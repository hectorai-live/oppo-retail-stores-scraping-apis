import re
from playwright.sync_api import sync_playwright

PRODUCT_URL_TEMPLATE = "https://www.reliancedigital.in/product/{slug}"
NEP_SELECTOR = ".pdp-offers-acc__price"
DISCOUNT_SELECTOR = ".product-price-discount"
MRP_SELECTOR = ".product-marked-price"


def parse_price(text):
    match = re.search(r"[\d,]+\.?\d*", text)
    if not match:
        return None
    return float(match.group(0).replace(",", ""))


def parse_discount_percentage(text):
    match = re.search(r"[\d.]+", text)
    if not match:
        return None
    return float(match.group(0))


def fetch_pricing(slug, browser):
    url = PRODUCT_URL_TEMPLATE.format(slug=slug)
    page = browser.new_page()
    try:
        page.goto(url, timeout=60000, wait_until="networkidle")

        page.wait_for_selector(NEP_SELECTOR, timeout=15000)
        nep = parse_price(page.locator(NEP_SELECTOR).first.get_attribute("aria-label"))

        mrp = None
        mrp_locator = page.locator(MRP_SELECTOR).first
        if mrp_locator.count():
            mrp = parse_price(mrp_locator.inner_text())

        discount_percentage = None
        discount_locator = page.locator(DISCOUNT_SELECTOR).first
        if discount_locator.count():
            discount_percentage = parse_discount_percentage(discount_locator.inner_text())

        # print(f"Fetched MRP={mrp}, NEP={nep}, discount={discount_percentage}% for slug={slug}")
        return {"mrp": mrp, "nep": nep, "discount_percentage": discount_percentage}
    finally:
        page.close()


def fetch_pricing_batch(slugs):
    results = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            for slug in slugs:
                try:
                    results[slug] = fetch_pricing(slug, browser)
                except Exception as error:
                    print(f"Skipped pricing for slug={slug}: {error}")
                    results[slug] = {"mrp": None, "nep": None, "discount_percentage": None}
        finally:
            browser.close()
    return results
