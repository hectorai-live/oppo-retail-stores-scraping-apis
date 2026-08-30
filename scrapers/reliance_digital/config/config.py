import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

# Two credential locations, on purpose:
#   creds/         (here)  - the captured cURL files, which are endpoint-specific
#                            to Reliance and expire, so they stay with the scraper
#   ../../creds/           - the service-account key shared by all three scrapers
CREDENTIALS = BASE_DIR / "creds"
SHARED_CREDENTIALS = BASE_DIR.parent.parent / "creds"

# DATA_DIR is also where the end-of-run receipt lands, which is how service.py
# reports what this run actually did rather than just its exit code.
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = DATA_DIR / "downloads"
UPLOADED_DIR = DATA_DIR / "uploaded"
LOGS_DIR = BASE_DIR / "logs"

VARIANTS_CURL_FILE = CREDENTIALS / "variants-reliance-digital.txt"
EMI_CURL_FILE = CREDENTIALS / "emi-options-bank-offers-reliance-digital.txt"


def _shared_cred(env_name, default_filename):
    """Resolve a credential in the shared creds/ folder; absolute paths win."""
    value = os.getenv(env_name, "").strip()
    path = Path(value) if value else Path(default_filename)
    return path if path.is_absolute() else SHARED_CREDENTIALS / path.name


GOOGLE_SERVICE_ACCOUNT_FILE = _shared_cred("GOOGLE_SERVICE_ACCOUNT_FILE",
                                           "oppo-ws-ingest-sa.json")
GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID", "")
GOOGLE_SHEET_NAME = os.getenv("GOOGLE_SHEET_NAME", "Sheet1")

VARIANTS_URL_TEMPLATE = "https://www.reliancedigital.in/ext/raven-api/v1.0/products/{product_id}/variants"
EMI_URL_TEMPLATE = "https://www.reliancedigital.in/ext/raven-api/promotions?article-id={article_id}&slug={slug}"
CATALOG_URL_TEMPLATE = "https://www.reliancedigital.in/ext/raven-api/catalog/v1.0/products/{slug}"

# Fynd storefront catalog API - the authoritative source for MRP / MOP.
# Unlike the two raven-api endpoints above this needs no captured cookies, only
# the Bearer token below, so it does not expire with a browser session.
SIZES_URL_TEMPLATE = "https://www.reliancedigital.in/api/service/application/catalog/v1.0/products/{slug}/sizes/"
# Public storefront token, but still a credential: the endpoint 401s without it.
SIZES_API_TOKEN = os.getenv("RELIANCE_API_TOKEN", "")

USER_AGENT = os.getenv(
    "USER_AGENT",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36",
)

REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "15"))
REQUEST_DELAY_SECONDS = float(os.getenv("REQUEST_DELAY_SECONDS", "1.0"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))

# --- BigQuery ---------------------------------------------------------------
# Stamped on every row so the three feeds stay distinguishable in one dataset.
PLATFORM = "reliance_digital"

# No defaults: a wrong-but-plausible default silently routes a whole day of
# data into a dataset nobody queries, and reports success. Unset -> skip.
BQ_PROJECT_ID = os.getenv("BQ_PROJECT_ID", "").strip()
BQ_DATASET_ID = os.getenv("BQ_DATASET_ID", "").strip()
# Left empty on purpose - set BQ_TABLE_NAME in .env to switch the upload on.
BQ_TABLE_NAME = os.getenv("BQ_TABLE_NAME", "").strip()
BQ_CREDS_FILE = _shared_cred("BQ_CREDS_FILE",
                             os.getenv("BQ_SERVICE_FILENAME", "oppo-ws-ingest-sa.json"))
BQ_UPLOAD_ENABLED = os.getenv("BQ_UPLOAD_ENABLED", "0") == "1"
# Region is fixed when a dataset is created and cannot be changed afterwards;
# it must match the other datasets in the project or queries cannot join them.
BQ_LOCATION = os.getenv("BQ_LOCATION", "asia-south1")
