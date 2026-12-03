"""End-to-end checks: the dirty sample, the real file, and the clean sample."""

from __future__ import annotations

import json
import re

import pandas as pd
import pytest

from src.clean import clean_records, write_clean_csv
from src.config import RAW_COLUMNS
from src.extract import extract_csv
from src.main import main
from src.validate import validate_records
from tests.conftest import AS_OF, BOUNDS, CLEAN_SAMPLE, DIRTY_CSV, RAW_CSV, SAMPLE_CLEAN_IDS

DIRTY_REJECTED = [
    ("TV000400", "duplicate_violation_id"),
    ("TV000400", "duplicate_violation_id"),
    ("TV000603", "invalid_date"),
    ("TV000502", "negative_fine"),
    ("TV000704", "invalid_coordinates"),
    ("TV000805", "invalid_coordinates"),
    ("TV000092", "missing_required_field:fine_amount"),
    ("TV000058", "missing_required_field:vehicle_type"),
    ("TV000306", "missing_required_field:violation_type"),
    ("TV000144", "missing_required_field:is_repeat_offender"),
    ("SAMP-NONNUM", "non_numeric_fine"),
    ("", "missing_required_field:violation_id"),
    ("SAMP-NOCITY", "missing_required_field:city"),
]

REAL_REJECTED = [
    ("TV000058", "missing_required_field:vehicle_type"),
    ("TV000092", "missing_required_field:fine_amount"),
    ("TV000144", "missing_required_field:is_repeat_offender"),
    ("TV000306", "missing_required_field:violation_type"),
    ("TV000400", "duplicate_violation_id"),
    ("TV000400", "duplicate_violation_id"),
    ("TV000502", "negative_fine"),
    ("TV000603", "invalid_date"),
    ("TV000704", "invalid_coordinates"),
    ("TV000805", "invalid_coordinates"),
]


def _output_args(tmp_path, raw) -> list[str]:
    return [
        "--raw-csv",
        str(raw),
        "--clean-csv",
        str(tmp_path / "clean.csv"),
        "--rejected-csv",
        str(tmp_path / "rejected.csv"),
        "--analysis-dir",
        str(tmp_path / "analysis"),
        "--log-dir",
        str(tmp_path / "logs"),
        "--as-of",
        AS_OF,
    ]


def test_dirty_sample_labels_match_the_contract():
    frame = extract_csv(DIRTY_CSV)
    valid, rejected = validate_records(frame, **BOUNDS, as_of=AS_OF)
    pairs = list(zip(rejected["violation_id"].tolist(), rejected["reject_reason"].tolist()))
    assert pairs == DIRTY_REJECTED
    assert set(valid["violation_id"]) == {"TV000212", "SAMP-NORM"}

    cleaned = clean_records(valid).set_index("violation_id")
    assert pd.isna(cleaned.loc["TV000212", "latitude"])
    assert cleaned.loc["TV000212", "longitude"] == pytest.approx(52.58008)
    assert cleaned.loc["SAMP-NORM", "city"] == "کرج"
    assert cleaned.loc["SAMP-NORM", "vehicle_type"] == "سواری"
    assert cleaned.loc["SAMP-NORM", "violation_type"] == "سرعت غیرمجاز"
    assert cleaned.loc["SAMP-NORM", "fine_amount"] == 1200000
    assert bool(cleaned.loc["SAMP-NORM", "is_repeat_offender"]) is True


def test_main_on_dirty_sample_prints_counts_and_is_deterministic(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    assert main(_output_args(first, DIRTY_CSV)) == 0
    assert main(_output_args(second, DIRTY_CSV)) == 0
    for name in ("clean.csv", "rejected.csv"):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    assert (first / "analysis" / "analysis_summary.json").read_bytes() == (
        second / "analysis" / "analysis_summary.json"
    ).read_bytes()
    summary = json.loads((first / "analysis" / "analysis_summary.json").read_text(encoding="utf-8"))
    assert summary["rows_read"] == 15
    assert summary["rows_valid"] == 2
    assert summary["rows_rejected"] == 13
    log = (first / "logs" / "pipeline.log").read_text(encoding="utf-8")
    assert "null_counts=" in log
    assert "rows_read=15" in log
    assert "reject_reason duplicate_violation_id=2" in log
    assert "reject_reason negative_fine=1" in log


def test_failed_extract_does_not_replace_outputs(tmp_path):
    raw = tmp_path / "empty.csv"
    raw.write_text(",".join(RAW_COLUMNS) + "\n", encoding="utf-8")
    clean = tmp_path / "clean.csv"
    clean.write_text("keep\n", encoding="utf-8")
    code = main(
        [
            "--raw-csv",
            str(raw),
            "--clean-csv",
            str(clean),
            "--rejected-csv",
            str(tmp_path / "rejected.csv"),
            "--analysis-dir",
            str(tmp_path / "analysis"),
            "--log-dir",
            str(tmp_path / "logs"),
        ]
    )
    assert code == 1
    assert clean.read_text(encoding="utf-8") == "keep\n"
    assert not (tmp_path / "rejected.csv").exists()


def test_main_rejects_bad_configuration():
    assert main(["--top-fine-quantile", "5"]) == 2


def test_real_file_rejects_only_the_known_bad_rows():
    frame = extract_csv(RAW_CSV)
    valid, rejected = validate_records(frame, **BOUNDS, as_of=AS_OF)
    pairs = sorted(zip(rejected["violation_id"].tolist(), rejected["reject_reason"].tolist()))
    assert pairs == sorted(REAL_REJECTED)
    assert len(frame) == len(valid) + len(rejected) == 1200
    kept = set(valid["violation_id"])
    assert {"TV000013", "TV000212", "TV000906", "TV001007"} <= kept
    assert "TV000400" not in kept


def test_sample_clean_matches_the_pipeline_and_the_contract(tmp_path):
    frame = extract_csv(RAW_CSV)
    subset = frame[frame["violation_id"].isin(SAMPLE_CLEAN_IDS)].copy()
    valid, rejected = validate_records(subset, **BOUNDS, as_of=AS_OF)
    assert rejected.empty
    cleaned = clean_records(valid)
    generated = tmp_path / "sample_clean.csv"
    write_clean_csv(cleaned, generated)
    assert generated.read_bytes() == CLEAN_SAMPLE.read_bytes()

    sample = pd.read_csv(CLEAN_SAMPLE, dtype=str, na_filter=False)
    assert list(sample.columns) == list(RAW_COLUMNS)
    assert len(sample) == 20
    assert sample["violation_id"].is_unique
    assert not CLEAN_SAMPLE.read_bytes().startswith(b"\xef\xbb\xbf")
    date_pattern = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")
    fine_pattern = re.compile(r"^\d+\.\d{2}$")
    coordinate_pattern = re.compile(r"^-?\d+\.\d+$")
    assert sample["violation_date"].map(lambda value: bool(date_pattern.match(value))).all()
    assert set(sample["is_repeat_offender"]) <= {"true", "false"}
    assert sample["fine_amount"].map(lambda value: bool(fine_pattern.match(value))).all()
    for column in ("latitude", "longitude"):
        present = sample[column] != ""
        assert sample.loc[present, column].map(lambda value: bool(coordinate_pattern.match(value))).all()
    assert sample.loc[sample["violation_id"] == "TV000013", "district"].item() == ""
    assert sample.loc[sample["violation_id"] == "TV000212", "latitude"].item() == ""
