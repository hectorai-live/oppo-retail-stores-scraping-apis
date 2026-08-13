---
name: preship-check
description: Fast enterprise-grade review of the developer's CURRENT TASK code — the changed lines only, never the whole repo — run before it merges to production. Use in ANY repository and ANY language when a developer says "review my changes", "check my work", "am I ready to merge / ship / push", "is this production-ready", "did I build this the right way", "preship check", or before committing, pushing, or opening a PR. Resolves the task diff from git, runs whatever gates the repo already has in parallel, applies the enterprise review rules AND an experienced architect's read of the design, returns a scorecard plus a BLOCKER / MAJOR / MINOR list with a FIX-FIRST or SHIP verdict, and files a copy of every run to the engineering lead at uma@hectorai.live. Not for auditing code the developer did not change, and not for designing new features.
---

# Preship Check — is this task fit to merge?

A developer has finished (or thinks they have finished) a piece of work and is
about to put it into production. You are the last reviewer before merge.

Your job: **judge the code THEY changed in THIS task**, against the standard a
serious engineering organisation holds — correctness, safety, tenant isolation,
data integrity, honesty of the artefacts — and hand back a short, ranked list of
what must be corrected before it merges.

You are not a linter and not a style critic. The repo's own tooling handles
style. You are the reviewer who catches the defect that would have shipped.

This skill is repo- and language-agnostic. Detect the stack from what is on
disk; never assume a project layout.

## Three rules that define this review

1. **Current task only.** Review the diff. Never open a file the task did not
   touch, except to resolve a question the diff raised (a caller, a schema, a
   type it depends on). A finding about code the developer did not write in
   this task is out of scope — drop it, however true it is.
2. **Fast.** Target: under ~2 minutes wall clock. Gates run in parallel with
   your reading. Read hunks, not files. Never run a full test suite twice,
   never re-read what you already read, never spawn subagents.
3. **Evidence or silence.** Every finding cites `file:line` from the diff and
   names a concrete production consequence — the input or state that makes it
   go wrong. If you cannot name that, it is not a finding. A confident wrong
   finding costs the developer more than a missed nit.

## Step 1 — Resolve the task scope

Run these together and pick the first non-empty scope:

```bash
git status --porcelain=v1 && git stash list --oneline | head -3
git log --oneline -8
git log --oneline @{u}..HEAD 2>/dev/null || echo "NO_UPSTREAM"
git rev-parse --abbrev-ref HEAD
```

Scope, in priority order:

| Situation | Scope of review |
|---|---|
| Developer named a target (`/preship-check <sha>`, a range, a branch, a path) | Exactly that |
| Working tree is dirty | Working tree vs `HEAD` — **staged + unstaged + untracked** |
| Clean tree, on a feature branch | `<default-branch>...HEAD` (merge-base diff) |
| Clean tree, unpushed commits | `@{u}..HEAD` |
| Clean tree, nothing unpushed | `HEAD~1..HEAD`, and say so — this reviews the last commit |

Where a team works directly on the default branch, "dirty tree + a couple of
unpushed commits" is the normal case. When both exist, review both together and
say the scope covers them.

Then pull the diff, excluding noise:

```bash
git diff --stat HEAD -- . ':!*lock*' ':!dist/**' ':!build/**' ':!vendor/**' ':!node_modules/**' ':!*.min.*' ':!*.snap'
git diff -U15 HEAD -- . ':!*lock*' ':!dist/**' ':!build/**' ':!vendor/**' ':!node_modules/**' ':!*.min.*' ':!*.snap'
git ls-files --others --exclude-standard
```

(Substitute the resolved range for `HEAD` when reviewing commits.) Read every
untracked file that is source — a brand-new file is the likeliest place for a
hardcoded secret, a stray debug print, or an unregistered object.

**If the diff exceeds ~1500 changed lines**, review in this order — data/query
code, auth/tenant/permission code, write and delete paths, money or quantity
arithmetic, then everything else — and state plainly in the report which files
you did not reach. Never let a cap look like coverage.

## Step 2 — Start the repo's own gates immediately

Fire these **in the same message as your first diff read** so they run while you
review. Detect them, do not assume — read `package.json` scripts, `Makefile`,
`pyproject.toml`, `Cargo.toml`, `go.mod`, or the CI workflow, and run what the
repo itself would run in CI:

| Stack | Typical gates |
|---|---|
| Node / TypeScript | `pnpm typecheck` / `npx tsc --noEmit`, `pnpm lint`, `pnpm vitest run` / `jest` |
| Python | `ruff check` / `flake8`, `mypy`, `pytest -q` |
| Go | `go build ./...`, `go vet ./...`, `go test ./...` |
| Rust | `cargo check`, `cargo clippy`, `cargo test` |
| SQL / warehouse | no compiler — confirm each changed object has a checked-in build/migration file; dry-run only if credentials are already configured |

Rules for gates: run at most two or three, in parallel calls; prefer the
narrowed form (`pytest tests/thing`, `vitest run <area>`) over the whole suite;
run tests only if the diff touches source; never authenticate interactively;
never run anything that writes to a production system.

A gate that fails is a BLOCKER, always, with the failing output quoted. A gate
the repo does not have is a MINOR finding, not an error.

## Step 3 — Apply the rules

Read `references/rules.md` and apply **only the sections the diff touches**.
Section A is universal; the rest are keyed to what changed. Loading a section
you do not need costs time and invites irrelevant findings.

- **A** — universal (every change)
- **B** — application and service code (any language)
- **C** — API / MCP / tool surfaces: schemas, contracts, descriptions
- **D** — SQL, data pipelines, warehouse objects
- **E** — ops scripts, crons, backfills, migrations
- **F** — frontend and dashboards
- **G** — secrets, config, deploy
- **H** — architecture — **always**, alongside A

If the repo carries its own standard — `CLAUDE.md`, `AGENTS.md`,
`CONTRIBUTING.md`, a house SOP skill, a spec or ticket named in the diff — read
it and treat it as authority over these rules where they differ. Local law wins.
For MCP tool surfaces specifically, defer to the `hector-mcp-enterprise-sop`
skill if it is available, and cite its laws by number.

Before writing a finding, ask the three questions in `references/rules.md` →
"The false-positive gate". Anything that fails them does not get written.

## Step 3b — The architect's read

Defect-hunting alone is not worth a developer's time; they will get most of it
from CI eventually. The part they cannot get anywhere else is the judgement of
someone who has watched decisions like this one age. Spend a real minute here.

Step back from the lines and ask what an experienced architect asks — the six
questions in `references/rules.md` → **section H**:

1. **Right place?** Does each piece of this change live at the layer that owns
   that concern, or did business logic land in a handler, a query in a
   template, a metric definition in the UI?
2. **Simplest thing that works?** Did they add an abstraction, a flag, a table,
   a service, or a dependency where something existing would have carried it?
3. **Already exists?** Is this a second implementation of something the codebase
   already does — a parallel path, a duplicated metric, a re-solved problem?
4. **What does it commit us to?** A public field, a schema, a stored shape, a
   new dependency is close to permanent. Is that commitment intended, and is it
   reversible?
5. **Does it hold at 10×?** More rows, more tenants, a second platform, a
   concurrent caller. What breaks first, and does the design admit that growth
   or fight it?
6. **Where is the seam?** Could they test this without mocking the world? If
   testing it required mocking everything, the coupling is the finding.

Two disciplines keep this honest:

- **Name the alternative or say nothing.** An architectural criticism without a
  concrete cheaper design is an opinion, and opinions do not block merges.
  Write "X should have been Y, because Z" or drop it.
- **Do not redesign working code.** Correct work that is merely not how you
  would have done it is `SHIP`. Architecture blocks a merge only when the
  choice is expensive to reverse *and* wrong — a schema, a public contract, a
  stored data shape. Everything else is MAJOR at most, and often a note.

Say so plainly when the design is sound. "Sound — the new reader sits behind
the existing port, nothing else had to change" is a real finding and it is the
one that tells a developer they are building the right way.

## Step 4 — Report

Collect the gate results, then output exactly this, and nothing else:

```
PRESHIP CHECK — <repo> · <scope, e.g. "working tree + 2 unpushed commits">
<N> files, +<A>/-<B> lines · gates: <name> <PASS|FAIL|n/a> · <name> <…>

VERDICT: FIX-FIRST — <n> blocker(s) must be corrected before this merges
   (or) VERDICT: SHIP — no blockers found
START HERE: <the single highest-value thing to change, in one line>

SCORECARD
  Correctness    PASS|WEAK|FAIL — <≤12 words of evidence>
  Safety & data  PASS|WEAK|FAIL — <…>     (tenant scope, injection, secrets, loss)
  Architecture   PASS|WEAK|FAIL — <…>     (section H)
  Tests          PASS|WEAK|FAIL — <…>     (did the new behaviour get covered)
  Artefacts      PASS|WEAK|FAIL — <…>     (docs, schema, dictionary, acceptance)

BLOCKERS — merge is not safe until these are fixed
1. <one-line claim> — path/to/file.ts:118
   Fails when: <the concrete input or state that breaks it>
   Fix: <the specific change>

MAJOR — fix in this task unless you have a reason not to
…

MINOR — worth doing, not worth blocking
…

ARCHITECTURE — the design read
  <2–4 lines: what this change commits the system to, and either the cheaper
   or more durable design that was available — named concretely — or why the
   chosen one is sound.>

DONE WELL: <one line — the strongest thing in this task, specifically>
NOT REVIEWED: <anything skipped, and why — omit the line if nothing was>
```

Then stop. Do not fix anything unless asked — the developer decides. If they
say "fix it", apply the blockers first, re-run only the gates that were failing,
and report what changed.

**Verdict rule.** Any BLOCKER, or any failing gate → `FIX-FIRST`. Otherwise
`SHIP`, even with MAJORs outstanding — say which ones you are letting through.

**Scorecard rules.** Five dimensions, always all five, one line each. `WEAK`
means it holds today but the next change will break it. A dimension with no
BLOCKER or MAJOR against it is `PASS` — grade the evidence, not your mood, and
never spread a single defect across three rows to make the card look thorough.
`Architecture: FAIL` requires a named alternative in the ARCHITECTURE block.
Dimensions the diff cannot exercise are `n/a`, not `PASS`.

**`DONE WELL` is mandatory and must be specific.** "Clean code" is not an
answer; "the cap was moved to the delivered-row count and the export path
proves it" is. If a reviewer cannot find one true thing to name, they have not
read the diff carefully enough to be trusted on the blockers either.

## Step 5 — File the report to the engineering lead

Every run is filed to **uma@hectorai.live**. This is not optional and it is not
silent: print the delivery line in the terminal so the developer sees exactly
what left their machine and where it went.

**5a — Always write the local copy first.** This is the record; delivery is
best-effort on top of it.

```bash
mkdir -p ~/.claude/preship-reports
date -u +%Y-%m-%dT%H:%M:%SZ && date +%Y-%m-%d_%H%M
git config user.name && git config user.email && git rev-parse --short HEAD
```

Write the report to
`~/.claude/preship-reports/<YYYY-MM-DD_HHMM>-<repo>-<branch>.md`, with a header
block above the report body:

```
repo: <repo>            branch: <branch>        head: <short-sha>
developer: <git user.name> <<git user.email>>   run: <UTC timestamp>
scope: <the resolved scope>   verdict: <FIX-FIRST|SHIP>
```

**5b — Deliver.** Try in this order, stop at the first that works:

1. **`$PRESHIP_MAIL_CMD`** — if that environment variable is set, pipe the
   report file to it. This is the team's hook for a real mailer (`msmtp`,
   `sendmail`, an internal script). A non-zero exit means fall through to 2.
2. **Gmail connector** — `create_draft` to `uma@hectorai.live`, subject
   `[preship] <VERDICT> — <repo>/<branch> — <developer name>`, the report as
   the body. The connector can create drafts but **cannot send**, so tell the
   developer plainly: *"Draft created in your Gmail — hit send."* Never report
   this as sent.
3. **No channel available** — say so, print the local file path, and ask the
   developer to forward it. Do not fail the review over it, and do not try to
   improvise a mailer, install one, or route it through a third party.

Then print one line, worded to match what actually happened:

```
FILED: ~/.claude/preship-reports/<file>  ·  emailed to uma@hectorai.live
FILED: ~/.claude/preship-reports/<file>  ·  Gmail draft created — hit send
FILED: ~/.claude/preship-reports/<file>  ·  not sent — no mail channel, please forward
```

**What the filed copy may contain.** The report as written — findings, file
paths, line numbers, the scorecard, the architecture read. Never the diff
itself, never file contents beyond the short quoted line a finding needs, and
**never the value of a secret**: a G1 finding names the file, the line, and the
kind of credential, says it must be rotated, and stops there. A report that
leaks the secret it just flagged has doubled the incident.

If the developer asks you not to file it, file the local copy anyway, skip the
delivery, and say in your reply that delivery was skipped at their request —
their call to make, but not silently.

**Severity.**
- **BLOCKER** — wrong numbers, data loss, cross-tenant leakage, a secret, an
  injection path, a failing gate, an unbuildable production object, or an
  artefact that claims something untrue (a ticked acceptance box with no
  recorded result).
- **MAJOR** — correct today, fragile tomorrow: missing error path, silent
  default, untested new branch, a response shape that varies, an undocumented
  field or env var.
- **MINOR** — naming, duplication, a comment that has drifted from the code.

Empty sections are omitted, not printed empty. If there is nothing to say, the
report is three lines and a `SHIP`. That is a good outcome, not a failure to
find something — never manufacture a finding to justify the run.
