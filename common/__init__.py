"""Code shared by all three scrapers.

The scrapers run as separate processes, each with its own top-level `config` and
`src` packages, so they cannot import one another - that name collision is why
run_all.py spawns subprocesses instead of importing. Anything genuinely common
lives here and is reached through each scraper's `bigquery_upload/` shim, which
puts this repo root on sys.path.
"""
