"""Send one HTML email over SMTP.

A port of the Hector alert-engine's notify/email.py, same env var names, so a
mailbox already configured for that service works here unchanged.

  SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, EMAIL_FROM
  Port 465 -> implicit SSL (SMTP_SSL); anything else -> STARTTLS on connect.

Pure stdlib - smtplib + email - so the scheduler adds no dependency to a repo
whose other three processes never send anything.
"""
from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

NAME = "email"


class EmailConfigError(RuntimeError):
    """Raised when required SMTP_* env vars are missing."""


def _config():
    config = {
        "host": os.getenv("SMTP_HOST", "").strip(),
        "port": int(os.getenv("SMTP_PORT", "465").strip() or "465"),
        "user": os.getenv("SMTP_USER", "").strip(),
        "password": os.getenv("SMTP_PASS", ""),
        "from": (os.getenv("EMAIL_FROM") or os.getenv("SMTP_USER", "")).strip(),
        "from_name": os.getenv("EMAIL_FROM_NAME", "OPPO Scrapers").strip(),
    }
    missing = [key for key in ("host", "user", "password") if not config[key]]
    if missing:
        raise EmailConfigError(
            "missing SMTP config: " + ", ".join("SMTP_" + key.upper() for key in missing))
    return config


def configured():
    """True when this channel has enough config to attempt a send."""
    return bool(os.getenv("SMTP_HOST", "").strip()
                and os.getenv("SMTP_USER", "").strip()
                and os.getenv("SMTP_PASS", ""))


def send(report, recipients):
    """Send `report` to `recipients`. Raises on any config or SMTP failure.

    The caller (notify.send) isolates and logs the failure - a broken mailbox
    must not fail a scrape that already succeeded and already uploaded.
    """
    recipients = [recipients] if isinstance(recipients, str) else list(recipients)
    if not recipients:
        raise ValueError("no recipients (set NOTIFY_TO)")

    config = _config()
    message = EmailMessage()
    message["Subject"] = report["subject"]
    message["From"] = formataddr((config["from_name"], config["from"]))
    message["To"] = ", ".join(recipients)
    # The plain-text part is the real report, not an apology: the same run
    # summary reads fine in a terminal mail client or a phone notification.
    message.set_content(report["text"])
    message.add_alternative(report["html"], subtype="html")

    if config["port"] == 465:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(config["host"], config["port"], context=context) as server:
            server.login(config["user"], config["password"])
            server.send_message(message, to_addrs=recipients)
    else:
        with smtplib.SMTP(config["host"], config["port"]) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(config["user"], config["password"])
            server.send_message(message, to_addrs=recipients)

    return f"{len(recipients)} recipient(s) via {config['host']}"
