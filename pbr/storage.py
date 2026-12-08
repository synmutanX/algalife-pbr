"""SQLite storage for readings and harvest events in the open PBR data format.

Two data tables: one row per reading and one row per harvest. Timestamps are
stored as fixed-width canonical ISO 8601 UTC text, so string comparison is also
chronological. JSON export is a list of schema-valid objects; CSV export has one
header row and the fields in ``FIELDS``/``HARVEST_FIELDS`` order. Both exports
can be imported back.

Devices have a sharing tier: ``private`` (the default), ``cooperative``, or
``public``. Public exports include only public-tier devices; pass
``public_only=False`` for a full local backup. Every tier change appends a
consent record with a self-declared author. A device may also carry a coarse
district-level ``area_code``, never GPS coordinates. Databases from older
versions that used a boolean ``published`` flag migrate automatically on open,
mapping published to public and unpublished to private. Storage does not make
data trustworthy: a record with ``source="simulated"`` is labelled simulated
model output, not a measurement from a real reactor.
"""

from __future__ import annotations

import csv
import json
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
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

SHARING_TIERS: tuple[str, ...] = ("private", "cooperative", "public")

TimestampLike: TypeAlias = str | datetime
TextTarget: TypeAlias = str | Path | IO[str]

_DEVICES_TABLE = """
CREATE TABLE IF NOT EXISTS devices (
    device_id TEXT PRIMARY KEY,
    sharing_tier TEXT NOT NULL DEFAULT 'private'
        CHECK (sharing_tier IN ('private', 'cooperative', 'public')),
    area_code TEXT
);
"""

_SCHEMA = f"""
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
{_DEVICES_TABLE}
CREATE TABLE IF NOT EXISTS consents (
    id INTEGER PRIMARY KEY,
    device_id TEXT NOT NULL,
    sharing_tier TEXT NOT NULL
        CHECK (sharing_tier IN ('private', 'cooperative', 'public')),
    changed_at TEXT NOT NULL,
    changed_by TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS consents_device_time
    ON consents (device_id, changed_at);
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
       COALESCE(d.sharing_tier, 'private') AS sharing_tier,
       d.area_code AS area_code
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


def _area_code_value(area_code: str | None) -> str | None:
    if area_code is None:
        return None
    if not isinstance(area_code, str):
        raise TypeError(f"area_code must be a string or None, got {area_code!r}")
    cleaned = area_code.strip()
    if not cleaned:
        return None
    if len(cleaned) > 64:
        raise ValueError(f"area_code must be at most 64 characters, got {len(cleaned)}")
    has_control = any(
        ord(character) < 32 or 127 <= ord(character) <= 159 for character in cleaned
    )
    if has_control:
        raise ValueError("area_code must not contain control characters")
    return cleaned


def _migrate_devices(connection: sqlite3.Connection) -> None:
    """Upgrade a legacy ``devices(device_id, published)`` table in place.

    ``published=1`` becomes ``public`` and ``published=0`` becomes ``private``.
    No consent rows are fabricated, because a database with the old flag kept
    no consent history. A fresh schema has no ``published`` column, so this is
    a no-op there and on every later open.
    """
    columns = {row[1] for row in connection.execute("PRAGMA table_info(devices)")}
    if "published" not in columns:
        return
    with connection:
        connection.execute("ALTER TABLE devices RENAME TO devices_legacy")
        connection.execute(_DEVICES_TABLE)
        connection.execute(
            """
            INSERT INTO devices (device_id, sharing_tier, area_code)
            SELECT device_id,
                   CASE WHEN published = 1 THEN 'public' ELSE 'private' END,
                   NULL
            FROM devices_legacy
            """
        )
        connection.execute("DROP TABLE devices_legacy")


@dataclass(frozen=True)
class DeviceSummary:
    """Aggregate of one device's readings."""

    device_id: str
    readings: int
    first_timestamp: datetime
    last_timestamp: datetime
    quantities: tuple[str, ...]
    sharing_tier: str = "private"
    area_code: str | None = None


@dataclass(frozen=True)
class Consent:
    """One recorded sharing-tier change for a device."""

    device_id: str
    sharing_tier: str
    changed_at: datetime
    changed_by: str


@dataclass(frozen=True)
class Withdrawal:
    """Counts deleted by ``ReadingStore.withdraw()``."""

    readings: int
    harvests: int


@dataclass(frozen=True)
class AreaHarvest:
    """A harvest event from a device that shares a coarse area code."""

    area_code: str
    harvest: HarvestRecord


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
        _migrate_devices(self._connection)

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

    def set_sharing_tier(
        self, device_id: str, tier: str, *, changed_by: str = "owner"
    ) -> None:
        """Set a device's sharing tier and append a consent record.

        ``tier`` must be one of ``SHARING_TIERS``. ``changed_by`` is a
        self-declared name and is stored trimmed.
        """
        key = _device_key(device_id)
        if tier not in SHARING_TIERS:
            raise ValueError(
                f"sharing_tier must be one of {', '.join(SHARING_TIERS)}, got {tier!r}"
            )
        if not isinstance(changed_by, str) or not changed_by.strip():
            raise ValueError("changed_by must be a non-empty string")
        author = changed_by.strip()
        changed_at = _storage_timestamp(datetime.now(timezone.utc))
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO devices (device_id, sharing_tier) VALUES (?, ?)
                ON CONFLICT(device_id) DO UPDATE SET sharing_tier = excluded.sharing_tier
                """,
                (key, tier),
            )
            self._connection.execute(
                """
                INSERT INTO consents (device_id, sharing_tier, changed_at, changed_by)
                VALUES (?, ?, ?, ?)
                """,
                (key, tier, changed_at, author),
            )

    def get_sharing_tier(self, device_id: str) -> str:
        """Return the device's sharing tier, or ``"private"`` if none is set."""
        key = _device_key(device_id)
        row = self._connection.execute(
            "SELECT sharing_tier FROM devices WHERE device_id = ?", (key,)
        ).fetchone()
        return str(row[0]) if row is not None else "private"

    def set_area_code(self, device_id: str, area_code: str | None) -> None:
        """Set a device's coarse area code; empty or whitespace clears it."""
        key = _device_key(device_id)
        value = _area_code_value(area_code)
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO devices (device_id, area_code) VALUES (?, ?)
                ON CONFLICT(device_id) DO UPDATE SET area_code = excluded.area_code
                """,
                (key, value),
            )

    def get_area_code(self, device_id: str) -> str | None:
        """Return the device's area code, or ``None`` if none is set."""
        key = _device_key(device_id)
        row = self._connection.execute(
            "SELECT area_code FROM devices WHERE device_id = ?", (key,)
        ).fetchone()
        return None if row is None or row[0] is None else str(row[0])

    def consents(self, *, device_id: str | None = None) -> list[Consent]:
        """Return consent records ordered oldest first, optionally per device."""
        sql = "SELECT device_id, sharing_tier, changed_at, changed_by FROM consents"
        params: list[object] = []
        if device_id is not None:
            sql += " WHERE device_id = ?"
            params.append(_device_key(device_id))
        sql += " ORDER BY changed_at, id"
        rows = self._connection.execute(sql, params).fetchall()
        return [
            Consent(
                device_id=str(row["device_id"]),
                sharing_tier=str(row["sharing_tier"]),
                changed_at=parse_timestamp(row["changed_at"]),
                changed_by=str(row["changed_by"]),
            )
            for row in rows
        ]

    def withdraw(self, device_id: str) -> Withdrawal:
        """Delete one device's readings, harvests, sharing row, and consents.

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
            self._connection.execute("DELETE FROM consents WHERE device_id = ?", (key,))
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
        public_only: bool = False,
    ) -> list[ReadingRecord]:
        """Return readings ordered by timestamp, optionally filtered.

        ``start`` and ``end`` are inclusive and may be datetimes or ISO 8601
        strings in any timezone. ``limit`` caps the number of rows returned.
        With ``public_only``, only readings from public-tier devices are
        returned.
        """
        clauses: list[str] = []
        params: list[object] = []
        if public_only:
            clauses.append(
                "device_id IN (SELECT device_id FROM devices WHERE sharing_tier = 'public')"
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
                sharing_tier=str(row["sharing_tier"]),
                area_code=(
                    None if row["area_code"] is None else str(row["area_code"])
                ),
            )
            for row in rows
        ]

    def export_json(
        self, destination: TextTarget, *, public_only: bool = True
    ) -> int:
        """Write readings as a JSON array; return the number written.

        The default is the public export, which includes public-tier devices
        only. Pass ``public_only=False`` for a full local backup.
        """
        records = self.query(public_only=public_only)
        payload = [record.model_dump(mode="json") for record in records]
        with _text_writer(destination) as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        return len(records)

    def export_csv(
        self, destination: TextTarget, *, public_only: bool = True
    ) -> int:
        """Write readings as CSV; return the number written.

        The default is the public export, which includes public-tier devices
        only. Pass ``public_only=False`` for a full local backup.
        """
        records = self.query(public_only=public_only)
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
        public_only: bool = False,
    ) -> list[HarvestRecord]:
        """Return harvest events ordered by timestamp, optionally filtered.

        ``start`` and ``end`` are inclusive and may be datetimes or ISO 8601
        strings in any timezone. ``limit`` caps the number of rows returned.
        With ``public_only``, only harvests from public-tier devices are
        returned.
        """
        clauses: list[str] = []
        params: list[object] = []
        if public_only:
            clauses.append(
                "device_id IN (SELECT device_id FROM devices WHERE sharing_tier = 'public')"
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

    def shared_harvests(self, *, area_code: str | None = None) -> list[AreaHarvest]:
        """Return harvests from cooperative and public devices with an area.

        Only devices whose sharing tier is ``cooperative`` or ``public`` and
        whose ``area_code`` is set are included. A blank ``area_code`` filter
        is an error, never a request for every area.
        """
        cleaned_area: str | None = None
        if area_code is not None:
            cleaned_area = _area_code_value(area_code)
            if cleaned_area is None:
                raise ValueError("area_code must be a non-empty string")
        columns = ", ".join(f"h.{name}" for name in HARVEST_FIELDS)
        sql = (
            f"SELECT {columns}, d.area_code AS area_code "
            "FROM harvests AS h "
            "JOIN devices AS d ON d.device_id = h.device_id "
            "WHERE d.sharing_tier IN ('cooperative', 'public') "
            "AND d.area_code IS NOT NULL"
        )
        params: list[object] = []
        if cleaned_area is not None:
            sql += " AND d.area_code = ?"
            params.append(cleaned_area)
        sql += " ORDER BY h.timestamp, h.id"
        rows = self._connection.execute(sql, params).fetchall()
        return [
            AreaHarvest(
                area_code=str(row["area_code"]),
                harvest=_harvest_record(row),
            )
            for row in rows
        ]

    def export_harvests_json(
        self, destination: TextTarget, *, public_only: bool = True
    ) -> int:
        """Write harvest events as a JSON array; return the number written.

        The default is the public export, which includes public-tier devices
        only. Pass ``public_only=False`` for a full local backup.
        """
        records = self.harvests(public_only=public_only)
        payload = [record.model_dump(mode="json") for record in records]
        with _text_writer(destination) as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        return len(records)

    def export_harvests_csv(
        self, destination: TextTarget, *, public_only: bool = True
    ) -> int:
        """Write harvest events as CSV; return the number written.

        The default is the public export, which includes public-tier devices
        only. Pass ``public_only=False`` for a full local backup.
        """
        records = self.harvests(public_only=public_only)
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


__all__ = [
    "FIELDS",
    "HARVEST_FIELDS",
    "SHARING_TIERS",
    "AreaHarvest",
    "Consent",
    "DeviceSummary",
    "ReadingStore",
    "Withdrawal",
]