"""Shared paths and the small labelled frames used by the unit tests."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.config import RAW_COLUMNS

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_CSV = PROJECT_ROOT / "data" / "raw" / "traffic_violations.csv"
DIRTY_CSV = PROJECT_ROOT / "data" / "sample" / "sample_raw_dirty.csv"
CLEAN_SAMPLE = PROJECT_ROOT / "data" / "sample" / "sample_clean.csv"

AS_OF = "2026-12-03T00:00:00Z"
BOUNDS = {
    "lat_min": 24.5,
    "lat_max": 40.0,
    "lon_min": 44.0,
    "lon_max": 63.5,
}

SAMPLE_CLEAN_IDS = (
    "TV000001",
    "TV000002",
    "TV000003",
    "TV000004",
    "TV000005",
    "TV000006",
    "TV000010",
    "TV000011",
    "TV000013",
    "TV000014",
    "TV000015",
    "TV000018",
    "TV000019",
    "TV000028",
    "TV000030",
    "TV000032",
    "TV000037",
    "TV000212",
    "TV000906",
    "TV001007",
)


def raw_row(**overrides: str) -> dict[str, str]:
    """One syntactically valid raw row, with overrides applied as strings."""
    row = {
        "violation_id": "TV000001",
        "violation_date": "2025-01-01 00:00:00",
        "city": "تهران",
        "district": "منطقه 1",
        "vehicle_type": "سواری",
        "violation_type": "سرعت غیرمجاز",
        "fine_amount": "1000000.0",
        "is_repeat_offender": "False",
        "latitude": "35.7",
        "longitude": "51.4",
    }
    row.update(overrides)
    return row


def raw_frame(rows: list[dict[str, str]]) -> pd.DataFrame:
    """Build a string dataframe in contract column order."""
    return pd.DataFrame(rows, columns=list(RAW_COLUMNS)).astype(str)


@pytest.fixture
def indicator_frame() -> pd.DataFrame:
    """Six clean rows with a tie, a null district, and a null latitude.

    Fines are 100, 200, 300, 400, 500, and 600 so the NumPy summaries are
    easy to check by hand.
    """
    return pd.DataFrame(
        {
            "violation_id": ["A", "B", "C", "D", "E", "F"],
            "violation_date": pd.to_datetime(
                [
                    "2025-01-15 10:00:00",
                    "2025-01-20 11:00:00",
                    "2025-02-01 12:00:00",
                    "2025-02-02 13:00:00",
                    "2025-03-05 14:00:00",
                    "2025-03-06 15:00:00",
                ]
            ),
            "city": ["تهران", "تهران", "مشهد", "مشهد", "کرج", "کرج"],
            "district": ["منطقه 1", "منطقه 1", "منطقه 2", "منطقه 2", "منطقه 3", pd.NA],
            "vehicle_type": ["سواری", "سواری", "موتورسیکلت", "تاکسی", "سواری", "وانت"],
            "violation_type": [
                "سرعت غیرمجاز",
                "پارک دوبل",
                "سرعت غیرمجاز",
                "پارک دوبل",
                "پارک دوبل",
                "سرعت غیرمجاز",
            ],
            "fine_amount": [100.0, 200.0, 300.0, 400.0, 500.0, 600.0],
            "is_repeat_offender": [True, False, True, False, False, True],
            "latitude": [35.7, 35.7, 36.2, 36.2, np.nan, 35.8],
            "longitude": [51.4, 51.4, 59.5, 59.5, 50.9, 51.0],
        }
    )
