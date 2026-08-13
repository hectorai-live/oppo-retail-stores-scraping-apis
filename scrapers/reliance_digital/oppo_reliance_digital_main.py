import time

from bigquery_upload import upload_csv_to_bigquery
from bigquery_upload.schema import reliance_digital_offers_schema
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
    expected = len(product_entries)
    skipped = expected - len(records)
    print(f"Saved: {path}")
    print(f"Summary: {expected} products in sheet, {len(records)} written to CSV, {skipped} skipped")

    # A short run must NOT upload: the load replaces every row carrying today's
    # run_date, so a partial set would delete a complete day and leave a
    # fragment behind. Same guard as croma.
    if records and skipped:
        print(f"Skipping the BigQuery upload: only {len(records)} of {expected} "
              f"product(s) produced rows. Uploading would replace today's complete "
              f"rows with this partial set. The CSV is on disk; re-run to load a full day.")
    elif records:
        upload_csv_to_bigquery(
            csv_path=path,
            credentials_path=config.BQ_CREDS_FILE,
            project_id=config.BQ_PROJECT_ID,
            dataset_id=config.BQ_DATASET_ID,
            table_name=config.BQ_TABLE_NAME,
            schema=reliance_digital_offers_schema,
            uploaded_dir=config.UPLOADED_DIR,
            enabled=config.BQ_UPLOAD_ENABLED,
            location=config.BQ_LOCATION,
            quality_column="mop",   # NULL = the sizes/ API returned no price
        )

    # Same exit-code rule as the other two: non-zero when the run was cut short
    # or produced nothing, zero when everything was attempted.
    if not records:
        print(f"Exiting 1: no products produced rows ({expected} were expected).")
        return 1
    if skipped:
        print(f"Exiting 1: the run was incomplete ({len(records)}/{expected} products).")
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(start_scraper())
