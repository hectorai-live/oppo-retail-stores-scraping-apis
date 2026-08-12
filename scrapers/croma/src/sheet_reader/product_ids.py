"""
The safe, never-raising front door for "give me the product ids".

One `except` per CAUSE, and each message says what broke, why, and how to fix
it. The final catch-all means an unexpected library error still exits cleanly
instead of dumping a traceback on the operator.
"""

import json
import os
import socket

import gspread

from config.settings import CREDS_PATH, SHEET_ID
from src.utils.console import log

from .sheet_client import _service_account_email, read_ids_from_sheet


def read_product_ids():
    """Get the product ids to scrape from the Google Sheet.

    The sheet is the only source. Every possible failure is caught and
    explained in plain English so the operator knows exactly what to fix.
    This function NEVER raises - it always returns a list (empty on failure,
    which main() treats as "stop, nothing to do").
    """
    log("Step 1: getting the product list from the Google Sheet...")

    if not os.path.exists(CREDS_PATH):
        log(f"  Google credentials not found at: {CREDS_PATH}")
        log("  Fix: copy creds/creds.example.json to creds/creds.json and fill in")
        log("       your service-account details (see README.md), or set CROMA_CREDS.")
        return []

    try:
        ids = read_ids_from_sheet()
        if ids:
            log(f"  Loaded {len(ids)} product id(s) from the Google Sheet.")
        else:
            log("  The sheet gave 0 usable ids - nothing to scrape.")
        return ids

    except (json.JSONDecodeError, ValueError) as exc:
        log(f"  {os.path.basename(CREDS_PATH)} is not a valid service-account json: {exc}")
        log("  Fix: re-download the key from Google Cloud Console (do not edit it by hand).")

    except gspread.exceptions.SpreadsheetNotFound:
        log(f"  Sheet id {SHEET_ID!r} was not found, or is not shared with this account.")
        log(f"  Fix: share the sheet (Viewer is enough) with {_service_account_email()}")

    except gspread.exceptions.APIError as exc:
        log(f"  Google refused the request: {exc}")
        log(f"  Usual cause: the sheet is not shared with {_service_account_email()},")
        log("  or the Sheets/Drive API is not enabled for that Google Cloud project.")

    except (socket.gaierror, socket.timeout, TimeoutError, ConnectionError) as exc:
        log(f"  Could not reach Google - looks like a network problem: {exc}")
        log("  Fix: check your internet connection / proxy / firewall.")

    except PermissionError as exc:
        log(f"  No permission to read the credentials file: {exc}")

    except Exception as exc:
        # Catch-all so an unexpected library error still degrades gracefully.
        log(f"  Unexpected problem reading the Google Sheet [{type(exc).__name__}]: {exc}")

    return []
