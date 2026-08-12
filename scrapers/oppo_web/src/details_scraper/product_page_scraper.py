"""Fetch the product page payload that carries the student and exchange offers.

Companion to price_scraper: detail/fetch has MOP, bank offers and EMI plans but
carries nothing about student or exchange offers, while page/fetch carries those
and no pricing at all. Both are needed, so a full run makes two calls per phone.

Verified to work with the same cookie-free headers as detail/fetch, so no
captured browser session is involved and nothing here expires.
"""
import json
import logging
from pathlib import Path

from config import config
from src.api_clients.api_clients import build_session, fetch_json
from src.details_scraper.price_scraper import build_headers

logger = logging.getLogger(__name__)


def build_request_body(product_code):
    return {
        "productCode": product_code,
        "storeViewCode": config.STORE_VIEW_CODE,
        "configModule": config.CONFIG_MODULE,
        "settleChannel": config.SETTLE_CHANNEL,
    }


def fetch_product_page(product_code, session=None):
    session = session or build_session()
    data = fetch_json(session, config.PRODUCT_PAGE_URL, build_headers(product_code),
                      build_request_body(product_code))

    if config.SAVE_RAW_RESPONSES:
        config.RAW_DIR.mkdir(parents=True, exist_ok=True)
        (config.RAW_DIR / f"{product_code}_page.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    logger.debug("Fetched product page for productCode=%s", product_code)
    return data


def load_page_fixture(product_code, fixture):
    """Load a saved page payload for offline runs; {} when none was saved."""
    fixture = Path(fixture)
    path = fixture / f"{product_code}_page.json" if fixture.is_dir() else fixture
    if not path.exists():
        logger.debug("No page fixture for %s at %s", product_code, path)
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload.get("data", payload)
