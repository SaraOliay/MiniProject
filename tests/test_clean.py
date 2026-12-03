"""Cleaning: per-column missing values, dates, fines, booleans, and letter folding."""

from __future__ import annotations

import pandas as pd
import pytest

from src.clean import CleanError, clean_records, empty_clean_frame, format_coordinate, write_clean_csv
from src.config import RAW_COLUMNS
from src.text_utils import is_blank, normalize_digits, normalize_text, parse_bool
from src.validate import validate_records
from tests.conftest import AS_OF, BOUNDS, raw_frame, raw_row


def _clean(rows: list[dict[str, str]]) -> pd.DataFrame:
    valid, rejected = validate_records(raw_frame(rows), **BOUNDS, as_of=AS_OF)
    assert rejected.empty
    return clean_records(valid)


def test_text_normalization_folds_variants_and_keeps_alef_madda():
    assert normalize_text("كرج") == "کرج"
    assert normalize_text("سواري") == "سواری"
    assert normalize_text("  منطقه\t۹  ") == "منطقه 9"
    assert normalize_text("آباد") == "آباد"
    assert normalize_text("\u200cکرج\u200c") == "کرج"
    assert normalize_text("می\u200cشود") == "می\u200cشود"
    assert normalize_digits("۱۲۳٤") == "1234"
    assert is_blank("  ")
    assert not is_blank("nan")


def test_boolean_vocabulary():
    assert parse_bool("بله") is True
    assert parse_bool("TRUE") is True
    assert parse_bool("خیر") is False
    assert parse_bool("0") is False
    assert parse_bool("") is None
    assert parse_bool("maybe") is None


def test_clean_normalizes_text_date_fine_and_boolean():
    cleaned = _clean(
        [
            raw_row(
                violation_id="SAMP-NORM",
                violation_date="2025-06-01 10:00:00",
                city=" \u0643\u0631\u062c ",
                district="منطقه 3",
                vehicle_type="\u0633\u0648\u0627\u0631\u064a",
                violation_type="\u0633\u0631\u0639\u062a \u063a\u064a\u0631\u0645\u062c\u0627\u0632",
                fine_amount="\u06f1\u06f2\u06f0\u06f0\u06f0\u06f0\u06f0",
                is_repeat_offender="بله",
                latitude="35.840000",
                longitude="50.990000",
            )
        ]
    )
    row = cleaned.iloc[0]
    assert row["city"] == "کرج"
    assert row["vehicle_type"] == "سواری"
    assert row["violation_type"] == "سرعت غیرمجاز"
    assert row["violation_date"] == pd.Timestamp("2025-06-01 10:00:00")
    assert row["fine_amount"] == 1200000
    assert bool(row["is_repeat_offender"]) is True


def test_missing_values_are_not_filled(tmp_path):
    cleaned = _clean(
        [
            raw_row(violation_id="B", district="", latitude="", fine_amount="500000"),
            raw_row(violation_id="A", district="منطقه 2", fine_amount="900000"),
        ]
    )
    assert list(cleaned["violation_id"]) == ["A", "B"]
    assert pd.isna(cleaned.loc[cleaned["violation_id"] == "B", "district"]).all()
    assert pd.isna(cleaned.loc[cleaned["violation_id"] == "B", "latitude"]).all()
    assert cleaned.loc[cleaned["violation_id"] == "A", "district"].item() == "منطقه 2"
    assert cleaned.loc[cleaned["violation_id"] == "A", "fine_amount"].item() == 900000
    assert cleaned.loc[cleaned["violation_id"] == "B", "fine_amount"].item() == 500000

    path = tmp_path / "clean.csv"
    write_clean_csv(cleaned, path)
    text = path.read_text(encoding="utf-8")
    assert "900000.00" in text
    assert "500000.00" in text
    assert "true" in text or "false" in text
    assert "2025-01-01T00:00:00" in text
    assert not path.read_bytes().startswith(b"\xef\xbb\xbf")
    header = text.splitlines()[0].split(",")
    assert header == list(RAW_COLUMNS)


def test_format_coordinate_trims_trailing_zeros():
    assert format_coordinate(35.716363) == "35.716363"
    assert format_coordinate(59.58735) == "59.58735"
    assert format_coordinate(36.249) == "36.249"
    assert format_coordinate(35) == "35.0"
    assert format_coordinate(None) == ""
    assert format_coordinate(float("nan")) == ""


def test_negative_fine_that_bypasses_validation_raises():
    frame = raw_frame([raw_row(fine_amount="-1")])
    with pytest.raises(CleanError):
        clean_records(frame)


def test_empty_clean_file_is_header_only(tmp_path):
    path = tmp_path / "clean.csv"
    write_clean_csv(empty_clean_frame(), path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines == [",".join(RAW_COLUMNS)]
