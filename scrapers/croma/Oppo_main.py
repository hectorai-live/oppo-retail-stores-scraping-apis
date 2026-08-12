"""
Croma - Oppo products daily scraper. ENTRY POINT.

This file holds main() and nothing else. Every other function lives in the
package that matches what it does:

    config/            every setting in one place (settings.py)
    browser/           start Chrome, build URLs, open a product page
    creds/             your Google service-account json (never committed)

    src/utils/         log() and now_stamp()
    src/sheet_reader/  step 1 - read the product ids from the Google Sheet
    src/product_data/  step 2 - read name / price / EMI / Super Savings
    src/storage/       upsert the finished rows into the output CSV

Flow:
  1. Read product IDs (or full product URLs) from a Google Sheet using the
     service-account credentials in the `creds/` folder (gspread). This is the
     single source of truth - if the sheet cannot be read the run stops with a
     plain-English explanation of what to fix.
  2. For each product, open the Croma product page and scrape via XPath:
        product_id, product_name, mop,
        emi_offers, no_cost_emi_offers, instant_offers, super_savings
  3. A page that does not render is retried (see CROMA_ATTEMPTS), and every
     product that still has no data gets one more pass at the end of the run.
  4. Anything not available for a product is stored as "NA".
  5. Offer fields are stored as a LIST OF DICTIONARIES (JSON string in the CSV).
  6. The CSV holds THIS RUN ONLY. It is cleared at the start and rewritten from
     memory after EVERY product, so the file always shows today's data in sheet
     order - never a previous run's products - and stopping the script half-way
     never loses the products already finished.
  7. Everything printed is also saved to logs/run-<timestamp>.log.

Quick start:
    python -m venv venv
    venv\\Scripts\\Activate.ps1          # PowerShell (Windows)
    python -m pip install -r requirements.txt
    python Oppo_main.py

Optional environment variables (no code editing needed):
    CROMA_CREDS          path to the service-account json
    CROMA_SHEET_ID       the Google Sheet id
    CROMA_SHEET_GID      the worksheet gid
    CROMA_ID_COLUMN      header of the column holding the product id / url
    CROMA_OUTPUT         path of the output csv
    CROMA_HEADLESS       "0" to watch a real Chrome window (default: hidden)
    CROMA_ATTEMPTS       tries per product page (default 3)
    CROMA_PRODUCT_DELAY  seconds between products (default 2)
    CROMA_LOG_DIR        where run logs go; "" turns logging off

NOTE: Croma is scraped purely with Selenium/XPath (no Croma API). The only API
used is Google's, to read your sheet via the service-account creds.
"""

import sys
import time

# --------------------------------------------------------------------------
# Trust the certificates Windows trusts, not just Python's bundled list.
#
# Antivirus HTTPS scanning (Avast, Kaspersky, ...) and corporate proxies
# re-sign every connection with their own root certificate. Windows and Chrome
# trust it, Python's bundled `certifi` list does not - so reading the Google
# Sheet fails with "CERTIFICATE_VERIFY_FAILED" on a machine where the browser
# works fine. This makes Python use the Windows store instead.
#
# This still VERIFIES certificates; it only changes which list it checks
# against. If truststore is not installed we carry on unchanged.
# --------------------------------------------------------------------------
try:
    import truststore

    truststore.inject_into_ssl()
except Exception:
    pass

# --------------------------------------------------------------------------
# Dependency check. This must run BEFORE the real imports so that a missing
# package produces a readable instruction instead of a raw ImportError.
# --------------------------------------------------------------------------
try:
    import pandas as pd
    import gspread
    from google.oauth2.service_account import Credentials

    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.common.exceptions import (
        NoSuchElementException,
        TimeoutException,
        WebDriverException,
        SessionNotCreatedException,
    )
except ImportError as exc:
    print("=" * 70)
    print("A required Python package is missing.")
    print(f"  Python says: {exc}")
    print()
    print("Fix it by creating a virtual environment and installing the deps:")
    print("  python -m venv venv")
    print("  # PowerShell:  .\\venv\\Scripts\\Activate.ps1")
    print("  # cmd:         venv\\Scripts\\activate")
    print("  # mac/linux:   source venv/bin/activate")
    print("  python -m pip install --upgrade pip")
    print("  python -m pip install -r requirements.txt")
    print("=" * 70)
    sys.exit(1)

# Project packages. These are imported AFTER the dependency check above, so a
# missing library still produces the friendly message instead of a traceback.
from browser import build_url, close_driver, extract_id, make_driver
from config.settings import FINAL_SWEEP, LOG_DIR, OUTPUT_CSV, PRODUCT_DELAY
from src.product_data import blank_row, scrape_product
from src.sheet_reader import read_product_ids
from src.storage import reset_output_csv, save_to_csv, serialize_offers
from src.utils.console import close_log_file, log, start_log_file


# ------------------------------ main ---------------------------------
def main():
    log_path = start_log_file(LOG_DIR)
    if log_path:
        log(f"Saving this run's output to {log_path}\n")

    product_ids = read_product_ids()
    if not product_ids:
        log("\nNo product IDs could be read from the Google Sheet. Nothing to do.")
        log("Fix the cause printed above, then run again. See README.md for setup.")
        return 1

    log("\nStep 2: starting Chrome...")
    driver = make_driver()
    if driver is None:
        log("\nChrome could not be started, so nothing was scraped.")
        return 1

    wait = WebDriverWait(driver, 10)

    rows = []         # this run's rows, in sheet order - the CSV mirrors this
    position = {}     # product_id -> its index in `rows`, for re-scrapes
    urls = {}         # product_id -> the URL it came from, for the final sweep

    def scrape_one(pid, url):
        """Scrape one id, store the row, rewrite the CSV. Returns False if the
        browser itself died, True otherwise."""
        try:
            row = scrape_product(driver, wait, pid, url)
        except WebDriverException as exc:
            log(f"FAILED on {pid}: the browser stopped responding "
                f"[{type(exc).__name__}]. Ending the run early.")
            return False
        except Exception as exc:
            log(f"FAILED on {pid} ({url}) [{type(exc).__name__}]: {exc}")
            row = blank_row(pid)

        row = serialize_offers(row)
        if pid in position:
            rows[position[pid]] = row          # final sweep: replace in place
        else:
            position[pid] = len(rows)
            rows.append(row)

        log(f"Done: {pid} -> name={row['product_name']!r} mop={row['mop']!r}")

        # Rewrite after EVERY product: a crash or Ctrl+C never loses finished
        # work, and the file never contains anything but this run.
        save_to_csv(rows, interactive=False)
        return True

    log(f"\nStep 3: scraping {len(product_ids)} product(s)...\n")
    reset_output_csv()      # the CSV holds today's run and nothing else

    browser_alive = True
    try:
        for raw in product_ids:
            pid = extract_id(raw)
            if pid in urls:
                continue
            urls[pid] = build_url(raw)

            if rows and PRODUCT_DELAY:
                time.sleep(PRODUCT_DELAY)   # don't hammer Croma back-to-back
            if not scrape_one(pid, urls[pid]):
                browser_alive = False       # no point sweeping with a dead Chrome
                break

        # One more pass at whatever still has nothing. Most of these are
        # transient bot-protection blocks that succeed on a later attempt.
        if FINAL_SWEEP and browser_alive:
            stragglers = [r["product_id"] for r in rows if r["product_name"] == "NA"]
            if stragglers:
                log(f"\nStep 4: final retry for {len(stragglers)} product(s) "
                    f"with no data -> {', '.join(stragglers)}\n")
                for pid in stragglers:
                    if PRODUCT_DELAY:
                        time.sleep(PRODUCT_DELAY)
                    if not scrape_one(pid, urls[pid]):
                        break

    except KeyboardInterrupt:
        log("\nStopped by you (Ctrl+C). Saving what has been scraped so far...")

    finally:
        close_driver(driver)
        if rows:
            save_to_csv(rows)

    failed = [r["product_id"] for r in rows if r["product_name"] == "NA"]

    log("\n" + "=" * 60)
    log(f"Scraped : {len(rows)} row(s), {len(rows) - len(failed)} with data")
    if failed:
        log(f"No data : {len(failed)} product(s) -> {', '.join(failed[:10])}"
            + (" ..." if len(failed) > 10 else ""))
        log("          Re-run with CROMA_HEADLESS=0 to watch what Croma serves them.")
    log(f"Saved to: {OUTPUT_CSV}")
    if log_path:
        log(f"Log     : {log_path}")
    log("=" * 60)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        log("\nInterrupted.")
        sys.exit(130)
    except Exception as exc:
        # Absolute last line of defence: never show a bare traceback.
        log(f"\nThe script stopped unexpectedly [{type(exc).__name__}]: {exc}")
        log("If this keeps happening, please share the message above.")
        sys.exit(1)
    finally:
        close_log_file()
