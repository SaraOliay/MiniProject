"""PostgreSQL connections with a bounded retry for transient failures."""

from __future__ import annotations

import logging
import sys
import time
from collections.abc import Callable
from typing import Any

import psycopg2

from .config import ConfigError, DbConfig, load_db_config
from .logging_config import configure_logging

logger = logging.getLogger(__name__)

# Authentication and missing-database errors will not succeed on a retry.
_NON_TRANSIENT_SQLSTATES = frozenset(
    {
        "28P01",  # invalid_password
        "28000",  # invalid_authorization_specification
        "3D000",  # invalid_catalog_name
        "42501",  # insufficient_privilege
    }
)
_NON_TRANSIENT_TEXT = (
    "password authentication failed",
    "authentication failed",
    "does not exist",
    "no pg_hba.conf entry",
)


class DatabaseConnectionError(RuntimeError):
    """Raised when PostgreSQL cannot be reached after the allowed attempts."""


def is_transient_connection_error(exc: BaseException) -> bool:
    """Return True when another attempt might succeed."""
    if not isinstance(exc, psycopg2.OperationalError):
        return False
    sqlstate = getattr(exc, "pgcode", None)
    if sqlstate in _NON_TRANSIENT_SQLSTATES:
        return False
    text = str(exc).lower()
    if any(marker in text for marker in _NON_TRANSIENT_TEXT):
        return False
    return True


def connect_with_retry(
    config: DbConfig,
    *,
    attempts: int | None = None,
    backoff_seconds: float | None = None,
    sleep: Callable[[float], None] = time.sleep,
    connect: Callable[..., Any] | None = None,
) -> Any:
    """Open a connection, retrying transient errors with exponential backoff.

    ``attempts`` and ``backoff_seconds`` override the config so tests can force
    a short schedule. ``sleep`` and ``connect`` are injectable for the same reason.
    The password is never included in a log line or in the raised message.
    """
    total = config.connect_attempts if attempts is None else attempts
    if total < 1:
        raise ValueError("attempts must be >= 1")
    delay = config.backoff_seconds if backoff_seconds is None else backoff_seconds
    if delay < 0:
        raise ValueError("backoff_seconds must be >= 0")
    opener = psycopg2.connect if connect is None else connect

    last_error: BaseException | None = None
    for attempt in range(1, total + 1):
        try:
            conn = opener(
                host=config.host,
                port=config.port,
                dbname=config.name,
                user=config.user,
                password=config.password,
                connect_timeout=config.connect_timeout,
                application_name="traffic_violations_pipeline",
            )
        except Exception as exc:
            last_error = exc
            if not is_transient_connection_error(exc):
                logger.error(
                    "Database connection failed and will not be retried "
                    "(host=%s port=%s dbname=%s user=%s): %s",
                    config.host,
                    config.port,
                    config.name,
                    config.user,
                    exc,
                )
                raise DatabaseConnectionError(_failure_message(config, attempt, exc)) from exc

            logger.error(
                "Database connection failed (attempt %s/%s) "
                "host=%s port=%s dbname=%s user=%s: %s",
                attempt,
                total,
                config.host,
                config.port,
                config.name,
                config.user,
                exc,
            )
            if attempt == total:
                break
            sleep(delay)
            delay *= 2
            continue

        conn.autocommit = True
        try:
            with conn.cursor() as cur:
                cur.execute("SET TIME ZONE 'UTC'")
        finally:
            conn.autocommit = False
        logger.info(
            "Connected to PostgreSQL host=%s port=%s dbname=%s user=%s",
            config.host,
            config.port,
            config.name,
            config.user,
        )
        return conn

    raise DatabaseConnectionError(
        _failure_message(config, total, last_error)
    ) from last_error


def _failure_message(config: DbConfig, attempts: int, exc: BaseException | None) -> str:
    detail = str(exc) if exc is not None else "unknown error"
    return (
        "Could not connect to PostgreSQL at "
        f"{config.host}:{config.port}/{config.name} as user {config.user} "
        f"after {attempts} attempt(s). Last error: {detail}"
    )


def main(argv: list[str] | None = None) -> int:
    """Wait until the database accepts a connection. Used by the shell script."""
    del argv
    configure_logging()
    try:
        config = load_db_config()
        conn = connect_with_retry(config)
    except (ConfigError, DatabaseConnectionError) as exc:
        logger.error("%s", exc)
        print(f"error: {exc}", file=sys.stderr)
        return 1
    conn.close()
    print(
        f"database is ready at {config.host}:{config.port}/{config.name}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
