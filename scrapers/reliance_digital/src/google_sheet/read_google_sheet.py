import time
import gspread
from google.oauth2.service_account import Credentials
from config import config
from src.details_scraper.catalog_details_scraper import resolve_product
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
]

def get_worksheet():
    credentials = Credentials.from_service_account_file(config.GOOGLE_SERVICE_ACCOUNT_FILE, scopes=SCOPES)
    client = gspread.authorize(credentials)
    spreadsheet = client.open_by_key(config.GOOGLE_SHEET_ID)
    return spreadsheet.worksheet(config.GOOGLE_SHEET_NAME)

def read_products():
    worksheet = get_worksheet()
    rows = worksheet.get_all_records()

    products = []
    for row in rows:
        url = row.get("URL", "").strip()
        if url:
            products.append({"url": url, "product_name": row.get("Product Name", "").strip()})

    print(f"Fetched {len(products)} products from Google Sheet")
    return products

def get_product_ids():
    products = read_products()
    product_ids = []
    seen = set()
    for product in products:
        try:
            resolved = resolve_product(product["url"])
        except Exception as error:
            print(f"Skipped url={product['url']}: {error}")
            continue
        time.sleep(config.REQUEST_DELAY_SECONDS)

        article_id = resolved["article_id"]
        if article_id not in seen:
            seen.add(article_id)
            # catalog_variant is the fallback for a product Reliance lists with
            # no variant grouping; it costs nothing extra, the catalog call that
            # produced the article_id already returned it.
            product_ids.append({"article_id": article_id,
                                "product_name": product["product_name"],
                                "catalog_variant": resolved["variant"]})

    print(f"Resolved {len(product_ids)} unique article_ids from Google Sheet")
    return product_ids
