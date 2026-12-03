"""Read the raw traffic-violations CSV.

The reader keeps every cell as text. Type conversion happens in cleaning,
after validation has decided which rows are usable. A blank cell stays a
blank string so it can be counted and, when the column is required, rejected.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from src.config import RAW_COLUMNS

logger = logging.getLogger(__name__)


class ExtractError(Exception):
    """The raw file could not be read as a usable violations table."""


class EmptyDatasetError(ExtractError):
    """The CSV is empty or has a header and no data rows."""


class MissingColumnsError(ExtractError):
    """One or more columns required by the data contract are absent."""


def extract_csv(path: Path | str) -> pd.DataFrame:
    """Read the raw CSV and return the contracted columns, in contract order.

    UTF-8 with a leading BOM is accepted. Pandas type inference is turned off
    so a negative fine, a Persian sentence in the date column, or a blank
    fine is still visible as text.

    Raises:
        EmptyDatasetError: the file is empty or has no data rows.
        MissingColumnsError: a contracted column is not in the header.
        ExtractError: the file is missing or is not a readable CSV.

    A column that is not in the contract is logged and dropped. The clean
    file and the rejected file both keep the fixed contract header.
    """
    csv_path = Path(path)
    if not csv_path.exists() or not csv_path.is_file():
        raise ExtractError(f"Input CSV does not exist: {csv_path}")
    if csv_path.stat().st_size == 0:
        raise EmptyDatasetError(f"Input CSV is empty: {csv_path}")

    try:
        frame = pd.read_csv(
            csv_path,
            encoding="utf-8-sig",
            dtype=str,
            na_filter=False,
            keep_default_na=False,
        )
    except pd.errors.EmptyDataError as exc:
        raise EmptyDatasetError(f"Input CSV has no header or rows: {csv_path}") from exc
    except pd.errors.ParserError as exc:
        raise ExtractError(f"Could not parse CSV {csv_path}: {exc}") from exc

    logger.info("row_count=%s", len(frame))
    logger.info("columns=%s", list(frame.columns))
    logger.info("dtypes=%s", {column: str(dtype) for column, dtype in frame.dtypes.items()})

    missing = [column for column in RAW_COLUMNS if column not in frame.columns]
    if missing:
        found = ", ".join(str(column) for column in frame.columns)
        needed = ", ".join(missing)
        raise MissingColumnsError(
            f"Input CSV is missing required column(s): {needed}. Found columns: {found}."
        )

    extra = [str(column) for column in frame.columns if column not in RAW_COLUMNS]
    if extra:
        logger.warning(
            "Ignoring %s column(s) that are not in the data contract: %s. "
            "They are not written to the clean or rejected files. "
            "Update docs/DATA_CONTRACT.md and the column list before keeping a new column.",
            len(extra),
            extra,
        )

    frame = frame.loc[:, list(RAW_COLUMNS)].copy()
    if frame.empty:
        raise EmptyDatasetError(f"Input CSV has no data rows: {csv_path}")

    null_counts = {
        column: int(frame[column].map(lambda value: str(value).strip() == "").sum())
        for column in frame.columns
    }
    logger.info("null_counts=%s", null_counts)
    return frame
