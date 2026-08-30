"""When does the next run fire? - the scheduler's clock, and nothing else.

One `datetime` in, one `datetime` out, no I/O and no sleeping, so the awkward
cases (midnight wrap, DST, several times a day) can be tested against a frozen
`now` instead of by waiting for tomorrow.

There is deliberately no cron library here. A daily fire is one sleep to the next
occurrence of SCHEDULER_AT in SCHEDULER_TZ, recomputed after every pass so a DST
shift is picked up on the next hop rather than drifting by an hour twice a year.
That is the same design the other Hector schedulers landed on.

Parsing FAILS OPEN: junk in SCHEDULER_AT warns and falls back to the default
rather than raising. A scheduler that refuses to start because someone typed
"8am" is worse than one that runs at 08:00 and says so loudly.
"""
from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_TIME = "08:00"
DEFAULT_TZ = "Asia/Kolkata"


def parse_times(raw, warnings=None):
    """"08:00, 20:00" -> [(8, 0), (20, 0)], sorted and de-duplicated.

    Every unusable entry is dropped with a warning. If that leaves nothing at
    all, fall back to DEFAULT_TIME so the service still has a schedule.
    """
    warn = warnings if warnings is not None else []
    found = set()

    for chunk in str(raw or "").replace(";", ",").split(","):
        text = chunk.strip()
        if not text:
            continue
        hour_minute = text.split(":")
        if len(hour_minute) != 2:
            warn.append(f"SCHEDULER_AT entry {text!r} is not HH:MM - ignored")
            continue
        try:
            hour, minute = int(hour_minute[0]), int(hour_minute[1])
        except ValueError:
            warn.append(f"SCHEDULER_AT entry {text!r} is not HH:MM - ignored")
            continue
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            warn.append(f"SCHEDULER_AT entry {text!r} is not a real time of day - ignored")
            continue
        found.add((hour, minute))

    if not found:
        if raw:
            warn.append(f"no usable time in SCHEDULER_AT={raw!r} - falling back to {DEFAULT_TIME}")
        hour, minute = (int(part) for part in DEFAULT_TIME.split(":"))
        found.add((hour, minute))

    return sorted(found)


def get_timezone(name, warnings=None):
    """Name -> ZoneInfo, falling back to DEFAULT_TZ when the name is unknown.

    An unknown zone is a typo, not a reason to refuse to run. On a machine with
    no tzdata at all even the fallback fails, so UTC is the last resort.
    """
    warn = warnings if warnings is not None else []
    wanted = str(name or "").strip() or DEFAULT_TZ
    try:
        return ZoneInfo(wanted)
    except (ZoneInfoNotFoundError, ValueError):
        warn.append(f"SCHEDULER_TZ={wanted!r} is not a known timezone - using {DEFAULT_TZ}")
    try:
        return ZoneInfo(DEFAULT_TZ)
    except (ZoneInfoNotFoundError, ValueError):   # no tzdata on this machine
        warn.append(f"{DEFAULT_TZ} is unavailable on this machine - using UTC")
        return _dt.timezone.utc


def next_run_at(times, tz, now=None):
    """The first scheduled moment STRICTLY after `now`, as an aware datetime.

    `times` is what parse_times returns. Strictly-after matters: at exactly
    08:00:00 the answer is tomorrow's 08:00, not this instant, so finishing a
    pass in under a second cannot fire the same slot twice.

    Days are walked one at a time rather than computed, because a wall-clock
    time is not always reachable across a DST jump. Asia/Kolkata has no DST, but
    the host might not stay in Kolkata.
    """
    now = now.astimezone(tz) if now else _dt.datetime.now(tz)

    for day_offset in range(0, 8):
        day = (now + _dt.timedelta(days=day_offset)).date()
        for hour, minute in times:
            candidate = _dt.datetime.combine(day, _dt.time(hour, minute), tzinfo=tz)
            if candidate > now:
                return candidate

    # Unreachable with a non-empty `times` (parse_times guarantees that), but a
    # scheduler that returns None would crash the loop at 3am. Fail forward.
    return now + _dt.timedelta(days=1)


def describe(times, tz):
    """"08:00, 20:00 Asia/Kolkata" - for the log line and the report."""
    label = getattr(tz, "key", None) or str(tz)
    return f"{', '.join(f'{h:02d}:{m:02d}' for h, m in times)} {label}"


def format_delay(seconds):
    """9315 -> "2h 35m". Used only in log lines, so approximate is fine."""
    seconds = max(0, int(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}h {minutes}m"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"
