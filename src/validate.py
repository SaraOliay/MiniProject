"""Row-level validation. Every failed row is returned with a reason.

A row is rejected when any rule fails. Rules do not delete rows on their own;
:func:`validate_records` builds the rejected table. A blank nullable column
(district, latitude, longitude) is not a failure. A present coordinate that
is not a number, or that sits outside the Iran bounding box, is a failure.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from src.config import RAW_COLUMNS, REQUIRED_FIELDS, TEXT_COLUMNS
from src.io_utils import write_csv
from src.text_utils import is_blank, normalize_digits, normalize_text, parse_bool

logger = logging.getLogger(__name__)

REASON_MISSING_REQUIRED = "missing_required_field"
REASON_DUPLICATE = "duplicate_violation_id"
REASON_INVALID_DATE = "invalid_date"
REASON_NEGATIVE_FINE = "negative_fine"
REASON_NON_NUMERIC_FINE = "non_numeric_fine"
REASON_INVALID_COORDINATES = "invalid_coordinates"
REASON_INVALID_BOOLEAN = "invalid_boolean"

BASE_REASONS: tuple[str, ...] = (
    REASON_MISSING_REQUIRED,
    REASON_DUPLICATE,
    REASON_INVALID_DATE,
    REASON_NEGATIVE_FINE,
    REASON_NON_NUMERIC_FINE,
    REASON_INVALID_COORDINATES,
    REASON_INVALID_BOOLEAN,
)

REJECTED_COLUMNS: tuple[str, ...] = RAW_COLUMNS + ("reject_reason", "rejected_at")
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_DIGIT_COLUMNS = ("violation_date", "fine_amount", "latitude", "longitude")


def normalize_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with trim, letter folding, and digit folding applied.

    Validation and cleaning both see this copy. The rejected file keeps the
    original cell text so the bad value is still visible.
    """
    working = frame.loc[:, list(RAW_COLUMNS)].copy()
    for column in working.columns:
        working[column] = working[column].map(lambda value: "" if is_blank(value) else str(value).strip())
    for column in TEXT_COLUMNS:
        working[column] = working[column].map(normalize_text)
    for column in _DIGIT_COLUMNS:
        working[column] = working[column].map(normalize_digits)
    return working


def duplicate_id_mask(ids: pd.Series) -> pd.Series:
    """True for every row whose non-empty violation_id occurs more than once.

    Blank ids are not duplicates of each other; the missing-field rule owns
    them. When an id is duplicated, every copy is marked, including the first,
    because the copies in this dataset are different events and neither one
    is a canonical record.
    """
    text = ids.map(lambda value: "" if is_blank(value) else str(value).strip())
    counts = text[text.ne("")].value_counts()
    duplicated = set(counts[counts > 1].index)
    return text.isin(duplicated)


def invalid_date_mask(dates: pd.Series) -> pd.Series:
    """True when a non-empty date is not ``YYYY-MM-DD HH:MM:SS``.

    A blank date is not an invalid date. The missing-field rule reports it.
    Persian and Arabic-Indic digits are folded to ASCII before parsing.
    """
    text = dates.map(lambda value: "" if is_blank(value) else normalize_digits(value))
    parsed = pd.to_datetime(text, format=_DATE_FORMAT, errors="coerce")
    return text.ne("") & parsed.isna()


def fine_issue(fines: pd.Series) -> pd.Series:
    """Classify each fine as ``''``, ``negative_fine``, or ``non_numeric_fine``.

    A blank fine is ``''`` so the missing-field rule can report it instead.
    Zero is allowed. There is no upper bound. Non-finite values such as
    ``inf`` are non-numeric.
    """
    issues: list[str] = []
    for value in fines:
        text = "" if is_blank(value) else normalize_digits(value)
        if text == "":
            issues.append("")
            continue
        number = pd.to_numeric(text, errors="coerce")
        if pd.isna(number) or not _is_finite(number):
            issues.append(REASON_NON_NUMERIC_FINE)
        elif float(number) < 0:
            issues.append(REASON_NEGATIVE_FINE)
        else:
            issues.append("")
    return pd.Series(issues, index=fines.index, dtype="object")


def invalid_coordinate_mask(
    latitudes: pd.Series,
    longitudes: pd.Series,
    *,
    lat_min: float,
    lat_max: float,
    lon_min: float,
    lon_max: float,
) -> pd.Series:
    """True when a present coordinate is non-numeric or outside the bounding box.

    A blank latitude or longitude is allowed and is not flagged. Each side
    that is present is checked on its own, so a blank latitude with an
    in-range longitude passes, and a blank latitude with longitude 210 fails.
    """
    flags = [
        _coordinate_problem(lat_value, lat_min, lat_max) or _coordinate_problem(lon_value, lon_min, lon_max)
        for lat_value, lon_value in zip(latitudes, longitudes)
    ]
    return pd.Series(flags, index=latitudes.index, dtype=bool)


def missing_required_fields(frame: pd.DataFrame) -> pd.Series:
    """Return the blank required fields for each row, joined in contract order.

    The result is ``''`` when the row has every required field. Field names
    are joined with a comma, in :data:`REQUIRED_FIELDS` order.
    """
    reasons: list[str] = []
    for _, row in frame.iterrows():
        missing = [column for column in REQUIRED_FIELDS if is_blank(row[column])]
        reasons.append(",".join(missing))
    return pd.Series(reasons, index=frame.index, dtype="object")


def invalid_boolean_mask(values: pd.Series) -> pd.Series:
    """True when a non-empty repeat-offender token is not a known boolean.

    A blank token is not flagged here. See :func:`src.text_utils.parse_bool`
    for the accepted vocabulary.
    """
    flags = []
    for value in values:
        if is_blank(value):
            flags.append(False)
        else:
            flags.append(parse_bool(value) is None)
    return pd.Series(flags, index=values.index, dtype=bool)


def assemble_reasons(
    missing: pd.Series,
    duplicate: pd.Series,
    bad_dates: pd.Series,
    fine_issues: pd.Series,
    bad_coordinates: pd.Series,
    bad_booleans: pd.Series,
) -> pd.Series:
    """Join every hit for a row with ``|``, in a fixed order.

    Order: missing required fields, duplicate id, invalid date, fine issue,
    coordinates, invalid boolean. An empty string means the row is valid.
    """
    reasons: list[str] = []
    for index in missing.index:
        parts: list[str] = []
        if missing.at[index]:
            parts.append(f"{REASON_MISSING_REQUIRED}:{missing.at[index]}")
        if bool(duplicate.at[index]):
            parts.append(REASON_DUPLICATE)
        if bool(bad_dates.at[index]):
            parts.append(REASON_INVALID_DATE)
        if fine_issues.at[index]:
            parts.append(str(fine_issues.at[index]))
        if bool(bad_coordinates.at[index]):
            parts.append(REASON_INVALID_COORDINATES)
        if bool(bad_booleans.at[index]):
            parts.append(REASON_INVALID_BOOLEAN)
        reasons.append("|".join(parts))
    return pd.Series(reasons, index=missing.index, dtype="object")


def reason_counts(reasons: pd.Series) -> list[tuple[str, int]]:
    """Count full reason segments, sorted by count descending then name ascending.

    A row with two reasons contributes one count to each segment. The rejected
    row count is the number of rows, which can be smaller than the sum of
    these counts.
    """
    parts: list[str] = []
    for value in reasons:
        parts.extend(piece for piece in str(value).split("|") if piece)
    if not parts:
        return []
    counts = pd.Series(parts).value_counts()
    items = [(str(reason), int(count)) for reason, count in counts.items()]
    items.sort(key=lambda item: (-item[1], item[0]))
    return items


def base_reason_counts(reasons: pd.Series) -> dict[str, int]:
    """Count the base reason code of each segment, including zeros.

    ``missing_required_field:fine_amount`` counts as ``missing_required_field``.
    """
    counts = {reason: 0 for reason in BASE_REASONS}
    for value in reasons:
        for piece in str(value).split("|"):
            if not piece:
                continue
            base = piece.split(":", 1)[0]
            counts[base] = counts.get(base, 0) + 1
    return counts


def validate_records(
    frame: pd.DataFrame,
    *,
    lat_min: float,
    lat_max: float,
    lon_min: float,
    lon_max: float,
    as_of: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split rows into a normalized valid frame and a rejected frame.

    The valid frame is sorted in source order and is safe to pass to
    :func:`src.clean.clean_records`. The rejected frame keeps original cell
    text plus ``reject_reason`` and ``rejected_at``.
    """
    missing_columns = [column for column in RAW_COLUMNS if column not in frame.columns]
    if missing_columns:
        raise ValueError(
            f"Cannot validate a frame that is missing column(s): {', '.join(missing_columns)}."
        )

    original = frame.loc[:, list(RAW_COLUMNS)].copy().reset_index(drop=True)
    working = normalize_frame(original)
    missing = missing_required_fields(working)
    duplicate = duplicate_id_mask(working["violation_id"])
    bad_dates = invalid_date_mask(working["violation_date"])
    fine_issues = fine_issue(working["fine_amount"])
    bad_coordinates = invalid_coordinate_mask(
        working["latitude"],
        working["longitude"],
        lat_min=lat_min,
        lat_max=lat_max,
        lon_min=lon_min,
        lon_max=lon_max,
    )
    bad_booleans = invalid_boolean_mask(working["is_repeat_offender"])
    reasons = assemble_reasons(missing, duplicate, bad_dates, fine_issues, bad_coordinates, bad_booleans)

    rejected_mask = reasons.ne("")
    valid = working.loc[~rejected_mask].reset_index(drop=True)
    rejected = original.loc[rejected_mask].copy()
    rejected["reject_reason"] = reasons.loc[rejected_mask].to_numpy()
    rejected["rejected_at"] = as_of
    rejected = rejected.loc[:, list(REJECTED_COLUMNS)].reset_index(drop=True)

    logger.info("rows_valid=%s rows_rejected=%s", len(valid), len(rejected))
    for reason, count in base_reason_counts(reasons.loc[rejected_mask]).items():
        logger.info("reject_reason %s=%s", reason, count)
    return valid, rejected


def write_rejected_csv(rejected: pd.DataFrame, path: Path | str) -> None:
    """Write rejected rows, or a header-only file when nothing was rejected."""
    if rejected.empty:
        empty = pd.DataFrame(columns=list(REJECTED_COLUMNS))
        write_csv(empty, path)
        return
    write_csv(rejected.loc[:, list(REJECTED_COLUMNS)], path)


def _coordinate_problem(value: object, low: float, high: float) -> bool:
    text = "" if is_blank(value) else normalize_digits(value)
    if text == "":
        return False
    number = pd.to_numeric(text, errors="coerce")
    if pd.isna(number) or not _is_finite(number):
        return True
    return float(number) < low or float(number) > high


def _is_finite(number: object) -> bool:
    try:
        return pd.notna(number) and float(number) == float(number) and abs(float(number)) != float("inf")
    except (TypeError, ValueError):
        return False
