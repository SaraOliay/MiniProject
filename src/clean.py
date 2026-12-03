"""Turn validated rows into the clean schema.

Missing values are handled per column. There is no blanket ``fillna``.

- ``violation_id``, ``city``, ``vehicle_type``, ``violation_type``: required,
  already rejected when blank, copied after text normalization.
- ``violation_date``: parsed from ``YYYY-MM-DD HH:MM:SS`` to a naive datetime.
  No timezone is applied.
- ``district``: blank becomes null. It is not replaced with a city-level guess.
- ``fine_amount``: parsed to a non-negative float (Rials). Blank and negative
  values are rejected earlier and are not filled with zero or a mean.
- ``is_repeat_offender``: mapped with :func:`src.text_utils.parse_bool`.
- ``latitude`` and ``longitude``: blank becomes null. A present number is
  kept. Coordinates are not imputed from the city.

:func:`clean_records` expects the normalized valid frame from
:func:`src.validate.validate_records`. If a row that validation should have
rejected reaches this stage, :class:`CleanError` is raised instead of writing
a silent bad value.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path

import pandas as pd

from src.config import RAW_COLUMNS
from src.io_utils import write_csv
from src.text_utils import is_blank, parse_bool

logger = logging.getLogger(__name__)

_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


class CleanError(Exception):
    """A row marked valid could not be converted to the clean schema."""


def empty_clean_frame() -> pd.DataFrame:
    """Return a zero-row frame with the clean dtypes."""
    return pd.DataFrame(
        {
            "violation_id": pd.Series(dtype="object"),
            "violation_date": pd.Series(dtype="datetime64[ns]"),
            "city": pd.Series(dtype="object"),
            "district": pd.Series(dtype="object"),
            "vehicle_type": pd.Series(dtype="object"),
            "violation_type": pd.Series(dtype="object"),
            "fine_amount": pd.Series(dtype="float64"),
            "is_repeat_offender": pd.Series(dtype="bool"),
            "latitude": pd.Series(dtype="float64"),
            "longitude": pd.Series(dtype="float64"),
        }
    )


def clean_records(valid: pd.DataFrame) -> pd.DataFrame:
    """Convert normalized valid rows into typed clean records.

    The result is sorted by ``violation_id`` so the same input always produces
    the same file. Sort is stable.
    """
    if valid.empty:
        logger.info("clean_rows=0")
        return empty_clean_frame()

    dates = pd.to_datetime(valid["violation_date"], format=_DATE_FORMAT, errors="coerce")
    if dates.isna().any():
        raise CleanError("A valid row has a date that cleaning could not parse.")

    fines = pd.to_numeric(valid["fine_amount"], errors="coerce")
    if fines.isna().any() or (fines < 0).any() or not fines.map(_is_finite_number).all():
        raise CleanError("A valid row has a fine that cleaning could not accept.")

    booleans = valid["is_repeat_offender"].map(parse_bool)
    if booleans.isna().any():
        raise CleanError("A valid row has a repeat-offender flag that cleaning could not map.")

    district = valid["district"].map(lambda value: pd.NA if is_blank(value) else str(value))
    latitude = _to_optional_float(valid["latitude"])
    longitude = _to_optional_float(valid["longitude"])

    cleaned = pd.DataFrame(
        {
            "violation_id": valid["violation_id"].astype(str),
            "violation_date": dates,
            "city": valid["city"].astype(str),
            "district": district,
            "vehicle_type": valid["vehicle_type"].astype(str),
            "violation_type": valid["violation_type"].astype(str),
            "fine_amount": fines.astype(float),
            "is_repeat_offender": booleans.astype(bool),
            "latitude": latitude,
            "longitude": longitude,
        }
    )
    cleaned = cleaned.sort_values("violation_id", kind="mergesort").reset_index(drop=True)
    logger.info("clean_rows=%s", len(cleaned))
    logger.info(
        "clean_nulls district=%s latitude=%s longitude=%s",
        int(cleaned["district"].isna().sum()),
        int(cleaned["latitude"].isna().sum()),
        int(cleaned["longitude"].isna().sum()),
    )
    return cleaned


def format_coordinate(value: object) -> str:
    """Format a coordinate with up to 6 decimal places and no trailing zeros.

    Null becomes an empty CSV field. A whole number is written with ``.0``
    so the column still looks like a decimal number.
    """
    if value is None:
        return ""
    try:
        missing = pd.isna(value)
    except TypeError:
        return ""
    if bool(missing):
        return ""
    number = float(value)
    if not math.isfinite(number):
        return ""
    text = f"{number:.6f}".rstrip("0").rstrip(".")
    if "." not in text:
        text += ".0"
    return text


def format_clean_frame(cleaned: pd.DataFrame) -> pd.DataFrame:
    """Render the typed clean frame in the contract's lexical form."""
    rendered = pd.DataFrame(
        {
            "violation_id": cleaned["violation_id"].astype(str),
            "violation_date": pd.to_datetime(cleaned["violation_date"]).dt.strftime("%Y-%m-%dT%H:%M:%S"),
            "city": cleaned["city"].astype(str),
            "district": cleaned["district"].map(lambda value: "" if is_blank(value) else str(value)),
            "vehicle_type": cleaned["vehicle_type"].astype(str),
            "violation_type": cleaned["violation_type"].astype(str),
            "fine_amount": cleaned["fine_amount"].map(lambda value: f"{float(value):.2f}"),
            "is_repeat_offender": cleaned["is_repeat_offender"].map(lambda value: "true" if bool(value) else "false"),
            "latitude": cleaned["latitude"].map(format_coordinate),
            "longitude": cleaned["longitude"].map(format_coordinate),
        }
    )
    return rendered.loc[:, list(RAW_COLUMNS)]


def write_clean_csv(cleaned: pd.DataFrame, path: Path | str) -> None:
    """Write ``clean_violations.csv`` in the contract format."""
    write_csv(format_clean_frame(cleaned), path)


def _to_optional_float(values: pd.Series) -> pd.Series:
    text = values.map(lambda value: pd.NA if is_blank(value) else str(value).strip())
    numeric = pd.to_numeric(text, errors="coerce")
    if text.notna().any() and numeric.isna().any() and bool((text.notna() & numeric.isna()).any()):
        # A non-blank coordinate that is not numeric should have been rejected.
        bad = text.notna() & numeric.isna()
        if bool(bad.any()):
            raise CleanError("A valid row has a coordinate that cleaning could not parse.")
    return numeric.astype(float)


def _is_finite_number(value: object) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False
