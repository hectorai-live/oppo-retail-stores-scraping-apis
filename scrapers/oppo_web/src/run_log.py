"""Dated run logs and an append-only per-product status history.

Two separate records, because they answer different questions:
  logs/oppo_offers_<date>.log  - full narrative of a run, for debugging
  logs/run_history.csv         - one row per product per run, for "did it work?"

Both are append-only and never pruned, so the history survives across daily runs.
Timestamps are local time (the schedule that triggers the run is local too).
"""
import csv
import logging
from datetime import datetime

from config import config

HISTORY_FIELDS = ["run_at", "product_id", "status", "skus", "priced", "error"]
LOG_FORMAT = "%(asctime)s %(levelname)-7s %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging(run_at=None, verbose=False):
    """Log to logs/oppo_offers_<date>.log and the console. Returns the log path."""
    run_at = run_at or datetime.now()
    config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = config.LOGS_DIR / f"oppo_offers_{run_at:%Y-%m-%d}.log"

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    console = logging.StreamHandler()
    console.setLevel(logging.DEBUG if verbose else logging.INFO)

    logging.basicConfig(
        level=logging.DEBUG,
        format=LOG_FORMAT,
        datefmt=DATE_FORMAT,
        handlers=[file_handler, console],
        force=True,  # replace handlers if a previous run configured them
    )
    return log_path


def append_history(rows):
    """Append per-product status rows, writing the header only on first create."""
    if not rows:
        return config.RUN_HISTORY_FILE

    path = config.RUN_HISTORY_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists()

    # utf-8-sig only when creating; appending it again would inject a BOM mid-file.
    with open(path, "a", newline="", encoding="utf-8-sig" if is_new else "utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=HISTORY_FIELDS, extrasaction="ignore")
        if is_new:
            writer.writeheader()
        writer.writerows(rows)
    return path


def history_row(run_at, product_id, status, skus=0, priced=0, error=""):
    return {
        "run_at": run_at.strftime("%Y-%m-%d %H:%M:%S"),
        "product_id": product_id,
        "status": status,
        "skus": skus,
        "priced": priced,
        # Keep the message single-line so the CSV stays readable.
        "error": " ".join(str(error).split()) if error else "",
    }
