"""Configuration: environment defaults and CLI overrides."""

from __future__ import annotations

import pytest

from src.config import load_config


def test_cli_overrides_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("TV_FINE_THRESHOLD", "10")
    monkeypatch.setenv("TV_RAW_CSV", str(tmp_path / "from-env.csv"))
    config = load_config(
        [
            "--fine-threshold",
            "25",
            "--raw-csv",
            str(tmp_path / "from-cli.csv"),
            "--as-of",
            "2026-12-03T03:30:00+03:30",
        ]
    )
    assert config.fine_threshold == 25
    assert config.raw_csv == (tmp_path / "from-cli.csv").resolve()
    assert config.resolved_as_of() == "2026-12-03T00:00:00Z"


def test_environment_is_used_when_cli_is_omitted(monkeypatch):
    monkeypatch.setenv("TV_FINE_THRESHOLD", "10")
    monkeypatch.setenv("TV_TOP_FINE_QUANTILE", "0.8")
    config = load_config([])
    assert config.fine_threshold == 10
    assert config.top_fine_quantile == 0.8
    assert config.raw_csv.name == "traffic_violations.csv"


def test_bad_quantile_and_bad_bounds_are_rejected():
    with pytest.raises(ValueError, match="quantile"):
        load_config(["--top-fine-quantile", "1"])
    with pytest.raises(ValueError, match="lat_min"):
        load_config(["--lat-min", "50", "--lat-max", "10"])
