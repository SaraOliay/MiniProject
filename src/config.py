"""Paths and thresholds, from the environment or the command line.

CLI arguments override environment variables. Environment variables override
the defaults. Relative paths are resolved from the current working directory.
The built-in default paths are anchored at the repository root, so the
pipeline still finds ``data/raw`` when it is launched from another directory
and no path is overridden.
"""

from __future__ import annotations

import argparse
import math
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

CONTRACT_VERSION = "1.0"

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Raw columns, in the order they are written to both output files.
RAW_COLUMNS: tuple[str, ...] = (
    "violation_id",
    "violation_date",
    "city",
    "district",
    "vehicle_type",
    "violation_type",
    "fine_amount",
    "is_repeat_offender",
    "latitude",
    "longitude",
)

# A blank value in any of these columns rejects the row.
REQUIRED_FIELDS: tuple[str, ...] = (
    "violation_id",
    "violation_date",
    "city",
    "vehicle_type",
    "violation_type",
    "fine_amount",
    "is_repeat_offender",
)

# A blank value is stored as null. It does not reject the row.
NULLABLE_FIELDS: tuple[str, ...] = ("district", "latitude", "longitude")

TEXT_COLUMNS: tuple[str, ...] = ("city", "district", "vehicle_type", "violation_type")

# Padded geographic box around Iran. It is the default validation range,
# not a legal border. Tehran, Mashhad, Karaj, Isfahan, and Shiraz sit inside it.
DEFAULT_LAT_MIN = 24.5
DEFAULT_LAT_MAX = 40.0
DEFAULT_LON_MIN = 44.0
DEFAULT_LON_MAX = 63.5
DEFAULT_FINE_THRESHOLD = 1_000_000.0
DEFAULT_TOP_FINE_QUANTILE = 0.9

ENV_RAW_CSV = "TV_RAW_CSV"
ENV_CLEAN_CSV = "TV_CLEAN_CSV"
ENV_REJECTED_CSV = "TV_REJECTED_CSV"
ENV_ANALYSIS_DIR = "TV_ANALYSIS_DIR"
ENV_LOG_DIR = "TV_LOG_DIR"
ENV_FINE_THRESHOLD = "TV_FINE_THRESHOLD"
ENV_LAT_MIN = "TV_LAT_MIN"
ENV_LAT_MAX = "TV_LAT_MAX"
ENV_LON_MIN = "TV_LON_MIN"
ENV_LON_MAX = "TV_LON_MAX"
ENV_TOP_FINE_QUANTILE = "TV_TOP_FINE_QUANTILE"
ENV_AS_OF = "TV_AS_OF"


@dataclass(frozen=True)
class CoordinateBounds:
    """Inclusive latitude and longitude limits, in decimal degrees."""

    lat_min: float
    lat_max: float
    lon_min: float
    lon_max: float

    def validate(self) -> None:
        """Raise ValueError when a minimum is not strictly below its maximum."""
        if self.lat_min >= self.lat_max:
            raise ValueError(
                f"lat_min ({self.lat_min}) must be less than lat_max ({self.lat_max})."
            )
        if self.lon_min >= self.lon_max:
            raise ValueError(
                f"lon_min ({self.lon_min}) must be less than lon_max ({self.lon_max})."
            )


@dataclass(frozen=True)
class Config:
    """Resolved settings for one pipeline run."""

    raw_csv: Path
    clean_csv: Path
    rejected_csv: Path
    analysis_dir: Path
    log_dir: Path
    fine_threshold: float
    bounds: CoordinateBounds
    top_fine_quantile: float
    as_of: str | None

    @property
    def log_file(self) -> Path:
        """Log file written by the CLI. The directory is created on startup."""
        return self.log_dir / "pipeline.log"

    def resolved_as_of(self) -> str:
        """UTC timestamp stored on every rejected row.

        ``TV_AS_OF`` / ``--as-of`` freezes the value so a rerun is byte-for-byte
        identical. When neither is set, the timestamp is the current UTC time
        and is the only field that changes between runs.
        """
        if self.as_of is None:
            return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return normalize_timestamp(self.as_of)


def normalize_timestamp(value: str) -> str:
    """Normalize an ISO-8601 timestamp to ``YYYY-MM-DDTHH:MM:SSZ`` (UTC)."""
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(
            f"Could not parse timestamp {value!r}. Use ISO-8601, for example 2026-12-03T00:00:00Z."
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    else:
        parsed = parsed.astimezone(timezone.utc)
    return parsed.strftime("%Y-%m-%dT%H:%M:%SZ")


def project_path(*parts: str) -> Path:
    """Return an absolute path under the repository root."""
    return PROJECT_ROOT.joinpath(*parts)


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser. Defaults are applied later, from the environment."""
    parser = argparse.ArgumentParser(
        prog="python -m src.main",
        description=(
            "Clean the traffic-violations CSV and write the Person 1 outputs: "
            "a contract-compliant clean file, a rejected-row file, and pandas/numpy analysis tables."
        ),
    )
    parser.add_argument("--raw-csv", default=None, help=f"Raw CSV path. Env {ENV_RAW_CSV}.")
    parser.add_argument("--clean-csv", default=None, help=f"Clean CSV path. Env {ENV_CLEAN_CSV}.")
    parser.add_argument(
        "--rejected-csv", default=None, help=f"Rejected CSV path. Env {ENV_REJECTED_CSV}."
    )
    parser.add_argument(
        "--analysis-dir", default=None, help=f"Analysis output directory. Env {ENV_ANALYSIS_DIR}."
    )
    parser.add_argument("--log-dir", default=None, help=f"Log directory. Env {ENV_LOG_DIR}.")
    parser.add_argument(
        "--fine-threshold",
        default=None,
        type=float,
        help=f"Fines strictly above this many Rials are flagged. Env {ENV_FINE_THRESHOLD}. Default {DEFAULT_FINE_THRESHOLD:.0f}.",
    )
    parser.add_argument("--lat-min", default=None, type=float, help=f"Env {ENV_LAT_MIN}.")
    parser.add_argument("--lat-max", default=None, type=float, help=f"Env {ENV_LAT_MAX}.")
    parser.add_argument("--lon-min", default=None, type=float, help=f"Env {ENV_LON_MIN}.")
    parser.add_argument("--lon-max", default=None, type=float, help=f"Env {ENV_LON_MAX}.")
    parser.add_argument(
        "--top-fine-quantile",
        default=None,
        type=float,
        help=f"Upper-tail quantile, exclusive of 0 and 1. Env {ENV_TOP_FINE_QUANTILE}. Default {DEFAULT_TOP_FINE_QUANTILE}.",
    )
    parser.add_argument(
        "--as-of",
        default=None,
        help=f"UTC timestamp written to rejected_at. Env {ENV_AS_OF}. Default: current UTC time.",
    )
    return parser


def load_config(argv: list[str] | None = None) -> Config:
    """Load settings from argv, then the environment, then the built-in defaults."""
    args = build_parser().parse_args(argv)
    config = Config(
        raw_csv=_pick_path(args.raw_csv, ENV_RAW_CSV, project_path("data", "raw", "traffic_violations.csv")),
        clean_csv=_pick_path(
            args.clean_csv, ENV_CLEAN_CSV, project_path("data", "processed", "clean_violations.csv")
        ),
        rejected_csv=_pick_path(
            args.rejected_csv,
            ENV_REJECTED_CSV,
            project_path("data", "processed", "rejected_records.csv"),
        ),
        analysis_dir=_pick_path(
            args.analysis_dir, ENV_ANALYSIS_DIR, project_path("data", "processed", "analysis")
        ),
        log_dir=_pick_path(args.log_dir, ENV_LOG_DIR, project_path("logs")),
        fine_threshold=_pick_float(args.fine_threshold, ENV_FINE_THRESHOLD, DEFAULT_FINE_THRESHOLD),
        bounds=CoordinateBounds(
            lat_min=_pick_float(args.lat_min, ENV_LAT_MIN, DEFAULT_LAT_MIN),
            lat_max=_pick_float(args.lat_max, ENV_LAT_MAX, DEFAULT_LAT_MAX),
            lon_min=_pick_float(args.lon_min, ENV_LON_MIN, DEFAULT_LON_MIN),
            lon_max=_pick_float(args.lon_max, ENV_LON_MAX, DEFAULT_LON_MAX),
        ),
        top_fine_quantile=_pick_float(
            args.top_fine_quantile, ENV_TOP_FINE_QUANTILE, DEFAULT_TOP_FINE_QUANTILE
        ),
        as_of=_pick_text(args.as_of, ENV_AS_OF),
    )
    config.bounds.validate()
    if not math.isfinite(config.fine_threshold):
        raise ValueError("The fine threshold must be a finite number of Rials.")
    if not 0 < config.top_fine_quantile < 1:
        raise ValueError(
            f"The top-fine quantile must be between 0 and 1 (got {config.top_fine_quantile})."
        )
    # Parse a frozen timestamp up front so a bad --as-of fails before any file is written.
    if config.as_of is not None:
        normalize_timestamp(config.as_of)
    return config


def _resolve(value: str | Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    return path.resolve()


def _pick_path(cli_value: str | None, env_name: str, default: Path) -> Path:
    if cli_value is not None:
        return _resolve(cli_value)
    env_value = os.environ.get(env_name)
    if env_value:
        return _resolve(env_value)
    return default


def _pick_float(cli_value: float | None, env_name: str, default: float) -> float:
    if cli_value is not None:
        return float(cli_value)
    env_value = os.environ.get(env_name)
    if env_value:
        try:
            return float(env_value)
        except ValueError as exc:
            raise ValueError(f"Environment variable {env_name} must be a number, got {env_value!r}.") from exc
    return float(default)


def _pick_text(cli_value: str | None, env_name: str) -> str | None:
    if cli_value is not None and cli_value.strip():
        return cli_value.strip()
    env_value = os.environ.get(env_name)
    if env_value and env_value.strip():
        return env_value.strip()
    return None
