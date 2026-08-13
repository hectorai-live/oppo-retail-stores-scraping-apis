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
BQ_PROJECT_ID=brandanalytics-414413
BQ_DATASET_ID=OPPO
BQ_TABLE_NAME=Croma_Offers_Report     # required — empty means "skip"
BQ_SERVICE_FILENAME=oppo-ws-ingest-sa.json
BQ_UPLOAD_ENABLED=1
```

The load is **idempotent**: rows carrying the `run_date`s in the incoming file
are deleted before the append, so re-running a scraper on the same day replaces
that day's rows instead of doubling them. Tables are auto-created, partitioned on
`run_date`. An uploaded CSV is archived to `data/uploaded/` rather than deleted.

A failed upload never raises — the CSV is already on disk, and losing a scrape to
a BigQuery outage would be the worse outcome.

> **Permissions:** `oppo-ws-ingest-sa@oppo-494021` currently gets **403** on
> `brandanalytics-414413`. Either grant it BigQuery Data Editor there, or point
> `BQ_SERVICE_FILENAME` at a key that already has access.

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
