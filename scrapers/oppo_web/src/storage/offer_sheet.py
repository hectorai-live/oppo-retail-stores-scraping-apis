"""Build the output CSV: one row per variant, offers as JSON lists of dicts.

Four offer columns. Student Offer and Exchange Offer come from product/page/fetch
and are product-level, so they repeat across a phone's variant rows; the 0%
interest and instant discount columns come from product/detail/fetch and are
per-variant. Any offer that does not apply is written as "not available".
"""
import csv
import json
import logging
from datetime import datetime
from typing import Any, Dict, Iterable, List

from config import config

logger = logging.getLogger(__name__)

# Column names are snake_case with no spaces or '%' because BigQuery only
# accepts letters, digits and underscores. The first three are the contract
# shared with the croma and reliance_digital feeds so the three can live in one
# dataset and still be told apart.
FIELDNAMES = [
    "run_date",
    "updated_on",
    "platform",
    "product_id",
    "product_name",
    "variant",
    "mop",
    "student_offer",
    "exchange_offer",
    "bank_offer_zero_interest_max_months",
    "instant_discounts",
]

# An offer that does not apply reads as "not available" rather than an empty cell.
OFFER_FIELDS = (
    "student_offer",
    "exchange_offer",
    "bank_offer_zero_interest_max_months",
    "instant_discounts",
)
NOT_AVAILABLE = "not available"

# Fixed once at process start so a run crossing midnight still files every row
# under the date it began - this is the BigQuery partition / dedup key.
RUN_DATE = datetime.now().strftime("%Y-%m-%d")


def stamp() -> Dict[str, str]:
    """The three run-identity columns every row carries."""
    return {
        "run_date": RUN_DATE,
        "updated_on": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "platform": config.PLATFORM,
    }


def _json(value: Any) -> str:
    """Serialise to a compact JSON string, or '' when there is nothing to say."""
    return json.dumps(value, ensure_ascii=False) if value else ""


def bank_offers(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Every bank discount on this variant, one dict per bank.

    A percentage offer carries percent + max_discount (the cap); a flat offer
    carries a single rupee amount. discount_type says which, so 'Rs.1000 off' is
    never mistaken for '1000% off'.
    """
    offers = []
    for offer in record["instant_offers"]:
        entry = {"bank": offer["bank"], "type": offer["type"]}
        if offer["is_percent"]:
            entry["discount_type"] = "percent"
            entry["percent"] = offer["value"]
            entry["max_discount"] = offer["max_discount"]
        else:
            entry["discount_type"] = "flat"
            entry["amount"] = offer["value"]
        entry["min_txn"] = offer["min_txn"]
        if offer.get("payment_methods"):
            entry["payment_methods"] = offer["payment_methods"]
        offers.append(entry)
    return offers


def instant_offers(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The INSTANT-type subset of the bank discounts."""
    return [offer for offer in bank_offers(record) if offer["type"] == "INSTANT"]


def _group_emi(plans: List[Dict[str, Any]], extra_keys=()) -> List[Dict[str, Any]]:
    """One dict per bank, with that bank's tenures nested."""
    by_bank: Dict[str, Dict[str, Any]] = {}
    for plan in plans:
        bank = plan["bank"]
        if plan.get("cardless"):
            entry = by_bank.setdefault(bank, {"bank": bank})
            entry["cardless"] = True
            entry["description"] = plan.get("description", "")
            continue
        entry = by_bank.setdefault(bank, {"bank": bank, "tenures": []})
        tenure = {"months": plan["tenure_months"], "per_month": plan["per_month"]}
        for key in extra_keys:
            if plan.get(key) is not None:
                tenure[key] = plan[key]
        entry.setdefault("tenures", []).append(tenure)
    return list(by_bank.values())


def zero_interest_max_months(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Per bank, the longest 0%-interest tenure plus every tenure behind it.

    Reported per bank because the cap genuinely differs - most banks reach 12
    months, DBS stops at 6 and ICICI at 3, so a single overall number would hide
    which bank actually gives you the long tenure.

    Bajaj Finserv is a cardless 0% option with no tenure list, only OPPO's own
    wording ("Pay later in 3,15 parts at 0% interest"). It carries no max_months
    because the API gives no structured months for it.
    """
    offers = []
    for entry in _group_emi(record["no_cost_emi"]):
        tenures = entry.get("tenures") or []
        months = [t["months"] for t in tenures if t.get("months") is not None]
        offer = {"bank": entry["bank"]}
        if months:
            offer["max_months"] = max(months)
        if entry.get("cardless"):
            offer["cardless"] = True
            offer["description"] = entry.get("description", "")
        if tenures:
            offer["tenures"] = sorted(tenures, key=lambda t: t.get("months") or 0)
        offers.append(offer)
    return sorted(offers, key=lambda o: (-(o.get("max_months") or 0), o["bank"]))


def build_variant_rows(product_code: str, records: List[Dict[str, Any]],
                       sheet_name: str = "",
                       page_offers: Dict[str, Any] = None) -> List[Dict[str, Any]]:
    """One row per variant of the requested phone.

    A payload also carries cross-sell SKUs - accessories, extended warranty and
    screen protection plans - under their own productCodes. Only SKUs matching
    the requested productCode are this phone's variants; everything else is
    dropped rather than falling back to the whole payload.

    page_offers holds the product-level student and exchange offers, so the same
    value lands on every variant row of the phone.
    """
    page_offers = page_offers or {}
    student = _json(page_offers.get("student"))
    exchange = _json(page_offers.get("exchange"))

    variants = [r for r in records if r["product_code"] == product_code]
    if not variants:
        logger.warning("No variants found for %s among %d SKUs in the payload",
                       product_code, len(records))
        return [{**stamp(), "product_id": product_code, "product_name": sheet_name,
                 "student_offer": student, "exchange_offer": exchange}]

    rows = []
    for record in sorted(variants, key=lambda r: (r["mop"] is None, r["mop"] or 0)):
        rows.append({
            **stamp(),
            "product_id": product_code,
            "product_name": record["product_name"] or sheet_name,
            "variant": record["variant_name"],
            "mop": record["mop"] if record["mop"] is not None else "",
            "student_offer": student,
            "exchange_offer": exchange,
            "bank_offer_zero_interest_max_months": _json(zero_interest_max_months(record)),
            "instant_discounts": _json(instant_offers(record)),
        })
    return rows


def _write(path, rows: Iterable[Dict[str, Any]]):
    # utf-8-sig so Excel opens it cleanly.
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            # Done here so the stub rows written for a failed product get it too.
            filled = {**row, **{field: row.get(field) or NOT_AVAILABLE
                                for field in OFFER_FIELDS}}
            writer.writerow(filled)


def write_csv(rows: Iterable[Dict[str, Any]], output_path) -> Any:
    """Write the CSV, falling back to a timestamped name if the file is locked.

    Excel holds an exclusive lock on an open CSV. The write happens after every
    product has been fetched, so failing here would throw away a whole run.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        _write(output_path, rows)
        return output_path
    except PermissionError:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        fallback = output_path.with_name(f"{output_path.stem}_{stamp}{output_path.suffix}")
        logger.warning("%s is locked (open in Excel?) - wrote %s instead",
                       output_path.name, fallback.name)
        _write(fallback, rows)
        return fallback
