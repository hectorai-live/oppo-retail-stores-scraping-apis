# Croma - Oppo Products Scraper

Scrapes price, EMI plans and bank offers for Oppo phones from **croma.com** and
saves everything into one CSV.

> New to this project? Read **[PROJECT_GUIDE.md](PROJECT_GUIDE.md)** — it explains the
> whole thing in plain English, function by function.

---

## 1. What you need first

| Requirement | Why | Where to get it |
|---|---|---|
| **Python 3.9 or newer** | runs the script | https://www.python.org/downloads/ (tick *"Add Python to PATH"*) |
| **Google Chrome** | Selenium drives a real Chrome window | https://www.google.com/chrome/ |
| **Google service account** | the product list is read from a Google Sheet | see section 4 |

You do **not** need to download chromedriver — Selenium 4 fetches the right one itself.

---

## 2. Install (one time)

**Windows PowerShell**
```powershell
cd c:\HectorAi\Crawler\Croma
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

**Windows cmd**
```cmd
cd c:\HectorAi\Crawler\Croma
python -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

**macOS / Linux**
```bash
cd /path/to/Croma
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

> If PowerShell blocks `Activate.ps1`, run once:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

---

## 3. Run

```
python Oppo_main.py
```

A Chrome window opens and works through the products. When it finishes you get
`Oppo_Products_data.csv`.

Press **Ctrl+C** any time — everything scraped so far is already saved.

> Run it from the project folder (the one holding `Oppo_main.py`), so Python can
> find the packages next to it.

---

## 3a. Where the code lives

`Oppo_main.py` holds **only `main()`** — the run in one readable page. Every
other function sits in the folder that matches what it does:

| Folder | What's in it | Key functions |
|---|---|---|
| [config/](config/) | every setting, one file | `settings.py` |
| [src/utils/](src/utils/) | console output, timestamps | `log()`, `now_stamp()` |
| [src/sheet_reader/](src/sheet_reader/) | **step 1** — read ids from the Google Sheet | `read_product_ids()`, `read_ids_from_sheet()` |
| [browser/](browser/) | start Chrome, build URLs, open a page | `make_driver()`, `build_url()`, `open_product_page()` |
| [src/product_data/](src/product_data/) | **step 2** — read name / price / offers | `scrape_product()`, `scrape_emi_dialog()`, `scrape_savings()` |
| [src/storage/](src/storage/) | rewrite the CSV from this run's rows | `save_to_csv()`, `reset_output_csv()` |
| [creds/](creds/) | your Google service-account json | — |

Looking for something? Pick the folder by *what it does*, not by scrolling.

---

## 4. Where the product list comes from

A **Google Sheet** — the single source of truth. The script reads it through a
service account, so it needs `creds/creds.json` present and the sheet shared
with that account. If the sheet cannot be read, the run stops and prints exactly
what to fix; it does not scrape a stale local list.

One-time setup:

1. Google Cloud Console → **IAM & Admin → Service Accounts** → create one.
2. **Keys → Add key → Create new key → JSON** → download it.
3. Save it as `creds/creds.json` (use `creds/creds.example.json` as the shape).
4. Enable the **Google Sheets API** and **Google Drive API** for that project.
5. Share your spreadsheet (Viewer is enough) with the `client_email` from the JSON.

Each row's `Product id` column holds either a bare Croma id (`322494`) or a full
product URL — both work. Only the products listed in the sheet are scraped: one
row in, one row out. Every colour / RAM / storage version you want data for must
have its own row in the sheet.

---

## 5. Settings without editing code

Every setting can be overridden with an environment variable.

| Variable | Default | Meaning |
|---|---|---|
| `CROMA_CREDS` | `creds/creds.json` | path to the Google key file |
| `CROMA_SHEET_ID` | *(the built-in sheet)* | Google Sheet id from its URL |
| `CROMA_SHEET_GID` | `699216459` | worksheet gid from the URL |
| `CROMA_ID_COLUMN` | `Product id` | header of the column holding the ids |
| `CROMA_OUTPUT` | `Oppo_Products_data.csv` | output CSV path |
| `CROMA_PINCODE` | *(empty)* | e.g. `400001`; empty just closes the popup |
| `CROMA_HEADLESS` | `1` | Chrome runs hidden; set `0` to watch the real window when debugging |
| `CROMA_PAGE_TIMEOUT` | `25` | seconds to wait for a product page |
| `CROMA_PAGE_WAIT` | `3` | seconds to wait after opening a dialog |
| `CROMA_ATTEMPTS` | `3` | tries per product page before it is written off as `NA` |
| `CROMA_RETRY_WAIT` | `5` | seconds before a retry (grows with each attempt) |
| `CROMA_PRODUCT_DELAY` | `2` | seconds between two products, to avoid rate limiting |
| `CROMA_FINAL_SWEEP` | `1` | `0` skips the end-of-run retry of the `NA` products |
| `CROMA_LOG_DIR` | `logs/` | where run logs go; empty turns the log file off |

Example (PowerShell):
```powershell
$env:CROMA_OUTPUT = "D:\reports\oppo_today.csv"
python Oppo_main.py
```

---

## 6. What the CSV contains

| Column | Meaning |
|---|---|
| `product_id` | Croma's numeric code — the unique key for each row |
| `product_name` | full product title |
| `mop` | market operating price shown on the page |
| `emi_offers` | JSON list of `{bank, monthly_plan, interest, discount, total_cost}` |
| `no_cost_emi_offers` | JSON list of `{bank, no_cost_emi_months, monthly_plan, interest, discount}` |
| `instant_offers` | JSON list of offers containing the word *instant* |
| `super_savings` | JSON list of the remaining bank offers |

Missing data is the text `NA`, never a blank.

The file holds **this run only**. It is cleared when the run starts and
rewritten from memory after every product, so it always contains exactly what
today's sheet produced, in sheet order — a product dropped from the sheet
disappears from the CSV instead of lingering forever. There is no merge with
the previous run, so keep your own copy if you need history.

Rewriting after every product keeps it crash-safe: stop at product 5 and the
file holds exactly products 1–5.

---

## 7. Troubleshooting

| Message you see | What it means | Fix |
|---|---|---|
| `A required Python package is missing` | venv not active, or deps not installed | activate the venv, `pip install -r requirements.txt` |
| `Could not start Google Chrome` | Chrome not installed / not found | install Chrome, then retry |
| `your Chrome and chromedriver versions do not match` | Chrome updated recently | update Chrome, then `pip install -U selenium` |
| `Google credentials not found` | no `creds/creds.json` | follow section 4 |
| `sheet is not shared with ...` | the service account has no access | share the sheet with that email |
| `Column 'Product id' not found` | your sheet uses a different header | set `CROMA_ID_COLUMN`, the script prints the real headers |
| `Could not reach Google` | no internet / proxy / firewall | check the connection, then run again |
| `the file is open in Excel` | the CSV is locked | close Excel and press Enter, or let it write `*.recovered.csv` |
| `could not open product page for id ...` | product removed or Croma blocked the request | it is retried automatically (3× plus a final sweep); if it still fails the row stays `NA` |
| `Search returned results but none of them is id ...` | Croma's search could not find that exact product | check the id in the sheet; the row stays `NA` rather than storing another phone's data |
| A few rows are `NA` but the rest are fine | transient bot-protection block | read `logs/run-*.log` for the landed URL and page title, raise `CROMA_ATTEMPTS`/`CROMA_PRODUCT_DELAY` |
| Everything comes back `NA` | Croma detected automation | run with `CROMA_HEADLESS=0` to watch what the browser is actually served |

---

## 8. Sending this project to somebody else

Send **only** these:

```
Oppo_main.py
config/          browser/
src/             (product_data, sheet_reader, storage, utils)
requirements.txt
README.md
PROJECT_GUIDE.md
.gitignore
creds/creds.example.json
```

Keep the folder layout intact — the imports depend on it.

Do **not** send `venv/` (it has your machine's paths hardcoded) or
`creds/creds.json` (it is a private key). `.gitignore` already excludes both.

The recipient runs section 2, then section 3 — nothing else.
