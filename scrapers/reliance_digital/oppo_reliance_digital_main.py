import time

from config import config
from src.storage.export_data import write_variants_csv
from src.storage.map_data import build_variant_records
from src.details_scraper.variants_details_scraper import fetch_variants
from src.google_sheet.read_google_sheet import get_product_ids

def start_scraper():
    product_entries = get_product_ids()
    all_variants = []
    for entry in product_entries:
        product_id = entry["article_id"]
        try:
            variants = fetch_variants(product_id)
        except Exception as error:
            print(f"Skipped product_id={product_id}: {error}")
            continue
        time.sleep(config.REQUEST_DELAY_SECONDS)

        matched_variant = None
        for variant in variants:
            if variant["article_id"] == product_id:
                matched_variant = variant
                break

        if not matched_variant:
            print(f"Skipped product_id={product_id}: not found in variant data")
            continue

        if entry["product_name"]:
            matched_variant["product_name"] = entry["product_name"]

        all_variants.append(matched_variant)

    records = build_variant_records(all_variants)
    path = write_variants_csv(records)
    print(f"Saved: {path}")
    print(f"Summary: {len(product_entries)} products in sheet, {len(records)} written to CSV, {len(product_entries) - len(records)} skipped")

if __name__ == "__main__":
    start_scraper()
