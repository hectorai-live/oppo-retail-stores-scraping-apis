import logging

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from config import config

logger = logging.getLogger(__name__)


def build_session(retries=config.MAX_RETRIES):
    session = requests.Session()
    retry = Retry(
        total=retries,
        backoff_factor=1.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("POST",),
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    # Trust the local TLS-scanning root when present; verification stays on.
    session.verify = config.CA_BUNDLE
    return session


def fetch_json(session, url, headers, json_body):
    logger.debug("POST %s body=%s", url, json_body)
    response = session.post(url, headers=headers, json=json_body, timeout=config.REQUEST_TIMEOUT)
    response.raise_for_status()
    payload = response.json()

    if not payload.get("success"):
        raise RuntimeError(
            f"API returned non-success for {url}: "
            f"code={payload.get('code')} message={payload.get('message')}"
        )

    return payload["data"]
