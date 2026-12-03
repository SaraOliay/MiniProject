"""Logging to stderr and logs/pipeline.log. Passwords are never written."""

from __future__ import annotations

import logging
from pathlib import Path


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def configure_logging() -> None:
    log_dir = project_root() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(log_dir / "pipeline.log", encoding="utf-8"),
        ],
        force=True,
    )
