"""Turn a finished pass into {subject, html, text, status} - the daily receipt.

This is the only thing that reports on the MACHINE rather than on OPPO's prices,
and it exists because the pipeline's worst failure is a silent one: a dead
service, an expired key or a Chrome that never starts produces no rows and no
noise, and "no rows today" is indistinguishable from "nothing ran today". A
report that arrives every morning, pass or fail, is what tells those apart.

Three rules it follows, because they are the difference between a report and a
comfortable lie:

  * Every selected scraper appears, even at zero, so the rows always reconcile
    against "3 scrapers ran". A silently omitted row reads as no row at all.
  * Missing numbers render as a dash, never as 0. A scraper that died before
    writing its receipt did not scrape zero products - we simply do not know.
  * The crash report says counts are unavailable rather than reporting zeros it
    cannot stand behind.

The HTML is a static shell (templates/run_report.html) with {{TOKENS}} replaced.
No template engine - the same approach as the Hector alert-engine's render.py.
"""
from __future__ import annotations

import datetime as _dt
import html
import os

NAVY = "#141440"
GREEN = "#1a7f37"
RED = "#b3261e"
AMBER = "#8a6100"
GREY = "#8a8aa0"

_SHELL_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "templates", "run_report.html")

# Column key -> (header, how to pull it out of one scraper's result)
#
# "Products" and "Rows" are deliberately separate columns because they are
# different units: croma writes one row per product, while oppo_web and
# reliance write one row per VARIANT, so 2 products legitimately becomes 14
# rows. Collapsing them into a single count made a healthy run look like an
# arithmetic error.
_COLUMNS = [
    ("scraper",  "Scraper",  lambda r: r["name"]),
    ("status",   "Status",   lambda r: _status_word(r)),
    ("products", "Products", lambda r: _products_word(r)),
    ("rows",     "Rows",     lambda r: _num(_receipt(r).get("rows"))),
    ("uploaded", "BigQuery", lambda r: _uploaded_word(r)),
    ("elapsed",  "Took",     lambda r: _duration(r.get("elapsed"))),
]


# ----------------------------- small helpers -----------------------------
def _receipt(result):
    return result.get("receipt") or {}


def _num(value):
    """A count, or an em dash when the scraper never told us."""
    return "-" if value is None else f"{value:,}" if isinstance(value, int) else str(value)


def _products_word(result):
    """"14/14" - products that produced data, over products the sheet asked for.

    This is the number that says whether the day is trustworthy, so it is shown
    as a fraction rather than two columns nobody would mentally divide.
    """
    receipt = _receipt(result)
    expected, ok = receipt.get("expected"), receipt.get("products_ok")
    if expected is None:
        return "-"
    return f"{expected}" if ok is None else f"{ok}/{expected}"


def degraded(result):
    """Exit 0, rows written, but not one of them carries a price.

    This is the failure that hides. Every scraper reads its price defensively -
    a missing block yields None rather than an exception - so an expired API
    token or a changed page produces a full set of priceless rows and a clean
    exit 0. The load into BigQuery is refused by the uploader's own quality
    guard, which protects the data but leaves the run looking green. Saying so
    here is the difference between a report and a comfortable lie.
    """
    if result.get("rc") != 0:
        return False
    receipt = _receipt(result)
    priced, rows = receipt.get("rows_priced"), receipt.get("rows")
    return bool(rows) and priced == 0


def _status_word(result):
    if result.get("rc") == 127:
        return "NOT FOUND"
    if result.get("rc") == 124:
        return "TIMED OUT"
    if result.get("rc") != 0:
        return f"FAILED ({result.get('rc')})"
    return "NO PRICES" if degraded(result) else "OK"


def _uploaded_word(result):
    """What actually reached BigQuery - the one line worth reading."""
    receipt = _receipt(result)
    if "uploaded" not in receipt:
        return "-"
    if receipt.get("uploaded") is True:
        rows = receipt.get("rows_uploaded")
        return f"{rows:,} rows" if isinstance(rows, int) else "yes"
    if receipt.get("upload_skipped_reason"):
        return "skipped"
    return "no"


def _duration(seconds):
    if seconds is None:
        return "-"
    seconds = int(seconds)
    minutes, secs = divmod(seconds, 60)
    return f"{minutes}m {secs}s" if minutes else f"{secs}s"


def _elapsed_between(started_at, finished_at):
    try:
        start = _dt.datetime.fromisoformat(started_at)
        end = _dt.datetime.fromisoformat(finished_at)
        return _duration((end - start).total_seconds())
    except (TypeError, ValueError):
        return "-"


def _clock(value):
    """ISO timestamp -> "2026-08-17 08:00:12", or the raw value if odd."""
    try:
        return _dt.datetime.fromisoformat(value).strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return str(value or "-")


def _shell():
    """Read the HTML shell. A missing template must not lose the report, so the
    fallback is a minimal shell with the same tokens."""
    try:
        with open(_SHELL_PATH, encoding="utf-8") as file:
            return file.read()
    except OSError:
        return ("<div><h2 style='color:{{BANNER_BG}}'>{{BANNER_TITLE}}</h2>"
                "<p>{{BANNER_SUB}}</p><table>{{INFO_ROWS}}</table>"
                "<table><thead><tr>{{THEAD}}</tr></thead><tbody>{{TBODY}}</tbody></table>"
                "{{PROBLEMS}}<p>{{FOOTER_NOTE}}</p><p>{{RUN_DATE}}</p></div>")


# ------------------------------- rendering -------------------------------
def render(pass_result):
    """Render a completed pass.

    pass_result:
      trigger        "scheduled" | "manual" | "cli"
      started_at     ISO string
      finished_at    ISO string
      schedule       human description, e.g. "08:00 Asia/Kolkata"
      results        [ {name, rc, elapsed, log_path, receipt, tail}, ... ] in run order
      dry_run        bool
    """
    results = pass_result.get("results") or []
    failed = [r for r in results if r.get("rc") != 0]
    stalled = [r for r in results if degraded(r)]
    # Both go in the "needs attention" block: a scraper that returned rows with
    # no prices in them needs a human just as much as one that exited non-zero.
    problems = failed + stalled
    ok_count = len(results) - len(problems)
    run_date = _clock(pass_result.get("started_at"))[:10]
    status = "fail" if problems else "pass"

    if problems:
        parts = []
        if failed:
            parts.append(f"{len(failed)} FAILED")
        if stalled:
            parts.append(f"{len(stalled)} NO PRICES")
        parts.append(f"{ok_count} OK")
        subject = f"[WARN] OPPO Scrapers - {', '.join(parts)} - {run_date}"
        banner_title = f"{len(problems)} of {len(results)} scrapers need attention"
        banner_bg = RED
    else:
        subject = f"[OK] OPPO Scrapers - {ok_count} OK, 0 failed - {run_date}"
        banner_title = f"All {ok_count} scrapers completed"
        banner_bg = GREEN

    if pass_result.get("trigger") in ("manual", "cli"):
        subject = subject.replace("OPPO Scrapers", f"OPPO Scrapers [{pass_result['trigger'].upper()}]", 1)
    if pass_result.get("dry_run"):
        subject = f"[DRY RUN] {subject}"

    info = [
        ("Trigger", pass_result.get("trigger", "-")),
        ("Started", _clock(pass_result.get("started_at"))),
        ("Duration", _elapsed_between(pass_result.get("started_at"),
                                      pass_result.get("finished_at"))),
        ("Schedule", pass_result.get("schedule", "-")),
    ]
    if pass_result.get("next_run_at"):
        info.append(("Next run", _clock(pass_result["next_run_at"])))

    footer = ("Rows are written to BigQuery by each scraper itself; a scraper that ran "
              "short skips its upload rather than replacing a complete day with a "
              "partial one.")

    return {
        "subject": subject,
        "status": status,
        "html": _html(banner_title, banner_bg, subject, info, results, problems, footer, run_date),
        "text": _text(banner_title, info, results, problems),
    }


def render_crash(started_at, error, trigger="scheduled", schedule="-"):
    """The pass itself died - no per-scraper results exist to report.

    Counts are reported as unavailable, NOT as zero: "0 scrapers ran" would be a
    claim this path has no evidence for.
    """
    run_date = _clock(started_at)[:10]
    subject = f"[WARN] OPPO Scrapers - PASS CRASHED - {run_date}"
    info = [
        ("Trigger", trigger),
        ("Started", _clock(started_at)),
        ("Failed at", _clock(_dt.datetime.now().isoformat())),
        ("Schedule", schedule),
    ]
    detail = f"{type(error).__name__}: {error}" if isinstance(error, BaseException) else str(error)
    footer = ("The scheduler survived this and will try again at the next scheduled time. "
              "If it repeats, the cause is above.")

    body = (f"<tr><td style='padding:12px 0;font-size:13px;color:{RED};'>"
            f"<strong>The run did not finish, so no scraper results are available.</strong>"
            f"<div style='color:#3a3a52;padding-top:8px;font-family:ui-monospace,"
            f"SFMono-Regular,Menlo,monospace;font-size:12px;white-space:pre-wrap;'>"
            f"{html.escape(detail)}</div></td></tr>")

    shell = _shell()
    for token, value in {
        "{{BANNER_BG}}": RED,
        "{{BANNER_TITLE}}": "The scheduled run crashed",
        "{{BANNER_SUB}}": "Counts unavailable - the pass did not finish",
        "{{INFO_ROWS}}": _info_rows_html(info),
        "{{THEAD}}": "",
        "{{TBODY}}": body,
        "{{PROBLEMS}}": "",
        "{{FOOTER_NOTE}}": footer,
        "{{RUN_DATE}}": run_date,
    }.items():
        shell = shell.replace(token, value)

    text = "\n".join([
        "OPPO SCRAPERS - PASS CRASHED",
        "",
        *[f"  {label:<12} {value}" for label, value in info],
        "",
        "  The run did not finish, so no scraper results are available.",
        "  Counts are unavailable, not zero.",
        "",
        f"  {detail}",
        "",
        f"  {footer}",
    ])

    return {"subject": subject, "status": "crash", "html": shell, "text": text}


# --------------------------------- HTML ----------------------------------
def _info_rows_html(info):
    return "".join(
        f"<tr>"
        f"<td style='padding:3px 16px 3px 0;color:{GREY};white-space:nowrap;'>{html.escape(str(label))}</td>"
        f"<td style='padding:3px 0;color:#22223a;'>{html.escape(str(value))}</td>"
        f"</tr>"
        for label, value in info)


def _html(banner_title, banner_bg, subject, info, results, failed, footer, run_date):
    head = "".join(
        f"<th style='text-align:{'left' if key in ('scraper', 'status') else 'right'};"
        f"padding:8px 10px;border-bottom:2px solid #ececf2;color:{GREY};"
        f"font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.4px;'>"
        f"{html.escape(header)}</th>"
        for key, header, _ in _COLUMNS)

    rows = []
    for result in results:
        colour = AMBER if degraded(result) else (GREEN if result.get("rc") == 0 else RED)
        cells = []
        for key, _, getter in _COLUMNS:
            try:
                value = getter(result)
            except Exception:   # noqa: BLE001 - a bad cell must not lose the report
                value = "-"
            align = "left" if key in ("scraper", "status") else "right"
            style = (f"padding:9px 10px;border-bottom:1px solid #f2f2f6;text-align:{align};"
                     f"color:#22223a;")
            if key == "status":
                style += f"color:{colour};font-weight:600;"
            if key == "scraper":
                style += "font-weight:600;"
            cells.append(f"<td style='{style}'>{html.escape(str(value))}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")

    problems = ""
    if failed:
        blocks = []
        for result in failed:
            reason = _failure_reason(result)
            log_path = result.get("log_path") or "-"
            tone = AMBER if degraded(result) else RED
            blocks.append(
                f"<div style='padding:10px 12px;margin-top:8px;background:#fdf9f3;"
                f"border-left:3px solid {tone};border-radius:3px;'>"
                f"<div style='font-weight:600;color:{tone};font-size:13px;'>"
                f"{html.escape(result['name'])} - {html.escape(_status_word(result))}</div>"
                f"<div style='color:#3a3a52;font-size:12px;padding-top:5px;line-height:1.5;"
                f"font-family:ui-monospace,SFMono-Regular,Menlo,monospace;white-space:pre-wrap;'>"
                f"{html.escape(reason)}</div>"
                f"<div style='color:{GREY};font-size:11px;padding-top:6px;'>"
                f"Log: {html.escape(str(log_path))}</div></div>")
        problems = (f"<tr><td style='padding:14px 24px 0 24px;'>"
                    f"<div style='font-size:12px;font-weight:600;color:{AMBER};"
                    f"text-transform:uppercase;letter-spacing:.4px;'>Needs attention</div>"
                    f"{''.join(blocks)}</td></tr>")

    shell = _shell()
    for token, value in {
        "{{BANNER_BG}}": banner_bg,
        "{{BANNER_TITLE}}": html.escape(banner_title),
        "{{BANNER_SUB}}": html.escape(f"{len(results)} scraper(s) - {run_date}"),
        "{{INFO_ROWS}}": _info_rows_html(info),
        "{{THEAD}}": head,
        "{{TBODY}}": "".join(rows),
        "{{PROBLEMS}}": problems,
        "{{FOOTER_NOTE}}": html.escape(footer),
        "{{RUN_DATE}}": html.escape(run_date),
    }.items():
        shell = shell.replace(token, value)
    return shell


# --------------------------------- text ----------------------------------
def _text(banner_title, info, results, failed):
    widths = [max(len(header), *(len(_cell(r, getter)) for r in results)) if results
              else len(header) for _, header, getter in _COLUMNS]

    header_line = "  ".join(h.ljust(w) for (_, h, _), w in zip(_COLUMNS, widths))
    lines = [
        "OPPO SCRAPERS - RUN REPORT",
        "=" * max(len(header_line), 26),
        "",
        *[f"  {label:<12} {value}" for label, value in info],
        "",
        f"  {banner_title}",
        "",
        "  " + header_line,
        "  " + "-" * len(header_line),
    ]
    for result in results:
        cells = [_cell(result, getter).ljust(width)
                 for (_, _, getter), width in zip(_COLUMNS, widths)]
        lines.append("  " + "  ".join(cells).rstrip())

    if failed:
        lines += ["", "  NEEDS ATTENTION", "  " + "-" * 15]
        for result in failed:
            lines.append(f"  {result['name']} - {_status_word(result)}")
            for line in _failure_reason(result).splitlines():
                lines.append(f"      {line}")
            lines.append(f"      Log: {result.get('log_path') or '-'}")
            lines.append("")

    return "\n".join(lines)


def _cell(result, getter):
    try:
        return str(getter(result))
    except Exception:   # noqa: BLE001
        return "-"


def _failure_reason(result, max_lines=6):
    """Why did this scraper fail? Prefer what it said itself over a guess.

    The scrapers all end with an explicit "Exiting 1: ..." line explaining the
    decision, so that line is the best available reason. Falling back to the raw
    tail is deliberately honest - better an unpolished excerpt than a confident
    summary the code did not actually produce.
    """
    receipt = _receipt(result)

    if degraded(result):
        return (f"The run completed and wrote {receipt.get('rows')} row(s), but not one "
                f"of them has a price. Nothing was loaded into BigQuery.\n"
                f"Most likely an expired API token or a changed page layout - "
                f"check the log below before tomorrow's run.")

    if receipt.get("exit_reason"):
        return str(receipt["exit_reason"])

    tail = [line for line in (result.get("tail") or []) if line.strip()]
    for line in reversed(tail):
        if "Exiting 1" in line or "Exiting " in line:
            return line.strip()
    if tail:
        return "\n".join(tail[-max_lines:])
    if result.get("rc") == 127:
        return "The entry file was not found - check the scraper folder."
    if result.get("rc") == 124:
        return ("The watchdog stopped this scraper: it was still running but no longer "
                "making progress. Nothing was uploaded for it today.")
    return "The scraper exited non-zero but produced no output to explain why."
