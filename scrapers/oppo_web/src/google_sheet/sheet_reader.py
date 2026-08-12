"""Read the product list from the Google Sheet.

Read-only: the sheet is input, results go to the CSV. Nothing here writes back.
Authenticates with the service account JSON named by SERVICE_ACCOUNT_FILE in
.env, so other .json files sitting in creds/ are never picked up by mistake.
"""
import logging
import os

import gspread
from google.oauth2.service_account import Credentials

from config import config

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]


def _apply_ca_bundle():
    # google-auth and gspread go through requests, which reads these env vars at
    # request time. Only set when a bundle is configured; a machine without TLS
    # interception uses the system roots and needs nothing.
    if isinstance(config.CA_BUNDLE, str):
        os.environ.setdefault("REQUESTS_CA_BUNDLE", config.CA_BUNDLE)
        os.environ.setdefault("SSL_CERT_FILE", config.CA_BUNDLE)


def _credentials():
    path = config.SERVICE_ACCOUNT_FILE
    if not path or not path.exists():
        raise FileNotFoundError(
            f"Service account file not found: {path}\n"
            "Set SERVICE_ACCOUNT_FILE in .env to the key file inside creds/."
        )
    return Credentials.from_service_account_file(str(path), scopes=SCOPES)


def open_worksheet():
    """Open the configured tab, preferring the tab name and falling back to gid."""
    if not config.SHEET_ID:
        raise ValueError("SHEET_ID is not set in .env")

    _apply_ca_bundle()
    credentials = _credentials()
    spreadsheet = gspread.authorize(credentials).open_by_key(config.SHEET_ID)

    worksheet = None
    if config.SHEET_TAB:
        try:
            worksheet = spreadsheet.worksheet(config.SHEET_TAB)
        except gspread.WorksheetNotFound:
            logger.warning("Tab %r not found; falling back to gid=%s",
                           config.SHEET_TAB, config.SHEET_GID)
    if worksheet is None:
        worksheet = spreadsheet.get_worksheet_by_id(config.SHEET_GID)
    if worksheet is None:
        raise gspread.WorksheetNotFound(
            f"No tab named {config.SHEET_TAB!r} or with gid={config.SHEET_GID}"
        )

    logger.info("Opened %r tab %r (gid=%s) as %s",
                spreadsheet.title, worksheet.title, worksheet.id,
                credentials.service_account_email)
    return worksheet


def read_product_list(worksheet=None):
    """Return [{code, name}] for every populated product row, de-duplicated."""
    worksheet = worksheet or open_worksheet()
    values = worksheet.get_all_values()
    if not values:
        return [], worksheet

    header = [cell.strip().lower() for cell in values[0]]
    code_header = config.PRODUCT_CODE_COLUMN.strip().lower()
    name_header = config.PRODUCT_NAME_COLUMN.strip().lower()

    if code_header not in header:
        raise ValueError(
            f"Tab {worksheet.title!r} has no {config.PRODUCT_CODE_COLUMN!r} column; "
            f"found {values[0]}"
        )
    code_index = header.index(code_header)
    name_index = header.index(name_header) if name_header in header else None

    products, seen = [], set()
    for row in values[1:]:
        code = row[code_index].strip() if len(row) > code_index else ""
        if not code or code in seen:
            continue
        seen.add(code)
        name = ""
        if name_index is not None and len(row) > name_index:
            name = row[name_index].strip()
        products.append({"code": code, "name": name})

    return products, worksheet
