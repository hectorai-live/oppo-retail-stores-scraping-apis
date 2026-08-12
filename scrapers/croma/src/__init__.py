"""
The scraper's working packages.

    sheet_reader/  step 1 - read the product ids from the Google Sheet
    product_data/  step 2 - read name / price / EMI / Super Savings off a page
    storage/       rewrite the output CSV from this run's finished rows
    utils/         log() and now_stamp(), used by everything

`config/` and `browser/` sit beside src/ at the project root, and `Oppo_main.py`
wires it all together.
"""
