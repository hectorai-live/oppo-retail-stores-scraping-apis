import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
CREDENTIALS= BASE_DIR / "creds"
OUTPUT_DIR = BASE_DIR / "data" / "downloads"
VARIANTS_CURL_FILE = CREDENTIALS / "variants-reliance-digital.txt"
EMI_CURL_FILE = CREDENTIALS / "emi-options-bank-offers-reliance-digital.txt"

GOOGLE_SERVICE_ACCOUNT_FILE = CREDENTIALS / os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "google-sheets-service-account.json")
GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID", "")
GOOGLE_SHEET_NAME = os.getenv("GOOGLE_SHEET_NAME", "Sheet1")

VARIANTS_URL_TEMPLATE = "https://www.reliancedigital.in/ext/raven-api/v1.0/products/{product_id}/variants"
EMI_URL_TEMPLATE = "https://www.reliancedigital.in/ext/raven-api/promotions?article-id={article_id}&slug={slug}"
CATALOG_URL_TEMPLATE = "https://www.reliancedigital.in/ext/raven-api/catalog/v1.0/products/{slug}"
REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "15"))
REQUEST_DELAY_SECONDS = float(os.getenv("REQUEST_DELAY_SECONDS", "1.0"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))