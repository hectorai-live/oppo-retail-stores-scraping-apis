"""
Every knob for the whole project, in one place.

This is the single most useful habit in the project: when you change something,
you change it HERE, not by hunting through the scrapers.

Nothing in this file does any work - it only defines values. That is why every
other module can import it without any risk of a circular import.
"""

import os

try:
    from dotenv import load_dotenv

    load_dotenv()   # values from .env become visible to _env() below
except ImportError:
    pass            # .env support is optional; plain env vars still work


# ============================== CONFIG ================================
# settings.py lives in <project>/config/, so the project root is TWO levels up.
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# This scraper now lives at <repo>/scrapers/croma/, so the repo root - and the
# creds/ folder shared by all three scrapers - is two levels above BASE_DIR.
REPO_ROOT = os.path.dirname(os.path.dirname(BASE_DIR))
CREDS_DIR = os.path.join(REPO_ROOT, "creds")


def _env(name, default):
    """Read an environment variable, falling back to the default.

    This is what lets somebody else run the project without editing code:
    they just set CROMA_SHEET_ID=... in their shell.
    """
    value = os.environ.get(name, "").strip()
    return value if value else default


# Google service-account json, shared with the other two scrapers.
# Anyone can point this elsewhere with CROMA_CREDS.
CREDS_PATH = _env("CROMA_CREDS", os.path.join(CREDS_DIR, "oppo-ws-ingest-sa.json"))

SHEET_ID = _env("CROMA_SHEET_ID", "1CYkMqni-Op3mgqzp2h-zvFPWj6yTX8rM_lQZT6A1z4U")
WORKSHEET_GID = int(_env("CROMA_SHEET_GID", "699216459"))   # gid from the sheet URL

# Header of the column that holds the product id / URL.
PRODUCT_ID_COLUMN = _env("CROMA_ID_COLUMN", "Product id")

OUTPUT_CSV = _env("CROMA_OUTPUT", os.path.join(BASE_DIR, "Oppo_Products_data.csv"))

# DATA_DIR is also where the end-of-run receipt lands, which is how service.py
# reports what this run actually did rather than just its exit code.
DATA_DIR = os.path.join(BASE_DIR, "data")

# Where an uploaded CSV is archived, so it stays as the local record of the run
# without being picked up again by the next one.
UPLOADED_DIR = _env("CROMA_UPLOADED_DIR", os.path.join(DATA_DIR, "uploaded"))

PINCODE = _env("CROMA_PINCODE", "")   # e.g. "400001". Empty -> just close the popup.

# Chrome runs hidden by default (faster, no window stealing focus).
# NOTE: Croma has bot protection. If a headless run starts returning all-"NA"
# rows, set CROMA_HEADLESS=0 to watch the real browser and see what it is shown.
HEADLESS = _env("CROMA_HEADLESS", "1") == "1"

PAGE_LOAD_TIMEOUT = int(_env("CROMA_PAGE_TIMEOUT", "25"))  # secs to wait for the title
PAGE_WAIT = int(_env("CROMA_PAGE_WAIT", "3"))              # base wait after dialog clicks

# --- retry / throttle -------------------------------------------------
# Croma's bot protection makes the odd page load fail for no lasting reason.
# One timeout used to become a permanent all-"NA" row; these three knobs are
# what turn a transient blip back into real data.
PRODUCT_ATTEMPTS = int(_env("CROMA_ATTEMPTS", "3"))     # tries per product page
RETRY_WAIT = int(_env("CROMA_RETRY_WAIT", "5"))         # secs before a retry (grows each try)
PRODUCT_DELAY = int(_env("CROMA_PRODUCT_DELAY", "2"))   # secs between two products
# One extra pass at the end over every product that still has no data.
FINAL_SWEEP = _env("CROMA_FINAL_SWEEP", "1") == "1"
# Chrome's session dies mid-run every so often (bot protection, a crash, a long
# headless session). Rather than dropping every remaining product, rebuild the
# browser and carry on - this many times before giving up.
BROWSER_RESTARTS = int(_env("CROMA_BROWSER_RESTARTS", "3"))

# Where the per-run console log is written. Set CROMA_LOG_DIR="" to disable.
LOG_DIR = _env("CROMA_LOG_DIR", os.path.join(BASE_DIR, "logs"))

# How many times save_to_csv retries when the CSV is locked (open in Excel).
SAVE_RETRIES = 3

# --- BigQuery ---------------------------------------------------------
# Which platform this scraper's rows came from, stamped on every row so the
# three feeds stay distinguishable once they are in the same dataset.
PLATFORM = "croma"

# No defaults: a wrong-but-plausible default silently routes a whole day of
# data into a dataset nobody queries, and reports success. Unset -> skip.
BQ_PROJECT_ID = _env("BQ_PROJECT_ID", "")
BQ_DATASET_ID = _env("BQ_DATASET_ID", "")
# Left empty on purpose - set BQ_TABLE_NAME in .env to switch the upload on.
BQ_TABLE_NAME = _env("BQ_TABLE_NAME", "")
BQ_CREDS_FILE = _env("BQ_CREDS_FILE",
                     os.path.join(CREDS_DIR, _env("BQ_SERVICE_FILENAME",
                                                  "oppo-ws-ingest-sa.json")))
BQ_UPLOAD_ENABLED = _env("BQ_UPLOAD_ENABLED", "0") == "1"
# Region is fixed when a dataset is created and cannot be changed afterwards;
# it must match the other datasets in the project or queries cannot join them.
BQ_LOCATION = _env("BQ_LOCATION", "asia-south1")
# ======================================================================


OFFER_COLUMNS = ["emi_offers", "no_cost_emi_offers", "instant_offers", "super_savings"]

# The four leading columns are the contract shared with the other two scrapers:
# run_date is the partition / dedup key, platform says which feed a row is from.
# `mop` keeps Croma's raw on-page text ("Rs.19,999.00"); `mop_numeric` is the
# same value parsed to a number, because BigQuery cannot aggregate the string.
CSV_COLUMNS = [
    "run_date", "updated_on", "platform",
    "product_id", "product_name", "mop", "mop_numeric",
    "emi_offers", "no_cost_emi_offers", "instant_offers", "super_savings",
]

# An offer inside the Super Savings dialog whose text contains any of these
# words is treated as an "instant offer" and stored in instant_offers;
# everything else in that dialog goes to super_savings.
INSTANT_KEYWORDS = ["instant"]

# Product title can live under a couple of slightly different wrappers; try a
# tolerant selector first, then the original exact one.
PRODUCT_NAME_XPATH = "//div[contains(@class,'info-wrap')]//h1 | //h1[@class='pdp-title']"
