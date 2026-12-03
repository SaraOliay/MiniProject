"""Read the clean and rejected CSV files described by the data contract."""

from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

CLEAN_COLUMNS = (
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

REJECTED_EXTRA = ("reject_reason", "rejected_at")
REJECTED_COLUMNS = CLEAN_COLUMNS + REJECTED_EXTRA

_FINGERPRINT_FIELDS = CLEAN_COLUMNS + ("reject_reason",)


@dataclass(frozen=True)
class CleanRow:
    violation_id: str
    violation_date: datetime
    city: str
    district: str | None
    vehicle_type: str
    violation_type: str
    fine_amount: Decimal
    is_repeat_offender: bool
    latitude: float | None
    longitude: float | None

    def as_tuple(self) -> tuple:
        return (
            self.violation_id,
            self.violation_date,
            self.city,
            self.district,
            self.vehicle_type,
            self.violation_type,
            self.fine_amount,
            self.is_repeat_offender,
            self.latitude,
            self.longitude,
        )


@dataclass(frozen=True)
class RejectedRow:
    violation_id: str | None
    violation_date: str | None
    city: str | None
    district: str | None
    vehicle_type: str | None
    violation_type: str | None
    fine_amount: str | None
    is_repeat_offender: str | None
    latitude: str | None
    longitude: str | None
    reject_reason: str
    rejected_at: datetime
    row_fingerprint: str

    def as_tuple(self) -> tuple:
        return (
            self.violation_id,
            self.violation_date,
            self.city,
            self.district,
            self.vehicle_type,
            self.violation_type,
            self.fine_amount,
            self.is_repeat_offender,
            self.latitude,
            self.longitude,
            self.reject_reason,
            self.rejected_at,
            self.row_fingerprint,
        )


def read_clean_csv(path: Path) -> list[CleanRow]:
    rows: list[CleanRow] = []
    seen: dict[str, int] = {}
    for line_no, raw in _iter_rows(path, CLEAN_COLUMNS):
        row = _parse_clean_row(raw, line_no)
        previous = seen.get(row.violation_id)
        if previous is not None:
            raise ValueError(
                f"{path}: duplicate violation_id {row.violation_id!r} "
                f"on lines {previous} and {line_no}"
            )
        seen[row.violation_id] = line_no
        rows.append(row)
    return rows


def read_rejected_csv(path: Path) -> list[RejectedRow]:
    rows: list[RejectedRow] = []
    for line_no, raw in _iter_rows(path, REJECTED_COLUMNS):
        rows.append(_parse_rejected_row(raw, line_no, path))
    return rows


def _iter_rows(path: Path, expected: tuple[str, ...]):
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = tuple(reader.fieldnames or ())
        if fieldnames != expected:
            raise ValueError(
                f"{path}: expected columns {', '.join(expected)}; "
                f"got {', '.join(fieldnames) or 'no header'}"
            )
        for line_no, raw in enumerate(reader, start=2):
            yield line_no, raw


def _parse_clean_row(raw: dict[str, str | None], line_no: int) -> CleanRow:
    violation_id = _required(raw, "violation_id", line_no)
    city = _required(raw, "city", line_no)
    vehicle_type = _required(raw, "vehicle_type", line_no)
    violation_type = _required(raw, "violation_type", line_no)
    fine_text = _required(raw, "fine_amount", line_no)
    if not _is_two_decimal_amount(fine_text):
        raise ValueError(
            f"line {line_no}: fine_amount must be a non-negative decimal "
            f"with exactly two fractional digits, got {fine_text!r}"
        )
    flag = _required(raw, "is_repeat_offender", line_no)
    if flag not in {"true", "false"}:
        raise ValueError(
            f"line {line_no}: is_repeat_offender must be true or false, got {flag!r}"
        )
    date_text = _required(raw, "violation_date", line_no)
    try:
        violation_date = datetime.strptime(date_text, "%Y-%m-%dT%H:%M:%S")
    except ValueError as exc:
        raise ValueError(
            f"line {line_no}: violation_date must be YYYY-MM-DDTHH:MM:SS, "
            f"got {date_text!r}"
        ) from exc

    return CleanRow(
        violation_id=violation_id,
        violation_date=violation_date,
        city=city,
        district=_blank_to_none(raw.get("district")),
        vehicle_type=vehicle_type,
        violation_type=violation_type,
        fine_amount=Decimal(fine_text),
        is_repeat_offender=flag == "true",
        latitude=_optional_float(raw.get("latitude"), "latitude", line_no),
        longitude=_optional_float(raw.get("longitude"), "longitude", line_no),
    )


def _parse_rejected_row(
    raw: dict[str, str | None], line_no: int, path: Path
) -> RejectedRow:
    reason = _required(raw, "reject_reason", line_no)
    rejected_text = _required(raw, "rejected_at", line_no)
    try:
        rejected_at = datetime.strptime(rejected_text, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
    except ValueError as exc:
        raise ValueError(
            f"{path}: line {line_no}: rejected_at must be YYYY-MM-DDTHH:MM:SSZ, "
            f"got {rejected_text!r}"
        ) from exc

    original = {column: "" if raw.get(column) is None else str(raw.get(column)) for column in CLEAN_COLUMNS}
    original["reject_reason"] = reason
    payload = "\x1f".join(original[column] for column in _FINGERPRINT_FIELDS)
    fingerprint = hashlib.sha256(payload.encode("utf-8")).hexdigest()

    return RejectedRow(
        violation_id=_blank_to_none(original["violation_id"]),
        violation_date=_blank_to_none(original["violation_date"]),
        city=_blank_to_none(original["city"]),
        district=_blank_to_none(original["district"]),
        vehicle_type=_blank_to_none(original["vehicle_type"]),
        violation_type=_blank_to_none(original["violation_type"]),
        fine_amount=_blank_to_none(original["fine_amount"]),
        is_repeat_offender=_blank_to_none(original["is_repeat_offender"]),
        latitude=_blank_to_none(original["latitude"]),
        longitude=_blank_to_none(original["longitude"]),
        reject_reason=reason,
        rejected_at=rejected_at,
        row_fingerprint=fingerprint,
    )


def _required(raw: dict[str, str | None], column: str, line_no: int) -> str:
    value = _blank_to_none(raw.get(column))
    if value is None:
        raise ValueError(f"line {line_no}: {column} is empty")
    return value


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value)
    if text == "":
        return None
    return text


def _optional_float(value: str | None, column: str, line_no: int) -> float | None:
    text = _blank_to_none(value)
    if text is None:
        return None
    try:
        return float(text)
    except ValueError as exc:
        raise ValueError(f"line {line_no}: {column} is not a float, got {text!r}") from exc


def _is_two_decimal_amount(value: str) -> bool:
    if len(value) < 4 or value[0] == "-":
        return False
    whole, dot, fraction = value.partition(".")
    if dot != "." or len(fraction) != 2 or not fraction.isdigit():
        return False
    return whole.isdigit() and whole != ""
