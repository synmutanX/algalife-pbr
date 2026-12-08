"""Tests for SQLite storage and JSON/CSV round trips."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from pbr.schema import HarvestRecord, ReadingRecord
from pbr.storage import (
    FIELDS,
    HARVEST_FIELDS,
    SHARING_TIERS,
    Consent,
    DeviceSummary,
    ReadingStore,
    Withdrawal,
)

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


def make_harvest(
    hours: float,
    *,
    device_id: str = "demo-01",
    wet_mass_g: float = 2.5,
    dry_mass_g: float | None = 0.5,
    method: str = "simulated_threshold",
    source: str = "simulated",
) -> HarvestRecord:
    return HarvestRecord(
        timestamp=T0 + timedelta(hours=hours),
        device_id=device_id,
        wet_mass_g=wet_mass_g,
        dry_mass_g=dry_mass_g,
        method=method,
        source=source,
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
def harvest_events() -> list[HarvestRecord]:
    return [
        make_harvest(0),
        make_harvest(1, device_id="demo-02", source="measured", method="manual"),
        make_harvest(2, wet_mass_g=3.0, dry_mass_g=None, method="filtered, rinsed"),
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
        assert source.export_json(exported, public_only=False) == len(records)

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
        assert source.export_csv(exported, public_only=False) == len(records)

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
    assert first.sharing_tier == "private"
    assert second.sharing_tier == "private"
    assert first.area_code is None
    assert second.area_code is None


def test_devices_ordered_by_device_id(store: ReadingStore, records: list[ReadingRecord]) -> None:
    store.insert_many(records)
    store.insert(make_record(5, device_id="demo-00", quantity="ph", unit="pH"))

    assert [summary.device_id for summary in store.devices()] == [
        "demo-00",
        "demo-01",
        "demo-02",
    ]


def test_store_is_private_by_default(
    store: ReadingStore, records: list[ReadingRecord], tmp_path: Path
) -> None:
    store.insert_many(records)

    assert store.get_sharing_tier("demo-01") == "private"
    assert store.query(public_only=True) == []

    public_json = tmp_path / "public.json"
    assert store.export_json(public_json) == 0
    assert json.loads(public_json.read_text(encoding="utf-8")) == []

    public_csv = tmp_path / "public.csv"
    assert store.export_csv(public_csv) == 0
    assert public_csv.read_text(encoding="utf-8").splitlines() == [",".join(FIELDS)]


def test_sharing_tiers_round_trip(
    store: ReadingStore, records: list[ReadingRecord]
) -> None:
    assert SHARING_TIERS == ("private", "cooperative", "public")
    store.insert_many(records)
    assert store.get_sharing_tier("demo-01") == "private"

    for tier in SHARING_TIERS:
        store.set_sharing_tier("demo-01", tier)
        assert store.get_sharing_tier("demo-01") == tier
        [summary] = [item for item in store.devices() if item.device_id == "demo-01"]
        assert summary.sharing_tier == tier

    assert store.get_sharing_tier("unknown-device") == "private"


@pytest.mark.parametrize("tier", ["", "published", "PUBLIC", "private "])
def test_invalid_sharing_tier_is_rejected(store: ReadingStore, tier: str) -> None:
    with pytest.raises(ValueError, match="sharing_tier"):
        store.set_sharing_tier("demo-01", tier)

    assert store.get_sharing_tier("demo-01") == "private"
    assert store.consents() == []


def test_public_only_readings_and_exports(
    store: ReadingStore, records: list[ReadingRecord], tmp_path: Path
) -> None:
    store.insert_many(records)
    store.insert(make_record(5, device_id="demo-03"))
    store.set_sharing_tier("demo-01", "public")
    store.set_sharing_tier("demo-02", "cooperative")

    public_records = [record for record in records if record.device_id == "demo-01"]
    assert store.query(public_only=True) == public_records

    public_json = tmp_path / "public.json"
    assert store.export_json(public_json) == len(public_records)
    exported_json = json.loads(public_json.read_text(encoding="utf-8"))
    assert {item["device_id"] for item in exported_json} == {"demo-01"}

    public_csv = tmp_path / "public.csv"
    assert store.export_csv(public_csv) == len(public_records)
    csv_text = public_csv.read_text(encoding="utf-8")
    assert "demo-01" in csv_text
    assert "demo-02" not in csv_text
    assert "demo-03" not in csv_text

    backup_json = tmp_path / "backup.json"
    assert store.export_json(backup_json, public_only=False) == len(records) + 1
    assert {item["device_id"] for item in json.loads(backup_json.read_text())} == {
        "demo-01",
        "demo-02",
        "demo-03",
    }

    backup_csv = tmp_path / "backup.csv"
    assert store.export_csv(backup_csv, public_only=False) == len(records) + 1


def test_tier_before_any_readings(store: ReadingStore) -> None:
    store.set_sharing_tier("demo-01", "public")

    assert store.get_sharing_tier("demo-01") == "public"
    assert store.query(public_only=True) == []
    assert store.devices() == []

    store.insert(make_record(0))

    assert store.query(public_only=True) == [make_record(0)]
    [summary] = store.devices()
    assert summary.sharing_tier == "public"


def test_consents_record_tier_changes(store: ReadingStore) -> None:
    before = datetime.now(UTC)
    store.set_sharing_tier("demo-01", "public", changed_by="  Ana  ")
    after = datetime.now(UTC)

    [consent] = store.consents()
    assert isinstance(consent, Consent)
    assert consent.device_id == "demo-01"
    assert consent.sharing_tier == "public"
    assert consent.changed_by == "Ana"
    assert consent.changed_at.tzinfo is not None
    assert consent.changed_at.utcoffset() == timedelta(0)
    assert before <= consent.changed_at <= after + timedelta(seconds=1)

    store.set_sharing_tier("demo-02", "cooperative")
    assert store.consents(device_id="demo-02")[0].changed_by == "owner"


def test_consents_ordered_oldest_first_and_filtered(store: ReadingStore) -> None:
    store.set_sharing_tier("demo-01", "public", changed_by="ana")
    store.set_sharing_tier("demo-02", "cooperative", changed_by="bo")
    store.set_sharing_tier("demo-01", "private", changed_by="ana")

    all_consents = store.consents()
    assert [consent.device_id for consent in all_consents] == [
        "demo-01",
        "demo-02",
        "demo-01",
    ]
    assert [consent.sharing_tier for consent in all_consents] == [
        "public",
        "cooperative",
        "private",
    ]
    assert [consent.changed_by for consent in all_consents] == ["ana", "bo", "ana"]
    assert [
        (consent.device_id, consent.sharing_tier)
        for consent in store.consents(device_id="demo-01")
    ] == [("demo-01", "public"), ("demo-01", "private")]


@pytest.mark.parametrize("changed_by", ["", "   "])
def test_blank_changed_by_is_rejected(store: ReadingStore, changed_by: str) -> None:
    with pytest.raises(ValueError, match="changed_by"):
        store.set_sharing_tier("demo-01", "public", changed_by=changed_by)
    assert store.consents() == []


def test_area_code_set_read_trim_and_clear(store: ReadingStore) -> None:
    store.insert(make_record(0))

    assert store.get_area_code("demo-01") is None

    store.set_area_code("demo-01", "  JK-01  ")
    assert store.get_area_code("demo-01") == "JK-01"
    [summary] = store.devices()
    assert summary.area_code == "JK-01"

    store.set_area_code("demo-01", "   ")
    assert store.get_area_code("demo-01") is None
    assert store.devices()[0].area_code is None

    store.set_area_code("demo-01", None)
    assert store.get_area_code("demo-01") is None


def test_area_code_length_limit(store: ReadingStore) -> None:
    allowed = "a" * 64
    store.set_area_code("demo-01", allowed)
    assert store.get_area_code("demo-01") == allowed

    with pytest.raises(ValueError, match="64"):
        store.set_area_code("demo-01", "a" * 65)
    assert store.get_area_code("demo-01") == allowed


@pytest.mark.parametrize("area_code", ["JK\x00-01", "JK\n01", "JK\x7f01"])
def test_area_code_rejects_control_characters(
    store: ReadingStore, area_code: str
) -> None:
    with pytest.raises(ValueError, match="control"):
        store.set_area_code("demo-01", area_code)
    assert store.get_area_code("demo-01") is None


def test_area_code_rejects_non_string(store: ReadingStore) -> None:
    with pytest.raises(TypeError, match="area_code"):
        store.set_area_code("demo-01", 123)  # type: ignore[arg-type]


def test_changing_tier_preserves_area_code(store: ReadingStore) -> None:
    store.set_area_code("demo-01", "JK-01")
    store.set_sharing_tier("demo-01", "public")

    assert store.get_area_code("demo-01") == "JK-01"
    assert store.get_sharing_tier("demo-01") == "public"

    store.set_area_code("demo-01", "JK-02")

    assert store.get_sharing_tier("demo-01") == "public"
    assert store.get_area_code("demo-01") == "JK-02"


def test_withdraw_deletes_only_the_target_device(
    store: ReadingStore, records: list[ReadingRecord]
) -> None:
    store.insert_many(records)
    store.set_sharing_tier("demo-01", "public", changed_by="ana")
    store.set_sharing_tier("demo-02", "cooperative", changed_by="bo")
    store.set_area_code("demo-01", "JK-01")
    store.set_area_code("demo-02", "JK-02")

    assert store.withdraw("demo-01") == Withdrawal(readings=4, harvests=0)

    assert store.count() == 1
    assert store.query() == [records[2]]
    assert store.get_sharing_tier("demo-01") == "private"
    assert store.get_sharing_tier("demo-02") == "cooperative"
    assert store.get_area_code("demo-01") is None
    assert store.get_area_code("demo-02") == "JK-02"
    assert store.consents(device_id="demo-01") == []
    assert [
        consent.sharing_tier for consent in store.consents(device_id="demo-02")
    ] == ["cooperative"]
    assert [summary.device_id for summary in store.devices()] == ["demo-02"]
    assert store.query(public_only=True) == []

    assert store.withdraw("unknown-device") == Withdrawal(readings=0, harvests=0)
    assert store.count() == 1


@pytest.mark.parametrize("device_id", ["", "   "])
def test_blank_device_id_is_rejected(store: ReadingStore, device_id: str) -> None:
    with pytest.raises(ValueError, match="device_id"):
        store.set_sharing_tier(device_id, "public")
    with pytest.raises(ValueError, match="device_id"):
        store.get_sharing_tier(device_id)
    with pytest.raises(ValueError, match="device_id"):
        store.set_area_code(device_id, "JK-01")
    with pytest.raises(ValueError, match="device_id"):
        store.get_area_code(device_id)
    with pytest.raises(ValueError, match="device_id"):
        store.withdraw(device_id)


def test_exports_default_to_public_devices_only(
    store: ReadingStore, records: list[ReadingRecord], tmp_path: Path
) -> None:
    store.insert_many(records)
    store.set_sharing_tier("demo-01", "public")

    public_json = tmp_path / "public.json"
    assert store.export_json(public_json) == 4
    public_devices = {item["device_id"] for item in json.loads(public_json.read_text())}
    assert public_devices == {"demo-01"}

    backup_json = tmp_path / "backup.json"
    assert store.export_json(backup_json, public_only=False) == len(records)
    assert len(json.loads(backup_json.read_text())) == len(records)

    public_csv = tmp_path / "public.csv"
    assert store.export_csv(public_csv) == 4
    assert "demo-02" not in public_csv.read_text(encoding="utf-8")

    backup_csv = tmp_path / "backup.csv"
    assert store.export_csv(backup_csv, public_only=False) == len(records)
    assert "demo-02" in backup_csv.read_text(encoding="utf-8")


def test_add_harvest_and_count(
    store: ReadingStore, harvest_events: list[HarvestRecord]
) -> None:
    assert store.add_harvest(harvest_events[0]) == 1
    assert store.add_harvests(harvest_events[1:]) == 2
    assert store.count_harvests() == 3
    assert store.harvests() == harvest_events


def test_harvests_order_by_timestamp(
    store: ReadingStore, harvest_events: list[HarvestRecord]
) -> None:
    store.add_harvests(reversed(harvest_events))

    assert store.harvests() == harvest_events


def test_harvest_filters_by_device_and_time(
    store: ReadingStore, harvest_events: list[HarvestRecord]
) -> None:
    store.add_harvests(harvest_events)

    assert store.harvests(device_id="demo-01") == [
        harvest_events[0],
        harvest_events[2],
    ]
    assert store.harvests(
        start=datetime(2026, 1, 1, 1, tzinfo=UTC),
        end=datetime(2026, 1, 1, 2, tzinfo=UTC),
    ) == harvest_events[1:]
    assert store.harvests(start="2026-01-01T07:00:00+07:00") == harvest_events
    assert store.harvests(limit=2) == harvest_events[:2]
    assert store.harvests(limit=0) == []


def test_harvests_reject_bad_limit(store: ReadingStore) -> None:
    with pytest.raises(ValueError, match="limit"):
        store.harvests(limit=-1)
    with pytest.raises(TypeError, match="limit"):
        store.harvests(limit="2")  # type: ignore[arg-type]


def test_harvest_json_round_trip(
    tmp_path: Path, harvest_events: list[HarvestRecord]
) -> None:
    exported = tmp_path / "harvests.json"
    with ReadingStore(tmp_path / "source.db") as source:
        source.add_harvests(harvest_events)
        assert source.export_harvests_json(exported, public_only=False) == 3

    payload = json.loads(exported.read_text(encoding="utf-8"))
    assert isinstance(payload, list)
    assert len(payload) == 3
    assert payload[0]["timestamp"] == "2026-01-01T00:00:00Z"
    assert payload[2]["dry_mass_g"] is None
    assert payload[1]["source"] == "measured"

    with ReadingStore(tmp_path / "target.db") as target:
        assert target.import_harvests_json(exported) == 3
        assert target.harvests() == harvest_events


def test_harvest_csv_round_trip(
    tmp_path: Path, harvest_events: list[HarvestRecord]
) -> None:
    exported = tmp_path / "harvests.csv"
    with ReadingStore(tmp_path / "source.db") as source:
        source.add_harvests(harvest_events)
        assert source.export_harvests_csv(exported, public_only=False) == 3

    lines = exported.read_text(encoding="utf-8").splitlines()
    assert lines[0] == ",".join(HARVEST_FIELDS)
    assert len(lines) == len(harvest_events) + 1
    assert "filtered, rinsed" in lines[3]
    assert lines[3].split(",")[3] == ""

    with ReadingStore(tmp_path / "target.db") as target:
        assert target.import_harvests_csv(exported) == 3
        assert target.harvests() == harvest_events


def test_public_only_harvests_and_exports(
    tmp_path: Path, store: ReadingStore, harvest_events: list[HarvestRecord]
) -> None:
    store.add_harvests(harvest_events)
    store.add_harvest(make_harvest(3, device_id="demo-03"))
    store.set_sharing_tier("demo-01", "public")
    store.set_sharing_tier("demo-02", "cooperative")

    public_harvests = [harvest_events[0], harvest_events[2]]
    assert store.harvests(public_only=True) == public_harvests

    public_json = tmp_path / "public.json"
    assert store.export_harvests_json(public_json) == 2
    exported_json = json.loads(public_json.read_text(encoding="utf-8"))
    assert {item["device_id"] for item in exported_json} == {"demo-01"}

    public_csv = tmp_path / "public.csv"
    assert store.export_harvests_csv(public_csv) == 2
    csv_text = public_csv.read_text(encoding="utf-8")
    assert "demo-01" in csv_text
    assert "demo-02" not in csv_text
    assert "demo-03" not in csv_text

    backup_json = tmp_path / "backup.json"
    assert store.export_harvests_json(backup_json, public_only=False) == 4
    assert {item["device_id"] for item in json.loads(backup_json.read_text())} == {
        "demo-01",
        "demo-02",
        "demo-03",
    }

    backup_csv = tmp_path / "backup.csv"
    assert store.export_harvests_csv(backup_csv, public_only=False) == 4


def test_harvest_exports_default_to_public_devices_only(
    tmp_path: Path, store: ReadingStore, harvest_events: list[HarvestRecord]
) -> None:
    store.add_harvests(harvest_events)
    store.set_sharing_tier("demo-01", "public")

    assert store.harvests(public_only=True) == [
        harvest_events[0],
        harvest_events[2],
    ]

    public_json = tmp_path / "public.json"
    assert store.export_harvests_json(public_json) == 2
    public_devices = {item["device_id"] for item in json.loads(public_json.read_text())}
    assert public_devices == {"demo-01"}

    backup_json = tmp_path / "backup.json"
    assert store.export_harvests_json(backup_json, public_only=False) == 3
    assert len(json.loads(backup_json.read_text())) == 3

    public_csv = tmp_path / "public.csv"
    assert store.export_harvests_csv(public_csv) == 2
    assert "demo-02" not in public_csv.read_text(encoding="utf-8")

    backup_csv = tmp_path / "backup.csv"
    assert store.export_harvests_csv(backup_csv, public_only=False) == 3
    assert "demo-02" in backup_csv.read_text(encoding="utf-8")


def test_harvest_json_import_rejects_bad_index(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text(
        '[{"timestamp": "2026-01-01T00:00:00Z", "device_id": "demo-01", '
        '"wet_mass_g": 2.5, "dry_mass_g": null, "method": "manual", '
        '"source": "estimated"}]',
        encoding="utf-8",
    )
    with ReadingStore(tmp_path / "pbr.db") as store:
        with pytest.raises(ValueError, match="harvest 0"):
            store.import_harvests_json(bad)
        non_array = tmp_path / "non-array.json"
        non_array.write_text("{}", encoding="utf-8")
        with pytest.raises(TypeError, match="array"):
            store.import_harvests_json(non_array)


def test_harvest_csv_import_rejects_bad_line(tmp_path: Path) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text(
        ",".join(HARVEST_FIELDS)
        + "\n2026-01-01T00:00:00Z,demo-01,2.5,3.0,manual,simulated\n",
        encoding="utf-8",
    )
    with ReadingStore(tmp_path / "pbr.db") as store, pytest.raises(
        ValueError, match="line 2"
    ):
        store.import_harvests_csv(bad)

    missing = tmp_path / "missing.csv"
    missing.write_text("timestamp,device_id\n2026-01-01T00:00:00Z,demo-01\n")
    with ReadingStore(tmp_path / "pbr.db") as store, pytest.raises(
        ValueError, match="missing"
    ):
        store.import_harvests_csv(missing)


def test_withdraw_deletes_only_the_target_devices_harvests(
    store: ReadingStore, harvest_events: list[HarvestRecord]
) -> None:
    store.insert_many([make_record(0), make_record(1), make_record(2, device_id="demo-02")])
    store.add_harvests(harvest_events)
    store.set_sharing_tier("demo-01", "public")
    store.set_sharing_tier("demo-02", "cooperative")

    assert store.withdraw("demo-01") == Withdrawal(readings=2, harvests=2)

    assert store.count() == 1
    assert store.count_harvests() == 1
    assert store.harvests() == [harvest_events[1]]
    assert store.get_sharing_tier("demo-01") == "private"
    assert store.get_sharing_tier("demo-02") == "cooperative"
    assert [consent.device_id for consent in store.consents()] == ["demo-02"]

    assert store.withdraw("unknown-device") == Withdrawal(readings=0, harvests=0)
    assert store.count_harvests() == 1


@pytest.mark.parametrize("device_id", ["", "   "])
def test_blank_device_id_is_rejected_for_harvests(device_id: str) -> None:
    with pytest.raises(ValidationError, match="device_id"):
        make_harvest(0, device_id=device_id)


def test_legacy_published_table_migrates(tmp_path: Path) -> None:
    path = tmp_path / "legacy.db"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE devices (
            device_id TEXT PRIMARY KEY,
            published INTEGER NOT NULL DEFAULT 0 CHECK (published IN (0, 1))
        );
        INSERT INTO devices (device_id, published) VALUES ('demo-01', 1);
        INSERT INTO devices (device_id, published) VALUES ('demo-02', 0);
        """
    )
    connection.commit()
    connection.close()

    with ReadingStore(path) as store:
        assert store.get_sharing_tier("demo-01") == "public"
        assert store.get_sharing_tier("demo-02") == "private"
        assert store.get_area_code("demo-01") is None
        assert store.consents() == []

        store.insert_many(
            [make_record(0, device_id="demo-01"), make_record(1, device_id="demo-02")]
        )
        assert store.query(public_only=True) == [make_record(0, device_id="demo-01")]
        assert [
            (summary.device_id, summary.sharing_tier) for summary in store.devices()
        ] == [("demo-01", "public"), ("demo-02", "private")]

    with sqlite3.connect(path) as connection:
        columns = [row[1] for row in connection.execute("PRAGMA table_info(devices)")]

    assert "published" not in columns
    assert set(columns) == {"device_id", "sharing_tier", "area_code"}

    with ReadingStore(path) as store:
        assert store.get_sharing_tier("demo-01") == "public"
        assert store.get_sharing_tier("demo-02") == "private"
        assert store.consents() == []
        assert store.query(public_only=True) == [make_record(0, device_id="demo-01")]