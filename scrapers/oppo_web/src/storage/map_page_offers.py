"""Pull the student and exchange offers out of a product/page/fetch payload.

These are product-level, not per-SKU: one value per productCode, repeated on
every variant row. That is how OPPO models them - the offers apply to the phone,
not to a specific colour or storage size.
"""
import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

# notice[] is populated on every product seen so far; marketing[] only on some,
# with the same content. Read notice first and fall back to marketing.
BANNER_KEYS = ("notice", "marketing")


def _collapse(text: Optional[str]) -> str:
    """One line, so the CSV cell stays readable."""
    return " ".join((text or "").split())


def extract_student_offer(page: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The student promo banner, or None when this phone has no student offer.

    Matched on the word "student" rather than taken by position, because these
    banner slots also carry unrelated notices; a delivery notice must not end up
    in the Student Offer column.
    """
    for key in BANNER_KEYS:
        for entry in page.get(key) or []:
            desc = _collapse(entry.get("desc"))
            uri = _collapse(entry.get("uri"))
            if "student" in desc.lower() or "student" in uri.lower():
                offer = {"offer": desc}
                if uri:
                    offer["link"] = uri
                action = _collapse(entry.get("uriText"))
                if action:
                    offer["action"] = action
                return offer
    return None


def replacement_policy(page: Dict[str, Any]) -> str:
    """The 30-day replacement window text from the FAQ block.

    Found by keyword, not by index - faqs[] ordering is not guaranteed. Note this
    text is identical on every product; it is OPPO's blanket returns policy, not
    a per-product offer, and is carried here only alongside the exchange flags.
    """
    for faq in page.get("faqs") or []:
        title = (faq.get("mainTitle") or "").lower()
        if "exchang" in title or "return" in title:
            return _collapse(faq.get("desc"))
    return ""


def extract_exchange_offer(page: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Whether this phone takes a trade-in, plus the replacement policy text.

    supportTradeIn / showOldDeviceBonus / exchangeStyle are the only per-product
    exchange signals the API returns. The rupee value is not here: the payload's
    exchangeBonusPage is an empty template and detail/fetch's
    tradeInAnythingBonus is null, because the bonus depends on which old device
    is traded in and is priced later in the exchange flow.
    """
    if not page:
        return None

    offer = {
        "exchange_available": bool(page.get("supportTradeIn")),
        "old_device_bonus": bool(page.get("showOldDeviceBonus")),
        "exchange_style": page.get("exchangeStyle"),
    }
    policy = replacement_policy(page)
    if policy:
        offer["replacement_policy"] = policy
    return offer


def build_page_offers(page: Dict[str, Any]) -> Dict[str, Any]:
    """{student, exchange} for one product; empty values when the page is absent."""
    if not page:
        return {"student": None, "exchange": None}
    return {
        "student": extract_student_offer(page),
        "exchange": extract_exchange_offer(page),
    }
