"""
Saving rows into the one output CSV.

The CSV holds EXACTLY ONE RUN: whatever is scraped today, in sheet order, and
nothing else. There is deliberately no merge with the previous file - an old
run's products used to survive forever and pile up above the fresh ones.

Two things make that safe:
  * Full rewrite - save_to_csv() is handed the whole list of rows scraped so
    far this run and rewrites the file from it, so the file always mirrors
    memory exactly.
  * Atomic write - a temp file is written first and then swapped in, so an
    interrupted save can never leave a half-written CSV.

Because it is a full rewrite, saving after every product is still crash-safe:
stop at product 5 and the file holds exactly products 1-5.

save_to_csv() never raises: if the file is locked (open in Excel) it retries,
and as a last resort writes a `.recovered.csv` so scraped data is never lost.
"""

import json
import os
import sys
import time

import pandas as pd

from config.settings import CSV_COLUMNS, OFFER_COLUMNS, OUTPUT_CSV, SAVE_RETRIES
from src.utils.console import log


def serialize_offers(row):
    """Turn offer lists into JSON strings so the CSV holds a list of dicts."""
    for col in OFFER_COLUMNS:
        val = row.get(col, "NA")
        if isinstance(val, (list, dict)):
            row[col] = json.dumps(val, ensure_ascii=False)
    return row


def reset_output_csv():
    """Delete the previous run's CSV so today's run starts from nothing.

    Called once before scraping. Without it, a run that dies before its first
    save would leave yesterday's file sitting there looking current.
    Returns False (after explaining) if the file could not be removed - the
    first save of the run overwrites it anyway.
    """
    if not os.path.exists(OUTPUT_CSV):
        return True
    try:
        os.remove(OUTPUT_CSV)
        return True
    except PermissionError:
        log(f"  Could not clear {os.path.basename(OUTPUT_CSV)} - it is open in "
            f"Excel or another program. Close it; this run will overwrite it.")
        return False
    except OSError as exc:
        log(f"  Could not clear the old CSV: {exc}")
        return False


def _write_csv(frame, path):
    """Write atomically: build a temp file first, then swap it in. An
    interrupted write therefore can never leave a half-written CSV."""
    tmp_path = path + ".tmp"
    frame.to_csv(tmp_path, index=False, na_rep="NA")
    os.replace(tmp_path, path)


def save_to_csv(rows, interactive=True):
    """Rewrite OUTPUT_CSV from `rows` - this run's rows, in scrape order.

    Pass EVERY row scraped so far, not just the newest one: the file is
    replaced, not appended to.

    Never raises. If the file is locked (typically: open in Excel) it asks the
    user to close it and retries; if that still fails the data is written to a
    `.recovered.csv` next to it so nothing is ever lost.
    """
    if not rows:
        return False

    # fillna before astype: a missing key would otherwise become the string
    # "nan" in the CSV instead of the "NA" every other empty field uses.
    frame = pd.DataFrame(rows).fillna("NA").astype(str)

    # keep a stable, predictable column order
    ordered = [c for c in CSV_COLUMNS if c in frame.columns]
    extras = [c for c in frame.columns if c not in ordered]
    frame = frame[ordered + extras]

    for attempt in range(1, SAVE_RETRIES + 1):
        try:
            _write_csv(frame, OUTPUT_CSV)
            return True

        except PermissionError:
            log(f"  Cannot write {os.path.basename(OUTPUT_CSV)} - the file is open "
                f"in Excel or another program (attempt {attempt}/{SAVE_RETRIES}).")
            if interactive and attempt < SAVE_RETRIES and sys.stdin and sys.stdin.isatty():
                try:
                    input("  Close the file, then press Enter to retry (Ctrl+C to skip)... ")
                    continue
                except (KeyboardInterrupt, EOFError):
                    log("")
                    break
            elif attempt < SAVE_RETRIES:
                time.sleep(3)
                continue
            break

        except OSError as exc:
            log(f"  Could not write the CSV: {exc}")
            break

        except Exception as exc:
            log(f"  Unexpected error while saving [{type(exc).__name__}]: {exc}")
            break

    # Last resort: never throw the scraped data away.
    recovery_path = os.path.splitext(OUTPUT_CSV)[0] + ".recovered.csv"
    try:
        frame.to_csv(recovery_path, index=False, na_rep="NA")
        log(f"  Data was saved to {recovery_path} instead. "
            f"Rename it once the main file is free.")
    except Exception as exc:
        log(f"  Could not write the recovery file either: {exc}")
    return False
