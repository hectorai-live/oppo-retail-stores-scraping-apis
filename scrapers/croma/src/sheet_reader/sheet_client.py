"""
Talking to Google: the raw sheet read.

Everything here RAISES on failure, on purpose. Turning those failures into
human-readable advice is product_ids.py's job.
"""

import json

import gspread
from google.oauth2.service_account import Credentials

from config.settings import CREDS_PATH, PRODUCT_ID_COLUMN, SHEET_ID, WORKSHEET_GID
from src.utils.console import log


def _service_account_email():
    """Read ONLY the client_email out of the creds file, for error messages.
    The private key is never read or printed."""
    try:
        with open(CREDS_PATH, "r", encoding="utf-8") as handle:
            return json.load(handle).get("client_email", "<unknown>")
    except Exception:
        return "<unknown>"


def read_ids_from_sheet():
    """Return a list of product-id strings from the Google Sheet.

    Raises on any failure - read_product_ids() is the one that catches and
    converts those failures into human-readable advice.
    """
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets.readonly",
        "https://www.googleapis.com/auth/drive.readonly",
    ]
    creds = Credentials.from_service_account_file(CREDS_PATH, scopes=scopes)
    client = gspread.authorize(creds)
    spreadsheet = client.open_by_key(SHEET_ID)

    worksheet = None
    for ws in spreadsheet.worksheets():
        if ws.id == WORKSHEET_GID:
            worksheet = ws
            break
    if worksheet is None:
        log(f"  Note: no worksheet with gid {WORKSHEET_GID}; using the first sheet.")
        worksheet = spreadsheet.sheet1

    records = worksheet.get_all_records()   # list of dicts keyed by header row
    if not records:
        log("  The worksheet is empty.")
        return []

    if PRODUCT_ID_COLUMN not in records[0]:
        log(f"  Column {PRODUCT_ID_COLUMN!r} not found in the sheet.")
        log(f"  Columns that DO exist: {list(records[0].keys())}")
        log("  Fix: set CROMA_ID_COLUMN to one of those names, or rename the column.")
        return []

    ids = []
    for row in records:
        val = str(row.get(PRODUCT_ID_COLUMN, "")).strip()
        if val:
            ids.append(val)
    return ids
