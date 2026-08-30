"""POST the run report as JSON to a webhook.

  Slack incoming webhook       NOTIFY_WEBHOOK_URL=https://hooks.slack.com/services/...
  Google Chat incoming webhook NOTIFY_WEBHOOK_URL=https://chat.googleapis.com/v1/spaces/...

A Slack URL is detected automatically and the report is sent as mrkdwn with the
table inside a code fence. That is not cosmetic: the report is a column-aligned
table, and Slack's default proportional font turns it into ragged nonsense.
Override the guess with NOTIFY_WEBHOOK_FORMAT=slack|plain if the URL is proxied.

Anything else gets {"text": "..."} , which Google Chat also accepts. For a
provider that wants a different shape:

  NOTIFY_WEBHOOK_FIELD=content   -> {"content": "<the report text>"}
  NOTIFY_WEBHOOK_TEMPLATE={"msg": {"body": "{text}"}, "type": "run_report"}
  NOTIFY_WEBHOOK_HEADERS={"Authorization": "Bearer xyz"}

The template is JSON with {text} / {subject} / {status} substituted into its
string values, so a new provider is usually a .env change rather than a code
change. When a provider needs real logic, add a module beside this one - the
dispatcher in __init__.py picks it up by name.

The URL is a CREDENTIAL: anyone holding it can post to that channel. It lives in
.env, which is gitignored, and must never be pasted into a tracked file.
"""
from __future__ import annotations

import json
import os

import requests

NAME = "webhook"

TIMEOUT_SECONDS = float(os.getenv("NOTIFY_WEBHOOK_TIMEOUT", "15") or "15")


def configured():
    """True when this channel has enough config to attempt a send."""
    return bool(os.getenv("NOTIFY_WEBHOOK_URL", "").strip())


def _json_env(name):
    """Parse a JSON object from an env var. Junk is ignored with no crash."""
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        value = json.loads(raw)
        return value if isinstance(value, dict) else None
    except ValueError:
        return None


def _fill(node, values):
    """Walk a parsed template and .format() every string leaf."""
    if isinstance(node, str):
        try:
            return node.format(**values)
        except (KeyError, IndexError, ValueError):
            return node   # an unknown placeholder is left as typed, not an error
    if isinstance(node, dict):
        return {key: _fill(item, values) for key, item in node.items()}
    if isinstance(node, list):
        return [_fill(item, values) for item in node]
    return node


# Slack's own limit is far higher, but a run report that needs more than this
# has something badly wrong with it and the tail is the least useful part.
MAX_BODY_CHARS = 12000

_STATUS_ICON = {
    "pass": ":white_check_mark:",
    "fail": ":warning:",
    "crash": ":rotating_light:",
}


def _is_slack(url):
    """Should this URL be formatted as Slack? NOTIFY_WEBHOOK_FORMAT wins."""
    forced = os.getenv("NOTIFY_WEBHOOK_FORMAT", "").strip().lower()
    if forced in ("slack", "plain"):
        return forced == "slack"
    return "hooks.slack.com" in url


def _slack_escape(text):
    """Slack treats &, < and > as markup. Only these three, and only these."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def slack_payload(report):
    """The report as Slack mrkdwn: a headline, then the table in a code fence.

    The code fence is what preserves the column alignment. Without it Slack
    renders the table in a proportional font and the columns stop lining up,
    which is the whole reason the table is readable at a glance.
    """
    headline = report["subject"]
    # The emoji already says pass/fail, so drop the text marker that duplicates
    # it. Any other marker ([TEST], [DRY RUN], [MANUAL]) is kept - those change
    # what the message MEANS and must survive.
    for marker in ("[OK] ", "[WARN] "):
        headline = headline.replace(marker, "", 1)

    body = report["text"]
    if len(body) > MAX_BODY_CHARS:
        body = body[:MAX_BODY_CHARS] + "\n... truncated, see the run log for the rest."

    icon = _STATUS_ICON.get(report.get("status"), ":information_source:")
    return {
        "text": f"{icon} *{_slack_escape(headline)}*\n```{_slack_escape(body)}```",
        "mrkdwn": True,
    }


def build_payload(report, url=""):
    """The JSON body to POST, honouring NOTIFY_WEBHOOK_TEMPLATE / _FIELD."""
    values = {
        "text": report["text"],
        "subject": report["subject"],
        "status": report.get("status", ""),
    }
    # An explicit template always wins - someone who wrote one meant it.
    template = _json_env("NOTIFY_WEBHOOK_TEMPLATE")
    if template is not None:
        return _fill(template, values)

    if _is_slack(url):
        return slack_payload(report)

    field = os.getenv("NOTIFY_WEBHOOK_FIELD", "text").strip() or "text"
    return {field: f"{report['subject']}\n\n{report['text']}"}


def send(report, recipients=None):
    """POST the report. Raises on a transport error or a non-2xx response."""
    url = os.getenv("NOTIFY_WEBHOOK_URL", "").strip()
    if not url:
        raise ValueError("NOTIFY_WEBHOOK_URL is not set")

    headers = {"Content-Type": "application/json"}
    headers.update(_json_env("NOTIFY_WEBHOOK_HEADERS") or {})

    response = requests.post(url, json=build_payload(report, url),
                             headers=headers, timeout=TIMEOUT_SECONDS)
    if not response.ok:
        # Truncated: a provider error page can be a full HTML document, and the
        # whole thing in a log line buries the run it was reporting on.
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:300]}")

    # Host only, never the full URL - the path IS the secret for a Slack hook,
    # and this string goes into a log the report itself may quote.
    host = url.split("/")[2] if "//" in url else url
    shape = "slack" if _is_slack(url) else "json"
    return f"HTTP {response.status_code} to {host} ({shape})"
