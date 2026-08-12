"""Project configuration - every setting lives in settings.py."""

from .settings import (
    BASE_DIR,
    CREDS_PATH,
    CSV_COLUMNS,
    HEADLESS,
    INSTANT_KEYWORDS,
    OFFER_COLUMNS,
    OUTPUT_CSV,
    PAGE_LOAD_TIMEOUT,
    PAGE_WAIT,
    PINCODE,
    PRODUCT_ID_COLUMN,
    PRODUCT_NAME_XPATH,
    SAVE_RETRIES,
    SHEET_ID,
    WORKSHEET_GID,
    _env,
)

__all__ = [
    "BASE_DIR", "CREDS_PATH", "CSV_COLUMNS", "HEADLESS", "INSTANT_KEYWORDS",
    "OFFER_COLUMNS", "OUTPUT_CSV", "PAGE_LOAD_TIMEOUT", "PAGE_WAIT", "PINCODE",
    "PRODUCT_ID_COLUMN", "PRODUCT_NAME_XPATH", "SAVE_RETRIES", "SHEET_ID",
    "WORKSHEET_GID", "_env",
]
