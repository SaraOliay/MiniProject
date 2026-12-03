"""Compare three SQL answers with pandas on the same clean CSV."""

import os
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from src.db.config import REQUIRED_ENV, load_db_config
from src.db.connection import connect_with_retry
from src.db.load import load_csvs
from src.db.run_queries import analysis_path, run_named_queries
from src.db.schema import apply_schema

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample" / "sample_clean.csv"

pytestmark = pytest.mark.skipif(
    not all(os.environ.get(name) for name in REQUIRED_ENV),
    reason="DB_HOST, DB_PORT, DB_NAME, DB_USER, and DB_PASSWORD are not set",
)


@pytest.fixture
def loaded_connection():
    conn = connect_with_retry(load_db_config())
    try:
        apply_schema(conn)
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "TRUNCATE TABLE violations, rejected_records, pipeline_runs "
                    "RESTART IDENTITY"
                )
        load_csvs(conn, SAMPLE)
        yield conn
    finally:
        conn.close()


def _as_dicts(columns, rows):
    return [dict(zip(columns, row)) for row in rows]


def test_sql_matches_pandas_on_sample(loaded_connection):
    frame = pd.read_csv(SAMPLE)
    sql_text = analysis_path().read_text(encoding="utf-8")
    results = {
        name: _as_dicts(columns, rows)
        for name, columns, rows in run_named_queries(loaded_connection, sql_text)
    }

    total = results["01_total_violations"][0]["total_violations"]
    assert int(total) == len(frame)

    by_type = results["04_mean_fine_by_violation_type"]
    sql_counts = {row["violation_type"]: int(row["violation_count"]) for row in by_type}
    pandas_counts = frame["violation_type"].value_counts().to_dict()
    assert sql_counts == pandas_counts

    pandas_means = frame.groupby("violation_type")["fine_amount"].mean()
    for row in by_type:
        sql_mean = float(Decimal(row["mean_fine"]))
        pandas_mean = float(pandas_means.loc[row["violation_type"]])
        assert sql_mean == pytest.approx(pandas_mean, abs=0.01)
