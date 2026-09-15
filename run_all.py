#!/usr/bin/env python3
"""
OPPO scrapers - single entry point.

Runs the Croma, OPPO Web and Reliance Digital scrapers in parallel, each as an
isolated subprocess in its own folder, streams their output with a per-scraper
label, and prints a summary at the end.

The three are run as subprocesses rather than imported, on purpose:
  * each ships its own top-level `config`, `src` and `bigquery_upload` packages,
    which would collide in a single interpreter, and
  * croma drives a real Chrome through Selenium while the other two are plain
    HTTP - keeping them in separate processes means one hanging browser cannot
    take the other two down.

All three read the shared service-account key in ./creds and, when their own
.env names a BQ_TABLE_NAME, upload their CSV to BigQuery themselves.

`run_scrapers()` is the same machinery without the CLI, so service.py can run a
scheduled pass and report on it. Everything below `main()` is presentation.

Usage:
    python run_all.py                     # run all three in parallel
    python run_all.py croma oppo_web      # run only the named scrapers
    python run_all.py --list              # list available scrapers
    python run_all.py --sequential        # one at a time (easier to read)
"""

import datetime as _dt
import os
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

from common.lockfile import FileLock, LockBusy
from common.receipt import read_receipt

BASE = Path(__file__).resolve().parent
PASS_LOCK = BASE / "logs" / "pass.lock"

# entry = the file that runs the full pipeline (scrape -> CSV -> BigQuery)
SCRAPERS = [
    {"name": "croma",
     "dir": BASE / "scrapers" / "croma",
     "entry": "Oppo_main.py",
     "about": "Selenium/XPath on croma.com product pages"},
    {"name": "oppo_web",
     "dir": BASE / "scrapers" / "oppo_web",
     "entry": "oppo_offers_batch.py",
     "about": "OPPO gateway API (headless, no browser)"},
    {"name": "reliance_digital",
     "dir": BASE / "scrapers" / "reliance_digital",
     "entry": "oppo_reliance_digital_main.py",
     "about": "Reliance raven-api + Fynd catalog API (no browser)"},
]

# ANSI colours so interleaved parallel output stays readable
_COLORS = {"croma": "\033[35m", "oppo_web": "\033[36m", "reliance_digital": "\033[32m"}
_RESET = "\033[0m"
_BOLD = "\033[1m"

# How many trailing output lines to keep per scraper. Enough to explain a failure
# in the run report, small enough that three of them stay readable in an email.
TAIL_LINES = 40

# Kill a scraper that has run this long, and report it as failed.
#
# This exists because of a real incident: oppo_web scraped fine, then hung for
# ELEVEN HOURS inside the BigQuery upload holding dead HTTPS sockets after the
# laptop slept. A hang is not an exception, so nothing caught it - the pass never
# finished, no report was sent, and the scheduler sat blocked waiting on that one
# thread, so the next day's run would not have fired either. One stuck scraper
# silently stopped the whole pipeline.
#
# 45 minutes is chosen against croma, the slowest, at ~7 minutes: generous enough
# that a slow-but-working run is never killed, short enough that a wedged one is
# reported the same morning instead of never.
TIMEOUT_MINUTES = float(os.getenv("SCRAPER_TIMEOUT_MINUTES", "45") or "45")

# Exit code for "killed by the watchdog" - matches GNU timeout(1)'s convention.
RC_TIMEOUT = 124


def _emit(text):
    print(text, flush=True)


def _python():
    """Prefer the repo's own venv so `python run_all.py` works from anywhere."""
    for candidate in (BASE / ".venv" / "bin" / "python",
                      BASE / ".venv" / "Scripts" / "python.exe",
                      BASE / "venv" / "bin" / "python",
                      BASE / "venv" / "Scripts" / "python.exe"):
        if candidate.exists():
            return str(candidate)
    return sys.executable


def _run_one(spec, results, on_line=_emit, env=None, log_dir=None):
    name = spec["name"]
    label = f"{_COLORS.get(name, '')}[{name}]{_RESET}"
    entry_path = spec["dir"] / spec["entry"]
    started_at = _dt.datetime.now()

    if not entry_path.exists():
        on_line(f"{label} ERROR: entry file not found: {entry_path}")
        results[name] = {"name": name, "rc": 127, "elapsed": 0.0,
                         "started_at": started_at.isoformat(timespec="seconds"),
                         "finished_at": started_at.isoformat(timespec="seconds"),
                         "log_path": None, "tail": [f"entry file not found: {entry_path}"],
                         "receipt": None}
        return

    # Reliance writes no log file of its own, so without this its output exists
    # only in whatever terminal was watching. Teeing here gives all three a file.
    log_file, log_path = None, None
    if log_dir:
        try:
            os.makedirs(log_dir, exist_ok=True)
            log_path = os.path.join(str(log_dir), f"{name}.log")
            log_file = open(log_path, "w", encoding="utf-8", errors="replace")
        except OSError:
            log_file, log_path = None, None   # a missing log must not stop a run

    start = time.time()
    tail = deque(maxlen=TAIL_LINES)
    timed_out = threading.Event()
    finished = threading.Event()
    watchdog = None
    on_line(f"{label} starting -> {spec['entry']}")

    try:
        process = subprocess.Popen(
            [_python(), "-u", spec["entry"]],
            cwd=str(spec["dir"]),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            env=env,
        )

        def _give_up():
            """Stop a scraper that is no longer making progress.

            SIGTERM first so Python can run its cleanup and flush the log, then
            SIGKILL if it will not go. A process wedged on a dead socket often
            ignores the polite request.
            """
            timed_out.set()
            on_line(f"{label} TIMED OUT after {TIMEOUT_MINUTES:g} minute(s) - stopping it. "
                    f"Raise SCRAPER_TIMEOUT_MINUTES if this run legitimately needs longer.")
            try:
                process.terminate()
                try:
                    process.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    on_line(f"{label} did not stop on SIGTERM; killing it.")
                    process.kill()
            except Exception:   # noqa: BLE001 - it may have exited on its own by now
                pass

        def _watch():
            """Poll WALL-CLOCK time until the deadline, then give up.

            Deliberately not threading.Timer. Timer waits on a condition
            variable, which uses time.monotonic(), and on macOS the monotonic
            clock STOPS while the machine is asleep. Measured on this laptop:
            55h of wall clock since boot, 21h of monotonic - 61% of elapsed time
            invisible. A 45-minute Timer therefore needed ~2 hours of real time
            to fire, and a run that hung at 12:25 was still hanging at 16:30
            with the watchdog none the wiser.

            time.time() is the wall clock and keeps running across sleep, so
            re-reading it every few seconds measures the thing we actually
            promised: minutes on the wall, not minutes of CPU being awake.
            """
            deadline = time.time() + TIMEOUT_MINUTES * 60
            while not finished.is_set():
                remaining = deadline - time.time()
                if remaining <= 0:
                    _give_up()
                    return
                # Short hops: after a sleep, time.time() jumps and the next
                # hop notices immediately rather than waiting out a long sleep.
                finished.wait(min(remaining, 15))

        if TIMEOUT_MINUTES > 0:
            watchdog = threading.Thread(target=_watch, name=f"watchdog-{name}", daemon=True)
            watchdog.start()

        for line in process.stdout:
            stripped = line.rstrip()
            tail.append(stripped)
            if log_file:
                log_file.write(line)
            on_line(f"{label} {stripped}")

        process.wait()
        returncode = process.returncode

        if timed_out.is_set():
            # Report the watchdog's verdict, not the signal's exit code, so the
            # run report can say WHY rather than showing a bare negative number.
            returncode = RC_TIMEOUT
            note = (f"Stopped by the watchdog after {TIMEOUT_MINUTES:g} minutes - it was "
                    f"still running but no longer making progress. The usual cause is a "
                    f"network connection that died while the machine slept, leaving the "
                    f"upload waiting on a socket that will never answer.")
            tail.append(note)
            if log_file:
                log_file.write(note + "\n")
    except Exception as exc:            # noqa: BLE001 - one scraper cannot kill the pass
        tail.append(f"{type(exc).__name__}: {exc}")
        on_line(f"{label} ERROR: could not run {spec['entry']} - {type(exc).__name__}: {exc}")
        returncode = 126
    finally:
        finished.set()          # stop the watchdog thread
        if log_file:
            log_file.close()

    elapsed = time.time() - start
    finished_at = _dt.datetime.now()

    # Only trust a receipt this run could have written. A scraper that died early
    # leaves yesterday's file behind, and yesterday's numbers on today's failure
    # would be a lie told with confidence.
    receipt = read_receipt(spec["dir"] / "data", max_age_seconds=elapsed + 120)

    results[name] = {
        "name": name,
        "rc": returncode,
        "elapsed": elapsed,
        "started_at": started_at.isoformat(timespec="seconds"),
        "finished_at": finished_at.isoformat(timespec="seconds"),
        "log_path": log_path,
        "tail": list(tail),
        "receipt": receipt,
    }
    status = "OK" if returncode == 0 else f"FAILED (exit {returncode})"
    on_line(f"{label} {status} in {elapsed:.1f}s")


def run_scrapers(selected=None, sequential=False, on_line=_emit, env=None, log_dir=None):
    """Run the given scrapers and return {name: result} in SCRAPERS order.

    This is what service.py calls. `on_line` receives every output line already
    labelled; `env` is passed to each subprocess (the scheduler uses it to pin
    TZ); `log_dir` tees each scraper's output to <log_dir>/<name>.log.

    Each result: name, rc, elapsed, started_at, finished_at, log_path, tail,
    receipt. `rc == 0` means the scraper considered its own run complete.
    """
    selected = list(selected or SCRAPERS)
    results = {}

    if sequential:
        for spec in selected:
            _run_one(spec, results, on_line, env, log_dir)
    else:
        threads = [threading.Thread(target=_run_one,
                                    args=(spec, results, on_line, env, log_dir),
                                    name=spec["name"])
                   for spec in selected]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    # Rebuild in SCRAPERS order: parallel threads finish out of order, and a
    # report whose rows shuffle daily is harder to read at a glance.
    #
    # Every selected scraper gets an entry even if its thread died before
    # recording one. A scraper silently missing from the report reads as a
    # scraper that was never asked to run, which is the opposite of the truth.
    ordered = {}
    for spec in selected:
        name = spec["name"]
        ordered[name] = results.get(name, {
            "name": name, "rc": -1, "elapsed": 0.0,
            "started_at": None, "finished_at": None, "log_path": None,
            "tail": ["This scraper recorded no result at all - the run that was "
                     "supposed to start it did not report back."],
            "receipt": None,
        })
    return ordered


def main():
    args = [a for a in sys.argv[1:] if a]

    if "--list" in args or "-l" in args:
        print("Available scrapers:")
        for spec in SCRAPERS:
            print(f"  - {spec['name']:<18} {spec['entry']:<32} {spec['about']}")
        return 0

    sequential = "--sequential" in args or "-s" in args

    selected = SCRAPERS
    names = [a for a in args if not a.startswith("-")]
    if names:
        known = {s["name"]: s for s in SCRAPERS}
        unknown = [n for n in names if n not in known]
        if unknown:
            print(f"Unknown scraper(s): {', '.join(unknown)}")
            print(f"Available: {', '.join(known)}")
            return 2
        selected = [known[n] for n in names]

    mode = "sequentially" if sequential else "in parallel"
    print(f"{_BOLD}OPPO scrapers{_RESET} - running {len(selected)} scraper(s) {mode}: "
          f"{', '.join(s['name'] for s in selected)}\n")

    overall_start = time.time()

    # Refuse to run alongside a scheduled pass. Two Selenium sessions fighting
    # over Chrome kills both, which is exactly how a Croma run died once already.
    try:
        with FileLock(PASS_LOCK, "run_all.py"):
            results = run_scrapers(selected, sequential=sequential)
    except LockBusy as busy:
        print(f"Not starting: the scrapers are already running under PID {busy.pid}.")
        print(f"That is usually service.py running a scheduled pass. Wait for it to "
              f"finish, or stop it first.")
        return 2

    total = time.time() - overall_start
    print(f"\n{_BOLD}{'=' * 60}{_RESET}")
    print(f"{_BOLD}SUMMARY{_RESET}  (wall clock: {total:.1f}s)")
    print(f"{_BOLD}{'=' * 60}{_RESET}")
    failures = 0
    for spec in selected:
        name = spec["name"]
        result = results.get(name, {"rc": -1, "elapsed": 0.0})
        ok = result["rc"] == 0
        failures += 0 if ok else 1
        mark = "OK  " if ok else "FAIL"
        state = "OK" if ok else f"exit {result['rc']}"
        print(f"  [{mark}] {name:<18} {state:<12} {result['elapsed']:.1f}s")
    print()

    # Non-zero exit so a scheduler notices a failed scraper.
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
