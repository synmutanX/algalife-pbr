"""Tests for the HTTP ingestion API."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pbr.api import create_app
from pbr.storage import FIELDS, ReadingStore


def make_payload(
    *,
    timestamp: str = "2026-01-01T00:00:00Z",
    device_id: str = "demo-01",
    quantity: str = "optical_density",
    value: float = 0.12,
    unit: str = "OD750",
    source: str = "simulated",
    calibration_id: str | None = "cal-od-1",
    firmware_version: str = "sim-0.1.0",
) -> dict[str, object]:
    return {
        "timestamp": timestamp,
        "device_id": device_id,
        "quantity": quantity,
        "value": value,
        "unit": unit,
        "source": source,
        "calibration_id": calibration_id,
        "firmware_version": firmware_version,
    }


def make_harvest(
    *,
    timestamp: str = "2026-01-01T00:00:00Z",
    device_id: str = "demo-01",
    wet_mass_g: float = 12.5,
    dry_mass_g: float | None = None,
    method: str = "simulated_threshold",
    source: str = "simulated",
) -> dict[str, object]:
    return {
        "timestamp": timestamp,
        "device_id": device_id,
        "wet_mass_g": wet_mass_g,
        "dry_mass_g": dry_mass_g,
        "method": method,
        "source": source,
    }


def seed(client: TestClient) -> list[dict[str, object]]:
    payloads = [
        make_payload(timestamp="2026-01-01T00:00:00Z"),
        make_payload(
            timestamp="2026-01-01T01:00:00Z",
            quantity="temperature",
            value=24.6,
            unit="°C",
            calibration_id=None,
        ),
        make_payload(
            timestamp="2026-01-01T02:00:00Z",
            device_id="demo-02",
            value=0.34,
            source="measured",
            calibration_id="cal-od-2",
            firmware_version="pbr-fw-0.1.0",
        ),
        make_payload(
            timestamp="2026-01-01T03:00:00Z",
            quantity="ph",
            value=9.0,
            unit="pH",
        ),
        make_payload(
            timestamp="2026-01-01T04:00:00Z",
            quantity="light",
            value=450.0,
            unit="µmol m-2 s-1",
            calibration_id=None,
        ),
    ]
    response = client.post("/readings", json=payloads)
    assert response.status_code == 201
    return payloads


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "pbr.db"


@pytest.fixture
def client(db_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path)) as test_client:
        yield test_client


def share(db_path: Path, *device_ids: str, tier: str = "public") -> None:
    with ReadingStore(db_path) as store:
        for device_id in device_ids:
            store.set_sharing_tier(device_id, tier)


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_post_single_and_get_round_trip(client: TestClient) -> None:
    payload = make_payload()
    response = client.post("/readings", json=payload)
    assert response.status_code == 201
    assert response.json() == {"inserted": 1}

    assert client.get("/readings").json() == []

    listed = client.get("/readings", params={"device_id": "demo-01"})
    assert listed.status_code == 200
    assert listed.json() == [payload]
    assert listed.json()[0]["timestamp"].endswith("Z")


def test_post_array(client: TestClient, db_path: Path) -> None:
    payloads = [
        make_payload(),
        make_payload(
            timestamp="2026-01-01T01:00:00Z",
            device_id="demo-02",
            quantity="temperature",
            value=24.6,
            unit="°C",
            source="measured",
        ),
    ]
    response = client.post("/readings", json=payloads)
    assert response.status_code == 201
    assert response.json() == {"inserted": 2}
    assert client.get("/readings").json() == []
    share(db_path, "demo-01", "demo-02")
    assert len(client.get("/readings").json()) == 2


def test_missing_source_is_rejected(client: TestClient) -> None:
    payload = make_payload()
    del payload["source"]
    response = client.post("/readings", json=payload)
    assert response.status_code == 422
    assert client.get("/readings").json() == []


def test_invalid_source_is_rejected(client: TestClient) -> None:
    payload = make_payload(source="estimated")
    assert client.post("/readings", json=payload).status_code == 422
    assert client.get("/readings").json() == []


def test_naive_timestamp_is_rejected(client: TestClient) -> None:
    payload = make_payload(timestamp="2026-01-01T00:00:00")
    assert client.post("/readings", json=payload).status_code == 422
    assert client.get("/readings").json() == []


def test_unknown_field_is_rejected(client: TestClient) -> None:
    payload = make_payload()
    payload["sensor"] = "extra"
    assert client.post("/readings", json=payload).status_code == 422
    assert client.get("/readings").json() == []


def test_batch_with_one_bad_record_inserts_nothing(client: TestClient) -> None:
    payloads = [
        make_payload(),
        make_payload(timestamp="2026-01-01T01:00:00Z", source="guessed"),
    ]
    response = client.post("/readings", json=payloads)
    assert response.status_code == 422
    assert client.get("/readings").json() == []


def test_get_filters(client: TestClient, db_path: Path) -> None:
    seed(client)
    share(db_path, "demo-01", "demo-02")

    def timestamps(response) -> list[str]:
        assert response.status_code == 200
        return [item["timestamp"] for item in response.json()]

    assert timestamps(client.get("/readings", params={"device_id": "demo-01"})) == [
        "2026-01-01T00:00:00Z",
        "2026-01-01T01:00:00Z",
        "2026-01-01T03:00:00Z",
        "2026-01-01T04:00:00Z",
    ]
    assert timestamps(client.get("/readings", params={"quantity": "temperature"})) == [
        "2026-01-01T01:00:00Z"
    ]
    assert timestamps(
        client.get(
            "/readings",
            params={"start": "2026-01-01T01:00:00Z", "end": "2026-01-01T03:00:00Z"},
        )
    ) == [
        "2026-01-01T01:00:00Z",
        "2026-01-01T02:00:00Z",
        "2026-01-01T03:00:00Z",
    ]
    assert timestamps(client.get("/readings", params={"start": "2026-01-01T06:00:00+05:00"})) == [
        "2026-01-01T01:00:00Z",
        "2026-01-01T02:00:00Z",
        "2026-01-01T03:00:00Z",
        "2026-01-01T04:00:00Z",
    ]
    assert timestamps(client.get("/readings", params={"limit": 2})) == [
        "2026-01-01T00:00:00Z",
        "2026-01-01T01:00:00Z",
    ]
    assert client.get("/readings", params={"limit": 0}).json() == []


def test_get_rejects_negative_limit(client: TestClient) -> None:
    assert client.get("/readings", params={"limit": -1}).status_code == 422


@pytest.mark.parametrize("name", ["start", "end"])
def test_get_rejects_malformed_timestamp(client: TestClient, name: str) -> None:
    response = client.get("/readings", params={name: "not-a-timestamp"})
    assert response.status_code == 422


def test_devices_summary(client: TestClient, db_path: Path) -> None:
    payloads = [
        make_payload(device_id="reactor-b", timestamp="2026-01-01T02:00:00Z", quantity="ph"),
        make_payload(device_id="reactor-b", timestamp="2026-01-01T00:00:00Z"),
        make_payload(
            device_id="reactor-a",
            timestamp="2026-01-01T01:00:00Z",
            quantity="temperature",
            value=24.6,
            unit="°C",
        ),
    ]
    assert client.post("/readings", json=payloads).status_code == 201

    response = client.get("/devices")
    assert response.status_code == 200
    assert response.json() == [
        {
            "device_id": "reactor-a",
            "readings": 1,
            "first_timestamp": "2026-01-01T01:00:00Z",
            "last_timestamp": "2026-01-01T01:00:00Z",
            "quantities": ["temperature"],
            "sharing_tier": "private",
            "area_code": None,
        },
        {
            "device_id": "reactor-b",
            "readings": 2,
            "first_timestamp": "2026-01-01T00:00:00Z",
            "last_timestamp": "2026-01-01T02:00:00Z",
            "quantities": ["optical_density", "ph"],
            "sharing_tier": "private",
            "area_code": None,
        },
    ]

    share(db_path, "reactor-b")
    assert [item["sharing_tier"] for item in client.get("/devices").json()] == [
        "private",
        "public",
    ]


def test_export_csv(client: TestClient, db_path: Path) -> None:
    payloads = seed(client)
    share(db_path, "demo-01", "demo-02")
    response = client.get("/export.csv")
    assert response.status_code == 200
    assert response.headers["content-type"].split(";")[0] == "text/csv"
    assert (
        response.headers["content-disposition"]
        == 'attachment; filename="pbr-readings.csv"'
    )

    reader = csv.DictReader(io.StringIO(response.text))
    assert reader.fieldnames == list(FIELDS)
    rows = list(reader)
    assert len(rows) == len(payloads)
    first = rows[0]
    assert first["timestamp"] == "2026-01-01T00:00:00Z"
    assert first["device_id"] == "demo-01"
    assert first["source"] == "simulated"
    assert first["calibration_id"] == "cal-od-1"
    assert rows[1]["calibration_id"] == ""
    assert rows[2]["source"] == "measured"


def test_empty_store(client: TestClient) -> None:
    assert client.get("/readings").json() == []
    assert client.get("/devices").json() == []

    response = client.get("/export.csv")
    assert response.status_code == 200
    assert response.text.splitlines() == [",".join(FIELDS)]


def test_readings_are_private_until_public_tier(client: TestClient, db_path: Path) -> None:
    seed(client)

    assert client.get("/readings").json() == []
    assert len(client.get("/readings", params={"device_id": "demo-01"}).json()) == 4
    assert len(client.get("/readings", params={"device_id": "demo-02"}).json()) == 1

    share(db_path, "demo-01")

    listed = client.get("/readings").json()
    assert [item["device_id"] for item in listed] == ["demo-01"] * 4
    assert len(client.get("/readings", params={"device_id": "demo-02"}).json()) == 1


def test_export_csv_includes_only_public_tier_devices(
    client: TestClient, db_path: Path
) -> None:
    seed(client)
    assert list(csv.DictReader(io.StringIO(client.get("/export.csv").text))) == []

    share(db_path, "demo-02")

    rows = list(csv.DictReader(io.StringIO(client.get("/export.csv").text)))
    assert [row["device_id"] for row in rows] == ["demo-02"]


def test_private_tier_is_absent_from_public_views(client: TestClient) -> None:
    seed(client)
    harvest = make_harvest()
    assert client.post("/harvests", json=harvest).status_code == 201

    assert client.get("/readings").json() == []
    assert client.get("/harvests").json() == []
    assert list(csv.DictReader(io.StringIO(client.get("/export.csv").text))) == []

    assert len(client.get("/readings", params={"device_id": "demo-01"}).json()) == 4
    assert len(client.get("/readings", params={"device_id": "demo-02"}).json()) == 1
    assert client.get("/harvests", params={"device_id": "demo-01"}).json() == [harvest]


def test_cooperative_tier_is_absent_from_public_views(
    client: TestClient, db_path: Path
) -> None:
    seed(client)
    assert client.post("/harvests", json=make_harvest()).status_code == 201
    share(db_path, "demo-01", "demo-02", tier="cooperative")

    assert client.get("/readings").json() == []
    assert client.get("/harvests").json() == []
    assert list(csv.DictReader(io.StringIO(client.get("/export.csv").text))) == []
    assert len(client.get("/readings", params={"device_id": "demo-01"}).json()) == 4
    assert len(client.get("/harvests", params={"device_id": "demo-01"}).json()) == 1


def test_public_tier_appears_in_public_views(client: TestClient, db_path: Path) -> None:
    seed(client)
    harvest = make_harvest()
    assert client.post("/harvests", json=harvest).status_code == 201
    share(db_path, "demo-01", "demo-02")

    expected_devices = ["demo-01", "demo-01", "demo-02", "demo-01", "demo-01"]
    assert [item["device_id"] for item in client.get("/readings").json()] == expected_devices
    assert client.get("/harvests").json() == [harvest]
    rows = list(csv.DictReader(io.StringIO(client.get("/export.csv").text)))
    assert [row["device_id"] for row in rows] == expected_devices


def test_devices_report_sharing_tier_and_area_code(
    client: TestClient, db_path: Path
) -> None:
    seed(client)
    with ReadingStore(db_path) as store:
        store.set_sharing_tier("demo-01", "cooperative")
        store.set_sharing_tier("demo-02", "public")
        store.set_area_code("demo-01", "ID-JB")

    devices = {item["device_id"]: item for item in client.get("/devices").json()}
    assert devices["demo-01"]["sharing_tier"] == "cooperative"
    assert devices["demo-01"]["area_code"] == "ID-JB"
    assert devices["demo-02"]["sharing_tier"] == "public"
    assert devices["demo-02"]["area_code"] is None


def test_devices_have_no_published_key(client: TestClient) -> None:
    seed(client)
    for item in client.get("/devices").json():
        assert set(item) == {
            "device_id",
            "readings",
            "first_timestamp",
            "last_timestamp",
            "quantities",
            "sharing_tier",
            "area_code",
        }


def test_forecast_without_prices(client: TestClient) -> None:
    response = client.get("/forecast", params={"volume_l": 20, "days": 7})
    assert response.status_code == 200
    payload = response.json()
    assert payload["strain"] == "spirulina"
    assert payload["source"] == "simulated"
    assert payload["money"] is None
    produced = payload["biomass_produced_g"]
    assert produced["low"] <= produced["central"] <= produced["high"]
    co2 = payload["co2_fixed_g"]
    assert co2["low"] <= co2["central"] <= co2["high"]
    assert payload["notes"]
    assert any("no prices" in note.lower() for note in payload["notes"])


def test_forecast_with_prices(client: TestClient) -> None:
    response = client.get(
        "/forecast",
        params={
            "volume_l": 20,
            "days": 7,
            "biomass_price_per_kg": 1_000_000,
            "electricity_price_per_kwh": 1500,
            "power_w": 10,
            "setup_cost": 50_000,
        },
    )
    assert response.status_code == 200
    money = response.json()["money"]
    assert isinstance(money, dict)
    assert set(money) == {
        "currency",
        "biomass_price_per_kg",
        "electricity_price_per_kwh",
        "power_w",
        "setup_cost",
        "revenue",
        "running_cost",
        "net_gain",
        "payback_days",
        "payback_note",
    }
    assert money["currency"] == "IDR"
    for key in (
        "biomass_price_per_kg",
        "electricity_price_per_kwh",
        "power_w",
        "setup_cost",
        "running_cost",
    ):
        assert isinstance(money[key], float)
    revenue = money["revenue"]
    assert revenue["low"] <= revenue["central"] <= revenue["high"]
    net_gain = money["net_gain"]
    assert net_gain["low"] <= net_gain["central"] <= net_gain["high"]
    assert money["payback_days"] is None or isinstance(money["payback_days"], float)
    assert isinstance(money["payback_note"], str)
    assert money["payback_note"]


def test_forecast_rejects_partial_prices(client: TestClient) -> None:
    response = client.get(
        "/forecast",
        params={"volume_l": 20, "days": 7, "biomass_price_per_kg": 1000},
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, str)
    for name in ("electricity_price_per_kwh", "power_w", "setup_cost"):
        assert name in detail


def test_forecast_rejects_unknown_strain(client: TestClient) -> None:
    response = client.get("/forecast", params={"volume_l": 20, "days": 7, "strain": "nope"})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, str)
    assert "unknown strain" in detail.lower()
    assert "nope" in detail


@pytest.mark.parametrize(
    "params",
    [
        {"volume_l": 0, "days": 7},
        {"volume_l": 20, "days": 0},
        {"volume_l": 20, "days": 400},
    ],
    ids=["zero-volume", "zero-days", "too-many-days"],
)
def test_forecast_rejects_invalid_limits(
    client: TestClient, params: dict[str, float]
) -> None:
    assert client.get("/forecast", params=params).status_code == 422


def test_forecast_is_json_serializable_with_empty_database(client: TestClient) -> None:
    assert client.get("/readings").json() == []
    response = client.get("/forecast", params={"volume_l": 20, "days": 7, "strain": "chlorella"})
    assert response.status_code == 200
    payload = response.json()
    assert json.loads(json.dumps(payload)) == payload


def test_post_single_harvest_and_get_round_trip(client: TestClient) -> None:
    payload = make_harvest()
    response = client.post("/harvests", json=payload)
    assert response.status_code == 201
    assert response.json() == {"inserted": 1}

    assert client.get("/harvests").json() == []

    listed = client.get("/harvests", params={"device_id": "demo-01"})
    assert listed.status_code == 200
    assert listed.json() == [payload]
    assert listed.json()[0]["timestamp"].endswith("Z")
    assert listed.json()[0]["dry_mass_g"] is None


def test_post_harvest_batch_and_public_tier(client: TestClient, db_path: Path) -> None:
    payloads = [
        make_harvest(),
        make_harvest(
            timestamp="2026-01-02T00:00:00Z",
            device_id="demo-02",
            wet_mass_g=30.0,
            dry_mass_g=3.5,
            source="measured",
        ),
    ]
    response = client.post("/harvests", json=payloads)
    assert response.status_code == 201
    assert response.json() == {"inserted": 2}
    assert client.get("/harvests").json() == []

    share(db_path, "demo-02")
    assert client.get("/harvests").json() == [payloads[1]]
    private = client.get("/harvests", params={"device_id": "demo-01"})
    assert private.json() == [payloads[0]]


def test_harvest_without_dry_mass_round_trips_as_null(client: TestClient) -> None:
    payload = make_harvest()
    del payload["dry_mass_g"]
    response = client.post("/harvests", json=payload)
    assert response.status_code == 201
    listed = client.get("/harvests", params={"device_id": "demo-01"}).json()
    assert listed[0]["dry_mass_g"] is None


def test_harvest_dry_mass_above_wet_is_rejected(client: TestClient) -> None:
    payload = make_harvest(wet_mass_g=10.0, dry_mass_g=11.0)
    assert client.post("/harvests", json=payload).status_code == 422
    assert client.get("/harvests", params={"device_id": "demo-01"}).json() == []


def test_harvest_missing_source_is_rejected(client: TestClient) -> None:
    payload = make_harvest()
    del payload["source"]
    assert client.post("/harvests", json=payload).status_code == 422
    assert client.get("/harvests", params={"device_id": "demo-01"}).json() == []


def test_harvest_unknown_field_is_rejected(client: TestClient) -> None:
    payload = make_harvest()
    payload["calibration_id"] = "cal-od-1"
    assert client.post("/harvests", json=payload).status_code == 422
    assert client.get("/harvests", params={"device_id": "demo-01"}).json() == []


def test_harvest_get_filters(client: TestClient) -> None:
    payloads = [
        make_harvest(timestamp=f"2026-02-0{day}T00:00:00Z") for day in (1, 2, 3)
    ]
    assert client.post("/harvests", json=payloads).status_code == 201
    device = {"device_id": "demo-01"}

    def timestamps(response) -> list[str]:
        assert response.status_code == 200
        return [item["timestamp"] for item in response.json()]

    assert timestamps(
        client.get(
            "/harvests",
            params={
                **device,
                "start": "2026-02-02T00:00:00Z",
                "end": "2026-02-03T00:00:00Z",
            },
        )
    ) == ["2026-02-02T00:00:00Z", "2026-02-03T00:00:00Z"]
    assert timestamps(client.get("/harvests", params={**device, "limit": 2})) == [
        "2026-02-01T00:00:00Z",
        "2026-02-02T00:00:00Z",
    ]
    assert client.get("/harvests", params={**device, "limit": 0}).json() == []


@pytest.mark.parametrize("name", ["start", "end"])
def test_harvest_get_rejects_malformed_timestamp(
    client: TestClient, name: str
) -> None:
    response = client.get("/harvests", params={name: "not-a-timestamp"})
    assert response.status_code == 422


def test_harvests_on_empty_store(client: TestClient) -> None:
    assert client.get("/harvests").json() == []
    assert client.get("/readings").json() == []
