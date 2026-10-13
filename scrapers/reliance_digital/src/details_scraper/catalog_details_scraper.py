from urllib.parse import urlparse
from config import config
from src.details_scraper.variants_details_scraper import to_variant
from src.loader.curl_loader import fetch_json, parse_curl_file

def slug_from_url(url):
    path = urlparse(url).path
    return path.strip("/").split("/")[-1]


def fetch_catalog(url):
    """The full catalog record for a product URL.

    This call was already being made to get `item_code` and everything else was
    thrown away, which is why a product with no variant siblings looked
    unscrapeable when the catalog had its name, specs and price all along.
    """
    slug = slug_from_url(url)
    headers = parse_curl_file(config.VARIANTS_CURL_FILE)
    return fetch_json(config.CATALOG_URL_TEMPLATE.format(slug=slug), headers)


def to_variant_from_catalog(data):
    """The catalog record in the same shape fetch_variants returns.

    The two endpoints describe the same product with one naming difference -
    the catalog calls the article id `item_code` - and carry identical
    attribute keys (model, ram, internal-storage, colour, price-zmr1). Mapping
    the one field and reusing to_variant keeps a single definition of what a
    variant row is, so the two paths cannot drift apart.
    """
    item = dict(data)
    item["article_id"] = str(data["item_code"])
    return to_variant(item)


def resolve_product(url):
    """{article_id, variant} for one sheet URL.

    `variant` is the product as its own single variant, used when the variants
    endpoint returns nothing. Reliance lists some models - the K14 Plus, for
    one - with has_variant=false and no variant grouping at all, so that
    endpoint answers 200 with an empty list and the product would otherwise be
    skipped every single day.
    """
    data = fetch_catalog(url)
    return {"article_id": str(data["item_code"]),
            "variant": to_variant_from_catalog(data)}


def resolve_article_id(url):
    """Kept for callers that only want the id."""
    return resolve_product(url)["article_id"]
