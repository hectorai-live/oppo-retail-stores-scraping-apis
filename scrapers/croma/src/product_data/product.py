"""
One product page -> one finished row.

This is where the whole scrape of a single page is assembled: open the page,
read the title and price, then run the two offer dialogs. Everything starts
from blank_row(), so a total failure still produces a correctly-shaped
all-"NA" row instead of a missing column.

A page that does not render is RETRIED before it is given up on. Croma's bot
protection makes the occasional load fail for no lasting reason, and a single
timeout used to become a permanent all-"NA" row in the CSV.
"""

import time

from selenium.common.exceptions import WebDriverException

from browser.page import get_text, open_product_page
from config.settings import PRODUCT_ATTEMPTS, PRODUCT_NAME_XPATH, RETRY_WAIT
from src.utils.console import log

from .offers import scrape_emi_dialog, scrape_savings


def blank_row(product_id):
    """An all-"NA" result row. Every scrape starts from this shape, so the CSV
    always has the same columns even when a product fails completely."""
    return {
        "product_id": product_id,
        "product_name": "NA",
        "mop": "NA",
        "emi_offers": "NA",
        "no_cost_emi_offers": "NA",
        "instant_offers": "NA",
        "super_savings": "NA",
    }


def scrape_product(driver, wait, product_id, url, attempts=None):
    """Scrape one product page, retrying while it gives back no data.

    An empty product_name is the signal to retry: it means the page never
    rendered (or rendered as a bot wall), so the offer dialogs were never even
    reached. Returns the finished row dict - all-"NA" if every attempt failed.
    """
    attempts = PRODUCT_ATTEMPTS if attempts is None else attempts
    row = blank_row(product_id)

    for attempt in range(1, max(attempts, 1) + 1):
        row = _scrape_once(driver, wait, product_id, url)
        if row["product_name"] != "NA":
            return row

        if attempt < attempts:
            # A dead browser would otherwise burn every remaining retry on
            # every remaining product, so probe it and let main() end the run.
            try:
                driver.title
            except WebDriverException:
                raise

            pause = RETRY_WAIT * attempt      # back off a little further each try
            log(f"  Attempt {attempt}/{attempts} got no data for {product_id} - "
                f"retrying in {pause}s...")
            time.sleep(pause)

    return row


def _scrape_once(driver, wait, product_id, url):
    """A single pass at one product page. Returns the finished row dict."""
    row = blank_row(product_id)

    if not open_product_page(driver, wait, product_id, url):
        return row   # page never rendered -> keep all NA, already logged why

    row["product_name"] = get_text(driver, PRODUCT_NAME_XPATH)
    row["mop"] = get_text(driver, "//span[@id='pdp-product-price']")

    emi_offers, no_cost_offers = scrape_emi_dialog(driver)
    row["emi_offers"] = emi_offers
    row["no_cost_emi_offers"] = no_cost_offers
    row["instant_offers"], row["super_savings"] = scrape_savings(driver)

    return row
