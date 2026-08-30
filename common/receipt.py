"""A small JSON file each scraper drops at the end of a run: what it actually did.

The scheduler knows a scraper's exit code and how long it took, and nothing else -
the subprocess output is prose meant for a human. But "exit 0" is not the sentence
anyone wants at 08:05; "14 of 14 products, 14 rows in BigQuery" is. Those numbers
already exist inside each scraper at the end of its run, so the cheapest honest
route is for the scraper to write them down rather than for the scheduler to guess
by parsing log lines that were never meant to be an interface.

Deliberately best-effort in both directions:

  * write_receipt never raises. A run that scraped fine and uploaded fine must not
    be reported as failed because a status file could not be written.
  * read_receipt returns None when there is nothing to read, and the report says
    so rather than substituting zeros - "0 rows" is a claim, and a crash before
    the receipt was written is not evidence for it.

Every field is optional. The report renders what is present and shows a dash for
the rest, so a scraper can add a number later without anything else changing.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import tempfile
import time

FILENAME = "last_run.json"


def write_receipt(directory, **fields):
    """Write <directory>/last_run.json. Returns the path, or None if it failed.

    Written to a temp file and renamed, so a reader can never catch a half-written
    file - the scheduler reads this immediately after the process exits.
    """
    try:
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, FILENAME)
        payload = {"written_at": _dt.datetime.now().isoformat(timespec="seconds")}
        payload.update({key: _plain(value) for key, value in fields.items()})

        handle, temp_path = tempfile.mkstemp(dir=directory, prefix=".receipt-", suffix=".tmp")
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump(payload, file, indent=2, ensure_ascii=False)
        os.replace(temp_path, path)
        return path
    except Exception:   # noqa: BLE001 - a status file must never fail a good run
        return None


def read_receipt(directory, max_age_seconds=None):
    """Read <directory>/last_run.json, or None if absent, unreadable or stale.

    `max_age_seconds` guards the case that matters: a scraper that dies before
    writing leaves YESTERDAY's receipt on disk, and reporting yesterday's numbers
    for today's failed run would be a lie told with confidence. The scheduler
    passes the age of the current run.
    """
    path = os.path.join(str(directory), FILENAME)
    try:
        if max_age_seconds is not None:
            age = time.time() - os.path.getmtime(path)
            if age > max_age_seconds:
                return None
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _plain(value):
    """Coerce to something json.dump accepts; never raise on an odd type."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple, set)):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    return str(value)
