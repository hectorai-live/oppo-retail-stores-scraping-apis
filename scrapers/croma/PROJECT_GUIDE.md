# The Complete Guide to This Project

Written so that you can (a) change anything in this project confidently, and
(b) build a brand-new scraper on your own, without help.

Read it top to bottom once. After that, use it as a lookup.

---

## Table of contents

1. [What this project does](#1-what-this-project-does)
2. [The big picture](#2-the-big-picture)
3. [The tools, in simple words](#3-the-tools-in-simple-words)
4. [Every function explained](#4-every-function-explained)
5. [The four tricky bits](#5-the-four-tricky-bits)
6. [How to modify it — five recipes](#6-how-to-modify-it--five-recipes)
7. [How to find an XPath yourself](#7-how-to-find-an-xpath-yourself)
8. [Build your own scraper from scratch](#8-build-your-own-scraper-from-scratch)
9. [Glossary](#9-glossary)

---

## 1. What this project does

Croma.com sells phones. For each Oppo phone it shows a price, a list of EMI
plans from different banks, and a pile of bank offers. Nobody wants to open
100 pages by hand every day and copy that into a spreadsheet.

So this project does it: it opens a real Chrome browser, visits each product
page, reads the numbers off the screen, and writes them into one CSV file.
Run it tomorrow and the same file is refreshed with tomorrow's prices.

That's it. Everything else in the code exists to make that reliable.

---

## 2. The big picture

The right-hand column shows **which folder does that step** — that is the map you
need when you go looking for code.

```
        ┌──────────────────────┐
        │   Google Sheet       │   ← where you keep the product list
        │   column "Product id"│
        └──────────┬───────────┘
                   │  (unreachable -> the run stops and says why)
                   ▼
        ┌──────────────────────┐
        │  list of product ids │   ['319985', '322494', ...]   src/sheet_reader/
        └──────────┬───────────┘
                   │
                   ▼
        ┌──────────────────────┐
        │  Chrome opens        │   https://www.croma.com/product/p/319985
        │  the product page    │                               browser/
        └──────────┬───────────┘
                   │
        ┌──────────┴────────────────────────────┐
        │  read these off the page:             │
        │    • product_name                     │
        │    • mop (price)                      │   src/product_data/
        │    • emi_offers        (click dialog) │
        │    • no_cost_emi_offers(click tab)    │
        │    • instant_offers    (click dialog) │
        │    • super_savings                    │
        └──────────┬────────────────────────────┘
                   │
                   │  one sheet id in, one row out       Oppo_main.py
                   ▼
        ┌──────────────────────┐
        │  one row per product │
        └──────────┬───────────┘
                   │  saved after EVERY product
                   ▼
        ┌──────────────────────────────────────┐
        │  Oppo_Products_data.csv              │
        │  cleared at the start of the run,    │   src/storage/
        │  then REWRITTEN from this run's rows │
        └──────────────────────────────────────┘

        config/  and  src/utils/  are used at every step above.
```

**The one sentence version:** *ids in → browser reads pages → rows out → CSV.*

`Oppo_main.py` holds only `main()` — it wires those folders together and owns
the loop. Everything else is in the folder named after what it does.

---

## 3. The tools, in simple words

### Selenium
A library that **remote-controls a real web browser**. You write
`driver.get(url)` and an actual Chrome window navigates there. You write
`element.click()` and it actually clicks.

Why not just download the page with `requests`? Because Croma's prices and EMI
tables are drawn by JavaScript *after* the page loads, and the EMI table only
exists after you click a button. `requests` downloads the raw HTML and stops —
it would find an empty shell. Selenium sees what a human sees.

### WebDriver
The bridge program between your Python code and Chrome. In this project it's
`chromedriver`. You never download it — Selenium 4 fetches the matching version
automatically. `driver` in the code *is* your browser.

### XPath
A little address language for pointing at one thing on a page. Like a file path,
but for HTML.

Take this line from the project:

```python
"//span[@id='pdp-product-price']"
```

Read it right to left:

| Piece | Meaning |
|---|---|
| `//` | search anywhere in the page (not just the top) |
| `span` | find a `<span>` tag |
| `[@id='pdp-product-price']` | but only the one whose `id` attribute is exactly `pdp-product-price` |

A slightly harder one, also from the project:

```python
"//div[contains(@class,'info-wrap')]//h1"
```

= "find any `<div>` whose class *contains* the text `info-wrap`, then inside it,
anywhere, find an `<h1>`."

`contains()` is safer than `=` because sites often write
`class="info-wrap typ-two active"` — an exact match would fail, `contains` survives.

And the `|` symbol means **or**:

```python
"//div[contains(@class,'info-wrap')]//h1 | //h1[@class='pdp-title']"
```
= "try the first address; if the page uses the other layout, try the second."
That's a fallback built into the selector itself.

### gspread
Reads Google Sheets from Python. Instead of logging in as you, it logs in as a
**service account** — a robot Google account with its own email address. That's
why you have to *share the sheet with that robot email*, exactly like sharing
with a colleague.

### pandas
A table library. `pd.DataFrame(rows)` turns a list of dictionaries into a
spreadsheet-in-memory; `.to_csv()` writes it to disk. We use it for three things
only: build the table, merge with yesterday's table, save.

---

## 4. Every function explained

The project follows the run: setup → get ids → helpers → scrapers → save → main.
Each function below gets **what goes in, what comes out, why it exists**, and a
link straight to the file it lives in.

Where to look for what:

| Folder | Responsibility |
|---|---|
| [config/](config/) | every setting in one file — `settings.py` |
| [src/utils/](src/utils/) | `log()` and `now_stamp()`, used by everything |
| [src/sheet_reader/](src/sheet_reader/) | step 1 — read the ids from the Google Sheet |
| [browser/](browser/) | start Chrome, build URLs, open a product page |
| [src/product_data/](src/product_data/) | step 2 — read name / price / EMI / Super Savings |
| [src/storage/](src/storage/) | rewrite the CSV from this run's finished rows |
| [Oppo_main.py](Oppo_main.py) | `main()` only — the run on one readable page |

**The import graph is a one-way tree.** `config` and `utils` depend on nothing
in the project, so everything can import them; `Oppo_main.py` sits at the top
and imports the rest. That is why there are no circular imports to trip over.

---

### Setup section

#### The import block — [Oppo_main.py:55-85](Oppo_main.py#L55-L85)
```python
try:
    import pandas as pd
    ...
except ImportError as exc:
    print("A required Python package is missing.")
    ...
    sys.exit(1)
```
**Why:** if someone runs the script without installing the libraries, plain
Python prints a scary traceback. This catches that one specific error and prints
the exact commands to fix it instead. `sys.exit(1)` stops the script — `1` means
"finished badly" (`0` means "finished fine"). Other programs can check that number.

#### `_env(name, default)` — [config/settings.py:20](config/settings.py#L20)
- **In:** an environment-variable name and a default value.
- **Out:** the environment variable if it's set, otherwise the default.
- **Why:** this is what makes the project portable. Instead of a hard-coded
  `OUTPUT_CSV = "C:\HectorAi\..."` that only works on your PC, someone else can
  type `set CROMA_OUTPUT=D:\mydata.csv` and run it unchanged.

The leading underscore in `_env` is a convention meaning "internal helper,
not meant to be used from outside this file". Python doesn't enforce it.

#### The CONFIG block — [config/settings.py:15-53](config/settings.py#L15-L53)
Every knob in one place. **This is the single most useful habit in this whole
project.** When you change something, you change it here, not by hunting through
seven packages.

```python
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
```
- `__file__` = the path of this script.
- `os.path.abspath` = turn it into a full path.
- `os.path.dirname` = strip the filename, leaving the folder.

It is applied **twice** because `settings.py` sits inside `config/` — one
`dirname` gives you `config/`, the second gives you the project root. That is
what keeps `creds/creds.json` and the output CSV pointing at the top folder.

**Why it matters:** without this, `open("creds/creds.json")` looks in whatever
folder your terminal happens to be in. With it, paths are always relative to the
*project*, so it runs from anywhere.

#### `log(message)` — [utils/console.py:21](src/utils/console.py#L21)
- **In:** text. **Out:** nothing; it prints.
- **Why not just use `print()`?** Two reasons.
  1. One place to change how everything is printed (add timestamps, write to a
     file, switch to the `logging` library) instead of editing 60 print calls.
  2. It catches `UnicodeEncodeError`. Old Windows consoles use a character set
     called cp1252 that has no `₹` symbol — and every Croma price has one. A raw
     `print()` **crashes the whole scraper on the rupee sign**. This was a real
     bug found while testing this project. `log()` replaces the character
     instead of dying.

#### `now_stamp()` — [utils/console.py:38](src/utils/console.py#L38)
Returns `"2026-08-06 11:04:22"`. A general-purpose timestamp for logs and
messages; it is not written into the CSV.

---

### Getting the product list

The Google Sheet is the **only** source of product ids. There is no local file
to drift out of date — if the sheet cannot be read, the run stops and tells you
what to fix.

#### `_service_account_email()` — [sheet_reader/sheet_client.py:17](src/sheet_reader/sheet_client.py#L17)
Opens `creds.json` and returns **only** the `client_email`. Used in error
messages ("share the sheet with *this* address"). It deliberately never touches
`private_key` — an error message must never leak a secret.

#### `read_ids_from_sheet()` — [sheet_reader/sheet_client.py:27](src/sheet_reader/sheet_client.py#L27)
- **In:** nothing. **Out:** list of ids. **Raises** on any problem, on purpose.

```python
creds  = Credentials.from_service_account_file(CREDS_PATH, scopes=scopes)
client = gspread.authorize(creds)
spreadsheet = client.open_by_key(SHEET_ID)
```
Three steps: read the key file → log in → open the spreadsheet by its id
(the long string in the sheet's URL).

```python
for ws in spreadsheet.worksheets():
    if ws.id == WORKSHEET_GID:
        worksheet = ws
```
A spreadsheet has several tabs. The `gid` in the URL identifies the tab. This
loop finds it; if it can't, it falls back to the first tab.

```python
records = worksheet.get_all_records()
```
Turns the sheet into a list of dictionaries, using **row 1 as the keys**:
`[{'Product id': '319985', 'Brand': 'Oppo'}, ...]`.

```python
if PRODUCT_ID_COLUMN not in records[0]:
    log(f"  Columns that DO exist: {list(records[0].keys())}")
```
**Why this matters:** the classic failure is a renamed column. Rather than
returning nothing silently, it prints the real column names so you can fix it in
five seconds. *An error message that tells you the answer is worth 20 lines of code.*

#### `read_product_ids()` — [sheet_reader/product_ids.py:21](src/sheet_reader/product_ids.py#L21)
The important one. **It never raises.** It always returns a list — the ids on
success, `[]` on any failure. `main()` treats `[]` as "stop, nothing to do".

The shape is:

```python
if not os.path.exists(CREDS_PATH):
    ...explain how to create creds.json...   return []

try:
    ids = read_ids_from_sheet()
    ...log how many (or that the sheet is empty)...
    return ids
except (json.JSONDecodeError, ValueError) as exc:   # broken key file
    ...
except gspread.exceptions.SpreadsheetNotFound:      # wrong id / not shared
    ...
except gspread.exceptions.APIError as exc:          # Google said no
    ...
except (socket.gaierror, TimeoutError, ConnectionError) as exc:  # no internet
    ...
except Exception as exc:                            # anything else
    log(f"  Unexpected problem [{type(exc).__name__}]: {exc}")

return []                                           # explained, then stop
```

**The lesson to copy into every future project:** don't write one giant
`except Exception: pass`. Write one `except` per *cause*, and make each message
say **what broke, why, and how to fix it**. Then keep a final catch-all so an
unexpected library error still exits cleanly instead of crashing with a stack
trace.

**Why no local fallback:** a stale backup list is worse than a clear failure.
Scraping yesterday's ids while the sheet is unreachable produces a CSV that
*looks* correct but silently ignores whatever changed in the sheet. Stopping
loudly means the operator fixes the real problem.

`type(exc).__name__` gives the error's class name (`"TimeoutError"`). Useful
when you don't know what to expect.

**Order matters:** Python checks `except` clauses top to bottom and uses the
first match. Specific errors must come *before* `Exception`, or the catch-all
would swallow everything.

---

### URL / ID helpers

#### `extract_id(product)` — [browser/urls.py:11](browser/urls.py#L11)
```python
match = re.search(r"/p/(\d+)", product)
return match.group(1) if match else product
```
Your sheet might hold `319985` or the full URL. This normalises both to `319985`.

The regex `/p/(\d+)`: `\d` = a digit, `+` = one or more, `( )` = "capture this
part, I want it back". `.group(1)` returns what was inside the brackets.
`r"..."` is a raw string — it stops Python treating `\d` as an escape code.
**Always use `r""` for regex.**

#### `build_url(product)` — [browser/urls.py:18](browser/urls.py#L18)
```python
if product.startswith("http"):
    return product
return f"https://www.croma.com/product/p/{product}"
```
Real Croma URLs look like `/oppo-reno15-pro-mini-.../p/319985`. That long name
part is called a **slug**. Croma actually looks the product up by the number at
the end — the slug is decoration. But the URL *shape* must have a slug segment,
or you get a 404. So we insert the dummy word `product` and Croma redirects to
the correct page. **Ten characters of code that removes the need to know any
product's name in advance.**

---

### Small utilities

#### `get_text(scope, xpath, default="NA")` — [browser/page.py:25](browser/page.py#L25)
```python
try:
    text = scope.find_element(By.XPATH, xpath).text.strip()
    return text if text else default
except (NoSuchElementException, WebDriverException):
    return default
```
- **In:** where to look, what to look for, what to return if it's not there.
- **Out:** the text, or `"NA"`.
- **Why:** Selenium's `find_element` *throws an exception* when it finds nothing.
  Without this wrapper you'd need a try/except at all 20 call sites. One tiny
  helper removes all of it.

Note `scope` is a parameter, not hardcoded to `driver`. You can pass the whole
page **or** a single element ("find the h1 *inside this box*"). That flexibility
is why `scrape_emi_dialog` can search within one bank's accordion.

#### `handle_location_popup(driver, wait)` — [browser/page.py:34](browser/page.py#L34)
Croma opens a "enter your pincode" dialog that covers the page and blocks
clicks. This either types a pincode or closes the dialog.

```python
except (NoSuchElementException, TimeoutException):
    pass
```
This is the **one** place a bare `pass` is correct: the popup genuinely doesn't
appear every time, and its absence is not a problem. Silence is the right
response — but only because we thought about it, not by accident.

#### `resolve_via_search(driver, wait, product_id)` — [browser/page.py:58](browser/page.py#L58)
Plan B. If the direct URL fails, search Croma for the id and click the first
result. Returns `True`/`False` instead of raising, so the caller can just do
`if resolve_via_search(...)`.

#### `open_product_page(driver, wait, product_id, url)` — [browser/page.py:84](browser/page.py#L84)
The gatekeeper. Every scrape starts here.

```python
driver.get(url)
time.sleep(2)
handle_location_popup(driver, wait)
WebDriverWait(driver, PAGE_LOAD_TIMEOUT).until(
    EC.presence_of_element_located((By.XPATH, PRODUCT_NAME_XPATH))
)
```

That `WebDriverWait(...).until(...)` is the most important pattern in Selenium.
Read it as: **"keep checking, up to 25 seconds, until the product title exists;
continue the moment it appears."**

Compare with `time.sleep(25)`, which always burns 25 seconds even when the page
was ready in 2 — and still fails if it takes 26.

| | `time.sleep(5)` | `WebDriverWait(...).until(...)` |
|---|---|---|
| Fast page | wastes 5s | continues in 0.3s |
| Slow page | fails | keeps waiting up to the limit |
| Use it when | you have no condition to check | you know what you're waiting for |

Use `WebDriverWait` whenever you can. This project still has some `time.sleep`
calls after clicks, because Croma's animated dialogs have no clean "I'm ready"
signal — that's the honest reason, not laziness.

When everything fails it prints the **landed URL and page title**. That single
line tells you whether you got a 404, a bot-check page, or a login wall.

---

### The section scrapers

#### `scrape_emi_dialog(driver)` — [product_data/offers.py:20](src/product_data/offers.py#L20)
- **Out:** a tuple `(emi_offers, no_cost_emi_offers)`, each a list of dicts or `"NA"`.

Structure: open the dialog once → read the No-Cost-EMI tab → read the EMI tab →
close the dialog. Both tabs live in the same popup, so opening it once and
reading both is faster and less fragile than opening it twice.

```python
for bank in banks:
    try:
        ...
    except Exception:
        continue
```
**Per-item error handling.** If HDFC's row fails, ICICI's data is still kept.
Without the inner try, one bad bank would lose the whole product.
**This pattern — a try/except *inside* a loop — is what separates a scraper that
returns 90% of the data from one that returns 0%.**

The line that confuses everyone:
```python
cells = [c.text.strip() for c in bank.find_elements(By.XPATH, ".//td")]
for i in range(0, len(cells) - 3, 4):
    collected.append({
        "bank": bank_name,
        "monthly_plan": cells[i],
        "interest":     cells[i + 1],
        "discount":     cells[i + 2],
        "total_cost":   cells[i + 3],
    })
```
`find_elements` (plural) returns **one flat list of every table cell**, with no
idea where rows begin. But we know the table has 4 columns. So we walk the list
in steps of 4 and treat each group of 4 as one row:

```
cells = [ "22246 X 3mo", "1740", "0", "66,739",   "11344 X 6mo", "3065", "0", "68,064",  ... ]
          i              i+1     i+2  i+3          i             i+1     i+2   i+3
          └──────── first row ──────┘              └──────── second row ──────┘
```

Why `len(cells) - 3` and not `len(cells)`? Safety. If the page returns 10 cells
instead of a clean 12, stopping at `len(cells)` would try to read `cells[11]`
and crash with `IndexError`. `- 3` guarantees `i+3` always exists.
**If you change the number of columns, change both the `4` and the `- 3`.**

Note `.//td` with a **dot** in front. `//td` means "every `<td>` on the whole
page"; `.//td` means "every `<td>` *inside this element*". Forgetting the dot is
the single most common XPath bug — you silently scrape the whole page instead of
one box.

#### `scrape_savings(driver)` — [product_data/offers.py:114](src/product_data/offers.py#L114)
Opens the bank-offers dialog, reads every offer, and sorts them into two piles:

```python
if any(k in txt.lower() for k in INSTANT_KEYWORDS):
    instant.append(entry)
else:
    other.append(entry)
```
`any(...)` = "is at least one of these true?" `.lower()` makes it
case-insensitive so *Instant*, *INSTANT* and *instant* all match. The keyword
list lives in CONFIG so you can add words without touching this function.

```python
txt = (offer.get_attribute("textContent") or "").strip()
```
Why `get_attribute("textContent")` and not `.text`? Because `.text` returns only
what is **visible on screen**, and offers scrolled out of view return `""`.
`textContent` returns the text whether it's visible or not. The `or ""` guards
against `None`. This is a genuine Selenium gotcha worth memorising.

---

### Per-product driver

#### `blank_row(product_id)` — [product_data/product.py:18](src/product_data/product.py#L18)
Returns a dictionary with every column set to `"NA"`.

**Why this is smart:** every scrape *starts* from a complete row and fills bits
in. So even a total failure produces a row with the right shape. Your CSV never
has ragged columns, and `"NA"` clearly means "we looked and found nothing",
which is different from an empty cell meaning "we never looked".

#### `scrape_product(driver, wait, product_id, url)` — [product_data/product.py:32](src/product_data/product.py#L32)
The conductor. It doesn't scrape anything itself — it calls the specialists in
order and assembles the row, then returns it.

```python
row["product_name"] = get_text(driver, PRODUCT_NAME_XPATH)
row["mop"] = get_text(driver, "//span[@id='pdp-product-price']")
```
Note **where** these lines sit: *before* any dialog is opened. Once a modal
dialog is on screen the page source can change and elements go stale.
**Collect what you need from the clean page first.** Ordering is a real design
decision, not an accident.

The scope is deliberately one-in-one-out: only the ids listed in the Google
Sheet are scraped. Colour / RAM / storage versions are not discovered or
followed — if you want a row for one, add its id to the sheet.

---

### Saving

#### `serialize_offers(row)` — [storage/csv_writer.py:25](src/storage/csv_writer.py#L25)
A CSV cell holds text, not a Python list. `json.dumps()` converts
`[{"bank": "HDFC"}]` into the string `'[{"bank": "HDFC"}]'`.

`ensure_ascii=False` keeps `₹` as `₹` instead of mangling it into `\u20b9`.

To read it back later: `json.loads(row["emi_offers"])` gives you the list again.

#### `_read_existing_csv()` — [storage/csv_writer.py:34](src/storage/csv_writer.py#L34)
Loads yesterday's CSV so today's rows can be merged into it. Three distinct
failure cases, three different responses:
- `EmptyDataError` (file exists but empty) → `None`, just start fresh
- `ParserError` (file corrupted) → say so, rebuild it
- `PermissionError` (open in Excel) → **re-raise**, because the caller has a
  retry loop that can handle it

Choosing *not* to swallow an exception is as much a design decision as catching it.

#### `_write_csv(frame, path)` — [storage/csv_writer.py:54](src/storage/csv_writer.py#L54)
```python
tmp_path = path + ".tmp"
frame.to_csv(tmp_path, index=False)
os.replace(tmp_path, path)
```
**An atomic write.** Write to a temp file, then swap it in. `os.replace` is
atomic at the operating-system level — it either fully happens or doesn't happen
at all. So if the power cuts mid-write, you lose the *new* file, never the old
one. Without this, an interrupted write leaves a half-written, unreadable CSV.

`index=False` stops pandas adding a useless `0,1,2,...` column.

#### `save_to_csv(rows, interactive=True)` — [storage/csv_writer.py](src/storage/csv_writer.py)
The heart of "the CSV shows this run, and nothing else".

It is handed **every row scraped so far this run**, and rewrites the whole file
from them:

```python
frame = pd.DataFrame(rows).astype(str)
_write_csv(frame, OUTPUT_CSV)          # temp file, then swap
```

There is deliberately **no merge with the old file**. An earlier version read
the previous CSV back in and `concat` + `drop_duplicates`-ed today's rows on
top ("upsert"). That sounded safe, but it meant a product removed from the
sheet stayed in the CSV forever, sitting *above* the fresh rows — the file grew
a permanent tail of stale products that looked current.

Because it is a full rewrite it is still crash-safe: the file is written after
every product, so stopping at product 40 of 50 leaves exactly those 40 rows.

[`reset_output_csv()`](src/storage/csv_writer.py) deletes the previous file
before scraping starts, so a run that dies before its first save doesn't leave
yesterday's CSV looking like today's.

```python
except PermissionError:
    log("... the file is open in Excel ...")
    input("  Close the file, then press Enter to retry ...")
```
The most common real-world failure: you left the CSV open in Excel, which locks
it. It asks you to close it, retries 3 times, and if it still can't, writes
`Oppo_Products_data.recovered.csv` so **the data is never thrown away**.

`sys.stdin.isatty()` checks whether a human is actually at the keyboard. If the
script runs from Task Scheduler there's nobody to press Enter, so it sleeps and
retries instead of hanging forever. **Always ask "what if nobody is watching?"**

#### `make_driver()` — [browser/driver.py:17](browser/driver.py#L17)
Builds the Chrome window and its settings.

| Option | What it does |
|---|---|
| `--headless=new` | run with no visible window — **on by default**, see below |
| `--window-size=1920,1080` | a real desktop size; small windows change the layout and break XPaths |
| `--disable-blink-features=AutomationControlled` | hides the biggest "I am a robot" flag |
| `excludeSwitches: enable-automation` | removes the "Chrome is being controlled by automated software" bar |
| `user-agent=...` | claims to be normal Chrome |

Then:
```python
driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument",
    {"source": "Object.defineProperty(navigator,'webdriver',{get:()=>undefined})"})
```
Runs a snippet of JavaScript before every page loads. By default Selenium sets
`navigator.webdriver = true` in the browser, and bot-detection scripts check
exactly that. This sets it to `undefined`.

**About `HEADLESS`:** it is **on** — hidden Chrome is faster and doesn't steal
focus. The old `--headless` mode rendered a different DOM and got blocked,
which is what once produced a CSV where every field was `"NA"`; `--headless=new`
renders what a visible Chrome renders. Croma's bot protection can still notice,
so if a run comes back mostly `NA`, set `CROMA_HEADLESS=0` and watch the real
window to see what the page is actually being served.

Two separate `except` blocks:
- `SessionNotCreatedException` → Chrome and chromedriver versions don't match
- `WebDriverException` → Chrome isn't installed at all

Different causes, different fixes, different messages. It returns `None` rather
than raising, so `main()` can exit politely.

#### `close_driver(driver)` — [browser/driver.py:64](browser/driver.py#L64)
```python
try:
    driver.quit()
except Exception:
    pass
```
Looks pointless. It isn't. If the browser has already crashed, `quit()` itself
raises — and if that happens inside a `finally`, it would **hide the original
error**. This makes shutdown unconditionally safe.

---

### `main()` — [Oppo_main.py:98](Oppo_main.py#L98)

The whole program in one readable page:

```python
product_ids = read_product_ids()          # step 1
if not product_ids: return 1

driver = make_driver()                    # step 2
if driver is None: return 1

try:                                      # step 3
    for raw in product_ids:
        ...scrape_one(...)
except KeyboardInterrupt:
    log("Stopped by you (Ctrl+C). Saving what has been scraped so far...")
finally:
    close_driver(driver)
    if rows: save_to_csv(rows)
```

Four things to notice:

**1. `finally` always runs.** Crash, Ctrl+C, or success — the browser closes and
the data is saved. This is what stops orphan `chrome.exe` processes piling up in
Task Manager. It was proven during testing: an unrelated crash mid-run still
closed Chrome and saved 14 KB of scraped data.

**2. `KeyboardInterrupt` is caught separately.** Ctrl+C is a normal way to stop a
long job, not an error. It deserves a calm message, not a traceback.
(`KeyboardInterrupt` is not caught by `except Exception` — it's a different
branch of Python's error family. You must name it explicitly.)

**3. The `urls` dict does two jobs.**
```python
if pid in urls: continue
urls[pid] = build_url(raw)
```
Looking a key up in a dict is instant, so this is the de-duplicator: the same
id often appears twice in the sheet — once as a bare number, once as a full URL
— and this makes sure it is only opened once. It also *remembers* each id's
URL, which is what the final sweep re-uses to retry the failures.

**4. Saving after every product.**
```python
save_to_csv(rows, interactive=False)
```
The **whole** list is passed, not just the newest row, because the file is
rewritten rather than appended to. Stop at product 40 of 50 and the file holds
exactly those 40. `interactive=False` so it doesn't stop to ask questions
mid-run.

**5. The final sweep.**
```python
stragglers = [r["product_id"] for r in rows if r["product_name"] == "NA"]
```
After the main loop, every product that still has no data gets one more go —
and `position[pid]` puts the fresh row back **in its original place**, so the
CSV stays in sheet order instead of shuffling recovered products to the end.

#### The bottom of the file
```python
if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:
        log(f"\nThe script stopped unexpectedly [{type(exc).__name__}]: {exc}")
        sys.exit(1)
```
`if __name__ == "__main__":` means "only run this when the file is executed
directly, not when another file imports it." Without it, importing a function
from this file would start scraping.

The outer try is the **last line of defence** — whatever goes wrong, the user
gets a sentence, not 30 lines of traceback. `130` is the conventional exit code
for "killed by Ctrl+C".

---

## 5. The four tricky bits

Quick reference for the things that will confuse you again in six months.

| Thing | Where | The point |
|---|---|---|
| The dummy `product` slug in the URL | `build_url` | `/p/319985` alone 404s; `/product/p/319985` redirects correctly. |
| `range(0, len(cells) - 3, 4)` | `scrape_emi_dialog` | Flat cell list walked 4 at a time = one table row. `-3` prevents `IndexError`. |
| `HEADLESS = True` | CONFIG | `--headless=new` renders the same DOM as a visible Chrome. Flip to `0` to debug a blocked run. |
| Rewriting the whole file every save | `save_to_csv` | The CSV mirrors this run only — no previous run's products, and still crash-safe. |
| Retrying an empty `product_name` | `scrape_product` | An empty title means the page never rendered, so one bot-protection blip no longer becomes a permanent `NA` row. |

---

## 6. How to modify it — five recipes

### Recipe 1: add a new field (say, the star rating)

1. Open the product page in Chrome, right-click the rating → **Inspect**.
2. Find its tag and a stable attribute, e.g. `<span class="rating-value">4.3</span>`.
3. Add the key to `blank_row()` in [product_data/product.py](src/product_data/product.py):
   ```python
   "rating": "NA",
   ```
4. Add it to `CSV_COLUMNS` in [config/settings.py](config/settings.py) (controls column order).
5. Read it in `scrape_product()`, same file as step 3:
   ```python
   row["rating"] = get_text(driver, "//span[contains(@class,'rating-value')]")
   ```

Done. `get_text` already returns `"NA"` if it's missing.

Two files touched, both named after what they hold — that is the whole point of
the folder split.

### Recipe 2: scrape a different brand
Nothing in the code says "Oppo" — that comes purely from the product list.
Put Samsung ids in the sheet and run. The XPaths are Croma page-layout
selectors, not brand selectors.

### Recipe 3: write Excel instead of CSV
In `_write_csv` — [storage/csv_writer.py](src/storage/csv_writer.py):
```python
frame.to_excel(tmp_path, index=False)
```
and change `OUTPUT_CSV` in [config/settings.py](config/settings.py) to end in
`.xlsx`. Also `pip install openpyxl`.
(You'd change `_read_existing_csv` to `pd.read_excel` too — same file.)

### Recipe 4: make it faster or slower
Everything is in [config/settings.py](config/settings.py). Lower
`CROMA_PAGE_WAIT` to `2` for speed; raise it to
`5` on a slow connection. If you start seeing `NA` where data should be, your
waits are too short.

### Recipe 5: use a different Google Sheet
Don't edit the code:
```powershell
$env:CROMA_SHEET_ID = "the-long-id-from-the-url"
$env:CROMA_SHEET_GID = "0"
$env:CROMA_ID_COLUMN = "SKU"
python Oppo_main.py
```
And share that sheet with the service-account email.

---

## 7. How to find an XPath yourself

This is the skill that makes you independent.

1. Open the page in Chrome. Right-click the thing you want → **Inspect**.
   DevTools opens with that element highlighted.
2. Look at the highlighted tag. You want a **stable** attribute:
   - `id` — best, usually unique: `//span[@id='pdp-product-price']`
   - a meaningful `class` — good: `//div[contains(@class,'info-wrap')]`
   - `data-*` attributes — good, often added for testing
   - position (`div[3]/span[2]`) — **avoid**, breaks the moment the page changes
3. Write your guess, then **test it before putting it in code**. In DevTools
   press `Ctrl+F` inside the Elements panel and paste your XPath. It shows
   "1 of 1" — that's a good selector. "1 of 47" means you're too vague.
4. Only then paste it into Python.

**Rules that keep XPaths alive:**

| Do | Don't | Why |
|---|---|---|
| `contains(@class,'info-wrap')` | `@class='info-wrap typ-two active'` | classes get extra words added |
| `//span[@id='price']` | `//div/div/div[2]/span` | position breaks on any layout change |
| `.//td` inside a loop | `//td` inside a loop | without the dot you search the whole page |
| `a \| b` fallbacks | one brittle path | survives A/B tests and layout variants |

**Copy → XPath from DevTools' right-click menu gives you the *position-based*
kind. It works today and breaks next month.** Use it as a starting hint, then
rewrite it by hand around an id or class.

---

## 8. Build your own scraper from scratch

The reusable recipe. This project is just these 8 steps filled in.

### Step 0 — check before you build
- Is there an **API**? A JSON endpoint beats scraping every time. Open DevTools
  → Network tab → reload → look for requests returning JSON. Half the time the
  data you want is right there.
- Read the site's `robots.txt` and terms. Scrape at a human pace. Don't hammer.
- Can `requests` + BeautifulSoup do it? If the data is in the raw HTML
  (`Ctrl+U` → View Source → `Ctrl+F` for the price), you don't need Selenium and
  your scraper will be 50× faster. Use Selenium only when JavaScript builds the
  content or you must click things.

### Step 1 — do it by hand, once
Open the site. Click exactly what your script will click. Write the steps down:
"open URL → close popup → click EMI → click bank → read table". **That list is
your program.** Never start coding before you have it.

### Step 2 — decide your output shape first
Write down your columns before writing any scraping code. It stops you
collecting data you don't need and forgetting data you do.

### Step 3 — the skeleton
Start every project with this. Roughly 40 lines, and it already handles the
things that bite you.

```python
"""One-line description of what this scrapes."""
import os, sys, time, json
import pandas as pd
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException, TimeoutException, WebDriverException

# ---- CONFIG: every setting in one place ----
BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
OUTPUT_CSV = os.path.join(BASE_DIR, "output.csv")
URLS       = ["https://example.com/item/1"]
TIMEOUT    = 20

def get_text(scope, xpath, default="NA"):
    try:
        return scope.find_element(By.XPATH, xpath).text.strip() or default
    except (NoSuchElementException, WebDriverException):
        return default

def blank_row(item_id):
    return {"id": item_id, "name": "NA", "price": "NA"}

def scrape_one(driver, url):
    row = blank_row(url)
    driver.get(url)
    WebDriverWait(driver, TIMEOUT).until(
        EC.presence_of_element_located((By.XPATH, "//h1")))
    row["name"]  = get_text(driver, "//h1")
    row["price"] = get_text(driver, "//span[@id='price']")
    return row

def main():
    options = Options()
    options.add_argument("--window-size=1920,1080")
    try:
        driver = webdriver.Chrome(options=options)
    except WebDriverException as exc:
        print(f"Could not start Chrome - is it installed? {exc}")
        return 1

    rows = []
    try:
        for url in URLS:
            try:
                rows.append(scrape_one(driver, url))
                print(f"Done: {url}")
            except Exception as exc:            # one bad page must not kill the run
                print(f"FAILED {url} [{type(exc).__name__}]: {exc}")
                rows.append(blank_row(url))
    except KeyboardInterrupt:
        print("Stopped by user. Saving what we have...")
    finally:
        try: driver.quit()
        except Exception: pass
        if rows:
            pd.DataFrame(rows).to_csv(OUTPUT_CSV, index=False)
            print(f"Saved {len(rows)} rows to {OUTPUT_CSV}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
```

### Step 4 — get ONE page working
Hardcode a single URL. Print to the screen, don't save yet. Only when one page
is perfect should you loop.

### Step 5 — add the loop and per-item try/except
The try goes **inside** the loop. One broken item must never kill the run.

### Step 6 — save incrementally
Save after each item, or at least every 10. Long jobs get interrupted.

### Step 7 — make the failures readable
Go through your code and ask of each risky line: *what if this fails?* Then
write the message that would have saved you an hour. That is the whole
difference between a script and a tool someone else can use.

### Step 8 — test it like a stranger
Before you send it anywhere:
- rename your creds file → does it explain itself, or crash?
- turn off wifi → readable message?
- open the output in Excel and run it → does it survive?
- press Ctrl+C halfway → is the data still there?
- delete the venv, make a new one, install from `requirements.txt` → does it work?

**Every one of those five checks found a real bug in this project.**

### Traps to know about in advance

| Trap | What happens | Fix |
|---|---|---|
| `StaleElementReferenceException` | you saved an element, the page re-rendered, your reference is dead | find the element again after any click that redraws |
| `.text` returns `""` | element is off-screen | use `get_attribute("textContent")` |
| Sleeping instead of waiting | slow *and* flaky | `WebDriverWait(...).until(...)` |
| Popups blocking clicks | `ElementClickInterceptedException` | dismiss the popup first, as `handle_location_popup` does |
| `//` inside a loop | you scrape the whole page each time | use `.//` for element-relative searches |
| Unicode on Windows | crash on `₹`, `—`, `°` | wrap printing, as `log()` does |
| Headless gets blocked | every field is `NA` | run with a visible window |
| Absolute paths | works on your PC only | `os.path.join(BASE_DIR, ...)` |
| Secrets in the folder | your private key gets shared | `.gitignore` + a `.example` file |
| No `finally` | orphan `chrome.exe` eating RAM | always `try/finally` around the browser |

---

## 9. Glossary

| Term | Meaning |
|---|---|
| **DOM** | the live structure of a page as the browser holds it in memory |
| **XPath** | an address for one element in the DOM |
| **Selector** | any way of pointing at an element (XPath, CSS, id) |
| **WebDriver** | the program Selenium uses to control the browser; `driver` in code |
| **Headless** | a browser with no visible window |
| **Slug** | the human-readable words in a URL, e.g. `oppo-reno15-pro-mini` |
| **Atomic write** | write a temp file, then swap it in, so a crash can't leave half a file |
| **Service account** | a robot Google account with its own email; you share sheets with it |
| **Scope** | how much of the page a search covers (whole page vs one element) |
| **Stale element** | a saved element reference that died when the page re-rendered |
| **Atomic write** | write to a temp file then swap, so a crash can't corrupt the real file |
| **venv** | a private folder of libraries for one project |
| **Exit code** | the number a program returns: `0` fine, anything else a problem |
| **MOP** | Market Operating Price — the price shown on the page |

---

## One last thing

The scraping in this project is maybe 150 lines. The other 600 are error
handling, configuration, and saving safely.

That ratio is not a mistake. **Making it work is the easy half; making it keep
working on somebody else's computer, on a bad wifi day, when the site changed
slightly and the CSV is open in Excel — that's the job.**

Build your next project in that order: get one page working, then spend the rest
of your effort on everything that can go wrong.
