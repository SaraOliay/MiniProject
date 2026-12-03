"""Command-line entry point for the Person 1 pipeline.

Runs extract, validate, clean, and analysis. Writes outputs only after every
stage has finished in memory, so a failed read does not replace the previous
clean file. Prints and logs the counts of rows read, rows kept, and rows rejected.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from src.analysis import build_analysis, write_analysis
from src.clean import clean_records, write_clean_csv
from src.config import Config, load_config
from src.extract import ExtractError, extract_csv
from src.validate import reason_counts, validate_records, write_rejected_csv

# Fixed name so `python -m src.main` still logs under the `src` handler.
# `__name__` is `__main__` in that case, which would bypass the file handler.
logger = logging.getLogger("src.main")


def configure_logging(log_file: Path) -> None:
    """Send INFO logs to stdout and to ``log_file`` (replaced on each run)."""
    pipeline_logger = logging.getLogger("src")
    pipeline_logger.setLevel(logging.INFO)
    for handler in list(pipeline_logger.handlers):
        handler.close()
        pipeline_logger.removeHandler(handler)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    log_file.parent.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(log_file, mode="w", encoding="utf-8")
    stream_handler = logging.StreamHandler(sys.stdout)
    file_handler.setFormatter(formatter)
    stream_handler.setFormatter(formatter)
    pipeline_logger.addHandler(file_handler)
    pipeline_logger.addHandler(stream_handler)
    pipeline_logger.propagate = True


def run_pipeline(config: Config) -> dict[str, object]:
    """Run every stage and return the row counts.

    Raises:
        ExtractError: the raw file is missing, empty, or has the wrong columns.
        CleanError: a row marked valid could not be converted.
    """
    as_of = config.resolved_as_of()
    logger.info(
        "pipeline start raw=%s fine_threshold=%s quantile=%s lat=[%s,%s] lon=[%s,%s] as_of=%s",
        config.raw_csv,
        config.fine_threshold,
        config.top_fine_quantile,
        config.bounds.lat_min,
        config.bounds.lat_max,
        config.bounds.lon_min,
        config.bounds.lon_max,
        as_of,
    )
    frame = extract_csv(config.raw_csv)
    valid, rejected = validate_records(
        frame,
        lat_min=config.bounds.lat_min,
        lat_max=config.bounds.lat_max,
        lon_min=config.bounds.lon_min,
        lon_max=config.bounds.lon_max,
        as_of=as_of,
    )
    cleaned = clean_records(valid)
    analysis = build_analysis(cleaned, rejected, config, rows_read=len(frame))
    write_rejected_csv(rejected, config.rejected_csv)
    write_clean_csv(cleaned, config.clean_csv)
    write_analysis(analysis, config.analysis_dir)

    reason_items = reason_counts(rejected["reject_reason"]) if not rejected.empty else []
    summary: dict[str, object] = {
        "rows_read": int(len(frame)),
        "rows_valid": int(len(cleaned)),
        "rows_rejected": int(len(rejected)),
        "reject_reason_counts": reason_items,
        "as_of": as_of,
        "clean_csv": str(config.clean_csv),
        "rejected_csv": str(config.rejected_csv),
        "analysis_dir": str(config.analysis_dir),
    }
    logger.info(
        "rows_read=%s rows_valid=%s rows_rejected=%s",
        summary["rows_read"],
        summary["rows_valid"],
        summary["rows_rejected"],
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, run the pipeline, and print the row counts."""
    try:
        config = load_config(argv)
    except ValueError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    configure_logging(config.log_file)
    try:
        summary = run_pipeline(config)
    except ExtractError as exc:
        logger.error("%s", exc)
        print(f"Pipeline failed: {exc}", file=sys.stderr)
        return 1

    print(f"rows_read={summary['rows_read']}")
    print(f"rows_valid={summary['rows_valid']}")
    print(f"rows_rejected={summary['rows_rejected']}")
    reason_items = summary["reject_reason_counts"]
    assert isinstance(reason_items, list)
    for reason, count in reason_items:
        print(f"reject_reason {reason}={count}")
    print(f"clean_csv={summary['clean_csv']}")
    print(f"rejected_csv={summary['rejected_csv']}")
    print(f"analysis_dir={summary['analysis_dir']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
