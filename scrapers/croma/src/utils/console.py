"""
Console output and timestamps.

Imported by almost every other module, so it deliberately depends on nothing
inside this project - that keeps the import graph a simple one-way tree. That
is also why start_log_file() is handed a directory instead of reading the
config itself.

Every line log() prints is also written to the run's log file (once
start_log_file() has been called), so a failure can still be diagnosed after
the console window is gone.
"""

import os
import sys
import datetime


# Windows consoles default to cp1252, which cannot print the rupee sign that
# appears in every Croma price. Switch the console to UTF-8 when possible.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


_log_file = None      # open file handle, or None when logging to console only


def start_log_file(directory):
    """Start mirroring log() into <directory>/run-<timestamp>.log.

    Returns the path, or None if logging is disabled or the folder cannot be
    created - a missing log file must never stop a scrape.
    """
    global _log_file
    close_log_file()
    if not directory:
        return None
    try:
        os.makedirs(directory, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        path = os.path.join(directory, f"run-{stamp}.log")
        _log_file = open(path, "w", encoding="utf-8")
        return path
    except Exception:
        _log_file = None
        return None


def close_log_file():
    """Flush and close the run log. Safe to call when there isn't one."""
    global _log_file
    if _log_file is None:
        return
    try:
        _log_file.close()
    except Exception:
        pass
    _log_file = None


def log(message):
    """Single place that prints to the console, so the output style stays
    consistent and can later be swapped for a real logger.

    Printing must never crash the scraper. Old Windows consoles cannot encode
    characters like the rupee sign, so we replace them rather than blow up.
    """
    try:
        print(message, flush=True)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "ascii"
        safe = str(message).encode(encoding, errors="replace").decode(encoding)
        print(safe, flush=True)
    except Exception:
        pass

    if _log_file is not None:
        try:
            _log_file.write(f"{message}\n")
            _log_file.flush()
        except Exception:
            pass


def now_stamp():
    """A "YYYY-MM-DD HH:MM:SS" timestamp, for logging and messages."""
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
