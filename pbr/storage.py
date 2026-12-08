"""SQLite storage for readings and harvest events in the open PBR data format.

Two data tables: one row per reading and one row per harvest. Timestamps are
stored as fixed-width canonical ISO 8601 UTC text, so string comparison is also
chronological. JSON export is a list of schema-valid objects; CSV export has one
header row and the fields in ``FIELDS``/``HARVEST_FIELDS`` order. Both exports
can be imported back.

Devices are private until explicitly published. Exports default to the public
view (published devices only); pass ``published_only=False`` for a full local
backup. Storage does not make data trustworthy: a record with
``source="simulated"`` is labelled simulated model output, not a measurement
from a real reactor.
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

from .schema import (
    HARVEST_FIELDS,
    HarvestRecord,
    ReadingRecord,
    as_utc,
    parse_timestamp,
)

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
CREATE TABLE IF NOT EXISTS harvests (
    id INTEGER PRIMARY KEY,
    timestamp TEXT NOT NULL,
    device_id TEXT NOT NULL,
    wet_mass_g REAL NOT NULL,
    dry_mass_g REAL,
    method TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('simulated', 'measured'))
);
CREATE INDEX IF NOT EXISTS harvests_device_time
    ON harvests (device_id, timestamp);
CREATE TABLE IF NOT EXISTS devices (
    device_id TEXT PRIMARY KEY,
    published INTEGER NOT NULL DEFAULT 0 CHECK (published IN (0, 1))
);
"""

_INSERT = """
INSERT INTO readings
    (timestamp, device_id, quantity, value, unit, source, calibration_id,
     firmware_version)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
"""

_SELECT = f"SELECT {', '.join(FIELDS)} FROM readings"

_HARVEST_INSERT = """
INSERT INTO harvests
    (timestamp, device_id, wet_mass_g, dry_mass_g, method, source)
VALUES (?, ?, ?, ?, ?, ?)
"""

_HARVEST_SELECT = f"SELECT {', '.join(HARVEST_FIELDS)} FROM harvests"

_DEVICES = """
SELECT r.device_id,
       COUNT(*) AS readings,
       MIN(r.timestamp) AS first_timestamp,
       MAX(r.timestamp) AS last_timestamp,
       GROUP_CONCAT(DISTINCT r.quantity) AS quantities,
       COALESCE(d.published, 0) AS published
FROM readings AS r
LEFT JOIN devices AS d ON d.device_id = r.device_id
GROUP BY r.device_id
ORDER BY r.device_id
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


def _harvest_row(record: HarvestRecord) -> tuple[object, ...]:
    data = record.model_dump(mode="json")
    data["timestamp"] = _storage_timestamp(record.timestamp)
    return tuple(data[name] for name in HARVEST_FIELDS)


def _harvest_record(row: sqlite3.Row) -> HarvestRecord:
    return HarvestRecord.model_validate({name: row[name] for name in HARVEST_FIELDS})


def _harvest_csv_row(record: HarvestRecord) -> dict[str, object]:
    row = record.model_dump(mode="json")
    if row["dry_mass_g"] is None:
        row["dry_mass_g"] = ""
    return row


def _limit_value(limit: int | None) -> int | None:
    if limit is None:
        return None
    if not isinstance(limit, int):
        raise TypeError(f"limit must be an integer, got {limit!r}")
    if limit < 0:
        raise ValueError(f"limit must be >= 0, got {limit!r}")
    return limit


def _device_key(device_id: str) -> str:
    if not isinstance(device_id, str) or not device_id.strip():
        raise ValueError("device_id must be a non-empty string")
    return device_id


@dataclass(frozen=True)
class DeviceSummary:
    """Aggregate of one device's readings."""

    device_id: str
    readings: int
    first_timestamp: datetime
    last_timestamp: datetime
    quantities: tuple[str, ...]
    published: bool = False


@dataclass(frozen=True)
class Withdrawal:
    """Counts deleted by ``ReadingStore.withdraw()``."""

    readings: int
    harvests: int


class ReadingStore:
    """A SQLite database of readings and harvest events.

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

    def set_published(self, device_id: str, published: bool = True) -> None:
        """Publish or unpublish one device; unpublished is the default."""
        key = _device_key(device_id)
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO devices (device_id, published) VALUES (?, ?)
                ON CONFLICT(device_id) DO UPDATE SET published = excluded.published
                """,
                (key, int(published)),
            )

    def is_published(self, device_id: str) -> bool:
        """Return whether the device is published (False if no row exists)."""
        key = _device_key(device_id)
        row = self._connection.execute(
            "SELECT published FROM devices WHERE device_id = ?", (key,)
        ).fetchone()
        return bool(row[0]) if row is not None else False

    def withdraw(self, device_id: str) -> Withdrawal:
        """Delete one device's readings, harvests, and publish row.

        Returns the number of readings and harvests deleted.
        """
        key = _device_key(device_id)
        with self._connection:
            deleted_readings = self._connection.execute(
                "DELETE FROM readings WHERE device_id = ?", (key,)
            ).rowcount
            deleted_harvests = self._connection.execute(
                "DELETE FROM harvests WHERE device_id = ?", (key,)
            ).rowcount
            self._connection.execute("DELETE FROM devices WHERE device_id = ?", (key,))
        return Withdrawal(readings=deleted_readings, harvests=deleted_harvests)

    def query(
        self,
        *,
        device_id: str | None = None,
        quantity: str | None = None,
        start: TimestampLike | None = None,
        end: TimestampLike | None = None,
        limit: int | None = None,
        published_only: bool = False,
    ) -> list[ReadingRecord]:
        """Return readings ordered by timestamp, optionally filtered.

        ``start`` and ``end`` are inclusive and may be datetimes or ISO 8601
        strings in any timezone. ``limit`` caps the number of rows returned.
        With ``published_only``, only readings from published devices are
        returned.
        """
        clauses: list[str] = []
        params: list[object] = []
        if published_only:
            clauses.append(
                "device_id IN (SELECT device_id FROM devices WHERE published = 1)"
            )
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
        limit = _limit_value(limit)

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
                published=bool(row["published"]),
            )
            for row in rows
        ]

    def export_json(self, destination: TextTarget, *, published_only: bool = True) -> int:
        """Write readings as a JSON array; return the number written.

        The default is the public export, which includes published devices
        only. Pass ``published_only=False`` for a full local backup.
        """
        records = self.query(published_only=published_only)
        payload = [record.model_dump(mode="json") for record in records]
        with _text_writer(destination) as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        return len(records)

    def export_csv(self, destination: TextTarget, *, published_only: bool = True) -> int:
        """Write readings as CSV; return the number written.

        The default is the public export, which includes published devices
        only. Pass ``published_only=False`` for a full local backup.
        """
        records = self.query(published_only=published_only)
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

    def add_harvest(self, record: HarvestRecord) -> int:
        """Insert one harvest event; return the number of rows inserted."""
        return self.add_harvests([record])

    def add_harvests(self, records: Iterable[HarvestRecord]) -> int:
        """Insert harvest events in one transaction; return the number inserted."""
        rows = [_harvest_row(record) for record in records]
        with self._connection:
            self._connection.executemany(_HARVEST_INSERT, rows)
        return len(rows)

    def count_harvests(self) -> int:
        """Return the total number of stored harvest events."""
        row = self._connection.execute("SELECT COUNT(*) FROM harvests").fetchone()
        return int(row[0])

    def harvests(
        self,
        *,
        device_id: str | None = None,
        start: TimestampLike | None = None,
        end: TimestampLike | None = None,
        limit: int | None = None,
        published_only: bool = False,
    ) -> list[HarvestRecord]:
        """Return harvest events ordered by timestamp, optionally filtered.

        ``start`` and ``end`` are inclusive and may be datetimes or ISO 8601
        strings in any timezone. ``limit`` caps the number of rows returned.
        With ``published_only``, only harvests from published devices are
        returned.
        """
        clauses: list[str] = []
        params: list[object] = []
        if published_only:
            clauses.append(
                "device_id IN (SELECT device_id FROM devices WHERE published = 1)"
            )
        if device_id is not None:
            clauses.append("device_id = ?")
            params.append(device_id)
        if start is not None:
            clauses.append("timestamp >= ?")
            params.append(_storage_timestamp(parse_timestamp(start)))
        if end is not None:
            clauses.append("timestamp <= ?")
            params.append(_storage_timestamp(parse_timestamp(end)))
        limit = _limit_value(limit)

        sql = _HARVEST_SELECT
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY timestamp, id"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)

        rows = self._connection.execute(sql, params).fetchall()
        return [_harvest_record(row) for row in rows]

    def export_harvests_json(
        self, destination: TextTarget, *, published_only: bool = True
    ) -> int:
        """Write harvest events as a JSON array; return the number written.

        The default is the public export, which includes published devices
        only. Pass ``published_only=False`` for a full local backup.
        """
        records = self.harvests(published_only=published_only)
        payload = [record.model_dump(mode="json") for record in records]
        with _text_writer(destination) as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        return len(records)

    def export_harvests_csv(
        self, destination: TextTarget, *, published_only: bool = True
    ) -> int:
        """Write harvest events as CSV; return the number written.

        The default is the public export, which includes published devices
        only. Pass ``published_only=False`` for a full local backup.
        """
        records = self.harvests(published_only=published_only)
        with _text_writer(destination) as handle:
            writer = csv.DictWriter(
                handle, fieldnames=HARVEST_FIELDS, lineterminator="\n"
            )
            writer.writeheader()
            for record in records:
                writer.writerow(_harvest_csv_row(record))
        return len(records)

    def import_harvests_json(self, source: TextTarget) -> int:
        """Read a JSON array of harvest events, insert them; return the count."""
        with _text_reader(source) as handle:
            payload = json.load(handle)
        if not isinstance(payload, list):
            raise TypeError("JSON import expects an array of harvest objects")

        records: list[HarvestRecord] = []
        for index, item in enumerate(payload):
            if not isinstance(item, dict):
                raise TypeError(f"JSON harvest {index} is not an object")
            try:
                records.append(HarvestRecord.model_validate(item))
            except ValidationError as exc:
                raise ValueError(f"JSON harvest {index} is invalid: {exc}") from exc
        return self.add_harvests(records)

    def import_harvests_csv(self, source: TextTarget) -> int:
        """Read a CSV exported by this module, insert it; return the count."""
        records: list[HarvestRecord] = []
        with _text_reader(source) as handle:
            reader = csv.DictReader(handle)
            fieldnames = reader.fieldnames
            if fieldnames is None:
                raise ValueError("CSV import expects a header row")
            missing = [name for name in HARVEST_FIELDS if name not in fieldnames]
            if missing:
                raise ValueError(f"CSV header is missing: {', '.join(missing)}")
            for line_number, row in enumerate(reader, start=2):
                payload: dict[str, object] = {
                    name: row.get(name) for name in HARVEST_FIELDS
                }
                if not payload["dry_mass_g"]:
                    payload["dry_mass_g"] = None
                try:
                    records.append(HarvestRecord.model_validate(payload))
                except ValidationError as exc:
                    raise ValueError(f"CSV line {line_number} is invalid: {exc}") from exc
        return self.add_harvests(records)


__all__ = ["FIELDS", "HARVEST_FIELDS", "DeviceSummary", "ReadingStore", "Withdrawal"]
