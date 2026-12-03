"""Extract: shape, empty files, missing columns, and ignored extra columns."""

from __future__ import annotations

import logging

import pandas as pd
import pytest

from src.config import RAW_COLUMNS
from src.extract import EmptyDatasetError, ExtractError, MissingColumnsError, extract_csv
from tests.conftest import raw_row


def _write_rows(path, rows: list[dict[str, str]], columns: list[str] | None = None) -> None:
    header = columns or list(RAW_COLUMNS)
    frame = pd.DataFrame(rows, columns=header)
    frame.to_csv(path, index=False, encoding="utf-8-sig")


def test_extract_reports_shape_and_nulls(tmp_path, caplog):
    path = tmp_path / "raw.csv"
    _write_rows(path, [raw_row(), raw_row(violation_id="TV000002", district="")])
    with caplog.at_level(logging.INFO):
        frame = extract_csv(path)
    assert len(frame) == 2
    assert list(frame.columns) == list(RAW_COLUMNS)
    assert str(frame["fine_amount"].dtype) == "object"
    assert "row_count=2" in caplog.text
    assert "columns=" in caplog.text
    assert "dtypes=" in caplog.text
    assert "null_counts=" in caplog.text
    assert frame.loc[1, "district"] == ""


def test_empty_file_with_header_fails(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text(",".join(RAW_COLUMNS) + "\n", encoding="utf-8")
    with pytest.raises(EmptyDatasetError, match="no data rows"):
        extract_csv(path)


def test_zero_byte_file_fails(tmp_path):
    path = tmp_path / "zero.csv"
    path.write_bytes(b"")
    with pytest.raises(EmptyDatasetError, match="empty"):
        extract_csv(path)


def test_missing_file_fails(tmp_path):
    with pytest.raises(ExtractError, match="does not exist"):
        extract_csv(tmp_path / "missing.csv")


def test_missing_column_fails_even_without_rows(tmp_path):
    path = tmp_path / "missing-column.csv"
    columns = [column for column in RAW_COLUMNS if column != "fine_amount"]
    path.write_text(",".join(columns) + "\n", encoding="utf-8")
    with pytest.raises(MissingColumnsError, match="fine_amount"):
        extract_csv(path)


def test_missing_column_with_rows_fails(tmp_path):
    path = tmp_path / "missing-column.csv"
    columns = [column for column in RAW_COLUMNS if column != "city"]
    row = raw_row()
    del row["city"]
    _write_rows(path, [row], columns=columns)
    with pytest.raises(MissingColumnsError, match="city"):
        extract_csv(path)


def test_extra_column_is_ignored(tmp_path, caplog):
    path = tmp_path / "extra.csv"
    row = raw_row()
    row["camera_id"] = "CAM-1"
    columns = list(RAW_COLUMNS) + ["camera_id"]
    _write_rows(path, [row], columns=columns)
    with caplog.at_level(logging.WARNING):
        frame = extract_csv(path)
    assert "camera_id" not in frame.columns
    assert "camera_id" in caplog.text
    assert "not in the data contract" in caplog.text
