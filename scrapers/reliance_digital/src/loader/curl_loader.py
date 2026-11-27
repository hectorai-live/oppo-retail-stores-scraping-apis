import re
import time
from pathlib import Path
import requests
from config import config

def parse_curl_file(path):
    # Extract headers variants cURL
    text = Path(path).read_text()
    headers = {}
    for match in re.finditer(r"-H\s+'([^:]+):\s*(.*?)'", text):
        name, value = match.group(1).strip(), match.group(2).strip()
        headers[name] = value

    cookie_match = re.search(r"-b\s+'(.*?)'", text, re.DOTALL)
    if cookie_match:
        headers["Cookie"] = cookie_match.group(1).strip()
    return headers


# One session for the whole run: reuses the TCP/TLS connection across the
# hundreds of calls a run makes, instead of reconnecting for every request.
_session = requests.Session()


def fetch_json(url, headers):
    # max(..., 1) so MAX_RETRIES=0 still makes one attempt. Without it the loop
    # never ran and the function silently returned None to its caller.
    attempts = max(config.MAX_RETRIES, 1)
    for attempt in range(1, attempts + 1):
        try:
            response = _session.get(url, headers=headers, timeout=config.REQUEST_TIMEOUT)
            if response.status_code == 403 and "Access Denied" in response.text[:500]:
                # Akamai's edge page, not the API: credentials were never looked
                # at. Retrying the same request will not change the answer.
                raise RuntimeError(
                    "Blocked by Reliance's CDN (Akamai 403 'Access Denied') - the request "
                    "headers were rejected before auth was checked. Not an expired token or "
                    "cURL file; compare this call's headers with a browser request."
                )
            if response.status_code in (401, 403):
                raise RuntimeError(
                    f"Auth failed ({response.status_code}) - the saved cURL credentials have likely expired. "
                    "Copy a fresh cURL from the browser and overwrite the file in creds/."
                )
            response.raise_for_status()
            payload = response.json()

            if "status" in payload and payload["status"] != "SUCCESS":
                raise RuntimeError(f"API returned non-success status: {payload.get('status')}")

            print(f"GET {url}")
            return payload.get("data", payload)
        except (requests.RequestException, RuntimeError) as error:
            print(f"Attempt {attempt} failed for {url}: {error}")
            if attempt == attempts:
                raise
            time.sleep(2)