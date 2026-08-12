import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
CREDENTIALS = BASE_DIR / "creds"
OUTPUT_DIR = BASE_DIR / "data" / "downloads"
RAW_DIR = BASE_DIR / "data" / "raw"

# Daily run log (one file per date) plus an append-only per-product status trail.
LOGS_DIR = BASE_DIR / "logs"
RUN_HISTORY_FILE = LOGS_DIR / "run_history.csv"


def _path(env_name, default):
    """Resolve an env path relative to the project root."""
    value = os.getenv(env_name, "").strip()
    path = Path(value) if value else Path(default)
    return path if path.is_absolute() else BASE_DIR / path


# --- Google Sheet -------------------------------------------------------------
# Named explicitly rather than globbed, so other .json files in creds/ are ignored.
SERVICE_ACCOUNT_FILE = _path("SERVICE_ACCOUNT_FILE", "creds/service-account.json")
SHEET_ID = os.getenv("SHEET_ID", "")
SHEET_TAB = os.getenv("SHEET_TAB", "").strip()
SHEET_GID = int(os.getenv("SHEET_GID", "0") or 0)
PRODUCT_CODE_COLUMN = os.getenv("PRODUCT_CODE_COLUMN", "Product Code")
PRODUCT_NAME_COLUMN = os.getenv("PRODUCT_NAME_COLUMN", "Product Name")

# --- Output -------------------------------------------------------------------
OUTPUT_CSV = _path("OUTPUT_CSV", "data/downloads/oppo_offers.csv")

# --- OPPO API -----------------------------------------------------------------
GATEWAY = os.getenv("GATEWAY", "https://opsg-gateway-in.oppo.com/v2/api/rest/")

# product/page/fetch carries catalog detail only (no pricing at all);
# product/detail/fetch is the one returning products/prices/gifts.
PRODUCT_PAGE_URL = GATEWAY + "mall/product/page/fetch"
PRICE_URL = GATEWAY + "mall/product/detail/fetch"

STORE_VIEW_CODE = os.getenv("STORE_VIEW_CODE", "in")
CONFIG_MODULE = int(os.getenv("CONFIG_MODULE", "3"))
SETTLE_CHANNEL = int(os.getenv("SETTLE_CHANNEL", "3"))

REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "15"))
REQUEST_DELAY_SECONDS = float(os.getenv("REQUEST_DELAY_SECONDS", "1.0"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))

# An antivirus/proxy that scans HTTPS (Avast here) re-signs responses with a root
# certifi does not carry. Point CA_BUNDLE at certifi+that root to keep
# verification enabled; leave the variable blank to use the default roots.
_CA_ENV = os.getenv("CA_BUNDLE", "").strip()
_CA_PATH = _path("CA_BUNDLE", "") if _CA_ENV else None
CA_BUNDLE = str(_CA_PATH) if _CA_PATH and _CA_PATH.exists() else True

SAVE_RAW_RESPONSES = os.getenv("SAVE_RAW_RESPONSES", "1") not in ("0", "false", "False")
