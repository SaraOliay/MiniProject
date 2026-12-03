"""Loader parsing and the analysis script, without a database."""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from src.db.csv_io import read_clean_csv, read_rejected_csv
from src.db.run_queries import parse_named_queries
from src.db.schema import statements

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample" / "sample_clean.csv"


def test_sample_clean_matches_the_contract():
    rows = read_clean_csv(SAMPLE)
    assert len(rows) == 20
    assert [row.violation_id for row in rows] == sorted(row.violation_id for row in rows)

    by_id = {row.violation_id: row for row in rows}
    assert by_id["TV000013"].district is None
    assert by_id["TV000013"].city == "تهران"
    assert by_id["TV000212"].latitude is None
    assert by_id["TV000212"].longitude == pytest.approx(52.58008)
    assert by_id["TV000011"].is_repeat_offender is True
    assert by_id["TV000001"].is_repeat_offender is False
    assert by_id["TV000001"].fine_amount == Decimal("880000.00")
    assert by_id["TV000001"].violation_date == datetime(2025, 10, 29, 22, 45, 38)
    assert by_id["TV000906"].city == "شهر نامشخص"


def test_rejected_fingerprint_ignores_rejected_at(tmp_path):
    header = (
        "violation_id,violation_date,city,district,vehicle_type,violation_type,"
        "fine_amount,is_repeat_offender,latitude,longitude,reject_reason,rejected_at"
    )
    body = (
        "TV000502,2026-06-01 11:19:08,مشهد,منطقه 5,سواری,ورود ممنوع,"
        "-250000.0,True,36.300909,59.519887,negative_fine,"
    )
    first = tmp_path / "rejected_a.csv"
    second = tmp_path / "rejected_b.csv"
    first.write_text(
        header + "\n" + body + "2026-01-01T00:00:00Z\n",
        encoding="utf-8",
    )
    second.write_text(
        header + "\n" + body + "2026-02-02T00:00:00Z\n",
        encoding="utf-8",
    )
    row_a = read_rejected_csv(first)[0]
    row_b = read_rejected_csv(second)[0]
    assert row_a.row_fingerprint == row_b.row_fingerprint
    assert row_a.rejected_at == datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert row_a.fine_amount == "-250000.0"
    assert row_a.reject_reason == "negative_fine"


def test_in_file_duplicate_id_is_rejected(tmp_path):
    path = tmp_path / "dup.csv"
    path.write_text(
        "violation_id,violation_date,city,district,vehicle_type,violation_type,"
        "fine_amount,is_repeat_offender,latitude,longitude\n"
        "TV1,2025-01-01T00:00:00,تهران,منطقه 1,سواری,پارک دوبل,1000000.00,false,35.7,51.4\n"
        "TV1,2025-01-02T00:00:00,مشهد,منطقه 2,تاکسی,ورود ممنوع,900000.00,true,36.3,59.5\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError) as caught:
        read_clean_csv(path)
    assert "duplicate violation_id" in str(caught.value)


def test_analysis_sql_has_eleven_named_queries():
    text = (ROOT / "sql" / "analysis.sql").read_text(encoding="utf-8")
    names = [name for name, _statement in parse_named_queries(text)]
    assert names == [
        "01_total_violations",
        "02_most_common_violation_type",
        "03_top_area",
        "04_mean_fine_by_violation_type",
        "05_monthly_trend",
        "06_vehicle_share",
        "07_top_5_areas",
        "08_most_frequent_type_per_area",
        "09_repeat_offender_mean_fine",
        "10_top_10_percent_fines",
        "11_rejected_counts_by_reason",
    ]
    upper = text.upper()
    assert "WITH " in upper
    assert "ROW_NUMBER()" in upper
    assert "RANK()" in upper
    assert "SUM(" in upper and "OVER" in upper
    assert "PERCENTILE_CONT(0.9)" in upper
    assert "GROUP BY CITY, DISTRICT" in upper
    for line in text.splitlines():
        compact = " ".join(line.strip().split())
        assert not compact.upper().startswith("GROUP BY DISTRICT")


def test_schema_script_creates_the_three_tables():
    text = (ROOT / "sql" / "schema.sql").read_text(encoding="utf-8")
    parsed = statements(text)
    joined = "\n".join(parsed)
    assert len(parsed) >= 3
    assert "CREATE TABLE IF NOT EXISTS violations" in joined
    assert "CREATE TABLE IF NOT EXISTS rejected_records" in joined
    assert "CREATE TABLE IF NOT EXISTS pipeline_runs" in joined
    assert "PRIMARY KEY" in joined
    assert "fine_amount >= 0" in joined
    assert "ON CONFLICT" not in joined
