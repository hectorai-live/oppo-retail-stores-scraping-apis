"""
Every knob for the whole project, in one place.

This is the single most useful habit in the project: when you change something,
you change it HERE, not by hunting through the scrapers.

Nothing in this file does any work - it only defines values. That is why every
other module can import it without any risk of a circular import.
"""

import os


# ============================== CONFIG ================================
# settings.py lives in <project>/config/, so the project root is TWO levels up.
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _env(name, default):
    """Read an environment variable, falling back to the default.

    This is what lets somebody else run the project without editing code:
    they just set CROMA_SHEET_ID=... in their shell.
    """
    value = os.environ.get(name, "").strip()
    return value if value else default


# Google service-account json. Anyone can point this elsewhere with CROMA_CREDS.
CREDS_PATH = _env("CROMA_CREDS", os.path.join(BASE_DIR, "creds", "creds.json"))

SHEET_ID = _env("CROMA_SHEET_ID", "1CYkMqni-Op3mgqzp2h-zvFPWj6yTX8rM_lQZT6A1z4U")
WORKSHEET_GID = int(_env("CROMA_SHEET_GID", "699216459"))   # gid from the sheet URL

# Header of the column that holds the product id / URL.
PRODUCT_ID_COLUMN = _env("CROMA_ID_COLUMN", "Product id")

OUTPUT_CSV = _env("CROMA_OUTPUT", os.path.join(BASE_DIR, "Oppo_Products_data.csv"))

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

# Where the per-run console log is written. Set CROMA_LOG_DIR="" to disable.
LOG_DIR = _env("CROMA_LOG_DIR", os.path.join(BASE_DIR, "logs"))

# How many times save_to_csv retries when the CSV is locked (open in Excel).
SAVE_RETRIES = 3
# ======================================================================


OFFER_COLUMNS = ["emi_offers", "no_cost_emi_offers", "instant_offers", "super_savings"]

CSV_COLUMNS = [
    "product_id", "product_name", "mop",
    "emi_offers", "no_cost_emi_offers", "instant_offers", "super_savings",
]

# An offer inside the Super Savings dialog whose text contains any of these
# words is treated as an "instant offer" and stored in instant_offers;
# everything else in that dialog goes to super_savings.
INSTANT_KEYWORDS = ["instant"]

# Product title can live under a couple of slightly different wrappers; try a
# tolerant selector first, then the original exact one.
PRODUCT_NAME_XPATH = "//div[contains(@class,'info-wrap')]//h1 | //h1[@class='pdp-title']"
