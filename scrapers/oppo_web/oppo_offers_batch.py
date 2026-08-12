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

from config import config
from src.google_sheet import read_product_list
from src.api_clients.api_clients import build_session
from src.details_scraper.price_scraper import fetch_product_prices, load_fixture
from src.details_scraper.product_page_scraper import fetch_product_page, load_page_fixture
from src.run_log import append_history, history_row, setup_logging
from src.storage.map_offers import build_offer_records
from src.storage.map_page_offers import build_page_offers
from src.storage.offer_sheet import build_variant_rows, write_csv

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
            priced = [r for r in variant_rows if r.get("MOP") != ""]
            status = "OK" if priced else "NO_PRICING"
            mops = sorted({r["MOP"] for r in priced})
            history.append(history_row(run_at, code, status, len(variant_rows), len(priced)))
            logger.info("[%d/%d] %s %s - %s, %d variants, MOP %s",
                        index, total, code, status, variant_rows[0].get("Product Name", ""),
                        len(variant_rows), mops[0] if mops else "-")
        except Exception as exc:
            failed += 1
            detail = f"{type(exc).__name__}: {exc}"
            rows.append({"Product ID": code, "Product Name": product.get("name", "")})
            history.append(history_row(run_at, code, "FAILED", error=detail))
            logger.error("[%d/%d] %s FAILED - %s", index, total, code, detail)
            logger.debug("Traceback for %s:\n%s", code, traceback.format_exc())

        if not args.fixture and index < total:
            time.sleep(args.delay)

    # 4. Write the CSV and append the status history.
    written_path = write_csv(rows, output_path)
    history_path = append_history(history)

    logger.info("Wrote %d rows to %s", len(rows), written_path)
    logger.info("Status history appended to %s", history_path)
    logger.info("Run finished: %d OK, %d failed, %.1fs elapsed",
                total - failed, failed, (datetime.now() - run_at).total_seconds())

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
