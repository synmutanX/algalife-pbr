"""Tests for SQLite storage and JSON/CSV round trips."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from pbr.schema import ReadingRecord
from pbr.storage import FIELDS, DeviceSummary, ReadingStore

UTC = timezone.utc
T0 = datetime(2026, 1, 1, tzinfo=UTC)


def make_record(
    hours: float,
    *,
    device_id: str = "demo-01",
    quantity: str = "optical_density",
    value: float = 0.12,
    unit: str = "OD750",
    source: str = "simulated",
    calibration_id: str | None = "cal-od-1",
    firmware_version: str = "sim-0.1.0",
) -> ReadingRecord:
    return ReadingRecord(
        timestamp=T0 + timedelta(hours=hours),
        device_id=device_id,
        quantity=quantity,
        value=value,
        unit=unit,
        source=source,
        calibration_id=calibration_id,
        firmware_version=firmware_version,
    )


@pytest.fixture
def records() -> list[ReadingRecord]:
    return [
        make_record(0),
        make_record(
            1,
            quantity="temperature",
            value=24.6,
            unit="°C",
            calibration_id=None,
        ),
        make_record(
            2,
            device_id="demo-02",
            value=0.34,
            source="measured",
            calibration_id="cal-od-2",
            firmware_version="pbr-fw-0.1.0",
        ),
        make_record(
            3,
            quantity="ph",
            value=9.0,
            unit="pH",
            calibration_id="cal-ph-1",
        ),
        make_record(
            4,
            quantity="light",
            value=450.0,
            unit="µmol m-2 s-1",
            calibration_id=None,
        ),
    ]


@pytest.fixture
def store(tmp_path: Path) -> Iterator[ReadingStore]:
    with ReadingStore(tmp_path / "pbr.db") as opened:
        yield opened


def test_insert_and_query_all(store: ReadingStore, records: list[ReadingRecord]) -> None:
    assert store.insert_many(records) == len(records)
    assert store.count() == len(records)
    assert store.query() == records


def test_insert_one(store: ReadingStore) -> None:
    reading = make_record(0)
    assert store.insert(reading) == 1
    assert store.query() == [reading]


def test_query_filters_by_device_quantity_and_time(
    store: ReadingStore, records: list[ReadingRecord]
) -> None:
    store.insert_many(records)

    assert store.query(device_id="demo-01") == [
        records[0],
        records[1],
        records[3],
        records[4],
    ]
    assert store.query(quantity="optical_density") == [records[0], records[2]]
    assert store.query(device_id="demo-01", quantity="ph") == [records[3]]
    assert store.query(
        start=datetime(2026, 1, 1, 1, tzinfo=UTC),
        end=datetime(2026, 1, 1, 3, tzinfo=UTC),
    ) == records[1:4]
    assert store.query(start="2026-01-01T07:00:00+07:00") == records
    assert store.query(start="2026-01-01T07:00:00+07:00", end="2026-01-01T09:00:00+07:00") == [
        records[0],
        records[1],
        records[2],
    ]
    assert store.query(limit=2) == records[:2]
    assert store.query(limit=0) == []


def test_query_orders_and_filters_subsecond_timestamps(store: ReadingStore) -> None:
    early = make_record(0)
    late = make_record(0.5 / 3600)  # half a second after ``early``
    store.insert_many([late, early])

    assert store.query() == [early, late]
    [summary] = store.devices()
    assert summary.first_timestamp == early.timestamp
    assert summary.last_timestamp == late.timestamp

    cutoff = early.timestamp + timedelta(milliseconds=400)
    assert store.query(start=cutoff) == [late]
    assert store.query(end=cutoff) == [early]


def test_query_rejects_bad_limit(store: ReadingStore) -> None:
    with pytest.raises(ValueError, match="limit"):
        store.query(limit=-1)
    with pytest.raises(TypeError, match="limit"):
        store.query(limit="2")  # type: ignore[arg-type]


def test_in_memory_database(records: list[ReadingRecord]) -> None:
    with ReadingStore(":memory:") as store:
        store.insert_many(records)
        assert store.query() == records


def test_json_round_trip(tmp_path: Path, records: list[ReadingRecord]) -> None:
    exported = tmp_path / "readings.json"
    with ReadingStore(tmp_path / "source.db") as source:
        source.insert_many(records)
        assert source.export_json(exported) == len(records)

    payload = json.loads(exported.read_text(encoding="utf-8"))
    assert isinstance(payload, list)
    assert len(payload) == len(records)
    assert payload[0]["source"] == "simulated"
    assert payload[2]["source"] == "measured"
    assert payload[0]["calibration_id"] == "cal-od-1"
    assert payload[1]["calibration_id"] is None
    assert payload[0]["timestamp"].endswith("Z")

    with ReadingStore(tmp_path / "target.db") as target:
        assert target.import_json(exported) == len(records)
        assert target.query() == records


def test_csv_round_trip(tmp_path: Path, records: list[ReadingRecord]) -> None:
    exported = tmp_path / "readings.csv"
    with ReadingStore(tmp_path / "source.db") as source:
        source.insert_many(records)
        assert source.export_csv(exported) == len(records)

    lines = exported.read_text(encoding="utf-8").splitlines()
    assert lines[0] == ",".join(FIELDS)
    assert len(lines) == len(records) + 1
    assert "demo-02" in lines[3]

    with ReadingStore(tmp_path / "target.db") as target:
        assert target.import_csv(exported) == len(records)
        assert target.query() == records


def test_json_import_rejects_non_array(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    with ReadingStore(tmp_path / "pbr.db") as store, pytest.raises(TypeError, match="array"):
        store.import_json(bad)


def test_csv_import_rejects_missing_columns(tmp_path: Path) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text("timestamp,device_id\n2026-01-01T00:00:00Z,demo-01\n", encoding="utf-8")
    with ReadingStore(tmp_path / "pbr.db") as store, pytest.raises(ValueError, match="missing"):
        store.import_csv(bad)


def test_devices_empty(store: ReadingStore) -> None:
    assert store.devices() == []


def test_devices_summary(store: ReadingStore, records: list[ReadingRecord]) -> None:
    store.insert_many(records)
    summaries = store.devices()

    assert [summary.device_id for summary in summaries] == ["demo-01", "demo-02"]
    assert all(isinstance(summary, DeviceSummary) for summary in summaries)
    first, second = summaries
    assert first.readings == 4
    assert first.first_timestamp == T0
    assert first.last_timestamp == T0 + timedelta(hours=4)
    assert first.quantities == ("light", "optical_density", "ph", "temperature")
    assert second.readings == 1
    assert second.first_timestamp == T0 + timedelta(hours=2)
    assert second.last_timestamp == T0 + timedelta(hours=2)
    assert second.quantities == ("optical_density",)


def test_devices_ordered_by_device_id(store: ReadingStore, records: list[ReadingRecord]) -> None:
    store.insert_many(records)
    store.insert(make_record(5, device_id="demo-00", quantity="ph", unit="pH"))

    assert [summary.device_id for summary in store.devices()] == [
        "demo-00",
        "demo-01",
        "demo-02",
    ]