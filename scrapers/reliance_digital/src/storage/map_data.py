import time

from config import config
from src.details_scraper.emi_details_scraper import fetch_emi_options
from src.details_scraper.nep_scraper import fetch_pricing_batch


def build_variant_records(variants):
    records = []
    for variant in variants:
        try:
            emi_details = fetch_emi_options(variant["article_id"], variant["slug"])
        except Exception as error:
            print(f"Skipped article_id={variant['article_id']}: {error}")
            continue

        variant["price"] = emi_details["price"]
        records.append({
            "variant": variant,
            "emi_options": emi_details["emi_options"],
            "bank_offers": emi_details["bank_offers"],
        })
        time.sleep(config.REQUEST_DELAY_SECONDS)

    pricing_by_slug = fetch_pricing_batch([record["variant"]["slug"] for record in records])
    for record in records:
        pricing = pricing_by_slug.get(record["variant"]["slug"], {})
        record["mrp"] = pricing.get("mrp")
        record["nep"] = pricing.get("nep")
        record["discount_percentage"] = pricing.get("discount_percentage")

    return records