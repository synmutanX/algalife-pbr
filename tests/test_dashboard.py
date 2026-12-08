"""Tests for the dashboard page and its per-device series endpoint."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pbr.api import create_app

PAYLOAD_KEYS = {
    "device_id",
    "source",
    "is_simulated",
    "readings",
    "quantities",
    "series",
    "calibration_is_placeholder",
    "co2_cumulative",
    "co2",
    "calibration_id",
    "linear_limit",
}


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


def seed_device(
    client: TestClient, *, device_id: str = "demo-01", source: str = "simulated"
) -> None:
    payloads = [
        make_payload(
            timestamp="2026-01-01T00:00:00Z", device_id=device_id, source=source, value=0.10
        ),
        make_payload(
            timestamp="2026-01-01T01:00:00Z", device_id=device_id, source=source, value=0.35
        ),
        make_payload(
            timestamp="2026-01-01T00:00:00Z",
            device_id=device_id,
            source=source,
            quantity="temperature",
            value=24.5,
            unit="°C",
            calibration_id=None,
        ),
        make_payload(
            timestamp="2026-01-01T00:00:00Z",
            device_id=device_id,
            source=source,
            quantity="ph",
            value=9.1,
            unit="pH",
            calibration_id=None,
        ),
        make_payload(
            timestamp="2026-01-01T00:00:00Z",
            device_id=device_id,
            source=source,
            quantity="light",
            value=450.0,
            unit="umol m-2 s-1",
            calibration_id=None,
        ),
    ]
    response = client.post("/readings", json=payloads)
    assert response.status_code == 201


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(tmp_path / "pbr.db")) as test_client:
        yield test_client


def test_dashboard_served_as_html(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "SIMULATED DATA" in response.text
    assert "/api/device/" in response.text


def test_dashboard_is_served_for_an_empty_database(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "No readings yet" in response.text
    assert client.get("/devices").json() == []


def test_series_returns_the_payload_contract(client: TestClient) -> None:
    seed_device(client)

    response = client.get("/api/device/demo-01/series")

    assert response.status_code == 200
    data = response.json()
    assert set(data) == PAYLOAD_KEYS
    assert data["device_id"] == "demo-01"
    assert data["source"] == "simulated"
    assert data["is_simulated"] is True
    assert data["readings"] == 5
    assert data["quantities"] == ["light", "optical_density", "ph", "temperature"]
    assert data["series"]["temperature"] == [{"t": "2026-01-01T00:00:00Z", "v": 24.5}]
    assert data["co2"] is not None
    assert data["co2"]["per_litre"]["low"] <= data["co2"]["per_litre"]["central"]
    assert data["co2"]["per_litre"]["central"] <= data["co2"]["per_litre"]["high"]
    assert data["linear_limit"] == 1.0
    assert data["calibration_id"] == "placeholder-od750"
    assert data["calibration_is_placeholder"] is True


def test_dashboard_marks_the_linear_range_limit(client: TestClient) -> None:
    response = client.get("/")
    html = response.text

    assert "linearLimitPlugin" in html
    assert "setLineDash([6, 4])" in html
    assert 'pointStyle: "triangle"' in html
    assert "data.linear_limit" in html


def test_dashboard_x_axes_span_the_data(client: TestClient) -> None:
    html = client.get("/").text

    assert 'bounds: "data"' in html
    assert "panel.chart.options.scales.x.min" in html
    assert "panel.chart.options.scales.x.max" in html


def test_dashboard_uses_one_number_format(client: TestClient) -> None:
    html = client.get("/").text

    assert html.count("function fmtNumber") == 1
    assert "function fmtValue" not in html


def test_dashboard_has_a_favicon(client: TestClient) -> None:
    html = client.get("/").text

    assert 'rel="icon"' in html
    assert "data:image/svg+xml" in html


def test_series_of_measured_only_device_is_not_simulated(client: TestClient) -> None:
    # A synthetic payload labelled measured exercises the provenance label; it is
    # not evidence that real measurements exist.
    seed_device(client, device_id="lab-01", source="measured")

    data = client.get("/api/device/lab-01/series").json()

    assert data["source"] == "measured"
    assert data["is_simulated"] is False


def test_series_with_simulated_and_measured_readings_is_flagged_simulated(
    client: TestClient,
) -> None:
    seed_device(client, device_id="mix-01")
    # A synthetic measured reading makes the device mixed for the provenance label.
    measured = make_payload(
        timestamp="2026-01-01T02:00:00Z",
        device_id="mix-01",
        quantity="temperature",
        value=25.0,
        unit="°C",
        source="measured",
        calibration_id=None,
    )
    assert client.post("/readings", json=[measured]).status_code == 201

    data = client.get("/api/device/mix-01/series").json()

    assert data["source"] == "mixed"
    assert data["is_simulated"] is True


def test_unknown_device_returns_404_with_detail(client: TestClient) -> None:
    response = client.get("/api/device/nope/series")

    assert response.status_code == 404
    assert "unknown device" in response.json()["detail"]
    assert "nope" in response.json()["detail"]


def test_dashboard_has_a_forecast_form(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    html = response.text
    assert 'id="forecast-form"' in html
    for element_id in (
        "fc-strain",
        "fc-volume",
        "fc-days",
        "fc-biomass-price",
        "fc-electricity-price",
        "fc-power",
        "fc-setup-cost",
        "fc-currency",
        "fc-submit",
        "forecast-result",
    ):
        assert f'id="{element_id}"' in html


def test_dashboard_forecast_calls_the_forecast_endpoint(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    html = response.text
    assert '"/forecast?"' in html
    assert "not financial advice" in html
    assert "scenario band" in html
    assert "not a confidence interval" in html
    assert "/api/device/" in html
