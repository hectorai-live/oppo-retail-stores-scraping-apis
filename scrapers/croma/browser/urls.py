"""
Turning whatever the sheet gives us into a clean id and a working URL.

Pure string work - no browser, no network, so this is the easiest module in the
project to test on its own.
"""

import re


def extract_id(product):
    """Get the clean numeric id whether the sheet gives a full URL or a bare id."""
    product = str(product).strip()
    match = re.search(r"/p/(\d+)", product)
    return match.group(1) if match else product


def build_url(product):
    """Build the Croma product URL from a full URL or a bare product id.

    Croma routes as /{name-slug}/p/{code}. The slug text is cosmetic - the
    server resolves by the trailing code - but the slug SEGMENT must exist,
    otherwise /p/{code} alone returns a 404. So we insert a dummy slug; Croma
    then redirects to the real slugged URL."""
    product = str(product).strip()
    if product.startswith("http"):
        return product
    return f"https://www.croma.com/product/p/{product}"
