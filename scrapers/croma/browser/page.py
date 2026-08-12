"""
Getting a product page open and readable.

This is the layer between "I have a URL" and "the product page is on screen":
the location popup, the search fallback, and the safe text reader that every
scraper uses.
"""

import time

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    NoSuchElementException,
    TimeoutException,
    WebDriverException,
)

from config.settings import PAGE_LOAD_TIMEOUT, PINCODE, PRODUCT_NAME_XPATH
from src.utils.console import log

from .urls import extract_id


def get_text(scope, xpath, default="NA"):
    """Safe single-element text extraction. Returns default if missing."""
    try:
        text = scope.find_element(By.XPATH, xpath).text.strip()
        return text if text else default
    except (NoSuchElementException, WebDriverException):
        return default


def handle_location_popup(driver, wait):
    """Set a pincode if configured, otherwise close the location dialog."""
    try:
        if PINCODE:
            box = wait.until(EC.presence_of_element_located((
                By.XPATH, "//input[contains(@id,'pincode') or contains(@placeholder,'Pin')]"
            )))
            box.clear()
            box.send_keys(PINCODE)
            box.send_keys(Keys.ENTER)
            time.sleep(2)
        else:
            btn = driver.find_element(
                By.XPATH, "//div[contains(@class,'mobile-pincode-container')]//button"
            )
            btn.click()
            time.sleep(1)
    except (NoSuchElementException, TimeoutException):
        # The popup simply is not there this time - perfectly normal.
        pass
    except WebDriverException as exc:
        log(f"  Note: could not handle the location popup: {type(exc).__name__}")


def resolve_via_search(driver, wait, product_id):
    """Fallback: search the id on Croma and open THAT product's result.

    The matching id is verified before the link is followed. Blindly taking the
    first result would silently file another phone's price and offers under
    this product_id, which is worse than an honest "NA" row.
    Returns True if the right product page renders.
    """
    try:
        driver.get(f"https://www.croma.com/search/?q={product_id}")
        time.sleep(3)
        handle_location_popup(driver, wait)
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.XPATH, "//a[contains(@href,'/p/')]"))
        )

        href = None
        for link in driver.find_elements(By.XPATH, "//a[contains(@href,'/p/')]"):
            candidate = link.get_attribute("href") or ""
            if extract_id(candidate) == str(product_id):
                href = candidate
                break
        if href is None:
            log(f"  Search returned results but none of them is id {product_id} - "
                f"refusing to guess, so this product stays NA.")
            return False

        driver.get(href)
        time.sleep(2)
        handle_location_popup(driver, wait)
        WebDriverWait(driver, PAGE_LOAD_TIMEOUT).until(
            EC.presence_of_element_located((By.XPATH, PRODUCT_NAME_XPATH))
        )
        return True
    except TimeoutException:
        return False
    except WebDriverException:
        return False
    except Exception:
        return False


def open_product_page(driver, wait, product_id, url):
    """Load the URL, dismiss the popup, and wait for the product title to
    render. Falls back to Croma search if the direct URL fails. On total
    failure prints the real URL and title so the cause is visible."""
    try:
        driver.get(url)
    except WebDriverException as exc:
        log(f"  Could not load {url}: {type(exc).__name__}")
        return False

    time.sleep(2)                      # let the location popup appear
    handle_location_popup(driver, wait)
    try:
        WebDriverWait(driver, PAGE_LOAD_TIMEOUT).until(
            EC.presence_of_element_located((By.XPATH, PRODUCT_NAME_XPATH))
        )
        return True
    except TimeoutException:
        pass

    # direct URL didn't render (e.g. 404) -> try search
    if resolve_via_search(driver, wait, product_id):
        return True

    try:
        landed, title = driver.current_url, driver.title
    except WebDriverException:
        landed, title = "<browser unavailable>", "<browser unavailable>"

    log(f"  WARNING: could not open product page for id {product_id}\n"
        f"           landed url = {landed!r}\n"
        f"           page title = {title!r}")
    return False
