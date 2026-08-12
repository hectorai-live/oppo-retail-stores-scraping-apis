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


def fetch_json(url, headers):
    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            response = requests.get(url, headers=headers, timeout=config.REQUEST_TIMEOUT)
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
            if attempt == config.MAX_RETRIES:
                raise
            time.sleep(2)