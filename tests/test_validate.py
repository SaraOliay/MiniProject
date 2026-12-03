"""One test per validation rule, plus the joined-reason behaviour."""

from __future__ import annotations

import pandas as pd

from src.validate import (
    REASON_DUPLICATE,
    REASON_INVALID_BOOLEAN,
    REASON_INVALID_COORDINATES,
    REASON_INVALID_DATE,
    REASON_MISSING_REQUIRED,
    REASON_NEGATIVE_FINE,
    REASON_NON_NUMERIC_FINE,
    assemble_reasons,
    base_reason_counts,
    duplicate_id_mask,
    fine_issue,
    invalid_boolean_mask,
    invalid_coordinate_mask,
    invalid_date_mask,
    missing_required_fields,
    reason_counts,
    validate_records,
    write_rejected_csv,
)
from tests.conftest import AS_OF, BOUNDS, raw_frame, raw_row


def _validate(rows: list[dict[str, str]]):
    return validate_records(raw_frame(rows), **BOUNDS, as_of=AS_OF)


def test_duplicate_ids_marks_every_copy():
    mask = duplicate_id_mask(pd.Series(["A", "B", "A", ""]))
    assert mask.tolist() == [True, False, True, False]


def test_duplicate_rows_are_all_rejected():
    valid, rejected = _validate(
        [
            raw_row(violation_id="TV000400", city="تهران"),
            raw_row(violation_id="TV000400", city="مشهد", fine_amount="700000"),
        ]
    )
    assert valid.empty
    assert rejected["reject_reason"].tolist() == [REASON_DUPLICATE, REASON_DUPLICATE]
    assert rejected["rejected_at"].tolist() == [AS_OF, AS_OF]


def test_invalid_date_and_blank_date_are_different():
    mask = invalid_date_mask(pd.Series(["تاریخ نامعتبر", "", "2025-01-01 00:00:00"]))
    assert mask.tolist() == [True, False, False]
    valid, rejected = _validate([raw_row(violation_date="تاریخ نامعتبر"), raw_row(violation_id="B", violation_date="")])
    assert valid.empty
    assert rejected["reject_reason"].tolist() == [
        REASON_INVALID_DATE,
        f"{REASON_MISSING_REQUIRED}:violation_date",
    ]


def test_negative_fine_and_non_numeric_fine_and_blank_fine():
    issues = fine_issue(pd.Series(["-250000.0", "نامعتبر", "", "0", "1000"]))
    assert issues.tolist() == [REASON_NEGATIVE_FINE, REASON_NON_NUMERIC_FINE, "", "", ""]
    _, rejected = _validate(
        [
            raw_row(violation_id="N", fine_amount="-250000.0"),
            raw_row(violation_id="X", fine_amount="نامعتبر"),
            raw_row(violation_id="M", fine_amount=""),
        ]
    )
    assert rejected["reject_reason"].tolist() == [
        REASON_NEGATIVE_FINE,
        REASON_NON_NUMERIC_FINE,
        f"{REASON_MISSING_REQUIRED}:fine_amount",
    ]
    assert rejected.loc[0, "fine_amount"] == "-250000.0"


def test_coordinates_out_of_range_and_blank_coordinates():
    mask = invalid_coordinate_mask(
        pd.Series(["95", "", "35.7", "abc"]),
        pd.Series(["51.4", "51.4", "210", "51.4"]),
        **BOUNDS,
    )
    assert mask.tolist() == [True, False, True, True]
    valid, rejected = _validate(
        [
            raw_row(violation_id="LAT", latitude="95"),
            raw_row(violation_id="LON", longitude="210"),
            raw_row(violation_id="MISS", latitude=""),
            raw_row(violation_id="EDGE", latitude="24.5", longitude="63.5"),
            raw_row(violation_id="UNDER", latitude="24.49"),
        ]
    )
    assert set(valid["violation_id"]) == {"MISS", "EDGE"}
    assert set(rejected["violation_id"]) == {"LAT", "LON", "UNDER"}
    assert set(rejected["reject_reason"]) == {REASON_INVALID_COORDINATES}


def test_missing_required_fields_names_the_columns_in_contract_order():
    frame = raw_frame([raw_row(city="", vehicle_type="  ")])
    assert missing_required_fields(frame).tolist() == ["city,vehicle_type"]
    _, rejected = _validate([raw_row(violation_id="", city="")])
    assert rejected.loc[0, "reject_reason"] == f"{REASON_MISSING_REQUIRED}:violation_id,city"


def test_invalid_boolean_is_not_treated_as_false():
    mask = invalid_boolean_mask(pd.Series(["maybe", "", "بله", "FALSE"]))
    assert mask.tolist() == [True, False, False, False]
    _, rejected = _validate([raw_row(is_repeat_offender="maybe")])
    assert rejected.loc[0, "reject_reason"] == REASON_INVALID_BOOLEAN


def test_multiple_reasons_are_joined_in_a_fixed_order():
    missing = pd.Series(["fine_amount"])
    duplicate = pd.Series([True])
    bad_dates = pd.Series([True])
    fines = pd.Series([""])
    coordinates = pd.Series([True])
    booleans = pd.Series([False])
    reason = assemble_reasons(missing, duplicate, bad_dates, fines, coordinates, booleans).iloc[0]
    assert reason == "|".join(
        [
            f"{REASON_MISSING_REQUIRED}:fine_amount",
            REASON_DUPLICATE,
            REASON_INVALID_DATE,
            REASON_INVALID_COORDINATES,
        ]
    )


def test_reason_counts_split_segments_and_base_codes_include_zeros():
    reasons = pd.Series([f"{REASON_MISSING_REQUIRED}:city", f"{REASON_DUPLICATE}|{REASON_NEGATIVE_FINE}"])
    assert reason_counts(reasons) == [
        (REASON_DUPLICATE, 1),
        (f"{REASON_MISSING_REQUIRED}:city", 1),
        (REASON_NEGATIVE_FINE, 1),
    ]
    bases = base_reason_counts(reasons)
    assert bases[REASON_MISSING_REQUIRED] == 1
    assert bases[REASON_DUPLICATE] == 1
    assert bases[REASON_NEGATIVE_FINE] == 1
    assert bases[REASON_INVALID_DATE] == 0


def test_rejected_csv_keeps_header_when_nothing_failed(tmp_path):
    path = tmp_path / "rejected.csv"
    _, rejected = _validate([raw_row()])
    write_rejected_csv(rejected, path)
    text = path.read_text(encoding="utf-8")
    assert text.splitlines()[0].endswith("reject_reason,rejected_at")
    assert len(text.splitlines()) == 1
    assert not path.read_bytes().startswith(b"\xef\xbb\xbf")
