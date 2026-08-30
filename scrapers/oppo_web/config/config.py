import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
# This scraper now lives at <repo>/scrapers/oppo_web/, so the creds/ folder
# shared by all three scrapers is two levels above BASE_DIR.
REPO_ROOT = BASE_DIR.parent.parent
CREDENTIALS = REPO_ROOT / "creds"
# DATA_DIR is also where the end-of-run receipt lands, which is how service.py
# reports what this run actually did rather than just its exit code.
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = DATA_DIR / "downloads"
RAW_DIR = DATA_DIR / "raw"
UPLOADED_DIR = DATA_DIR / "uploaded"

# Daily run log (one file per date) plus an append-only per-product status trail.
LOGS_DIR = BASE_DIR / "logs"
RUN_HISTORY_FILE = LOGS_DIR / "run_history.csv"


def _path(env_name, default):
    """Resolve an env path relative to the project root."""
    value = os.getenv(env_name, "").strip()
    path = Path(value) if value else Path(default)
    return path if path.is_absolute() else BASE_DIR / path


def _cred(env_name, default_filename):
    """Resolve a credential file inside the shared creds/ folder.

    An absolute path in the env var wins; a bare filename is looked up in
    creds/, so .env only ever needs to name the file.
    """
    value = os.getenv(env_name, "").strip()
    path = Path(value) if value else Path(default_filename)
    return path if path.is_absolute() else CREDENTIALS / path.name


# --- Google Sheet -------------------------------------------------------------
# Named explicitly rather than globbed, so other .json files in creds/ are ignored.
SERVICE_ACCOUNT_FILE = _cred("SERVICE_ACCOUNT_FILE", "oppo-ws-ingest-sa.json")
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
# The bundle is a property of the machine, not of this scraper, so it lives in
# the shared creds/ folder alongside the service-account key.
_CA_ENV = os.getenv("CA_BUNDLE", "").strip()
_CA_PATH = _cred("CA_BUNDLE", "") if _CA_ENV else None
CA_BUNDLE = str(_CA_PATH) if _CA_PATH and _CA_PATH.exists() else True

SAVE_RAW_RESPONSES = os.getenv("SAVE_RAW_RESPONSES", "1") not in ("0", "false", "False")

# --- BigQuery -----------------------------------------------------------------
# Stamped on every row so the three feeds stay distinguishable in one dataset.
PLATFORM = "oppo_web"

# No defaults: a wrong-but-plausible default silently routes a whole day of
# data into a dataset nobody queries, and reports success. Unset -> skip.
BQ_PROJECT_ID = os.getenv("BQ_PROJECT_ID", "").strip()
BQ_DATASET_ID = os.getenv("BQ_DATASET_ID", "").strip()
# Left empty on purpose - set BQ_TABLE_NAME in .env to switch the upload on.
BQ_TABLE_NAME = os.getenv("BQ_TABLE_NAME", "").strip()
BQ_CREDS_FILE = _cred("BQ_CREDS_FILE", os.getenv("BQ_SERVICE_FILENAME",
                                                 "oppo-ws-ingest-sa.json"))
BQ_UPLOAD_ENABLED = os.getenv("BQ_UPLOAD_ENABLED", "0") == "1"
# Region is fixed when a dataset is created and cannot be changed afterwards;
# it must match the other datasets in the project or queries cannot join them.
BQ_LOCATION = os.getenv("BQ_LOCATION", "asia-south1")
