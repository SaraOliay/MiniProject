"""Pandas and NumPy answers for the clean violations, plus reject counts.

Indicators are pure functions so tests can call them with a small frame.
:func:`build_analysis` assembles every table. :func:`write_analysis` saves
CSV and one JSON summary under the analysis directory.

Monetary figures are rounded to 2 decimal Rials with Python's half-even
``round``. Shares are rounded to 6 decimal places. The same input therefore
produces the same files.
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path

import numpy as np
import pandas as pd

from src.clean import format_coordinate
from src.config import CONTRACT_VERSION, Config
from src.io_utils import write_csv
from src.validate import base_reason_counts, reason_counts

logger = logging.getLogger(__name__)

_MONEY_COLUMNS = {"mean_fine", "total_fine", "fine_amount", "value", "cutoff_rials"}


def count_by(series: pd.Series, column_name: str) -> pd.DataFrame:
    """Count values of ``series``. Nulls are counted as an empty string.

    Rows are sorted by count descending, then by the category name ascending,
    so a tie does not depend on the order of the input rows.
    """
    if len(series) == 0:
        return pd.DataFrame({column_name: pd.Series(dtype="object"), "count": pd.Series(dtype="int64")})
    values = series.fillna("").astype(str)
    counted = values.value_counts(dropna=False).rename_axis(column_name).reset_index(name="count")
    counted["count"] = counted["count"].astype(int)
    counted = counted.sort_values(["count", column_name], ascending=[False, True], kind="mergesort")
    return counted.reset_index(drop=True)


def fine_statistics(fines: np.ndarray) -> dict[str, float | None]:
    """Mean, median, min, and max of a fine array. Empty input returns nulls."""
    values = np.asarray(fines, dtype=float)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return {"mean": None, "median": None, "min": None, "max": None}
    return {
        "mean": round(float(np.mean(values)), 2),
        "median": round(float(np.median(values)), 2),
        "min": round(float(np.min(values)), 2),
        "max": round(float(np.max(values)), 2),
    }


def fines_above_mask(fines: np.ndarray, threshold: float) -> np.ndarray:
    """Boolean mask for fines strictly above ``threshold`` (Rials)."""
    values = np.asarray(fines, dtype=float)
    return values > float(threshold)


def mean_fine_by_violation_type(clean: pd.DataFrame) -> pd.DataFrame:
    """Mean fine and row count for each violation type, using ``numpy.mean``."""
    columns = ["violation_type", "mean_fine", "count"]
    if clean.empty:
        return pd.DataFrame(columns=columns)
    records = []
    for violation_type, part in clean.groupby("violation_type", dropna=False, sort=False):
        values = part["fine_amount"].to_numpy(dtype=float)
        records.append(
            {
                "violation_type": "" if pd.isna(violation_type) else str(violation_type),
                "mean_fine": round(float(np.mean(values)), 2),
                "count": int(values.size),
            }
        )
    frame = pd.DataFrame(records, columns=columns)
    frame = frame.sort_values(["mean_fine", "violation_type"], ascending=[False, True], kind="mergesort")
    return frame.reset_index(drop=True)


def monthly_trend(clean: pd.DataFrame) -> pd.DataFrame:
    """Count, mean fine, and total fine for each calendar month (``YYYY-MM``)."""
    columns = ["month", "count", "mean_fine", "total_fine"]
    if clean.empty:
        return pd.DataFrame(columns=columns)
    months = pd.to_datetime(clean["violation_date"]).dt.strftime("%Y-%m")
    frame = clean.assign(month=months)
    records = []
    for month, part in frame.groupby("month", dropna=False, sort=True):
        values = part["fine_amount"].to_numpy(dtype=float)
        records.append(
            {
                "month": str(month),
                "count": int(values.size),
                "mean_fine": round(float(np.mean(values)), 2),
                "total_fine": round(float(np.sum(values)), 2),
            }
        )
    return pd.DataFrame(records, columns=columns)


def counts_by_month(clean: pd.DataFrame) -> pd.DataFrame:
    """Violation counts by calendar month, sorted chronologically."""
    if clean.empty:
        return pd.DataFrame(columns=["month", "count"])
    months = pd.to_datetime(clean["violation_date"]).dt.strftime("%Y-%m")
    counted = count_by(months, "month")
    return counted.sort_values("month", kind="mergesort").reset_index(drop=True)


def vehicle_share(clean: pd.DataFrame) -> pd.DataFrame:
    """Count and share of each vehicle type. Shares are rounded to 6 decimals."""
    counted = count_by(clean["vehicle_type"] if not clean.empty else pd.Series(dtype="object"), "vehicle_type")
    if counted.empty:
        counted["share"] = pd.Series(dtype="float64")
        return counted
    total = int(counted["count"].sum())
    counted["share"] = (counted["count"] / total).round(6)
    return counted


def ranked_districts(clean: pd.DataFrame, limit: int | None = None) -> pd.DataFrame:
    """Rank non-blank districts by count. Blank district is excluded from the rank.

    Ties break by district name ascending. ``limit`` keeps the first N ranks.
    """
    series = clean["district"] if not clean.empty else pd.Series(dtype="object")
    counted = count_by(series, "district")
    ranked = counted[counted["district"].astype(str) != ""].reset_index(drop=True)
    if limit is not None:
        ranked = ranked.head(limit).reset_index(drop=True)
    ranked.insert(0, "rank", np.arange(1, len(ranked) + 1))
    return ranked


def most_frequent_type_per_district(clean: pd.DataFrame) -> pd.DataFrame:
    """Most common violation type inside each district, including a blank district.

    Ties break by ``violation_type`` ascending (Unicode code point order).
    """
    columns = ["district", "violation_type", "count"]
    if clean.empty:
        return pd.DataFrame(columns=columns)
    frame = clean.copy()
    frame["district"] = frame["district"].fillna("").astype(str)
    counted = (
        frame.groupby(["district", "violation_type"], dropna=False)
        .size()
        .reset_index(name="count")
    )
    counted["count"] = counted["count"].astype(int)
    counted = counted.sort_values(
        ["district", "count", "violation_type"],
        ascending=[True, False, True],
        kind="mergesort",
    )
    top = counted.groupby("district", sort=True, dropna=False).head(1)
    return top.loc[:, columns].reset_index(drop=True)


def repeat_offender_mean_fine(clean: pd.DataFrame) -> pd.DataFrame:
    """Mean fine for repeat offenders and for everyone else."""
    columns = ["is_repeat_offender", "count", "mean_fine"]
    if clean.empty:
        return pd.DataFrame(columns=columns)
    labels = np.where(clean["is_repeat_offender"].to_numpy(dtype=bool), "true", "false")
    frame = clean.assign(is_repeat_offender=labels)
    records = []
    for label, part in frame.groupby("is_repeat_offender", sort=True):
        values = part["fine_amount"].to_numpy(dtype=float)
        records.append(
            {
                "is_repeat_offender": str(label),
                "count": int(values.size),
                "mean_fine": round(float(np.mean(values)), 2),
            }
        )
    return pd.DataFrame(records, columns=columns)


def top_quantile_fines(clean: pd.DataFrame, quantile: float) -> tuple[pd.DataFrame, float | None]:
    """Rows whose fine is at or above the linear NumPy quantile.

    The cutoff used for the comparison is that quantile rounded to 2 decimal
    Rials, so the published cutoff and the selected rows describe one rule:
    ``fine_amount >= cutoff_rials``.
    """
    columns = ["violation_id", "violation_type", "district", "fine_amount"]
    if clean.empty:
        return pd.DataFrame(columns=columns), None
    values = clean["fine_amount"].to_numpy(dtype=float)
    exact = float(np.quantile(values, quantile, method="linear"))
    cutoff = float(f"{exact:.2f}")
    selected = clean.loc[values >= cutoff, columns].copy()
    selected["district"] = selected["district"].fillna("").astype(str)
    selected = selected.sort_values(
        ["fine_amount", "violation_id"],
        ascending=[False, True],
        kind="mergesort",
    )
    return selected.reset_index(drop=True), cutoff


def fines_above_threshold(clean: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Rows with ``fine_amount > threshold``, selected with a NumPy boolean mask."""
    columns = ["violation_id", "violation_type", "fine_amount"]
    if clean.empty:
        return pd.DataFrame(columns=columns)
    mask = fines_above_mask(clean["fine_amount"].to_numpy(dtype=float), threshold)
    selected = clean.loc[mask, columns].copy()
    selected = selected.sort_values(
        ["fine_amount", "violation_id"],
        ascending=[False, True],
        kind="mergesort",
    )
    return selected.reset_index(drop=True)


def missing_coordinate_rows(clean: pd.DataFrame) -> pd.DataFrame:
    """Clean rows where latitude or longitude is null."""
    columns = ["violation_id", "latitude", "longitude"]
    if clean.empty:
        return pd.DataFrame(columns=columns)
    mask = clean["latitude"].isna() | clean["longitude"].isna()
    selected = clean.loc[mask, columns].copy()
    selected = selected.sort_values("violation_id", kind="mergesort")
    return selected.reset_index(drop=True)


def invalid_coordinate_rows(rejected: pd.DataFrame) -> pd.DataFrame:
    """Rejected rows whose reason includes ``invalid_coordinates``.

    Latitude and longitude stay in the original raw text.
    """
    columns = ["violation_id", "latitude", "longitude", "reject_reason"]
    if rejected.empty or "reject_reason" not in rejected.columns:
        return pd.DataFrame(columns=columns)
    mask = rejected["reject_reason"].astype(str).str.contains("invalid_coordinates", regex=False)
    return rejected.loc[mask, columns].reset_index(drop=True)


def rejected_reason_frame(rejected: pd.DataFrame) -> pd.DataFrame:
    """One row per full reject-reason segment and its count."""
    if rejected.empty or "reject_reason" not in rejected.columns:
        return pd.DataFrame(columns=["reason", "count"])
    items = reason_counts(rejected["reject_reason"])
    return pd.DataFrame(items, columns=["reason", "count"])


def top_category(counts: pd.DataFrame, column_name: str) -> dict[str, object] | None:
    """Return the first row of a ``count_by`` frame, or None when it is empty."""
    if counts.empty:
        return None
    row = counts.iloc[0]
    return {column_name: row[column_name], "count": int(row["count"])}


def build_analysis(
    clean: pd.DataFrame,
    rejected: pd.DataFrame,
    config: Config,
    *,
    rows_read: int,
) -> dict[str, object]:
    """Compute every indicator. The returned dict is ready to write."""
    fines = clean["fine_amount"].to_numpy(dtype=float) if not clean.empty else np.array([], dtype=float)
    stats = fine_statistics(fines)
    by_type = count_by(clean["violation_type"] if not clean.empty else pd.Series(dtype="object"), "violation_type")
    by_district = count_by(clean["district"] if not clean.empty else pd.Series(dtype="object"), "district")
    by_vehicle = count_by(clean["vehicle_type"] if not clean.empty else pd.Series(dtype="object"), "vehicle_type")
    by_month = counts_by_month(clean)
    fine_by_type = mean_fine_by_violation_type(clean)
    trend = monthly_trend(clean)
    shares = vehicle_share(clean)
    top5 = ranked_districts(clean, limit=5)
    per_district = most_frequent_type_per_district(clean)
    repeat = repeat_offender_mean_fine(clean)
    top_tail, cutoff = top_quantile_fines(clean, config.top_fine_quantile)
    above = fines_above_threshold(clean, config.fine_threshold)
    missing_coords = missing_coordinate_rows(clean)
    invalid_coords = invalid_coordinate_rows(rejected)
    reason_frame = rejected_reason_frame(rejected)
    named_districts = ranked_districts(clean, limit=None).drop(columns=["rank"])

    repeat_lookup = {
        str(row["is_repeat_offender"]): {"count": int(row["count"]), "mean_fine": float(row["mean_fine"])}
        for _, row in repeat.iterrows()
    }
    fine_summary = pd.DataFrame(
        {
            "stat": ["mean", "median", "min", "max"],
            "value": [stats["mean"], stats["median"], stats["min"], stats["max"]],
        }
    )

    summary = {
        "contract_version": CONTRACT_VERSION,
        "rows_read": int(rows_read),
        "rows_valid": int(len(clean)),
        "rows_rejected": int(len(rejected)),
        "fine_threshold_rials": float(config.fine_threshold),
        "top_fine_quantile": float(config.top_fine_quantile),
        "quantile_method": "linear",
        "coordinate_bounds": {
            "lat_min": config.bounds.lat_min,
            "lat_max": config.bounds.lat_max,
            "lon_min": config.bounds.lon_min,
            "lon_max": config.bounds.lon_max,
        },
        "fine_summary_rials": stats,
        "questions": {
            "total_valid_violations": int(len(clean)),
            "most_common_violation_type": top_category(by_type, "violation_type"),
            "top_district": top_category(named_districts, "district"),
            "mean_fine_by_violation_type": _records(fine_by_type),
            "monthly_trend": _records(trend),
            "vehicle_share": _records(shares),
            "top_5_districts": _records(top5),
            "most_frequent_type_per_district": _records(per_district),
            "repeat_offender_vs_others_mean_fine": {
                "repeat_offender": repeat_lookup.get("true"),
                "other": repeat_lookup.get("false"),
            },
            "top_10_percent_fines": {
                "quantile": float(config.top_fine_quantile),
                "method": "linear",
                "rule": "fine_amount >= cutoff_rials",
                "cutoff_rials": cutoff,
                "count": int(len(top_tail)),
            },
            "rejected_counts_by_reason": _records(reason_frame),
            "rejected_counts_by_base_reason": base_reason_counts(
                rejected["reject_reason"] if not rejected.empty else pd.Series(dtype="object")
            ),
        },
        "fines_above_threshold": {
            "threshold_rials": float(config.fine_threshold),
            "rule": "fine_amount > threshold_rials",
            "count": int(len(above)),
        },
        "invalid_coordinates_count": int(len(invalid_coords)),
        "missing_coordinates_count": int(len(missing_coords)),
    }
    frames = {
        "counts_by_violation_type": by_type,
        "counts_by_district": by_district,
        "counts_by_vehicle_type": by_vehicle,
        "counts_by_month": by_month,
        "fine_summary": fine_summary,
        "mean_fine_by_violation_type": fine_by_type,
        "monthly_trend": trend,
        "vehicle_share": shares,
        "top5_districts": top5,
        "most_frequent_type_per_district": per_district,
        "repeat_offender_mean_fine": repeat,
        "top_10_percent_fines": top_tail,
        "fines_above_threshold": above,
        "invalid_coordinates": invalid_coords,
        "missing_coordinates": missing_coords,
        "rejected_counts_by_reason": reason_frame,
    }
    logger.info(
        "analysis rows_valid=%s rows_rejected=%s fines_above_threshold=%s top_quantile=%s invalid_coordinates=%s missing_coordinates=%s",
        len(clean),
        len(rejected),
        len(above),
        len(top_tail),
        len(invalid_coords),
        len(missing_coords),
    )
    return {"summary": summary, "frames": frames}


def write_analysis(result: dict[str, object], directory: Path | str) -> None:
    """Write each analysis frame as CSV and the summary as JSON."""
    destination = Path(directory)
    destination.mkdir(parents=True, exist_ok=True)
    frames: dict[str, pd.DataFrame] = result["frames"]  # type: ignore[assignment]
    for name, frame in frames.items():
        write_csv(_format_frame(frame), destination / f"{name}.csv")
    payload = _sanitize(result["summary"])
    json_path = destination / "analysis_summary.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _records(frame: pd.DataFrame) -> list[dict[str, object]]:
    if frame.empty:
        return []
    return [_sanitize(row) for row in frame.to_dict(orient="records")]


def _sanitize(value: object) -> object:
    if isinstance(value, dict):
        return {str(key): _sanitize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_sanitize(item) for item in value]
    if value is None:
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        if not math.isfinite(float(value)):
            return None
        return float(f"{float(value):.6f}")
    try:
        if pd.isna(value):
            return None
    except TypeError:
        pass
    return value


def _format_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Render money, shares, and coordinates in a stable lexical form."""
    rendered = frame.copy()
    for column in rendered.columns:
        if column in _MONEY_COLUMNS:
            rendered[column] = rendered[column].map(_format_money)
        elif column == "share":
            rendered[column] = rendered[column].map(lambda value: "" if _is_missing(value) else f"{float(value):.6f}")
        elif column in {"latitude", "longitude"} and pd.api.types.is_numeric_dtype(frame[column]):
            rendered[column] = rendered[column].map(format_coordinate)
    return rendered


def _format_money(value: object) -> str:
    if _is_missing(value):
        return ""
    return f"{float(value):.2f}"


def _is_missing(value: object) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except TypeError:
        return False
