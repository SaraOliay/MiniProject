"""Idempotent load of a clean violations CSV and an optional rejected CSV."""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from psycopg2.extras import execute_values

from .config import ConfigError, load_db_config
from .connection import DatabaseConnectionError, connect_with_retry
from .csv_io import read_clean_csv, read_rejected_csv
from .logging_config import configure_logging

logger = logging.getLogger(__name__)

_ERROR_LIMIT = 4000


@dataclass(frozen=True)
class LoadResult:
    run_id: int
    rows_read: int
    rows_valid: int
    rows_rejected: int
    rows_inserted: int
    rows_already_present: int
    rejected_inserted: int


def load_csvs(
    conn,
    input_path: Path,
    rejected_path: Path | None = None,
) -> LoadResult:
    """Load both files in one transaction and record the run.

    A violation_id that is already stored is left unchanged
    (``ON CONFLICT (violation_id) DO NOTHING``). Loading the same clean file
    again therefore inserts zero rows.
    """
    started = datetime.now(timezone.utc)
    run_id = _start_run(conn, started, str(input_path))
    try:
        clean_rows = read_clean_csv(input_path)
        rejected_rows = read_rejected_csv(rejected_path) if rejected_path else []
        with conn:
            with conn.cursor() as cur:
                inserted = _insert_violations(cur, [row.as_tuple() for row in clean_rows])
                rejected_inserted = _insert_rejected(
                    cur, [row.as_tuple() for row in rejected_rows]
                )
                finished = datetime.now(timezone.utc)
                rows_read = len(clean_rows)
                rows_rejected = len(rejected_rows)
                already_present = rows_read - inserted
                cur.execute(
                    """
                    UPDATE pipeline_runs
                    SET finished_at = %s,
                        rows_read = %s,
                        rows_valid = %s,
                        rows_rejected = %s,
                        rows_inserted = %s,
                        rows_already_present = %s,
                        status = 'success',
                        error_message = NULL
                    WHERE run_id = %s
                    """,
                    (
                        finished,
                        rows_read,
                        rows_read,
                        rows_rejected,
                        inserted,
                        already_present,
                        run_id,
                    ),
                )
        result = LoadResult(
            run_id=run_id,
            rows_read=rows_read,
            rows_valid=rows_read,
            rows_rejected=rows_rejected,
            rows_inserted=inserted,
            rows_already_present=already_present,
            rejected_inserted=rejected_inserted,
        )
        logger.info(
            "Load success run_id=%s rows_read=%s rows_valid=%s rows_rejected=%s "
            "rows_inserted=%s rows_already_present=%s rejected_inserted=%s",
            result.run_id,
            result.rows_read,
            result.rows_valid,
            result.rows_rejected,
            result.rows_inserted,
            result.rows_already_present,
            result.rejected_inserted,
        )
        return result
    except Exception as exc:
        _mark_failed(conn, run_id, exc)
        logger.error("Load failed for %s: %s", input_path, exc)
        raise


def _start_run(conn, started: datetime, input_path: str) -> int:
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pipeline_runs (started_at, input_path, status)
                VALUES (%s, %s, 'running')
                RETURNING run_id
                """,
                (started, input_path),
            )
            run_id = cur.fetchone()[0]
    return int(run_id)


def _mark_failed(conn, run_id: int, exc: BaseException) -> None:
    message = str(exc).strip() or exc.__class__.__name__
    if len(message) > _ERROR_LIMIT:
        message = message[:_ERROR_LIMIT]
    try:
        conn.rollback()
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE pipeline_runs
                    SET finished_at = %s,
                        status = 'failed',
                        error_message = %s
                    WHERE run_id = %s
                    """,
                    (datetime.now(timezone.utc), message, run_id),
                )
    except Exception:
        logger.exception("Could not record the failed pipeline run %s", run_id)


def _insert_violations(cur, rows: list[tuple]) -> int:
    if not rows:
        return 0
    inserted = execute_values(
        cur,
        """
        INSERT INTO violations (
            violation_id,
            violation_date,
            city,
            district,
            vehicle_type,
            violation_type,
            fine_amount,
            is_repeat_offender,
            latitude,
            longitude
        ) VALUES %s
        ON CONFLICT (violation_id) DO NOTHING
        RETURNING violation_id
        """,
        rows,
        fetch=True,
    )
    return len(inserted)


def _insert_rejected(cur, rows: list[tuple]) -> int:
    if not rows:
        return 0
    unique_rows: list[tuple] = []
    seen: set[str] = set()
    for row in rows:
        fingerprint = row[-1]
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        unique_rows.append(row)
    inserted = execute_values(
        cur,
        """
        INSERT INTO rejected_records (
            violation_id,
            violation_date,
            city,
            district,
            vehicle_type,
            violation_type,
            fine_amount,
            is_repeat_offender,
            latitude,
            longitude,
            reject_reason,
            rejected_at,
            row_fingerprint
        ) VALUES %s
        ON CONFLICT (row_fingerprint) DO NOTHING
        RETURNING rejected_id
        """,
        unique_rows,
        fetch=True,
    )
    return len(inserted)


def _existing_file(path: Path, label: str) -> Path | None:
    if path.is_file():
        return path
    logger.error("%s file not found: %s", label, path)
    print(f"error: {label} file not found: {path}", file=sys.stderr)
    return None


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    parser = argparse.ArgumentParser(
        description="Load a clean violations CSV into PostgreSQL."
    )
    parser.add_argument("--input", required=True, help="Path to the clean CSV")
    parser.add_argument(
        "--rejected",
        help="Optional path to rejected_records.csv (raw columns, reject_reason, rejected_at)",
    )
    args = parser.parse_args(argv)

    input_path = Path(args.input)
    if _existing_file(input_path, "input") is None:
        return 2
    rejected_path = None
    if args.rejected:
        rejected_path = Path(args.rejected)
        if _existing_file(rejected_path, "rejected") is None:
            return 2

    try:
        config = load_db_config()
        conn = connect_with_retry(config)
    except (ConfigError, DatabaseConnectionError) as exc:
        logger.error("%s", exc)
        print(f"error: {exc}", file=sys.stderr)
        return 1

    try:
        result = load_csvs(conn, input_path, rejected_path)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()

    print(
        "rows_read={rows_read} rows_valid={rows_valid} rows_rejected={rows_rejected} "
        "rows_inserted={rows_inserted} rows_already_present={rows_already_present} "
        "rejected_inserted={rejected_inserted}".format(
            rows_read=result.rows_read,
            rows_valid=result.rows_valid,
            rows_rejected=result.rows_rejected,
            rows_inserted=result.rows_inserted,
            rows_already_present=result.rows_already_present,
            rejected_inserted=result.rejected_inserted,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
