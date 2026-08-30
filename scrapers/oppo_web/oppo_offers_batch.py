"""Read product IDs from the Google Sheet, fetch each phone's offers, write a CSV.

    python oppo_offers_batch.py                     # normal daily run
    python oppo_offers_batch.py --fixture saved.json  # offline, replay a saved payload
    python oppo_offers_batch.py --verbose           # show every request on the console

One row per variant. Columns: Product ID, Product Name, Variant, MOP,
Student Offer, Exchange Offer, Bank Offer 0% Interest Max Months, Instant
Discounts. The four offer columns hold JSON, or "not available" when the variant
has no offer of that kind.

Two API calls per phone: detail/fetch for pricing and bank offers, page/fetch for
the student and exchange offers.

The Google Sheet is read-only input. The run narrative goes to
logs/oppo_offers_<date>.log, a per-product row is appended to
logs/run_history.csv, and the process exits 1 if any product failed.
"""
import argparse
import logging
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

from bigquery_upload import upload_csv_to_bigquery, write_receipt
from bigquery_upload.schema import oppo_web_offers_schema
from config import config
from src.google_sheet import read_product_list
from src.api_clients.api_clients import build_session
from src.details_scraper.price_scraper import fetch_product_prices, load_fixture
from src.details_scraper.product_page_scraper import fetch_product_page, load_page_fixture
from src.run_log import append_history, history_row, setup_logging
from src.storage.map_offers import build_offer_records
from src.storage.map_page_offers import build_page_offers
from src.storage.offer_sheet import build_variant_rows, stamp, write_csv

logger = logging.getLogger("oppo_offers")


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", default=None, help="Saved payload file or directory (offline)")
    parser.add_argument("--out", default=None, help="Override the output CSV path")
    parser.add_argument("--delay", type=float, default=config.REQUEST_DELAY_SECONDS,
                        help="Seconds to wait between requests")
    parser.add_argument("--verbose", action="store_true", help="Log every request to the console")
    return parser.parse_args()


def fetch_one(product, args, session):
    """Fetch one phone. Returns one row per variant.

    Two calls per phone: detail/fetch for pricing and bank offers, page/fetch for
    the student and exchange offers. A page/fetch failure is not fatal - the
    pricing is the more valuable half, so those two columns fall back to
    "not available" rather than losing the whole product.
    """
    code = product["code"]
    if args.fixture:
        data = load_fixture(code, args.fixture)
        page = load_page_fixture(code, args.fixture)
    else:
        data = fetch_product_prices(code, session=session)
        try:
            page = fetch_product_page(code, session=session)
        except Exception as exc:
            page = {}
            logger.warning("%s: page/fetch failed, no student/exchange offers - %s: %s",
                           code, type(exc).__name__, exc)

    return build_variant_rows(code, build_offer_records(data), product.get("name", ""),
                              page_offers=build_page_offers(page))


def main():
    args = parse_args()
    run_at = datetime.now()
    log_path = setup_logging(run_at, verbose=args.verbose)
    output_path = Path(args.out) if args.out else config.OUTPUT_CSV

    logger.info("=" * 70)
    logger.info("Run started %s | log=%s", run_at.strftime("%Y-%m-%d %H:%M:%S"), log_path.name)

    # 1. Read the product list from the Google Sheet.
    try:
        products, worksheet = read_product_list()
    except Exception as exc:
        logger.error("Could not read the sheet: %s: %s", type(exc).__name__, exc)
        logger.debug("Traceback:\n%s", traceback.format_exc())
        append_history([history_row(run_at, "-", "FAILED", error=exc)])
        return 1

    if not products:
        logger.error("No product IDs found in tab %r", worksheet.title)
        append_history([history_row(run_at, "-", "FAILED", error="no product IDs in sheet")])
        return 1
    logger.info("Read %d product IDs from tab %r", len(products), worksheet.title)

    # 2. One HTTP session, reused for every product.
    session = None if args.fixture else build_session()

    # 3. Fetch each phone; one bad ID must not kill the run.
    rows, history, failed = [], [], 0
    total = len(products)

    for index, product in enumerate(products, start=1):
        code = product["code"]
        try:
            variant_rows = fetch_one(product, args, session)
            rows.extend(variant_rows)
            priced = [r for r in variant_rows if r.get("mop") != ""]
            status = "OK" if priced else "NO_PRICING"
            mops = sorted({r["mop"] for r in priced})
            history.append(history_row(run_at, code, status, len(variant_rows), len(priced)))
            logger.info("[%d/%d] %s %s - %s, %d variants, MOP %s",
                        index, total, code, status, variant_rows[0].get("product_name", ""),
                        len(variant_rows), mops[0] if mops else "-")
        except Exception as exc:
            failed += 1
            detail = f"{type(exc).__name__}: {exc}"
            rows.append({**stamp(), "product_id": code, "product_name": product.get("name", "")})
            history.append(history_row(run_at, code, "FAILED", error=detail))
            logger.error("[%d/%d] %s FAILED - %s", index, total, code, detail)
            logger.debug("Traceback for %s:\n%s", code, traceback.format_exc())

        # Rewrite after every product rather than once at the end: the file is
        # replaced, not appended to, so a crash at product 8 of 20 still leaves
        # a complete CSV of the first 8 instead of losing the whole run.
        write_csv(rows, output_path)

        if not args.fixture and index < total:
            time.sleep(args.delay)

    # 4. Final write, then append the status history.
    written_path = write_csv(rows, output_path)
    history_path = append_history(history)

    logger.info("Wrote %d rows to %s", len(rows), written_path)
    logger.info("Status history appended to %s", history_path)

    # A short run must NOT upload: the load replaces every row carrying today's
    # run_date, so a partial set would delete a complete day and leave a
    # fragment behind. Same guard as the other two scrapers.
    uploaded, skip_reason = False, None
    priced_rows = sum(1 for row in rows if row.get("mop") not in ("", None))
    if rows and failed:
        skip_reason = f"{failed} of {total} product(s) failed"
        logger.warning(
            "Skipping the BigQuery upload: %d of %d product(s) failed. Uploading "
            "would replace today's complete rows with this partial set. The CSV "
            "is on disk; re-run to load a full day.", failed, total)
    elif rows:
        uploaded = upload_csv_to_bigquery(
            csv_path=written_path,
            credentials_path=config.BQ_CREDS_FILE,
            project_id=config.BQ_PROJECT_ID,
            dataset_id=config.BQ_DATASET_ID,
            table_name=config.BQ_TABLE_NAME,
            schema=oppo_web_offers_schema,
            uploaded_dir=config.UPLOADED_DIR,
            enabled=config.BQ_UPLOAD_ENABLED,
            location=config.BQ_LOCATION,
            quality_column="mop",   # NULL = the variant came back unpriced
            log=logger.info,
        )
    else:
        skip_reason = "no rows were produced"

    logger.info("Run finished: %d OK, %d failed, %.1fs elapsed",
                total - failed, failed, (datetime.now() - run_at).total_seconds())

    # Same exit-code rule as the other two: non-zero when the run was cut short
    # or produced nothing, zero when everything was attempted.
    if not rows:
        reason = f"Exiting 1: no rows were produced from {total} product(s)."
    elif failed:
        reason = f"Exiting 1: {failed} of {total} product(s) failed."
    else:
        reason = None

    # The scheduler reports from this, so it is written on every path - including
    # the failure paths, where knowing what did come back is the point.
    write_receipt(
        config.DATA_DIR,
        platform="oppo_web",
        expected=total,             # products in the sheet
        products_ok=total - failed,
        rows=len(rows),             # one row per VARIANT, so > products
        rows_priced=priced_rows,
        failed=failed,
        uploaded=bool(uploaded),
        rows_uploaded=len(rows) if uploaded else None,
        upload_skipped_reason=skip_reason,
        csv_path=str(written_path),
        log_path=str(log_path),
        exit_reason=reason,
    )

    if reason:
        logger.error(reason)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
