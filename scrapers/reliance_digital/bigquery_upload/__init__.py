"""Shim onto the shared code in <repo>/common/.

Each scraper runs with its own directory as the working directory, so the repo
root is not importable by default. Adding it here keeps the shared logic in one
place instead of copied three times, while leaving every scraper runnable on its
own with `python <entry>.py`.

Two things come through this door:
  upload_csv_to_bigquery  the shared loader        (common/bigquery.py)
  write_receipt           the end-of-run status file the scheduler reports from
                          (common/receipt.py)
"""
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from common.bigquery import upload_csv_to_bigquery  # noqa: E402
from common.receipt import write_receipt  # noqa: E402

__all__ = ["upload_csv_to_bigquery", "write_receipt"]
