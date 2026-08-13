import time

from config import config
from src.details_scraper.emi_details_scraper import fetch_emi_options
from src.details_scraper.price_details_scraper import NO_PRICE, fetch_price


def _cross_check(variant, pricing):
    """Warn when MRP disagrees with the variants API's own listed price.

    These two are the same quantity from two endpoints and matched on every
    variant tested, so a mismatch means one of them changed shape. Worth a loud
    line in the log, never worth failing a run over - sizes/ stays authoritative.

    The EMI endpoint's transaction_amount is deliberately NOT compared here: it
    is the price after a card-specific instant bank discount, not the listed
    selling price. On the OPPO K14x it reads 18499 against a 19999 MOP, which is
    exactly the 7.5% instant-discount offer in bank_offers - a real difference in
    meaning, not a discrepancy. It is stored in its own column instead.
    """
    listed = variant.get("price")            # price-zmr1 from the variants API
    mrp = pricing.get("mrp")
    if mrp is not None and listed and float(listed) != mrp:
        print(f"  price check: MRP {mrp} != variants price-zmr1 {listed} "
              f"for article_id={variant['article_id']}")


def build_variant_records(variants):
    """One record per variant: identity + pricing + EMI options + bank offers.

    Pricing comes from the sizes/ catalog API rather than a rendered page, so
    this whole function is plain HTTP - there is no browser in this scraper.
    """
    records = []
    for variant in variants:
        try:
            emi_details = fetch_emi_options(variant["article_id"], variant["slug"])
        except Exception as error:
            print(f"Skipped article_id={variant['article_id']}: {error}")
            continue

        try:
            pricing = fetch_price(variant["slug"])
        except Exception as error:
            # A price lookup failing must not lose the EMI data we already have.
            print(f"No pricing for article_id={variant['article_id']}: {error}")
            pricing = dict(NO_PRICE)

        _cross_check(variant, pricing)

        # `mop` is only ever the catalog's listed selling price. The EMI
        # transaction_amount is a different quantity - the price after a
        # card-specific instant bank discount - so it gets its own column rather
        # than being used as a fallback, which would put two different measures
        # in one column and quietly skew any average built on it.
        emi_price = emi_details.get("price")
        variant["price"] = pricing.get("mop")
        records.append({
            "variant": variant,
            "emi_options": emi_details["emi_options"],
            "bank_offers": emi_details["bank_offers"],
            "emi_transaction_amount": float(emi_price) if emi_price else None,
            **pricing,
        })
        time.sleep(config.REQUEST_DELAY_SECONDS)

    return records
