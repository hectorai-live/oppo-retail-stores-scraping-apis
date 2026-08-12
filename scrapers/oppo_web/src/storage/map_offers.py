"""Flatten a products/prices payload into one record per SKU.

The payload keys are joinable on skuCode:
  data["products"] -> identity (name, codes)
  data["prices"]   -> MOP, bank offers, EMI plans
Accessory and warranty SKUs appear in products with no prices entry.
"""
import re
from typing import Any, Dict, List, Optional

STORAGE_RE = re.compile(r"^\d+\+\d+(?:GB|TB)$", re.IGNORECASE)


def _money(value: Any) -> Optional[int]:
    # Prices arrive as strings ("46999"); keep them numeric for downstream maths.
    if value in (None, ""):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def product_names(products: List[Dict[str, Any]]) -> Dict[str, str]:
    """Recover the base product name from the tokens all its variants share.

    The payload only carries full variant names ("OPPO Reno16c 5G Starry White
    8+128GB"), so the common prefix across one productCode is the product name.
    """
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for product in products:
        groups.setdefault(product.get("productCode", ""), []).append(product)

    names: Dict[str, str] = {}
    for group in groups.values():
        token_lists = [(p.get("name") or "").split() for p in group]
        prefix: List[str] = []
        for tokens in zip(*token_lists):
            if len(set(tokens)) != 1:
                break
            prefix.append(tokens[0])

        # A trailing storage token is variant detail, not part of the name.
        while prefix and STORAGE_RE.match(prefix[-1]):
            prefix.pop()

        for product in group:
            names[product.get("skuCode", "")] = " ".join(prefix)
    return names


def _is_percent(offer: Dict[str, Any]) -> bool:
    """Distinguish a percentage discount from a flat rupee amount.

    Two shapes occur. A percentage offer carries a rendered label
    ("10.00% up to Rs.4699") with discount=10 and a separate larger cap. A flat
    offer has an empty label and discount == maxDiscount (e.g. 1000 == 1000),
    meaning a straight Rs.1000 off - reading that as a percentage would report
    "1000% off".
    """
    if "%" in (offer.get("discountPercentage") or ""):
        return True
    discount, cap = offer.get("discount"), offer.get("maxDiscount")
    if discount is not None and discount == cap:
        return False
    return True


def extract_instant_offers(price: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Instant bank discounts.

    The bank object's own type/discount fields are null; the real terms live in
    offerDiscounts.
    """
    offers = []
    for bank in price.get("discountBankList") or []:
        for offer in bank.get("offerDiscounts") or []:
            offers.append({
                "bank": bank.get("bankName", ""),
                "type": (offer.get("type") or "").upper(),
                "is_percent": _is_percent(offer),
                "value": offer.get("discount"),
                "max_discount": offer.get("maxDiscount"),
                "min_txn": offer.get("minTxnAmount"),
                "payment_methods": offer.get("supportMethods") or [],
            })
    return offers


NO_COST_EMI_TYPE = 1   # interest discounted by the merchant - genuinely no cost
STANDARD_EMI_TYPE = 3  # interest added to the total - payable by the customer


def extract_emi_plans(price: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    """Split EMI plans into no-cost and standard (interest payable).

    Bajaj Finserv appears as a cardless 0% option with no creditCardList, so it
    is grouped with the no-cost plans.
    """
    no_cost: List[Dict[str, Any]] = []
    standard: List[Dict[str, Any]] = []

    for bank in price.get("emiBankList") or []:
        name = bank.get("bankName", "")
        for plan in bank.get("creditCardList") or []:
            row = {
                "bank": name,
                "tenure_months": plan.get("period"),
                "per_month": plan.get("perAmount"),
                "cardless": False,
            }
            if plan.get("emiType") == NO_COST_EMI_TYPE:
                no_cost.append(row)
            elif plan.get("emiType") == STANDARD_EMI_TYPE:
                row["total_payable"] = plan.get("payAmount")
                row["interest_rate"] = plan.get("originalRate")
                standard.append(row)

        if bank.get("cardLess") and bank.get("noCost"):
            no_cost.append({
                "bank": name,
                "tenure_months": None,
                "per_month": None,
                "cardless": True,
                "description": bank.get("cardLess", ""),
            })

    return {"no_cost": no_cost, "standard": standard}


def build_offer_records(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One record per SKU, with pricing and offers attached where present."""
    products = data.get("products") or []
    prices = data.get("prices") or {}
    names = product_names(products)

    records = []
    for product in products:
        sku_code = product.get("skuCode", "")
        price = prices.get(sku_code) or {}
        emi = extract_emi_plans(price)
        records.append({
            "product_code": product.get("productCode", ""),
            "sku_code": sku_code,
            "product_name": names.get(sku_code, ""),
            "variant_name": product.get("name", ""),
            "mop": _money(price.get("nowPrice")),
            "has_pricing": bool(price),
            "instant_offers": extract_instant_offers(price),
            "no_cost_emi": emi["no_cost"],
            "standard_emi": emi["standard"],
        })
    return records
