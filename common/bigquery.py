"""Load a scraper's CSV into BigQuery, idempotently.

One implementation shared by all three scrapers. They cannot import each other -
each runs as its own process with its own top-level `config` and `src` packages -
so each has a thin `bigquery_upload/` shim that puts the repo root on sys.path
and re-exports what is here. The upload logic itself exists once.

The load is idempotent by design: rows are keyed on run_date, and any existing
rows carrying the dates present in the incoming file are deleted before the
append. Running the same scraper twice in a day therefore replaces that day's
rows rather than doubling them - which matters, because these scrapers are
scheduled and a retry after a partial failure is normal.

Nothing here raises on a bad upload. A scraper that has already written its CSV
has done the expensive part of its job; a BigQuery outage should be reported,
not allowed to throw away the run.
"""
import datetime as _dt
import os
from datetime import datetime
from pathlib import Path

import pandas as pd
from google.cloud import bigquery
from google.oauth2 import service_account

# Every BigQuery call is bounded. The client's default is to wait FOREVER, and
# that is not theoretical here: after the laptop slept mid-upload, oppo_web sat
# holding seven dead HTTPS sockets for eleven hours. It never raised, so nothing
# caught it - it simply stopped, taking the whole scheduled pass down with it,
# because a hang is not an exception.
#
# API_TIMEOUT covers a single HTTP request (metadata lookups, job submission).
# JOB_TIMEOUT covers waiting for a submitted job to finish, which legitimately
# takes longer. Both raise on expiry, and this module already turns any failure
# into a logged, reported False rather than a crash.
API_TIMEOUT = float(os.getenv("BQ_API_TIMEOUT_SECONDS", "60") or "60")
JOB_TIMEOUT = float(os.getenv("BQ_JOB_TIMEOUT_SECONDS", "600") or "600")


def _coerce(frame, schema, log):
    """Make the DataFrame match the schema's types and column set.

    load_table_from_dataframe maps pandas dtypes onto BigQuery types, so a
    column left as text lands as STRING even when the schema says FLOAT and the
    job fails. Coercing here keeps that failure out of the load.
    """
    frame = frame.copy()

    for field in schema:
        name, kind = field.name, field.field_type.upper()
        if name not in frame.columns:
            log(f"  column {name!r} missing from the CSV - filling with NULL")
            frame[name] = None
            continue

        column = frame[name]
        # "" and "NA" are how the scrapers spell "we looked and found nothing".
        column = column.replace({"": None, "NA": None, "not available": None})

        if kind == "DATE":
            frame[name] = pd.to_datetime(column, errors="coerce").dt.date
        elif kind in ("DATETIME", "TIMESTAMP"):
            frame[name] = pd.to_datetime(column, errors="coerce")
        elif kind in ("FLOAT", "FLOAT64", "NUMERIC"):
            frame[name] = pd.to_numeric(column, errors="coerce")
        elif kind in ("INTEGER", "INT64"):
            frame[name] = pd.to_numeric(column, errors="coerce").astype("Int64")
        elif kind in ("BOOLEAN", "BOOL"):
            frame[name] = column.map(
                lambda v: None if v is None or (isinstance(v, float) and pd.isna(v))
                else str(v).strip().lower() in ("true", "1", "yes")
            ).astype("boolean")
        else:
            # STRING. Cast element-wise rather than leaving the column as-is:
            # a numeric-looking id (Reliance article_id 494743004, Croma 325267)
            # is inferred as int64 by read_csv, and pyarrow refuses to convert an
            # int64 column into a STRING field. Ints must become real strings.
            frame[name] = column.map(
                lambda v: None if v is None or (isinstance(v, float) and pd.isna(v))
                else str(v)
            ).astype("object")

    # Drop anything the schema does not mention, and fix the column order.
    known = [field.name for field in schema]
    extra = [c for c in frame.columns if c not in known]
    if extra:
        log(f"  ignoring {len(extra)} column(s) not in the schema: {extra}")
    return frame[known]


def _date_params(dates):
    """Build a DATE-typed array parameter for the run_date filter.

    run_date is a DATE column, so an ARRAY<STRING> parameter fails outright with
    "No matching signature for operator IN UNNEST". The values arrive here as
    date objects after coercion, or as 'YYYY-MM-DD' strings from the caller's
    logging path, so normalise both to real dates.
    """
    out = []
    for value in dates:
        if isinstance(value, _dt.datetime):
            out.append(value.date())
        elif isinstance(value, _dt.date):
            out.append(value)
        else:
            out.append(_dt.date.fromisoformat(str(value)[:10]))
    return bigquery.ArrayQueryParameter("dates", "DATE", out)


def _count_existing(client, project_id, dataset_id, table_name, date_column,
                    dates, platforms, quality_column=None):
    """Rows the table already holds for these dates (and platforms).

    When quality_column is given, only rows where it is non-NULL are counted.
    That is the number worth protecting: a scraper that reaches every product
    but fails on most of them still emits a full-length file of mostly-empty
    rows, so a plain row count would call that "the same size" and happily
    replace a good day with it.
    """
    where = [f"{date_column} IN UNNEST(@dates)"]
    params = [_date_params(dates)]
    if platforms:
        where.append("platform IN UNNEST(@platforms)")
        params.append(bigquery.ArrayQueryParameter("platforms", "STRING", list(platforms)))
    if quality_column:
        where.append(f"{quality_column} IS NOT NULL")
    query = (f"SELECT COUNT(*) AS n FROM `{project_id}.{dataset_id}.{table_name}` "
             f"WHERE {' AND '.join(where)}")
    job = client.query(query, job_config=bigquery.QueryJobConfig(query_parameters=params),
                       timeout=API_TIMEOUT)
    return next(iter(job.result(timeout=JOB_TIMEOUT))).n


def _ensure_dataset(client, project_id, dataset_id, location, log):
    """Find the dataset, creating it only if it is genuinely absent.

    `location` matters and cannot be changed after creation: BigQuery refuses to
    query across regions, so a dataset accidentally created in US would be
    permanently unjoinable with the asia-south1 datasets it belongs beside.
    """
    reference = bigquery.DatasetReference(project_id, dataset_id)
    try:
        existing = client.get_dataset(reference, timeout=API_TIMEOUT)
        if location and existing.location.lower() != location.lower():
            log(f"  NOTE: {dataset_id} is in {existing.location}, but BQ_LOCATION "
                f"says {location}. Loading anyway; a dataset's region is fixed at "
                f"creation, so fix this by recreating the dataset if it matters.")
        return reference
    except Exception:
        pass

    dataset = bigquery.Dataset(reference)
    dataset.location = location
    client.create_dataset(dataset, exists_ok=True, timeout=API_TIMEOUT)
    log(f"  created dataset {dataset_id} in {location}")
    return reference


def _ensure_table(client, reference, table_name, schema, date_column, log):
    table_ref = reference.table(table_name)
    try:
        client.get_table(table_ref, timeout=API_TIMEOUT)
        return table_ref, True
    except Exception:
        table = bigquery.Table(table_ref, schema=schema)
        # Partition on the run date: every sensible query over this data filters
        # or groups by it, and partitioning keeps a daily append cheap to scan.
        if any(f.name == date_column and f.field_type.upper() == "DATE" for f in schema):
            table.time_partitioning = bigquery.TimePartitioning(
                type_=bigquery.TimePartitioningType.DAY, field=date_column
            )
        client.create_table(table, timeout=API_TIMEOUT)
        log(f"  created table {table_name} (partitioned on {date_column})")
        return table_ref, False


def _delete_dates(client, project_id, dataset_id, table_name, date_column,
                  dates, platforms, log):
    """Remove rows already carrying the dates this load is about to write.

    Scoped by platform as well as date. Each feed has its own table today, so
    the extra clause is a no-op - but nothing enforces that, and two .env files
    pointing at one table would otherwise let one feed erase another's day
    mid-flight. One clause turns that misconfiguration from silent data loss
    into a harmless overlap.

    Dates and platforms are passed as query parameters rather than interpolated.
    They are internally generated (strftime output and a config constant), so
    this is hardening rather than a live injection risk - but it is a DELETE
    against a shared production table, which is the wrong place to be relaxed.
    """
    where = [f"{date_column} IN UNNEST(@dates)"]
    params = [_date_params(dates)]
    if platforms:
        where.append("platform IN UNNEST(@platforms)")
        params.append(bigquery.ArrayQueryParameter("platforms", "STRING", list(platforms)))

    query = (f"DELETE FROM `{project_id}.{dataset_id}.{table_name}` "
             f"WHERE {' AND '.join(where)}")
    job = client.query(query, job_config=bigquery.QueryJobConfig(query_parameters=params),
                       timeout=API_TIMEOUT)
    job.result(timeout=JOB_TIMEOUT)
    removed = job.num_dml_affected_rows or 0
    scope = f" for {', '.join(platforms)}" if platforms else ""
    log(f"  replaced {removed} existing row(s) for {', '.join(dates)}{scope}")
    return removed


def upload_csv_to_bigquery(csv_path, credentials_path, project_id, dataset_id,
                           table_name, schema, date_column="run_date",
                           uploaded_dir=None, enabled=True, location="asia-south1",
                           quality_column=None, allow_shrink=False, log=print):
    """Load one CSV into BigQuery. Returns True when rows were written.

    Skips - loudly but harmlessly - when the upload is switched off, the table
    name is unset, or the CSV is missing or empty.
    """
    csv_path = Path(csv_path)

    if not enabled:
        log("BigQuery upload is off (BQ_UPLOAD_ENABLED=0) - CSV kept locally.")
        return False
    # Every destination part must be named explicitly. Skipping is safe; guessing
    # is not - _ensure_dataset creates what is absent, so a mistyped or missing
    # value would quietly manufacture a dataset and report a successful load.
    missing = [name for name, value in (("BQ_PROJECT_ID", project_id),
                                        ("BQ_DATASET_ID", dataset_id),
                                        ("BQ_TABLE_NAME", table_name)) if not value]
    if missing:
        log(f"BigQuery upload skipped: {', '.join(missing)} not set in .env.")
        return False
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        log(f"BigQuery upload skipped: {csv_path.name} is missing or empty.")
        return False

    credentials_path = Path(credentials_path)
    if not credentials_path.exists():
        log(f"BigQuery upload skipped: credentials not found at {credentials_path}")
        return False

    try:
        frame = pd.read_csv(csv_path)
    except Exception as exc:
        log(f"BigQuery upload skipped: could not read {csv_path.name} - {exc}")
        return False

    if frame.empty:
        log(f"BigQuery upload skipped: {csv_path.name} has no rows.")
        return False

    log(f"Uploading {len(frame)} row(s) -> {project_id}.{dataset_id}.{table_name}")

    try:
        credentials = service_account.Credentials.from_service_account_file(
            str(credentials_path),
            scopes=["https://www.googleapis.com/auth/cloud-platform"],
        )
        client = bigquery.Client(credentials=credentials, project=project_id,
                                 location=location)

        frame = _coerce(frame, schema, log)

        dataset_ref = _ensure_dataset(client, project_id, dataset_id, location, log)
        table_ref, existed = _ensure_table(
            client, dataset_ref, table_name, schema, date_column, log)

        # Idempotency: clear this run's dates before appending them again.
        if existed and date_column in frame.columns:
            dates = sorted({str(d) for d in frame[date_column].dropna().unique()})
            platforms = (sorted({str(p) for p in frame["platform"].dropna().unique()})
                         if "platform" in frame.columns else [])
            if dates:
                # Last line of defence against a degraded run replacing a good
                # day. Compared on data-bearing rows, not raw row count: a
                # scraper that reaches every product but fails on most of them
                # still produces a full-length file of empty rows.
                incoming = (int(frame[quality_column].notna().sum())
                            if quality_column and quality_column in frame.columns
                            else len(frame))
                stored = _count_existing(client, project_id, dataset_id, table_name,
                                         date_column, dates, platforms, quality_column)
                measure = f"row(s) with {quality_column}" if quality_column else "row(s)"
                if stored > incoming and not allow_shrink:
                    log(f"REFUSING to upload: {table_name} already holds {stored} "
                        f"{measure} for {', '.join(dates)}, but this run has only "
                        f"{incoming}. Replacing would lose {stored - incoming} - which "
                        f"is how a degraded re-run destroys a complete day.")
                    log(f"  {csv_path} was kept. Re-run the scraper, or pass "
                        f"allow_shrink=True if the drop is genuine.")
                    return False
                _delete_dates(client, project_id, dataset_id, table_name,
                              date_column, dates, platforms, log)

        job_config = bigquery.LoadJobConfig(
            schema=schema,
            write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
            schema_update_options=[
                bigquery.SchemaUpdateOption.ALLOW_FIELD_ADDITION,
                bigquery.SchemaUpdateOption.ALLOW_FIELD_RELAXATION,
            ],
        )
        client.load_table_from_dataframe(
            dataframe=frame, destination=table_ref, job_config=job_config,
            timeout=API_TIMEOUT).result(timeout=JOB_TIMEOUT)

        log(f"  uploaded {len(frame)} row(s) successfully.")
    except Exception as exc:
        # The CSV is already on disk; a failed upload must not lose the run.
        log(f"BigQuery upload FAILED [{type(exc).__name__}]: {exc}")
        log(f"  {csv_path} was kept - fix the cause and re-run to retry.")
        return False

    # Keep the CSV as the local record of the run, out of the way of next run.
    if uploaded_dir:
        try:
            uploaded_dir = Path(uploaded_dir)
            uploaded_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            archived = uploaded_dir / f"{csv_path.stem}_{stamp}{csv_path.suffix}"
            csv_path.replace(archived)
            log(f"  archived to {archived.name}")
        except Exception as exc:
            log(f"  could not archive the CSV (harmless): {exc}")

    return True
