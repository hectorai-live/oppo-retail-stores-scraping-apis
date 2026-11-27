"""MRP and MOP for one variant, from Reliance's Fynd storefront catalog API.

This replaces the old Playwright page scrape (nep_scraper.py). Everything that
scrape read off the rendered page - marked price, selling price, discount - is
returned here as JSON, so the scraper needs no browser at all.

Two things make this endpoint the authoritative price source:

  * It is the only one that returns MRP and MOP together, already reconciled.
    Verified against all six variants of product 494794317:
        price.marked.min     == the variants API's `price-zmr1`   (MRP)
        price.effective.min  == the EMI API's best_plan.transaction_amount
        price.effective.min  == price.selling.min                 (MOP)
    effective and selling were identical on every variant, so `mop` takes
    effective and falls back to selling only if effective is absent.

  * It needs no captured browser session. The two raven-api endpoints replay a
    cURL file full of cookies that expire; this one wants only the Bearer token
    in RELIANCE_API_TOKEN. Signature headers (x-fp-signature, x-fp-date) and the
    cookie jar were all confirmed optional, and the pincode in x-location-detail
    does not change the price (Mumbai, Delhi and no location agreed exactly).

Failure mode worth knowing: an unknown or delisted slug does NOT 404. It answers
HTTP 200 with {"sellable": false, "sizes": []} and no `price` key at all, so
every read here is defensive - a missing price yields None, never a KeyError.
"""
import re

from config import config
from src.loader.curl_loader import fetch_json

# "11% OFF" -> 11.0, keeping continuity with the float the old page scrape gave.
_PERCENT_RE = re.compile(r"([\d.]+)\s*%")

# What a product with no price looks like. Same keys as a successful read, so
# callers never have to branch on whether the lookup worked.
NO_PRICE = {
    "mrp": None,
    "mop": None,
    "selling_price": None,
    "effective_price": None,
    "discount_label": "",
    "discount_percentage": None,
    "sellable": False,
    "stock_quantity": None,
}


def _headers():
    # Since 2026-11-27 Reliance's Akamai edge answers 403 "Access Denied" (an
    # HTML page, before the token is ever checked) to a request carrying only a
    # user-agent. Any one of accept-language / sec-fetch-* gets through; send
    # the set a real browser sends on a same-site XHR so one rule change on
    # their side does not take prices out again.
    return {
        "accept": "application/json, text/plain, */*",
        "accept-language": "en-US,en;q=0.9",
        "authorization": f"Bearer {config.SIZES_API_TOKEN}",
        "referer": "https://www.reliancedigital.in/",
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
        "x-currency-code": "INR",
        "user-agent": config.USER_AGENT,
    }


def parse_discount_percentage(label):
    """'11% OFF' -> 11.0; None when the label carries no number."""
    match = _PERCENT_RE.search(str(label or ""))
    return float(match.group(1)) if match else None


def fetch_price(slug):
    """MRP/MOP/discount/stock for one variant slug.

    Returns a copy of NO_PRICE (all None) rather than raising when the API has
    no price for this slug - one delisted variant must not kill the run.
    """
    if not config.SIZES_API_TOKEN:
        raise RuntimeError(
            "RELIANCE_API_TOKEN is not set - the sizes/ API returns 401 without it, "
            "so MRP and MOP would all be empty. Copy the 'authorization: Bearer ...' "
            "header from any reliancedigital.in request in DevTools into .env."
        )

    data = fetch_json(config.SIZES_URL_TEMPLATE.format(slug=slug), _headers())

    price = (data or {}).get("price") or {}
    if not price:
        # 200 OK with no price block: delisted or unknown slug.
        print(f"No price returned for slug={slug} (sellable={(data or {}).get('sellable')})")
        return dict(NO_PRICE)

    def _min(block):
        # Explicit None check, NOT `or`: 0.0 is a legitimate price and must not
        # silently fall through to the next candidate.
        value = (price.get(block) or {}).get("min")
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    effective, selling = _min("effective"), _min("selling")
    label = data.get("discount") or ""

    return {
        "mrp": _min("marked"),
        "mop": effective if effective is not None else selling,
        "selling_price": selling,
        "effective_price": effective,
        "discount_label": label,
        "discount_percentage": parse_discount_percentage(label),
        "sellable": bool(data.get("sellable")),
        "stock_quantity": sum((size.get("quantity") or 0)
                              for size in data.get("sizes") or []),
    }
