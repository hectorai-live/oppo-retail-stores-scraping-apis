from config import config
from src.loader.curl_loader import fetch_json, parse_curl_file

def parse_price(attributes):
    try:
        return float(attributes.get("price-zmr1", 0))
    except (TypeError, ValueError):
        return 0.0

def to_variant(item):
    attributes = item.get("attributes", {})
    return {
        "article_id": str(item["article_id"]),
        "uid": item["slug"].rsplit("-", 1)[-1],
        "slug": item["slug"],
        "product_name": attributes.get("model", ""),
        "ram": attributes.get("ram", ""),
        "storage": attributes.get("internal-storage", ""),
        "colour": attributes.get("colour", ""),
        "price": parse_price(attributes),
        "is_selected": bool(item.get("is_selected", False)),
    }


def fetch_variants(product_id):
    headers = parse_curl_file(config.VARIANTS_CURL_FILE)
    url = config.VARIANTS_URL_TEMPLATE.format(product_id=product_id)

    data = fetch_json(url, headers)

    variants = []
    for item in data:
        variants.append(to_variant(item))

    print(f"Fetched {len(variants)} variants for product_id={product_id}")
    return variants
