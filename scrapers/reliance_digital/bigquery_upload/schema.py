"""BigQuery schema for the Reliance Digital offers feed.

One row per variant. Prices come from the Fynd storefront catalog API
(products/{slug}/sizes/), which returns MRP and the listed selling price
together and already reconciled.

Read the three price columns as three different things:
  mrp                     the struck-through marked price
  mop                     the listed selling price - use this for "the price"
  emi_transaction_amount  the price after a card-specific instant bank discount,
                          so it is normally LOWER than mop and is not a substitute
                          for it (OPPO K14x: mop 19999, emi 18499, the difference
                          being the 7.5% instant-discount offer in bank_offers)
"""
from google.cloud import bigquery

SchemaField = bigquery.SchemaField

reliance_digital_offers_schema = [
    # --- shared core, identical across all three platform feeds ---
    SchemaField("run_date", "DATE",
                description="Date the run started; partition and de-duplication key"),
    SchemaField("updated_on", "DATETIME",
                description="When this row was last written locally"),
    SchemaField("platform", "STRING",
                description="Always 'reliance_digital' in this table"),

    # --- product identity ---
    SchemaField("product_id", "STRING",
                description="article_id - the key the Reliance APIs are called with"),
    SchemaField("uid", "STRING",
                description="Trailing slug segment; what the site shows as Product ID"),
    SchemaField("slug", "STRING", description="URL slug, joins back to the product page"),
    SchemaField("product_name", "STRING"),
    SchemaField("ram", "STRING"),
    SchemaField("storage", "STRING"),
    SchemaField("colour", "STRING"),

    # --- pricing (see the module docstring: three distinct measures) ---
    SchemaField("mrp", "FLOAT", description="price.marked.min - the marked price"),
    SchemaField("mop", "FLOAT",
                description="price.effective.min - the listed selling price"),
    SchemaField("emi_transaction_amount", "FLOAT",
                description="Price after the best card's instant bank discount"),
    SchemaField("discount_label", "STRING", description="As shown, e.g. '9% OFF'"),
    SchemaField("discount_percentage", "FLOAT", description="discount_label parsed"),

    # --- availability ---
    SchemaField("sellable", "BOOLEAN"),
    SchemaField("stock_quantity", "INTEGER",
                description="Total quantity across sizes; NULL when unknown"),

    # --- offers, JSON arrays of objects ---
    SchemaField("emi_options", "STRING",
                description="[{bank_name, card_name, tenure, interest_percentage, "
                            "emi_amount, total_amount, interest_amount, offer_amount}]"),
    SchemaField("bank_offers", "STRING", description="[{offer_desc}]"),
]
