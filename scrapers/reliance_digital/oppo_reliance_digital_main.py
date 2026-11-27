import time

from bigquery_upload import upload_csv_to_bigquery, write_receipt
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

        # Not every product has variant siblings. Reliance lists some models -
        # the K14 Plus among them - with has_variant=false, and for those the
        # variants endpoint answers 200 with an empty list. Such a product is
        # simply its own only variant, and the catalog record fetched while
        # resolving the sheet URL already describes it in full.
        if not matched_variant:
            matched_variant = entry.get("catalog_variant")
            if matched_variant:
                print(f"product_id={product_id}: no variant grouping; "
                      f"using the catalog record for this product")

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
    # Rows can be written with no price at all: fetch_price returns all-None
    # rather than raising when the sizes/ API rejects the token, so a stale
    # RELIANCE_API_TOKEN produces a full set of priceless rows and an exit 0.
    # Counting them here is what lets the run report say so out loud.
    priced = sum(1 for record in records if record.get("mop") not in (None, ""))
    print(f"Saved: {path}")
    print(f"Summary: {expected} products in sheet, {len(records)} written to CSV, {skipped} skipped")
    if records and not priced:
        print(f"WARNING: none of the {len(records)} row(s) has a price. The sizes/ API "
              f"returned nothing usable - check the 'No pricing for' lines above for the "
              f"cause (an expired RELIANCE_API_TOKEN, or a CDN block).")

    # A short run must NOT upload: the load replaces every row carrying today's
    # run_date, so a partial set would delete a complete day and leave a
    # fragment behind. Same guard as croma.
    uploaded, skip_reason = False, None
    if records and skipped:
        skip_reason = f"only {len(records)} of {expected} product(s) produced rows"
        print(f"Skipping the BigQuery upload: only {len(records)} of {expected} "
              f"product(s) produced rows. Uploading would replace today's complete "
              f"rows with this partial set. The CSV is on disk; re-run to load a full day.")
    elif records:
        uploaded = upload_csv_to_bigquery(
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
    else:
        skip_reason = "no rows were produced"

    # Same exit-code rule as the other two: non-zero when the run was cut short
    # or produced nothing, zero when everything was attempted.
    if not records:
        reason = f"Exiting 1: no products produced rows ({expected} were expected)."
    elif skipped:
        reason = f"Exiting 1: the run was incomplete ({len(records)}/{expected} products)."
    else:
        reason = None

    # The scheduler reports from this, so it is written on every path - including
    # the two failure paths below, where knowing what did come back is the point.
    write_receipt(
        config.DATA_DIR,
        platform="reliance_digital",
        expected=expected,          # products in the sheet
        products_ok=len(records),   # one record per matched product
        rows=len(records),
        rows_priced=priced,
        skipped=skipped,
        uploaded=bool(uploaded),
        rows_uploaded=len(records) if uploaded else None,
        upload_skipped_reason=skip_reason,
        csv_path=str(path),
        exit_reason=reason,
    )

    if reason:
        print(reason)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(start_scraper())
