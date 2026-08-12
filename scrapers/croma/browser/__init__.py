"""
Everything to do with driving Chrome.

    driver.py - start / stop the browser
    urls.py   - sheet value -> clean id + working Croma URL
    page.py   - open a product page, dismiss popups, read text safely
"""

from .driver import close_driver, make_driver
from .page import get_text, handle_location_popup, open_product_page, resolve_via_search
from .urls import build_url, extract_id

__all__ = [
    "make_driver", "close_driver",
    "extract_id", "build_url",
    "get_text", "handle_location_popup", "open_product_page", "resolve_via_search",
]
