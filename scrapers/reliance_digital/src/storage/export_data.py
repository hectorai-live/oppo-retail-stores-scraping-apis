"""Write the variant records to CSV.

Column names are snake_case with no spaces because BigQuery only accepts
letters, digits and underscores. The first three are the contract shared with
the croma and oppo_web feeds, so all three can live in one dataset and still be
told apart.

Note this file previously dropped every price it was given: mrp, nep and
discount_percentage were computed by a Playwright pass and `price` came back
from the EMI endpoint, but none of the four appeared in FIELDNAMES, so all of
that work was thrown away on every run. They are all written now.
"""
import csv
import json
from datetime import datetime

from config import config

FIELDNAMES = [
    "run_date",
    "updated_on",
    "platform",
    "product_id",          # article_id - the key the APIs are actually called with
    "uid",                 # trailing segment of the slug, shown as "Product ID" on site
    "slug",
    "product_name",
    "ram",
    "storage",
    "colour",
    "mrp",                 # marked price
    "mop",                 # listed selling price (sizes/ effective == selling)
    "emi_transaction_amount",   # price after the best card's instant bank discount
    "discount_label",
    "discount_percentage",
    "sellable",
    "stock_quantity",
    "emi_options",
    "bank_offers",
]

# Fixed once at process start so a run crossing midnight still files every row
# under the date it began - this is the BigQuery partition / dedup key.
RUN_DATE = datetime.now().strftime("%Y-%m-%d")


def build_row(record):
    variant = record["variant"]

    emi_entries = []
    for option in record["emi_options"]:
        emi_entries.append({
            "bank_name": option["bank_name"],
            "card_name": option["card_name"],
            "tenure": option["tenure"],
            "interest_percentage": option["interest_percentage"],
            "emi_amount": option["emi_amount"],
            "total_amount": option["total_amount"],
            "interest_amount": option["interest_amount"],
            "offer_amount": option["offer_amount"],
            "total_offer_amount": option["total_offer_amount"],
        })

    offer_entries = []
    for offer in record["bank_offers"]:
        offer_entries.append({"offer_desc": offer["offer_desc"]})

    return {
        "run_date": RUN_DATE,
        "updated_on": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "platform": config.PLATFORM,
        "product_id": variant["article_id"],
        "uid": variant["uid"],
        "slug": variant["slug"],
        "product_name": variant["product_name"],
        "ram": variant["ram"],
        "storage": variant["storage"],
        "colour": variant["colour"],
        # "" rather than None so an empty cell reads back as NULL in BigQuery.
        "mrp": "" if record.get("mrp") is None else record["mrp"],
        "mop": "" if record.get("mop") is None else record["mop"],
        "emi_transaction_amount": ("" if record.get("emi_transaction_amount") is None
                                   else record["emi_transaction_amount"]),
        "discount_label": record.get("discount_label", ""),
        "discount_percentage": ("" if record.get("discount_percentage") is None
                                else record["discount_percentage"]),
        "sellable": bool(record.get("sellable")),
        "stock_quantity": ("" if record.get("stock_quantity") is None
                           else record["stock_quantity"]),
        "emi_options": json.dumps(emi_entries, ensure_ascii=False),
        "bank_offers": json.dumps(offer_entries, ensure_ascii=False),
    }


def write_variants_csv(records, file_name="oppo_products_reliance_digital.csv",
                       output_dir=config.OUTPUT_DIR):
    output_dir.mkdir(parents=True, exist_ok=True)
    file_path = output_dir / file_name

    with open(file_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES, extrasaction="ignore")
        writer.writeheader()
        for record in records:
            writer.writerow(build_row(record))

    print(f"Wrote {len(records)} variant rows to {file_path}")
    return file_path
