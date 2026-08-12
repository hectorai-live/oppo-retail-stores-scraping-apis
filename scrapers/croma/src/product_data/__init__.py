"""
Reading the actual data off a Croma product page.

    offers.py  - the EMI and Super Savings dialogs
    product.py - assembles one complete row (name, price, offers)

`scrape_product()` is the one function main() calls per product.
"""

from .offers import scrape_emi_dialog, scrape_savings
from .product import blank_row, scrape_product

__all__ = ["scrape_product", "blank_row", "scrape_emi_dialog", "scrape_savings"]
