"""Tests for the HTTP ingestion API."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pbr.api import create_app
from pbr.storage import FIELDS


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
            unit="umol m-2 s-1",
            calibration_id=None,
        ),
    ]
    response = client.post("/readings", json=payloads)
    assert response.status_code == 201
    return payloads


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(tmp_path / "pbr.db")) as test_client:
        yield test_client


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_post_single_and_get_round_trip(client: TestClient) -> None:
    payload = make_payload()
    response = client.post("/readings", json=payload)
    assert response.status_code == 201
    assert response.json() == {"inserted": 1}

    listed = client.get("/readings")
    assert listed.status_code == 200
    assert listed.json() == [payload]
    assert listed.json()[0]["timestamp"].endswith("Z")


def test_post_array(client: TestClient) -> None:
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


def test_get_filters(client: TestClient) -> None:
    seed(client)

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


def test_devices_summary(client: TestClient) -> None:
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
        },
        {
            "device_id": "reactor-b",
            "readings": 2,
            "first_timestamp": "2026-01-01T00:00:00Z",
            "last_timestamp": "2026-01-01T02:00:00Z",
            "quantities": ["optical_density", "ph"],
        },
    ]


def test_export_csv(client: TestClient) -> None:
    payloads = seed(client)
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
