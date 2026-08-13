"""BigQuery schema for the Croma offers feed.

The offer columns hold JSON strings rather than nested records, matching how the
other retail scrapers in this repo store theirs. Query into them with
JSON_VALUE / JSON_QUERY, e.g.

    SELECT JSON_VALUE(offer, '$.bank')
    FROM `<project>.OPPO.<table>`, UNNEST(JSON_QUERY_ARRAY(emi_offers)) AS offer
"""
from google.cloud import bigquery

SchemaField = bigquery.SchemaField

croma_offers_schema = [
    # --- shared core, identical across all three platform feeds ---
    SchemaField("run_date", "DATE",
                description="Date the run started; partition and de-duplication key"),
    SchemaField("updated_on", "DATETIME",
                description="When this row was last written locally"),
    SchemaField("platform", "STRING", description="Always 'croma' in this table"),

    # --- product identity ---
    SchemaField("product_id", "STRING", description="Croma product id from the sheet"),
    SchemaField("product_name", "STRING"),

    # --- pricing ---
    SchemaField("mop", "STRING",
                description="Price exactly as printed on the page, e.g. 'Rs.19,999.00'"),
    SchemaField("mop_numeric", "FLOAT",
                description="mop parsed to a number; NULL when the page showed no price"),

    # --- offers, JSON arrays of objects ---
    SchemaField("emi_offers", "STRING",
                description="[{bank, monthly_plan, interest, discount, total_cost}]"),
    SchemaField("no_cost_emi_offers", "STRING",
                description="[{bank, no_cost_emi_months, monthly_plan, interest, discount}]"),
    SchemaField("instant_offers", "STRING",
                description="[{offer}] - bank offers whose text mentions 'instant'"),
    SchemaField("super_savings", "STRING",
                description="[{offer}] - every other offer in the Super Savings dialog"),
]
