import csv
import json

from config import config

FIELDNAMES = ["Product Name", "Product ID", "RAM", "Storage", "Colour","EMI Options", "Bank Offers"]


def build_row(record):
    variant = record["variant"]

    emi_entries = []
    for option in record["emi_options"]:
        emi_entries.append({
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
        "Product Name": variant["product_name"],
        "Product ID": variant["uid"],
        "RAM": variant["ram"],
        "Storage": variant["storage"],
        "Colour": variant["colour"],
        "EMI Options": json.dumps(emi_entries),
        "Bank Offers": json.dumps(offer_entries),
    }


def write_variants_csv(records, file_name="oppo_products_reliance_digital.csv", output_dir=config.OUTPUT_DIR):
    output_dir.mkdir(parents=True, exist_ok=True)
    file_path = output_dir / file_name

    with open(file_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        for record in records:
            writer.writerow(build_row(record))

    print(f"Wrote {len(records)} variant rows to {file_path}")
    return file_path
