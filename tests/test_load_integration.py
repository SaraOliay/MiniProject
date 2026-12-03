"""Load sample_clean.csv into PostgreSQL and prove a second load inserts nothing."""

import os
from pathlib import Path

import pytest

from src.db.config import REQUIRED_ENV, load_db_config
from src.db.connection import connect_with_retry
from src.db.csv_io import read_clean_csv
from src.db.load import load_csvs
from src.db.schema import apply_schema

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample" / "sample_clean.csv"

pytestmark = pytest.mark.skipif(
    not all(os.environ.get(name) for name in REQUIRED_ENV),
    reason="DB_HOST, DB_PORT, DB_NAME, DB_USER, and DB_PASSWORD are not set",
)


@pytest.fixture
def connection():
    conn = connect_with_retry(load_db_config())
    try:
        apply_schema(conn)
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "TRUNCATE TABLE violations, rejected_records, pipeline_runs "
                    "RESTART IDENTITY"
                )
        yield conn
    finally:
        conn.close()


def _count(conn, table: str) -> int:
    with conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        return int(cur.fetchone()[0])


def test_sample_load_is_idempotent(connection):
    expected = len(read_clean_csv(SAMPLE))

    first = load_csvs(connection, SAMPLE)
    assert first.rows_read == expected
    assert first.rows_valid == expected
    assert first.rows_inserted == expected
    assert first.rows_already_present == 0
    assert _count(connection, "violations") == expected

    second = load_csvs(connection, SAMPLE)
    assert second.rows_read == expected
    assert second.rows_inserted == 0
    assert second.rows_already_present == expected
    assert _count(connection, "violations") == expected

    with connection.cursor() as cur:
        cur.execute(
            """
            SELECT district IS NULL, latitude IS NULL
            FROM violations
            WHERE violation_id = 'TV000013'
            """
        )
        district_is_null, latitude_is_null = cur.fetchone()
        assert district_is_null is True
        assert latitude_is_null is False

        cur.execute(
            """
            SELECT latitude IS NULL, longitude IS NOT NULL
            FROM violations
            WHERE violation_id = 'TV000212'
            """
        )
        latitude_is_null, longitude_present = cur.fetchone()
        assert latitude_is_null is True
        assert longitude_present is True

        cur.execute(
            """
            SELECT status, rows_inserted
            FROM pipeline_runs
            ORDER BY run_id
            """
        )
        runs = cur.fetchall()
    assert runs == [("success", expected), ("success", 0)]
