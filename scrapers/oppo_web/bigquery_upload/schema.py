"""BigQuery schema for the OPPO Web (oppo.com gateway) offers feed.

One row per variant. Student and exchange offers are product-level in OPPO's
API, so they repeat across a phone's variant rows; the EMI and instant-discount
columns are per-variant.

Offer columns hold JSON strings, matching the other retail feeds in this repo.
"""
from google.cloud import bigquery

SchemaField = bigquery.SchemaField

oppo_web_offers_schema = [
    # --- shared core, identical across all three platform feeds ---
    SchemaField("run_date", "DATE",
                description="Date the run started; partition and de-duplication key"),
    SchemaField("updated_on", "DATETIME",
                description="When this row was last written locally"),
    SchemaField("platform", "STRING", description="Always 'oppo_web' in this table"),

    # --- product identity ---
    SchemaField("product_id", "STRING", description="OPPO productCode, e.g. P1110128"),
    SchemaField("product_name", "STRING",
                description="Base model name shared by the variants"),
    SchemaField("variant", "STRING",
                description="Full SKU name including colour and storage"),

    # --- pricing ---
    SchemaField("mop", "FLOAT",
                description="nowPrice from product/detail/fetch; NULL when unpriced"),

    # --- offers, JSON objects / arrays ---
    SchemaField("student_offer", "STRING",
                description="{offer, link, action} or 'not available'"),
    SchemaField("exchange_offer", "STRING",
                description="{exchange_available, old_device_bonus, exchange_style, "
                            "replacement_policy}"),
    SchemaField("bank_offer_zero_interest_max_months", "STRING",
                description="[{bank, max_months, tenures[]}] - longest 0% tenure per bank"),
    SchemaField("instant_discounts", "STRING",
                description="[{bank, discount_type, percent|amount, max_discount, min_txn}]"),
]
