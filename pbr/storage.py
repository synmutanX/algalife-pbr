"""SQLite storage for readings in the open PBR data format.

One table, one row per reading. Timestamps are stored as fixed-width canonical
ISO 8601 UTC text, so string comparison is also chronological. JSON export is
a list of schema-valid reading objects; CSV export has one header row and the
fields in ``FIELDS`` order. Both exports can be imported back.

Storage does not make data trustworthy: a record with ``source="simulated"``
is labelled simulated model output, not a measurement from a real reactor.
"""

from __future__ import annotations

import csv
import json
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import IO, TypeAlias

from pydantic import ValidationError

from .schema import ReadingRecord, as_utc, parse_timestamp

FIELDS: tuple[str, ...] = (
    "timestamp",
    "device_id",
    "quantity",
    "value",
    "unit",
    "source",
    "calibration_id",
    "firmware_version",
)

TimestampLike: TypeAlias = str | datetime
TextTarget: TypeAlias = str | Path | IO[str]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
    id INTEGER PRIMARY KEY,
    timestamp TEXT NOT NULL,
    device_id TEXT NOT NULL,
    quantity TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('simulated', 'measured')),
    calibration_id TEXT,
    firmware_version TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS readings_device_quantity_time
    ON readings (device_id, quantity, timestamp);
CREATE INDEX IF NOT EXISTS readings_time ON readings (timestamp);
"""

_INSERT = """
INSERT INTO readings
    (timestamp, device_id, quantity, value, unit, source, calibration_id,
     firmware_version)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
"""

_SELECT = f"SELECT {', '.join(FIELDS)} FROM readings"

_DEVICES = """
SELECT device_id,
       COUNT(*) AS readings,
       MIN(timestamp) AS first_timestamp,
       MAX(timestamp) AS last_timestamp,
       GROUP_CONCAT(DISTINCT quantity) AS quantities
FROM readings
GROUP BY device_id
ORDER BY device_id
"""


@contextmanager
def _text_writer(destination: TextTarget) -> Iterator[IO[str]]:
    if hasattr(destination, "write"):
        yield destination
        return
    with open(destination, "w", encoding="utf-8", newline="") as handle:
        yield handle


@contextmanager
def _text_reader(source: TextTarget) -> Iterator[IO[str]]:
    if hasattr(source, "read"):
        yield source
        return
    with open(source, encoding="utf-8-sig") as handle:
        yield handle


def _storage_timestamp(value: datetime) -> str:
    """Return a fixed-width UTC timestamp, so text order is time order."""
    return as_utc(value).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _row(record: ReadingRecord) -> tuple[object, ...]:
    data = record.model_dump(mode="json")
    data["timestamp"] = _storage_timestamp(record.timestamp)
    return tuple(data[name] for name in FIELDS)


def _record(row: sqlite3.Row) -> ReadingRecord:
    return ReadingRecord.model_validate({name: row[name] for name in FIELDS})


def _csv_row(record: ReadingRecord) -> dict[str, object]:
    row = record.model_dump(mode="json")
    row["calibration_id"] = row["calibration_id"] or ""
    return row


@dataclass(frozen=True)
class DeviceSummary:
    """Aggregate of one device's readings."""

    device_id: str
    readings: int
    first_timestamp: datetime
    last_timestamp: datetime
    quantities: tuple[str, ...]


class ReadingStore:
    """A SQLite database of readings.

    Use as a context manager, or call ``close()`` when finished. ``path``
    may be ``":memory:"`` for a temporary database.
    """

    def __init__(self, path: str | Path = "pbr.db") -> None:
        self.path = Path(path)
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(str(self.path))
        self._connection.row_factory = sqlite3.Row
        self._connection.executescript(_SCHEMA)

    def __enter__(self) -> ReadingStore:  # noqa: PYI034 - typing.Self needs Python 3.11
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def __repr__(self) -> str:
        return f"{type(self).__name__}({str(self.path)!r})"

    def close(self) -> None:
        """Close the database connection."""
        self._connection.close()

    def insert(self, record: ReadingRecord) -> int:
        """Insert one reading; return the number of rows inserted."""
        return self.insert_many([record])

    def insert_many(self, records: Iterable[ReadingRecord]) -> int:
        """Insert readings in one transaction; return the number inserted."""
        rows = [_row(record) for record in records]
        with self._connection:
            self._connection.executemany(_INSERT, rows)
        return len(rows)

    def count(self) -> int:
        """Return the total number of stored readings."""
        row = self._connection.execute("SELECT COUNT(*) FROM readings").fetchone()
        return int(row[0])

    def query(
        self,
        *,
        device_id: str | None = None,
        quantity: str | None = None,
        start: TimestampLike | None = None,
        end: TimestampLike | None = None,
        limit: int | None = None,
    ) -> list[ReadingRecord]:
        """Return readings ordered by timestamp, optionally filtered.

        ``start`` and ``end`` are inclusive and may be datetimes or ISO 8601
        strings in any timezone. ``limit`` caps the number of rows returned.
        """
        clauses: list[str] = []
        params: list[object] = []
        if device_id is not None:
            clauses.append("device_id = ?")
            params.append(device_id)
        if quantity is not None:
            clauses.append("quantity = ?")
            params.append(quantity)
        if start is not None:
            clauses.append("timestamp >= ?")
            params.append(_storage_timestamp(parse_timestamp(start)))
        if end is not None:
            clauses.append("timestamp <= ?")
            params.append(_storage_timestamp(parse_timestamp(end)))
        if limit is not None:
            if not isinstance(limit, int):
                raise TypeError(f"limit must be an integer, got {limit!r}")
            if limit < 0:
                raise ValueError(f"limit must be >= 0, got {limit!r}")

        sql = _SELECT
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY timestamp, id"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)

        rows = self._connection.execute(sql, params).fetchall()
        return [_record(row) for row in rows]

    def devices(self) -> list[DeviceSummary]:
        """Return one summary per device, ordered by ``device_id``."""
        rows = self._connection.execute(_DEVICES).fetchall()
        return [
            DeviceSummary(
                device_id=str(row["device_id"]),
                readings=int(row["readings"]),
                first_timestamp=parse_timestamp(row["first_timestamp"]),
                last_timestamp=parse_timestamp(row["last_timestamp"]),
                quantities=tuple(sorted(str(row["quantities"]).split(","))),
            )
            for row in rows
        ]

    def export_json(self, destination: TextTarget) -> int:
        """Write all readings as a JSON array; return the number written."""
        records = self.query()
        payload = [record.model_dump(mode="json") for record in records]
        with _text_writer(destination) as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        return len(records)

    def export_csv(self, destination: TextTarget) -> int:
        """Write all readings as CSV; return the number written."""
        records = self.query()
        with _text_writer(destination) as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            for record in records:
                writer.writerow(_csv_row(record))
        return len(records)

    def import_json(self, source: TextTarget) -> int:
        """Read a JSON array of readings, insert them; return the count."""
        with _text_reader(source) as handle:
            payload = json.load(handle)
        if not isinstance(payload, list):
            raise TypeError("JSON import expects an array of reading objects")

        records: list[ReadingRecord] = []
        for index, item in enumerate(payload):
            if not isinstance(item, dict):
                raise TypeError(f"JSON reading {index} is not an object")
            try:
                records.append(ReadingRecord.model_validate(item))
            except ValidationError as exc:
                raise ValueError(f"JSON reading {index} is invalid: {exc}") from exc
        return self.insert_many(records)

    def import_csv(self, source: TextTarget) -> int:
        """Read a CSV exported by this module, insert it; return the count."""
        records: list[ReadingRecord] = []
        with _text_reader(source) as handle:
            reader = csv.DictReader(handle)
            fieldnames = reader.fieldnames
            if fieldnames is None:
                raise ValueError("CSV import expects a header row")
            missing = [name for name in FIELDS if name not in fieldnames]
            if missing:
                raise ValueError(f"CSV header is missing: {', '.join(missing)}")
            for line_number, row in enumerate(reader, start=2):
                payload: dict[str, object] = {name: row.get(name) for name in FIELDS}
                if not payload["calibration_id"]:
                    payload["calibration_id"] = None
                try:
                    records.append(ReadingRecord.model_validate(payload))
                except ValidationError as exc:
                    raise ValueError(f"CSV line {line_number} is invalid: {exc}") from exc
        return self.insert_many(records)


__all__ = ["FIELDS", "DeviceSummary", "ReadingStore"]