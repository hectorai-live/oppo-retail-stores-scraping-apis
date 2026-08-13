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

Usage:
    python run_all.py                     # run all three in parallel
    python run_all.py croma oppo_web      # run only the named scrapers
    python run_all.py --list              # list available scrapers
    python run_all.py --sequential        # one at a time (easier to read)
"""

import subprocess
import sys
import threading
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent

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


def _python():
    """Prefer the repo's own venv so `python run_all.py` works from anywhere."""
    for candidate in (BASE / ".venv" / "bin" / "python",
                      BASE / ".venv" / "Scripts" / "python.exe",
                      BASE / "venv" / "bin" / "python",
                      BASE / "venv" / "Scripts" / "python.exe"):
        if candidate.exists():
            return str(candidate)
    return sys.executable


def _run_one(spec, results):
    name = spec["name"]
    label = f"{_COLORS.get(name, '')}[{name}]{_RESET}"
    entry_path = spec["dir"] / spec["entry"]

    if not entry_path.exists():
        print(f"{label} ERROR: entry file not found: {entry_path}", flush=True)
        results[name] = {"rc": 127, "elapsed": 0.0}
        return

    start = time.time()
    print(f"{label} starting -> {spec['entry']}", flush=True)

    process = subprocess.Popen(
        [_python(), "-u", spec["entry"]],
        cwd=str(spec["dir"]),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    for line in process.stdout:
        print(f"{label} {line.rstrip()}", flush=True)

    process.wait()
    elapsed = time.time() - start
    results[name] = {"rc": process.returncode, "elapsed": elapsed}
    status = "OK" if process.returncode == 0 else f"FAILED (exit {process.returncode})"
    print(f"{label} {status} in {elapsed:.1f}s", flush=True)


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
    results = {}

    if sequential:
        for spec in selected:
            _run_one(spec, results)
    else:
        threads = [threading.Thread(target=_run_one, args=(spec, results), name=spec["name"])
                   for spec in selected]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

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
