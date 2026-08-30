"""Fan the run report out to whichever channels NOTIFY_CHANNELS names.

    NOTIFY_CHANNELS=            nothing is sent, the report is logged  (the default)
    NOTIFY_CHANNELS=email       one channel
    NOTIFY_CHANNELS=email,webhook

Two rules, both learned the hard way elsewhere in this codebase:

  * Channels are isolated and this NEVER raises. The scrape has already run and
    the rows are already in BigQuery by the time we get here; a dead SMTP box is
    not a reason to report the day as failed.

  * A channel that is named but not configured is LOUD. Silently doing nothing
    looks exactly like a quiet successful day, which is the one failure mode a
    run report exists to prevent.

Adding a channel: drop a module beside this one exposing NAME, configured() and
send(report, recipients), then list it in _CHANNELS. Nothing else changes.
"""
from __future__ import annotations

import os

from . import email as email_channel
from . import webhook as webhook_channel

_CHANNELS = {
    email_channel.NAME: email_channel,
    webhook_channel.NAME: webhook_channel,
}


def enabled_channels():
    """The channel names listed in NOTIFY_CHANNELS, plus any unknown names."""
    raw = os.getenv("NOTIFY_CHANNELS", "")
    return [name.strip().lower() for name in raw.replace(";", ",").split(",") if name.strip()]


def recipients():
    """NOTIFY_TO as a list. Only the email channel uses it."""
    raw = os.getenv("NOTIFY_TO", "")
    return [address.strip() for address in raw.replace(";", ",").split(",") if address.strip()]


def send(report, log=print):
    """Deliver `report` to every enabled channel. Returns {channel: ok}.

    `report` is what common.report.render() produces:
    {"subject": str, "html": str, "text": str, "status": str}.
    """
    wanted = enabled_channels()
    if not wanted:
        log("Notification: NOTIFY_CHANNELS is empty, so nothing was sent. "
            "The report is above; set NOTIFY_CHANNELS=email in .env to receive it.")
        return {}

    to = recipients()
    results = {}

    for name in wanted:
        channel = _CHANNELS.get(name)
        if channel is None:
            log(f"Notification: unknown channel {name!r} in NOTIFY_CHANNELS "
                f"(known: {', '.join(sorted(_CHANNELS))}) - nothing sent for it.")
            results[name] = False
            continue

        if not channel.configured():
            log(f"Notification: channel {name!r} is listed in NOTIFY_CHANNELS but is not "
                f"configured, so NOTHING was sent for it. See .env.example for its variables.")
            results[name] = False
            continue

        try:
            detail = channel.send(report, to)
            log(f"Notification: sent via {name} ({detail}).")
            results[name] = True
        except Exception as exc:   # noqa: BLE001 - delivery must not fail the run
            log(f"Notification: {name} FAILED to send [{type(exc).__name__}]: {exc}")
            log(f"              The run itself is unaffected - see the summary above.")
            results[name] = False

    return results
