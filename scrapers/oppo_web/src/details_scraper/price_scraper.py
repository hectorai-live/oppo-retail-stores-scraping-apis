"""Fetch the products/prices/gifts payload that carries MOP and offer data.

This is a different gateway path than product/page/fetch, which carries catalog
detail only and no pricing whatsoever. The gateway whitelists paths (an
unregistered one answers code=310017 "Access api is invalid"), which is how this
path was identified: mall/product/detail/fetch is the one returning
products/prices/gifts. No hand-captured request is needed.
"""
import json

from config import config
from src.api_clients.api_clients import build_session, fetch_json

REQUIRED_KEYS = ("products", "prices")

HEADERS = {
    "accept": "application/json, text/plain, */*",
    "content-type": "application/json",
    "origin": "https://www.oppo.com",
    "user-agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36"
    ),
}


def build_request_body(product_code):
    return {
        "productCode": product_code,
        "storeViewCode": config.STORE_VIEW_CODE,
        "configModule": config.CONFIG_MODULE,
        "settleChannel": config.SETTLE_CHANNEL,
    }


def build_headers(product_code):
    # The gateway expects a same-site referer; the product page URL is enough.
    headers = dict(HEADERS)
    headers["referer"] = f"https://www.oppo.com/{config.STORE_VIEW_CODE}/"
    return headers


def fetch_product_prices(product_code, session=None):
    session = session or build_session()
    data = fetch_json(session, config.PRICE_URL, build_headers(product_code),
                      build_request_body(product_code))

    missing = [key for key in REQUIRED_KEYS if key not in (data or {})]
    if missing:
        raise RuntimeError(
            f"Response for {product_code} is missing {missing}; "
            f"got keys={sorted((data or {}).keys())}."
        )

    if config.SAVE_RAW_RESPONSES:
        config.RAW_DIR.mkdir(parents=True, exist_ok=True)
        (config.RAW_DIR / f"{product_code}.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    return data


def load_fixture(product_code, fixture):
    """Load a saved payload instead of calling the API (offline runs / testing)."""
    from pathlib import Path

    fixture = Path(fixture)
    path = fixture / f"{product_code}.json" if fixture.is_dir() else fixture
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload.get("data", payload)
