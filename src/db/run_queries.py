"""Run the named statements in sql/analysis.sql and write one CSV per query."""

from __future__ import annotations

import csv
import logging
import sys
from decimal import Decimal
from pathlib import Path

from .config import ConfigError, load_db_config
from .connection import DatabaseConnectionError, connect_with_retry
from .logging_config import configure_logging, project_root

logger = logging.getLogger(__name__)

_NAME_PREFIX = "-- name:"


def analysis_path() -> Path:
    return project_root() / "sql" / "analysis.sql"


def default_output_dir() -> Path:
    return project_root() / "data" / "processed" / "sql_results"


def parse_named_queries(sql_text: str) -> list[tuple[str, str]]:
    """Split analysis.sql on ``-- name: <slug>`` markers."""
    queries: list[tuple[str, str]] = []
    name: str | None = None
    buffer: list[str] = []
    for line in sql_text.splitlines():
        if line.startswith(_NAME_PREFIX):
            if name is not None:
                statement = _statement(buffer)
                if statement:
                    queries.append((name, statement))
            name = line[len(_NAME_PREFIX) :].strip()
            if not name:
                raise ValueError("analysis.sql has an empty query name")
            buffer = []
            continue
        buffer.append(line)
    if name is not None:
        statement = _statement(buffer)
        if statement:
            queries.append((name, statement))
    if not queries:
        raise ValueError("analysis.sql does not contain any named queries")
    return queries


def run_named_queries(conn, sql_text: str) -> list[tuple[str, list[str], list[tuple]]]:
    results = []
    with conn.cursor() as cur:
        for name, statement in parse_named_queries(sql_text):
            cur.execute(statement)
            columns = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
            results.append((name, columns, rows))
            logger.info("Query %s returned %s rows", name, len(rows))
    return results


def write_result_csv(path: Path, columns: list[str], rows: list[tuple]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            writer.writerow([_format_cell(value) for value in row])


def run_and_save(conn, output_dir: Path | None = None, sql_text: str | None = None) -> list[Path]:
    text = sql_text if sql_text is not None else analysis_path().read_text(encoding="utf-8")
    destination = output_dir or default_output_dir()
    written: list[Path] = []
    for name, columns, rows in run_named_queries(conn, text):
        path = destination / f"{name}.csv"
        write_result_csv(path, columns, rows)
        written.append(path)
    return written


def _statement(lines: list[str]) -> str:
    text = "\n".join(lines).strip()
    if text.endswith(";"):
        text = text[:-1].rstrip()
    return text


def _format_cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def main(argv: list[str] | None = None) -> int:
    del argv
    configure_logging()
    try:
        config = load_db_config()
        conn = connect_with_retry(config)
    except (ConfigError, DatabaseConnectionError) as exc:
        logger.error("%s", exc)
        print(f"error: {exc}", file=sys.stderr)
        return 1
    try:
        paths = run_and_save(conn)
    except Exception as exc:
        logger.error("Query run failed: %s", exc)
        print(f"error: query run failed: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()
    for path in paths:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
