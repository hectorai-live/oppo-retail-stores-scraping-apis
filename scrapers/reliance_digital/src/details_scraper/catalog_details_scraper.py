from urllib.parse import urlparse
from config import config
from src.loader.curl_loader import fetch_json, parse_curl_file

def slug_from_url(url):
    path = urlparse(url).path
    return path.strip("/").split("/")[-1]

def resolve_article_id(url):
    slug = slug_from_url(url)
    headers = parse_curl_file(config.VARIANTS_CURL_FILE)
    catalog_url = config.CATALOG_URL_TEMPLATE.format(slug=slug)
    data = fetch_json(catalog_url, headers)
    return str(data["item_code"])
