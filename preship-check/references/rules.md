# Preship rules

Every rule is a *check on changed lines*, with the production consequence that
earned it. Where an incident is named, that incident really happened — cite it
in the finding, it is what makes a developer act.

Load section A always. Load the others only if the diff touches that file type.

---

## The false-positive gate

Before you write any finding, all three must be true:

1. **It is in the diff.** The defect lives on a line this task added or changed.
   Pre-existing code the task merely sits next to is out of scope.
2. **You can name the trigger.** A specific input, row, tenant, date, or state
   that makes it produce a wrong result, leak, crash, or corrupt. "This could be
   cleaner" is not a trigger. If the trigger is hypothetical to the point that
   you cannot describe it in one clause, drop the finding.
3. **The fix is smaller than the finding.** If you cannot say what to change in
   a sentence, you are describing a design disagreement, not a defect — put it
   in MINOR as a question, or leave it out.

Do not report: formatting, import order, naming preferences, "add a comment",
"consider extracting", or anything the repo's linter already enforces.

---

## A — Universal (every change)

**A1 · Numbers that no longer reconcile.** Any change to aggregation, rounding,
filtering, or a cap: does the summary still equal the sum of the rows? Does the
row counter count the rows actually delivered?
*Incident:* a 3-row grouped answer exported to a file because the cap compared
SCANNED rows, not DELIVERED rows. Caps, thresholds and completeness flags
compare the post-aggregation count (`rows_grouped`), never `rows_matched`.

**A2 · Rounding before aggregation.** A quantity rounded at a grain that is
about to be summed changes the total. Round at presentation, once, at the final
grain — never in an intermediate CTE, subquery, or per-row map that a later
`SUM`/`GROUP BY` consumes.

**A3 · Silent defaults.** When input is ambiguous or missing and more than one
answer is reachable, the code must refuse and say what it needed — not pick one.
*Incident:* two brands reachable, none named; answered for one, no warning.

**A4 · Meaning hidden inside a value.** `n_cities = 0` meaning "national" rather
than zero. A sentinel number, a magic string, or an empty array standing in for
a state is a defect: the state gets its own explicit field.

**A5 · A shape that varies.** A field that is an array is an array always, even
for one element; an object never becomes `null` on the empty case. Conditional
response shapes break every consumer that did not hit that condition in testing.

**A6 · The artefact tells the truth.** A ticked checkbox, a "✅ verified", a
"tested" note, or a doc claiming behaviour, with no recorded actual output
behind it, is a BLOCKER. Acceptance means the real response is written down.
*Incident:* `start_ts` was specified, dropped in the build, and found in
production seven weeks later, behind a ticked box.

**A7 · Timezone and boundaries.** This business runs in IST. A date computed in
UTC, a `new Date()` on the server, or a day boundary that shifts by 5h30m,
silently reassigns yesterday's numbers. Also: event date vs report date are
different clocks — a change must not blur them.

**A8 · The new branch has no test.** New conditional behaviour, a new error
path, a new coded value: at least one test exercising it, in this task. Not a
coverage target — one test on the branch that the diff introduced.

**A9 · Debug residue.** `console.log`, `print`, a commented-out block left "just
in case", a `TODO` with no ticket, a hardcoded date/id/brand used while testing,
a temporarily loosened guard. Search the diff for these explicitly.

**A10 · Backward compatibility.** A renamed or removed field, a narrowed enum, a
changed default: name every existing caller in the diff's blast radius, or the
change is a BLOCKER until they are named.

---

## B — Application and service code (any language)

Examples below are TypeScript because that is this org's main stack; every rule
applies unchanged to Python, Go, Rust, or Java — read the idiom across.


**B1 · Tenant scoping.** Every query path reaching data must carry the tenant /
brand / profile scope, taken from the authenticated context — never from a
user-supplied parameter that the caller could set freely. A new endpoint, TVF
call, or query builder branch that skips it leaks across customers. BLOCKER.

**B2 · User input into SQL.** Anything user-supplied that reaches SQL goes
through a query parameter **and** a registry/field-dictionary lookup for
identifiers. String interpolation into SQL is a BLOCKER regardless of how
"internal" the caller is. `having`, `order_by`, and field selectors are the
usual offenders.

**B3 · Errors that lose their cause.** `catch {}`, `catch (e) { return null }`,
or a rethrow that drops the original. An error must either be handled
meaningfully or propagate with its cause and enough context to locate it.

**B4 · Logging.** No PII, no tokens, no full auth headers, no whole request
bodies. Log identifiers, not payloads. Structured (`pino`), not `console`.

**B5 · Boundary validation.** New external input (HTTP body, MCP tool arg, env
var, third-party response) is validated at the boundary — `zod` where the repo
already uses it. A field trusted from a vendor response is untrusted input.

**B6 · Escape hatches from the type system.** A new `any`, `as unknown as`, `!`,
`# type: ignore`, `interface{}`, or `unwrap()` around external data defeats the
only check standing between a shape change and production. Each one in the diff
needs a reason or a narrowing.

**B7 · Identity keys on grouping.** A display name never groups alone — the id
travels with it (`withIdentityKeys()`). Before pairing a name with an id, verify
the id is not FINER than the name, or every rollup built on it fragments.

**B8 · Async correctness.** A floating promise, an `await` inside a loop over a
large collection, a missing timeout on an outbound call, a retry with no cap or
no backoff.

---

## C — Contract surfaces (APIs, MCP tools, schemas, public descriptions)

Anything another team, another service, or an agent consumes. For MCP tool
surfaces the authority is the **`hector-mcp-enterprise-sop`** skill where it is
available — check against its ten laws and cite them by number. The recurring
blockers, which generalise to any published contract:

**C1 · The description is the product.** Anything the description does not say,
the agent guesses; a wrong guess in production is the developer's defect. New
parameter or behaviour → the description, title and dictionary move with it.

**C2 · No invented meanings.** A coded value whose meaning is not evidenced
ships `meaning: null` + `needs_product_input: true`. An invented meaning looks
authoritative and is worse than a missing one.
*Incident:* `ON_HOLD` = daily budget exhausted mid-day, **still serving, still
billing**. Read as "paused", it left ₹16.5L burning.

**C3 · Tool multiplication.** A new verb on an existing subject joins the
`action` enum on the existing tool. A new tool per verb is a BLOCKER — tool
count is a hard budget.

**C4 · Field dictionary coverage.** Every new field: a description of ≤15 words,
keyed by field NAME in the shared dictionary; every fixed-value-set field
carries complete `values[]` with `origin` and, if derived, `rule`. Every
dictionary field must appear in at least one response.

**C5 · Legend discipline.** `response_meta.legend` returns meanings for coded
values **present in this response, for selected fields only** — never the full
value set, never an unselected field, never restated in the description.

**C6 · Row caps and export.** The founder-default caps (5 / 50 / Excel) apply to
delivered rows, and the counters must be consistent in **both** a preview and an
export response.

**C7 · Verbatim strings.** Strings marked verbatim in a spec are compared
character-for-character. A reword is a BLOCKER even if it reads better.

**C8 · No roadmap language.** "Coming soon", "will support", "currently limited"
in a tool description. The surface describes what it does today.

---

## D — SQL, data pipelines, warehouse objects

**D1 · Never hand-edit production.** Every changed database or warehouse object
must have a checked-in build or migration file that reproduces it (in this org:
a numbered file under the dataset's documented `build/` path). An object edited
in a console with no build file is a BLOCKER — six such objects were already
found in production here.

**D2 · Fan-out on join.** A join to a table that is not unique on the join key
multiplies rows and silently inflates every downstream `SUM`. Prove uniqueness
or de-duplicate before joining.
*Incident:* the nightly market-data ingest needed merchant-level dedup; without
it, quantities double-counted.

**D3 · Grain.** State the grain of every new CTE and confirm the final `SELECT`
matches it. A `GROUP BY` that drops a key present in the source, or an added
column that is finer than the existing key, changes the meaning of every metric.

**D4 · Partition and cost.** A new query over a partitioned table filters on the
partition column. A `SELECT *` over a wide table, a cross join, or an unbounded
scan in a nightly job is a MAJOR at minimum.

**D5 · Idempotency.** A backfill, `MERGE`, or nightly rebuild must be safe to
run twice. `INSERT` without a delete/merge guard duplicates on re-run.

**D6 · Derived tables are derived.** Never `INSERT` into a table the pipeline
derives (`client_brand` is the standing example) — fix the source and re-run the
step that builds it.

**D7 · Nulls in arithmetic and filters.** `NULL` in a `SUM` is skipped but
`NULL` in a `WHERE` drops the row and in a `!=` filter drops it silently.
Division without a zero/null guard. `SAFE_DIVIDE` or an explicit guard.

**D8 · Job ordering.** A new object that another job reads: is it built before
its reader runs? A nightly job silently clobbering a weekly enrichment has
happened here before.

---

## E — Ops scripts, crons, backfills

**E1 · Blast radius stated.** A script that writes or deletes says, at the top,
what it touches and how to reverse it. A destructive script with no dry-run mode
is a BLOCKER.

**E2 · Failure is visible.** `set -euo pipefail` in bash; a cron whose failure
goes nowhere is an outage nobody sees. Exit codes must reflect reality.

**E3 · No credentials in the script.** Read from env or the box's configured
credential; never inline. A script that assumes an interactive auth prompt will
hang forever under cron.

**E4 · Re-runnable.** Same rule as D5 — a backfill will be run twice, by
someone, at 2am.

---

## F — Dashboards and frontend

**F1 · The number matches the source.** A metric rendered in HTML/JS must be
computed the same way as the warehouse defines it — no second definition of
ROAS, OSA, or share drifting in a template.

**F2 · Empty, loading, and error states.** A new panel that renders only the
happy path shows a blank box in production and nobody knows whether it is broken
or genuinely zero. Zero and unknown must look different.

**F3 · No injection into the DOM.** User- or API-supplied strings through
`innerHTML` / `dangerouslySetInnerHTML` without escaping.

**F4 · Build files and live files agree.** If the repo keeps both a source and a
deployed copy, a change to one without the other ships nothing (or ships twice).

---

## G — Secrets, config, deploy

**G1 · Nothing secret in the diff.** API keys, tokens, service-account JSON,
`.pem`, connection strings, a real customer identifier in a fixture. Scan the
diff explicitly, including untracked new files. BLOCKER, and say it must be
rotated, not just removed — history keeps it.

**G2 · New env var is documented.** Added to `.env.example` and named in the
deploy note. Production `.env` files live only on the box and deploys do not
touch them — an undocumented var means the service starts and fails at runtime.

**G3 · Config has a safe default.** A new flag defaults to current behaviour.
Fail closed on anything touching auth, scope, or a write path.

**G4 · Deploy is reversible.** A schema change, a renamed object, or a dropped
column needs the rollback stated. If rollback is impossible, that must be an
explicit, stated decision — not a discovery made during the incident.

---

## H — Architecture (apply to every change)

The question is not "is this code correct" — sections A–G cover that. It is:
**did an experienced engineer's judgement go into the shape of this solution,
or did the first thing that worked get shipped?**

Answer the six, in this order. Most tasks produce one or two findings here at
most; that is the correct yield. A task that produces six is a task that should
have been designed before it was written — say that in one sentence rather than
filing six findings.

**H1 · Right place.** Every piece of the change sits at the layer that owns its
concern. Business rules in a request handler, a SQL string in a template, a
metric redefined in the frontend, a vendor's data model leaking into the domain,
a utility that reaches back into the module that called it — each one is
correct today and a rewrite later. Ask: if this rule changes, how many files
open? If the answer is "one, and it is the obvious one", the placement is right.

**H2 · Simplest thing that works.** New abstraction, new config flag, new table,
new service, new dependency: each must earn its place against the existing thing
that could have carried it. Two implementations of a behaviour selected by a
boolean is usually one type with two cases. A generic solution to one concrete
problem is speculation — the cost is paid now and the benefit is hypothetical.
Equally: hardcoding what is *known* to vary next sprint is the same error
inverted. Judge against what is actually on the roadmap, not what might be.

**H3 · Already exists.** The highest-yield architectural finding in any codebase
is a second implementation of something already there — a parallel query path, a
duplicated metric definition, a re-solved date helper, a copy of a module with
three lines changed. Before accepting a new helper, class, or table, look for
the existing one. Two definitions of one truth will drift, and the drift is
found by a customer.

**H4 · What it commits us to.** Rank the change's parts by cost of reversal:
stored data shape and published contracts are close to permanent; internal
module boundaries are cheap; a function body is free. Effort in review belongs
where reversal is expensive. A field added to a public response can never be
quietly removed. A column added to a table outlives the feature that needed it.
Where the commitment is expensive, the diff should show it was a decision — a
note, a ticket, a comment — not an accident.

**H5 · Holds at 10×.** More rows, more tenants, a second platform or client, a
concurrent caller, a retry storm. Look for: a query per row in a loop, an
unbounded result loaded into memory, an in-process cache that becomes wrong with
two instances, a "one brand" assumption baked into a key, a sequential loop over
something that will be a thousand. Name what breaks first. Not every change
needs to scale — but the developer should know which limit they just set.

**H6 · Where the seam is.** If testing this required mocking the world, the
coupling is the defect and the test is the symptom. Good structure shows up as a
test that needs no network, no clock, and no database. Conversely: new logic
with no seam to test it at all — buried in a handler, a cron body, a template —
will never be covered, and its next bug will be found in production.

**H7 · Consistency with the codebase.** A change that solves the problem in a
way the repo does not otherwise use imposes a second pattern on everyone who
reads it next. Matching the surrounding idiom beats a marginally better idea.
Where the developer *deliberately* broke the pattern for a good reason, that
reason belongs in the code, not in their head. (This cuts both ways: do not
demand consistency with a pattern the repo is actively migrating away from.)

### Grading architecture

- `PASS` — placement, reuse and commitments are right; a reader six months from
  now will find the change where they expect it.
- `WEAK` — it works, but a named future change is now more expensive than it
  needed to be. State that change.
- `FAIL` — an expensive-to-reverse decision made wrongly, or a duplicated source
  of truth. Requires a concrete named alternative, or downgrade it to `WEAK`.

Never grade `FAIL` on taste. "I would have used a different pattern" is not a
finding; "this is the second definition of ROAS and they already disagree for
zero-spend rows" is.
