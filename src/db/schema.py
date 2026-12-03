"""Apply sql/schema.sql."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from .config import ConfigError, load_db_config
from .connection import DatabaseConnectionError, connect_with_retry
from .logging_config import configure_logging, project_root

logger = logging.getLogger(__name__)


def schema_path() -> Path:
    return project_root() / "sql" / "schema.sql"


def statements(sql_text: str) -> list[str]:
    """Split a script on semicolons that end a line. Comments are kept."""
    parts: list[str] = []
    buffer: list[str] = []
    for line in sql_text.splitlines():
        buffer.append(line)
        if line.strip().endswith(";"):
            statement = "\n".join(buffer).strip()
            if statement:
                parts.append(statement)
            buffer = []
    tail = "\n".join(buffer).strip()
    if tail:
        parts.append(tail)
    return parts


def apply_schema(conn, path: Path | None = None) -> int:
    target = path or schema_path()
    script = target.read_text(encoding="utf-8")
    parsed = statements(script)
    with conn:
        with conn.cursor() as cur:
            for statement in parsed:
                cur.execute(statement)
    logger.info("Applied %s statements from %s", len(parsed), target)
    return len(parsed)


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
        count = apply_schema(conn)
    except Exception as exc:
        logger.error("Schema apply failed: %s", exc)
        print(f"error: schema apply failed: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()
    print(f"schema applied ({count} statements)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
