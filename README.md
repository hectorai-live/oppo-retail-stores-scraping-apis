# OPPO retail scrapers

Three scrapers for OPPO phone pricing and offers, in one project. Each keeps its
own code and its own quirks — they scrape very different things in very
different ways — but they share credentials, an output contract, and a single
entry point.

| Scraper | How it works | Grain | Output |
|---|---|---|---|
| `croma` | Selenium drives a real Chrome through croma.com product pages | one row per product id | `Oppo_Products_data.csv` |
| `oppo_web` | OPPO gateway API, two JSON calls per phone, no browser | one row per variant | `data/downloads/oppo_offers.csv` |
| `reliance_digital` | Reliance raven-api + Fynd catalog API, no browser | one row per variant | `data/downloads/oppo_products_reliance_digital.csv` |

All three read their product list from tabs of the same Google Sheet
(*All Models Scraper DOC*) and write a CSV that is ready to load into BigQuery.

---

## Setup

```bash
cd Hector/Oppo
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

You also need **Google Chrome** installed — for `croma` only. Selenium downloads
the matching chromedriver itself.

Credentials live in `creds/` and are gitignored:

| File | Used by | Notes |
|---|---|---|
| `creds/oppo-ws-ingest-sa.json` | all three | Google service account; the sheet must be shared with `oppo-ws-ingest-sa@oppo-494021.iam.gserviceaccount.com` |
| `creds/ca-bundle.pem` | optional | only on machines whose antivirus/proxy re-signs HTTPS |
| `scrapers/reliance_digital/creds/*.txt` | reliance | captured cURL files — **these expire**, see below |

Each scraper reads the `.env` in its own folder. `.env.example` at the repo root
documents every variable.

---

## Run

```bash
python run_all.py                     # all three, in parallel
python run_all.py croma oppo_web      # just these
python run_all.py --sequential        # one at a time, easier to read
python run_all.py --list
```

Or run one on its own — each is self-contained and must be run from its own
folder, because they each have top-level `config` and `src` packages:

```bash
cd scrapers/oppo_web && python oppo_offers_batch.py
cd scrapers/oppo_web && python oppo_offers_batch.py --fixture data/raw   # offline replay
```

`run_all.py` exits non-zero if any scraper fails, so a scheduler notices.

---

## The scheduler

`service.py` is a single always-on process that owns its own clock. There is no
cron, no Airflow and no Task Scheduler involved — it sleeps until the next time
listed in `SCHEDULER_AT`, runs the scrapers, and **sends a report on every run,
pass or fail**.

```bash
python service.py                    # run forever on the schedule (the deployment)
python service.py --once             # one pass now, then exit
python service.py --once --dry-run   # run the scrapers, send NOTHING
python service.py --notify-test      # send a sample pass + fail report, then exit
python service.py --next             # print the next few fire times, then exit
```

Everything is set in the **repo-root `.env`** (see `.env.example`):

```
SCHEDULER_ENABLED=1
SCHEDULER_AT=08:00            # comma-separate for twice a day: 08:00,20:00
SCHEDULER_TZ=Asia/Kolkata
NOTIFY_CHANNELS=email         # or webhook, or email,webhook. Empty = print only
NOTIFY_TO=you@hectorai.live
```

> Only `SCHEDULER_*`, `NOTIFY_*`, `SMTP_*` and `EMAIL_*` belong in the root
> `.env`. The scrapers inherit this process's environment, and `python-dotenv`
> will not override an already-set variable — so a `BQ_TABLE_NAME` up there
> would silently point all three scrapers at one table.

### Keeping it alive

The scheduler decides *when* things run; it still needs a supervisor to decide
*that it is running at all* after a reboot or a crash. Both are in
[`deploy/`](deploy/) with install instructions in the file:

| Host | File | Install |
|---|---|---|
| macOS | `com.hectorai.oppo-scrapers.plist` | `launchctl load -w ~/Library/LaunchAgents/…` |
| Linux | `oppo-scrapers.service` | `systemctl enable --now oppo-scrapers` |

On a laptop, note that a Mac asleep at 08:00 runs nothing and fires late on wake.
An always-on machine is the real fix.

### Going live

Deploy with the scheduler **off**, prove one pass by hand, then turn it on:

```bash
python service.py --notify-test      # 1. credentials work
python service.py --once             # 2. a real pass looks right
# 3. set SCHEDULER_ENABLED=1 in .env, then start the service
```

### What the report says

```
  Scraper           Status     Products  Rows  BigQuery  Took
  ----------------------------------------------------------
  croma             OK         14/14     14    14 rows   3m 4s
  oppo_web          OK         2/2       14    14 rows   42s
  reliance_digital  NO PRICES  11/11     11    no        31s
```

`Products` is *products that produced data / products in the sheet*. `Rows` is a
separate column because Croma writes one row per product while the other two
write one per variant — two products legitimately becoming fourteen rows is not
an error.

`NO PRICES` is the status worth knowing about. Every scraper reads prices
defensively, so an expired API token produces a full set of rows with every
price empty and a clean exit 0. The upload is refused by the uploader's quality
guard, which protects the data — but the run would otherwise look green. The
report calls it out instead.

Two locks stop runs from colliding: a second `service.py` refuses to start, and
`run_all.py` refuses to run while a scheduled pass is in flight. Two Chrome
sessions fighting is how a Croma run died once already.

Per-run output is kept at `logs/runs/<timestamp>/<scraper>.log` — including for
`reliance_digital`, which writes no log of its own.

---

## The shared output contract

Every CSV starts with the same three columns, so the three feeds can sit in one
BigQuery dataset and still be told apart:

| Column | Type | Meaning |
|---|---|---|
| `run_date` | DATE | date the run **started** — the partition and de-duplication key |
| `updated_on` | DATETIME | when the row was written |
| `platform` | STRING | `croma` / `oppo_web` / `reliance_digital` |

After that each scraper keeps its natural columns. Every name is snake_case with
no spaces or `%`, because BigQuery only accepts letters, digits and underscores.

Nested data (EMI plans, bank offers) is stored as **JSON strings**. Query it with:

```sql
SELECT JSON_VALUE(offer, '$.bank')
FROM `<project>.OPPO.<table>`, UNNEST(JSON_QUERY_ARRAY(emi_offers)) AS offer
```

### Reading the Reliance price columns

Three different quantities — do not use them interchangeably:

| Column | What it is |
|---|---|
| `mrp` | the struck-through marked price |
| `mop` | **the listed selling price — this is "the price"** |
| `emi_transaction_amount` | price *after* a card-specific instant bank discount, so normally lower than `mop` |

On the OPPO K14x: `mrp` 21999, `mop` 19999, `emi_transaction_amount` 18499 — the
1500 gap is exactly the 7.5% instant-discount offer listed in `bank_offers`.

---

## BigQuery upload

Off by default. Each scraper uploads its own CSV after writing it, using the
shared uploader in [`common/bigquery.py`](common/bigquery.py).

To switch on, in that scraper's `.env`:

```
BQ_PROJECT_ID=oppo-494021
BQ_DATASET_ID=oppo_retail_stores_scraping     # asia-south1
BQ_TABLE_NAME=croma_products_data             # required — empty means "skip"
BQ_SERVICE_FILENAME=oppo-ws-ingest-sa.json
BQ_UPLOAD_ENABLED=1
```

One table per platform: `croma_products_data`, `oppo_web_products_data`,
`reliance_digital_products_data`.

The load is **idempotent**: rows carrying the `run_date`s in the incoming file
are deleted before the append, so re-running a scraper on the same day replaces
that day's rows instead of doubling them. Tables are auto-created, partitioned on
`run_date`. An uploaded CSV is archived to `data/uploaded/` rather than deleted.

A failed upload never raises — the CSV is already on disk, and losing a scrape to
a BigQuery outage would be the worse outcome.

There is also a **shrink guard**: if a re-run would replace a day's rows with
fewer good ones than are already stored, the upload is refused. That is what
turns a degraded scrape into a stale day rather than a wrong one.

> **Permissions are per-dataset in BigQuery, not per-project.** A new dataset
> needs `oppo-ws-ingest-sa@oppo-494021` granted on it explicitly, even in a
> project where the key already works. A `404` means the dataset does not exist;
> a `403` means it exists but the key was never granted on it.

---

## Maintenance notes

**The Reliance cURL files expire.** `variants-reliance-digital.txt` and
`emi-options-bank-offers-reliance-digital.txt` in
`scrapers/reliance_digital/creds/` are browser captures containing session
cookies. When the run starts reporting `Auth failed (401/403)`, open
reliancedigital.in in Chrome, right-click the request in DevTools → Copy as cURL,
and overwrite the file. The `sizes/` price API does **not** have this problem —
it needs only `RELIANCE_API_TOKEN`, a long-lived storefront Bearer token.

**Croma is the fragile one.** It is the only scraper reading a rendered page, so
Croma layout changes break XPaths, and its bot protection occasionally serves a
blank page. It already retries (`CROMA_ATTEMPTS`) and does a final sweep over
anything still empty. If a run comes back mostly `NA`, set `CROMA_HEADLESS=0`
and watch what the real browser is served.
See [scrapers/croma/PROJECT_GUIDE.md](scrapers/croma/PROJECT_GUIDE.md) for a
function-by-function walkthrough.

**Why subprocesses?** All three ship top-level `config` and `src` packages that
would collide in one interpreter, and Croma drives a browser while the other two
are plain HTTP. `run_all.py` therefore spawns each in its own process and working
directory rather than importing them.
