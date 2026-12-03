"""Indicator calculations on a six-row frame with known fines."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from src.analysis import (
    build_analysis,
    count_by,
    counts_by_month,
    fine_statistics,
    fines_above_mask,
    fines_above_threshold,
    invalid_coordinate_rows,
    mean_fine_by_violation_type,
    missing_coordinate_rows,
    monthly_trend,
    most_frequent_type_per_district,
    ranked_districts,
    repeat_offender_mean_fine,
    top_category,
    top_quantile_fines,
    vehicle_share,
    write_analysis,
)
from src.clean import empty_clean_frame
from src.config import load_config
from src.validate import REJECTED_COLUMNS


def test_fine_statistics_and_threshold_mask():
    fines = np.array([100, 200, 300, 400, 500, 600], dtype=float)
    assert fine_statistics(fines) == {"mean": 350.0, "median": 350.0, "min": 100.0, "max": 600.0}
    assert fine_statistics(np.array([], dtype=float)) == {"mean": None, "median": None, "min": None, "max": None}
    mask = fines_above_mask(fines, 300)
    assert mask.tolist() == [False, False, False, True, True, True]
    assert int(mask.sum()) == 3


def test_counts_tie_break_by_name(indicator_frame):
    counts = count_by(indicator_frame["violation_type"], "violation_type")
    assert "سرعت غیرمجاز" < "پارک دوبل"
    assert top_category(counts, "violation_type") == {"violation_type": "سرعت غیرمجاز", "count": 3}
    assert int(counts["count"].sum()) == 6


def test_district_rank_excludes_blank_and_breaks_ties_by_name(indicator_frame):
    assert "منطقه 1" < "منطقه 2"
    top = ranked_districts(indicator_frame, limit=5)
    assert top["district"].tolist() == ["منطقه 1", "منطقه 2", "منطقه 3"]
    assert top["count"].tolist() == [2, 2, 1]
    assert top["rank"].tolist() == [1, 2, 3]
    assert top_category(ranked_districts(indicator_frame).drop(columns=["rank"]), "district") == {
        "district": "منطقه 1",
        "count": 2,
    }


def test_mean_fine_monthly_trend_and_vehicle_share(indicator_frame):
    means = mean_fine_by_violation_type(indicator_frame)
    speed = means.loc[means["violation_type"] == "سرعت غیرمجاز"].iloc[0]
    assert speed["count"] == 3
    assert speed["mean_fine"] == round(float(np.mean(np.array([100, 300, 600], dtype=float))), 2)

    trend = monthly_trend(indicator_frame)
    assert trend["month"].tolist() == ["2025-01", "2025-02", "2025-03"]
    assert trend["count"].tolist() == [2, 2, 2]
    assert trend["total_fine"].tolist() == [300.0, 700.0, 1100.0]
    assert counts_by_month(indicator_frame)["count"].tolist() == [2, 2, 2]

    shares = vehicle_share(indicator_frame)
    assert int(shares["count"].sum()) == 6
    # Each share is rounded to 6 decimals, so the sum can miss 1 by a few millionths.
    assert float(shares["share"].sum()) == pytest.approx(1, abs=1e-5)


def test_repeat_offenders_top_tail_and_coordinate_split(indicator_frame):
    repeat = repeat_offender_mean_fine(indicator_frame).set_index("is_repeat_offender")
    assert repeat.loc["true", "count"] == 3
    assert repeat.loc["true", "mean_fine"] == 333.33
    assert repeat.loc["false", "mean_fine"] == 366.67

    exact = float(np.quantile(indicator_frame["fine_amount"].to_numpy(dtype=float), 0.9, method="linear"))
    assert float(f"{exact:.2f}") == 550.0
    selected, cutoff = top_quantile_fines(indicator_frame, 0.9)
    assert cutoff == 550.0
    assert selected["violation_id"].tolist() == ["F"]

    above = fines_above_threshold(indicator_frame, 300)
    assert above["violation_id"].tolist() == ["F", "E", "D"]

    missing = missing_coordinate_rows(indicator_frame)
    assert missing["violation_id"].tolist() == ["E"]

    rejected = pd.DataFrame(
        [
            {
                "violation_id": "BAD",
                "latitude": "95",
                "longitude": "51.4",
                "reject_reason": "invalid_coordinates",
            }
        ]
    )
    invalid = invalid_coordinate_rows(rejected)
    assert invalid["violation_id"].tolist() == ["BAD"]
    assert invalid.loc[0, "latitude"] == "95"


def test_per_district_mode_breaks_ties_by_violation_type(indicator_frame):
    modes = most_frequent_type_per_district(indicator_frame)
    district_one = modes.loc[modes["district"] == "منطقه 1", "violation_type"].item()
    assert district_one == "سرعت غیرمجاز"
    blank = modes.loc[modes["district"] == "", "violation_type"].item()
    assert blank == "سرعت غیرمجاز"


def test_empty_analysis_writes_headers_and_null_stats(tmp_path):
    config = load_config(
        [
            "--raw-csv",
            str(tmp_path / "unused.csv"),
            "--analysis-dir",
            str(tmp_path / "analysis"),
            "--as-of",
            "2026-12-03T00:00:00Z",
        ]
    )
    rejected = pd.DataFrame(columns=list(REJECTED_COLUMNS))
    result = build_analysis(empty_clean_frame(), rejected, config, rows_read=0)
    write_analysis(result, tmp_path / "analysis")
    summary = json.loads((tmp_path / "analysis" / "analysis_summary.json").read_text(encoding="utf-8"))
    assert summary["questions"]["total_valid_violations"] == 0
    assert summary["fine_summary_rials"]["mean"] is None
    assert summary["questions"]["most_common_violation_type"] is None
    header = (tmp_path / "analysis" / "fine_summary.csv").read_text(encoding="utf-8").splitlines()[0]
    assert header == "stat,value"
