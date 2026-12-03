"""Unit tests for bounded connection retry. The database is not contacted."""

import logging

import psycopg2
import pytest

from src.db.config import load_db_config
from src.db.connection import DatabaseConnectionError, connect_with_retry


def _config():
    return load_db_config(
        {
            "DB_HOST": "db",
            "DB_PORT": "5432",
            "DB_NAME": "traffic_violations",
            "DB_USER": "pipeline",
            "DB_PASSWORD": "super-secret-value",
            "DB_CONNECT_ATTEMPTS": "5",
            "DB_CONNECT_BACKOFF_SECONDS": "0.5",
        }
    )


class _FakeConnection:
    def __init__(self):
        self.autocommit = False
        self.statements = []

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def execute(self, statement, params=None):
        self.statements.append(statement)


def test_transient_failure_retries_then_connects(caplog):
    config = _config()
    calls = {"n": 0}
    sleeps = []

    def connect(**kwargs):
        calls["n"] += 1
        assert kwargs["password"] == "super-secret-value"
        assert "password" not in kwargs["host"]
        if calls["n"] < 3:
            raise psycopg2.OperationalError("connection refused")
        return _FakeConnection()

    caplog.set_level(logging.ERROR)
    conn = connect_with_retry(
        config,
        attempts=3,
        backoff_seconds=0.2,
        sleep=sleeps.append,
        connect=connect,
    )

    assert isinstance(conn, _FakeConnection)
    assert calls["n"] == 3
    assert sleeps == [0.2, 0.4]
    assert "SET TIME ZONE 'UTC'" in conn.statements
    assert "connection refused" in caplog.text
    assert "super-secret-value" not in caplog.text


def test_connection_failure_stops_after_the_attempt_limit(caplog):
    config = _config()
    calls = {"n": 0}
    sleeps = []

    def connect(**kwargs):
        calls["n"] += 1
        raise psycopg2.OperationalError("could not connect to server: Connection refused")

    caplog.set_level(logging.ERROR)
    with pytest.raises(DatabaseConnectionError) as caught:
        connect_with_retry(
            config,
            attempts=3,
            backoff_seconds=0.5,
            sleep=sleeps.append,
            connect=connect,
        )

    message = str(caught.value)
    assert calls["n"] == 3
    assert sleeps == [0.5, 1.0]
    assert "db:5432/traffic_violations" in message
    assert "after 3 attempt" in message
    assert "Connection refused" in message
    assert "super-secret-value" not in message
    assert "super-secret-value" not in caplog.text
    assert caplog.text.count("Database connection failed") == 3


def _unexpected_sleep(delay):
    raise AssertionError(f"should not sleep ({delay})")


def test_authentication_failure_is_not_retried():
    calls = {"n": 0}

    def connect(**kwargs):
        calls["n"] += 1
        raise psycopg2.OperationalError(
            'password authentication failed for user "pipeline"'
        )

    with pytest.raises(DatabaseConnectionError) as caught:
        connect_with_retry(
            _config(),
            attempts=4,
            backoff_seconds=1,
            sleep=_unexpected_sleep,
            connect=connect,
        )

    assert calls["n"] == 1
    assert "authentication failed" in str(caught.value)
    assert "super-secret-value" not in str(caught.value)


def test_non_operational_error_is_not_retried():
    calls = {"n": 0}

    def connect(**kwargs):
        calls["n"] += 1
        raise psycopg2.ProgrammingError("syntax error")

    with pytest.raises(DatabaseConnectionError):
        connect_with_retry(
            _config(),
            attempts=4,
            backoff_seconds=0,
            sleep=_unexpected_sleep,
            connect=connect,
        )
    assert calls["n"] == 1
