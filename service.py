#!/usr/bin/env python3
"""
OPPO scrapers - the always-on scheduler.

One long-running process that owns its own clock. It sleeps until the next time
listed in SCHEDULER_AT, runs all three scrapers, and sends a report every pass -
pass or fail. There is no cron, no Airflow and no Task Scheduler in the loop, and
no scheduling library either: a daily fire is one sleep to the next occurrence,
recomputed after every pass so a clock or DST change is picked up on the next hop
instead of drifting.

    python service.py                  run forever on the schedule (the deployment)
    python service.py --once           one pass now, then exit
    python service.py --once --dry-run run the scrapers, send NOTHING
    python service.py --notify-test    send a sample pass + fail report, then exit
    python service.py --next           print the next few fire times and exit

Configured entirely from the repo-root .env - see .env.example. Note that this
process is still supervised by launchd/systemd/Docker for "is it alive"; see
deploy/. That supervisor has no opinion about WHEN anything runs. This file does.
"""

import argparse
import datetime as _dt
import os
import signal
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent

try:
    from dotenv import load_dotenv
    # Explicit path, not a search: this process runs from the repo root but a
    # supervisor may start it from anywhere.
    load_dotenv(BASE / ".env")
except ImportError:
    pass    # .env support is optional; real environment variables still work

from common import notify, report as report_module
from common.lockfile import FileLock, LockBusy
from common.schedule import (
    DEFAULT_TIME, DEFAULT_TZ, describe, format_delay, get_timezone, next_run_at, parse_times,
)
from run_all import SCRAPERS, run_scrapers

LOG_DIR = BASE / "logs"
SERVICE_LOCK = LOG_DIR / "service.lock"
PASS_LOCK = LOG_DIR / "pass.lock"

_stopping = False


def log(message=""):
    """Timestamped line to stdout. The supervisor captures stdout to a file, so
    this is the service log - hence the flush on every line."""
    if message:
        print(f"{_dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  {message}", flush=True)
    else:
        print("", flush=True)


# ------------------------------- config ---------------------------------
def _flag(name, default=False):
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def load_config():
    """Read the schedule out of the environment, warning rather than raising."""
    warnings = []
    times = parse_times(os.getenv("SCHEDULER_AT", DEFAULT_TIME), warnings)
    tz = get_timezone(os.getenv("SCHEDULER_TZ", DEFAULT_TZ), warnings)

    try:
        retry_after = int(os.getenv("SCHEDULER_RETRY_AFTER_MINUTES", "0").strip() or "0")
    except ValueError:
        warnings.append("SCHEDULER_RETRY_AFTER_MINUTES is not a number - retries disabled")
        retry_after = 0

    return {
        "times": times,
        "tz": tz,
        "sequential": _flag("SCHEDULER_SEQUENTIAL", False),
        "enabled": _flag("SCHEDULER_ENABLED", True),
        "retry_after_minutes": max(0, retry_after),
        "warnings": warnings,
    }


def subprocess_env(config):
    """The environment each scraper subprocess gets.

    TZ is pinned to SCHEDULER_TZ on purpose. Every scraper stamps run_date from
    the LOCAL date and that column is the BigQuery partition key, so on a UTC
    host an early-morning IST run would file its rows under yesterday. Pinning TZ
    makes the schedule day and the partition day agree on any host, which is what
    "runs anywhere" has to mean for the data and not just for the code.
    """
    env = os.environ.copy()
    zone = getattr(config["tz"], "key", None)
    if zone:
        env["TZ"] = zone
    return env


# -------------------------------- a pass ---------------------------------
def run_pass(config, trigger="scheduled", dry_run=False, selected=None):
    """Run every scraper once, then build the report. Returns (report, results).

    Raises only if the machinery itself breaks; a scraper failing is a normal
    outcome recorded in the results.
    """
    started = _dt.datetime.now()
    stamp = started.strftime("%Y-%m-%d_%H-%M-%S")
    run_log_dir = LOG_DIR / "runs" / stamp

    selected = selected or SCRAPERS
    log(f"Pass starting ({trigger}) - {len(selected)} scraper(s), "
        f"{'sequential' if config['sequential'] else 'parallel'}, logs in {run_log_dir}")

    results = run_scrapers(
        selected,
        sequential=config["sequential"],
        on_line=lambda line: print(line, flush=True),
        env=subprocess_env(config),
        log_dir=run_log_dir,
    )

    failed = [name for name, result in results.items() if result["rc"] != 0]

    # A retry is safe because the BigQuery load is delete-then-append keyed on
    # run_date, so re-running a scraper replaces its own rows rather than adding
    # to them. Croma's bot wall is transient and usually clears on a second try.
    if failed and config["retry_after_minutes"] and not _stopping:
        wait_minutes = config["retry_after_minutes"]
        log(f"{len(failed)} scraper(s) failed: {', '.join(failed)}")
        log(f"Retrying just those in {wait_minutes} minute(s) "
            f"(SCHEDULER_RETRY_AFTER_MINUTES={wait_minutes}).")
        if _sleep_until(time.time() + wait_minutes * 60):
            retry_specs = [s for s in selected if s["name"] in failed]
            retry_dir = LOG_DIR / "runs" / f"{stamp}_retry"
            retried = run_scrapers(
                retry_specs,
                sequential=config["sequential"],
                on_line=lambda line: print(line, flush=True),
                env=subprocess_env(config),
                log_dir=retry_dir,
            )
            for name, result in retried.items():
                result["retried"] = True
                results[name] = result
            log(f"Retry finished: "
                f"{sum(1 for r in retried.values() if r['rc'] == 0)}/{len(retried)} recovered.")

    finished = _dt.datetime.now()
    upcoming = next_run_at(config["times"], config["tz"])

    built = report_module.render({
        "trigger": trigger,
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": finished.isoformat(timespec="seconds"),
        "schedule": describe(config["times"], config["tz"]),
        "next_run_at": upcoming.isoformat(timespec="seconds"),
        "results": list(results.values()),
        "dry_run": dry_run,
    })

    print()
    print(built["text"])
    print()

    if dry_run:
        log("Dry run: the report above was NOT sent.")
    else:
        notify.send(built, log=log)

    return built, results


# -------------------------------- sleeping --------------------------------
def _sleep_until(deadline_epoch):
    """Sleep until `deadline_epoch`, in short hops. Returns False if stopped.

    Short hops rather than one long sleep so SIGTERM is noticed within a second -
    a supervisor restarting the service should not wait out a 12-hour sleep - and
    so a laptop that suspends mid-wait re-checks the real clock on waking instead
    of firing late by however long it slept.
    """
    while not _stopping:
        remaining = deadline_epoch - time.time()
        if remaining <= 0:
            return True
        time.sleep(min(remaining, 1.0))
    return False


def _install_signal_handlers():
    def handler(signum, _frame):
        global _stopping
        _stopping = True
        log(f"Received {signal.Signals(signum).name} - finishing up and exiting.")

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(sig, handler)
        except (ValueError, OSError):
            pass    # not the main thread, or unsupported on this platform


# --------------------------------- modes ----------------------------------
def serve(config):
    """The deployment mode: loop until stopped."""
    log("=" * 70)
    log(f"OPPO scraper service starting (PID {os.getpid()})")
    log(f"Schedule: {describe(config['times'], config['tz'])}")
    log(f"Scrapers: {', '.join(s['name'] for s in SCRAPERS)}")
    channels = notify.enabled_channels()
    log(f"Notify  : {', '.join(channels) if channels else 'nothing (NOTIFY_CHANNELS is empty)'}")
    for warning in config["warnings"]:
        log(f"WARNING : {warning}")
    log("=" * 70)

    while not _stopping:
        upcoming = next_run_at(config["times"], config["tz"])
        delay = (upcoming - _dt.datetime.now(config["tz"])).total_seconds()
        log(f"Next run at {upcoming.strftime('%Y-%m-%d %H:%M:%S %Z')} "
            f"(in {format_delay(delay)}). Sleeping.")

        if not _sleep_until(time.time() + delay):
            break

        started = _dt.datetime.now()
        try:
            with FileLock(PASS_LOCK, "scheduled pass"):
                run_pass(config, trigger="scheduled")
        except LockBusy as busy:
            # Something else is already driving Chrome. Running anyway would kill
            # both. Skip this slot and say so rather than failing silently.
            log(f"SKIPPED this run: scrapers are already running under PID {busy.pid} "
                f"(a manual run_all.py, or a previous pass that has not finished). "
                f"Nothing was scraped and nothing was sent.")
        except Exception as exc:    # noqa: BLE001 - never let a pass kill the loop
            log(f"PASS CRASHED [{type(exc).__name__}]: {exc}")
            import traceback
            traceback.print_exc()
            try:
                crash = report_module.render_crash(
                    started.isoformat(timespec="seconds"), exc,
                    trigger="scheduled", schedule=describe(config["times"], config["tz"]))
                notify.send(crash, log=log)
            except Exception as report_error:   # noqa: BLE001
                log(f"Could not even send the crash report: {report_error}")

    log("Service stopped.")
    return 0


def notify_test(config):
    """Prove the notification path without waiting for 08:00 or burning a scrape.

    Sends TWO samples stamped on consecutive days, so they read as a sequence in
    the channel - a good day, then a bad one - rather than as two messages
    stamped the same minute, which look like a duplicate send.

    Day two carries one FAILED and one NO PRICES on purpose: those are the two
    different ways a run goes wrong, and the second is the one worth learning to
    recognise, because the scraper exits 0 and looks healthy from the outside.
    """
    channels = notify.enabled_channels()
    if not channels:
        log("NOTIFY_CHANNELS is empty, so there is nothing to test. "
            "Set it in .env (e.g. NOTIFY_CHANNELS=email) and try again.")
        return 1

    log(f"Sending two sample reports via: {', '.join(channels)}")
    today = _dt.datetime.now().replace(microsecond=0)
    yesterday = today - _dt.timedelta(days=1)
    schedule = describe(config["times"], config["tz"])

    def pass_result(started, results):
        return {
            "trigger": "manual", "schedule": schedule, "dry_run": False,
            "started_at": started.isoformat(timespec="seconds"),
            "finished_at": (started + _dt.timedelta(minutes=6, seconds=40)
                            ).isoformat(timespec="seconds"),
            "results": results,
        }

    def scraper(name, rc, elapsed, **receipt):
        return {"name": name, "rc": rc, "elapsed": elapsed,
                "log_path": f"logs/runs/sample/{name}.log", "receipt": receipt}

    # Day one - everything worked. This is what most mornings should look like.
    sample_ok = pass_result(yesterday, [
        scraper("croma", 0, 394.0, expected=14, products_ok=14, rows=14,
                rows_priced=14, uploaded=True, rows_uploaded=14),
        scraper("oppo_web", 0, 42.0, expected=2, products_ok=2, rows=14,
                rows_priced=14, uploaded=True, rows_uploaded=14),
        scraper("reliance_digital", 0, 49.0, expected=11, products_ok=11, rows=11,
                rows_priced=11, uploaded=True, rows_uploaded=11),
    ])

    # Day two - one hard failure and one silent one.
    sample_fail = pass_result(today, [
        scraper("croma", 0, 401.0, expected=14, products_ok=14, rows=14,
                rows_priced=14, uploaded=True, rows_uploaded=14),
        scraper("oppo_web", 1, 22.0, expected=2, products_ok=1, rows=6,
                rows_priced=6, uploaded=False,
                upload_skipped_reason="1 of 2 product(s) failed",
                exit_reason="Exiting 1: 1 of 2 product(s) failed."),
        scraper("reliance_digital", 0, 47.0, expected=11, products_ok=11, rows=11,
                rows_priced=0, uploaded=False),
    ])

    ok = notify.send({**report_module.render(sample_ok),
                      "subject": "[TEST] " + report_module.render(sample_ok)["subject"]}, log=log)
    fail = notify.send({**report_module.render(sample_fail),
                        "subject": "[TEST] " + report_module.render(sample_fail)["subject"]},
                       log=log)

    delivered = all(ok.values()) and all(fail.values())
    log("Both sample reports were delivered." if delivered
        else "At least one channel failed - see the lines above.")
    return 0 if delivered else 1


def show_next(config):
    """Print the next few fire times - a sanity check on SCHEDULER_AT/TZ."""
    print(f"Schedule: {describe(config['times'], config['tz'])}")
    for warning in config["warnings"]:
        print(f"WARNING : {warning}")
    moment = _dt.datetime.now(config["tz"])
    print(f"Now     : {moment.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    for index in range(5):
        moment = next_run_at(config["times"], config["tz"], moment)
        print(f"  {index + 1}. {moment.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    return 0


# ---------------------------------- main -----------------------------------
def parse_args():
    parser = argparse.ArgumentParser(
        description="Run the OPPO scrapers on a schedule and report on every run.")
    parser.add_argument("--once", action="store_true",
                        help="run a single pass now, then exit")
    parser.add_argument("--dry-run", action="store_true",
                        help="with --once: run the scrapers but send no notification")
    parser.add_argument("--notify-test", action="store_true",
                        help="send a sample pass and fail report, then exit")
    parser.add_argument("--next", action="store_true",
                        help="print the next few scheduled times, then exit")
    parser.add_argument("scrapers", nargs="*",
                        help="with --once: limit to these scrapers")
    return parser.parse_args()


def main():
    args = parse_args()
    config = load_config()
    _install_signal_handlers()

    if args.next:
        return show_next(config)

    if args.notify_test:
        return notify_test(config)

    selected = None
    if args.scrapers:
        known = {spec["name"]: spec for spec in SCRAPERS}
        unknown = [name for name in args.scrapers if name not in known]
        if unknown:
            print(f"Unknown scraper(s): {', '.join(unknown)}")
            print(f"Available: {', '.join(known)}")
            return 2
        selected = [known[name] for name in args.scrapers]

    if args.once:
        for warning in config["warnings"]:
            log(f"WARNING : {warning}")
        started = _dt.datetime.now()
        try:
            with FileLock(PASS_LOCK, "manual pass"):
                _, results = run_pass(config, trigger="manual",
                                      dry_run=args.dry_run, selected=selected)
        except LockBusy as busy:
            log(f"Not starting: scrapers are already running under PID {busy.pid}. "
                f"Wait for that run to finish, or stop it first.")
            return 2
        except Exception as exc:    # noqa: BLE001
            log(f"PASS CRASHED [{type(exc).__name__}]: {exc}")
            import traceback
            traceback.print_exc()
            if not args.dry_run:
                notify.send(report_module.render_crash(
                    started.isoformat(timespec="seconds"), exc, trigger="manual",
                    schedule=describe(config["times"], config["tz"])), log=log)
            return 1
        return 1 if any(result["rc"] != 0 for result in results.values()) else 0

    if not config["enabled"]:
        log("SCHEDULER_ENABLED=0, so the service will not run anything. "
            "Set it to 1 in .env when you are ready. Exiting.")
        return 0

    # One scheduler per machine. Two would scrape everything twice and send two
    # reports; worse, both would drive Chrome and neither would survive it.
    try:
        with FileLock(SERVICE_LOCK, "scheduler"):
            return serve(config)
    except LockBusy as busy:
        log(f"Another scheduler is already running (PID {busy.pid}, {SERVICE_LOCK}). "
            f"Exiting so the two do not scrape everything twice.")
        return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        log("Interrupted.")
        sys.exit(130)
