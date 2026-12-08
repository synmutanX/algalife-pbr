"""Tests for :mod:`pbr.series`: the shared per-device aggregation."""

from __future__ import annotations

import warnings
from datetime import datetime, timedelta, timezone

import pytest

from pbr.co2 import (
    PLACEHOLDER_CALIBRATION,
    Calibration,
    PlaceholderCalibrationWarning,
)
from pbr.od import DEFAULT_LINEAR_LIMIT
from pbr.schema import ReadingRecord
from pbr.series import CHART_QUANTITIES, device_series, devices
from pbr.storage import ReadingStore

UTC = timezone.utc
START = datetime(2026, 1, 1, tzinfo=UTC)


def record(
    quantity: str,
    value: float,
    *,
    hours: float = 0.0,
    device_id: str = "dev-01",
    source: str = "simulated",
    unit: str | None = None,
) -> ReadingRecord:
    units = {"optical_density": "OD750", "temperature": "°C", "ph": "pH", "light": "µmol m-2 s-1"}
    return ReadingRecord(
        timestamp=START + timedelta(hours=hours),
        device_id=device_id,
        quantity=quantity,
        value=value,
        unit=unit or units[quantity],
        source=source,
        firmware_version="test",
    )


def store_with(records: list[ReadingRecord]) -> ReadingStore:
    store = ReadingStore(":memory:")
    store.insert_many(records)
    return store


def test_series_splits_quantities_and_keeps_order() -> None:
    with store_with(
        [
            record("temperature", 30.0, hours=2),
            record("optical_density", 0.2, hours=0),
            record("optical_density", 0.4, hours=1),
            record("ph", 9.4, hours=1),
            record("light", 100.0, hours=1),
        ]
    ) as store:
        series = device_series(store, "dev-01")

    assert series.readings == 5
    assert series.source == "simulated"
    assert series.is_simulated
    assert set(series.series) == set(CHART_QUANTITIES)
    assert [point.value for point in series.series["optical_density"]] == [0.2, 0.4]
    assert series.quantities == ("light", "optical_density", "ph", "temperature")


def test_co2_cumulative_matches_the_net_estimate() -> None:
    with store_with(
        [
            record("optical_density", 0.5, hours=0),
            record("optical_density", 0.8, hours=24),
            record("optical_density", 1.1, hours=48),
        ]
    ) as store:
        series = device_series(store, "dev-01")

    assert series.co2 is not None
    assert series.co2.od_start == pytest.approx(0.5)
    assert series.co2.od_end == pytest.approx(1.1)
    # Cumulative series starts at the second reading, not the first.
    assert len(series.co2_cumulative) == 2
    assert series.co2_cumulative[-1].value == pytest.approx(series.co2.co2_fixed_g_per_l.central)
    assert series.co2_cumulative[0].value < series.co2_cumulative[-1].value
    assert series.co2_range_label.endswith("g/L")


def test_decreasing_biomass_reports_zero_co2_not_negative() -> None:
    with store_with(
        [
            record("optical_density", 1.2, hours=0),
            record("optical_density", 0.6, hours=24),
        ]
    ) as store:
        series = device_series(store, "dev-01")

    assert series.co2 is not None
    assert series.co2.biomass_decreased
    assert series.co2.co2_fixed_g_per_l.central == 0.0
    assert series.co2_cumulative[-1].value == 0.0


def test_single_od_reading_has_no_co2_estimate() -> None:
    with store_with([record("optical_density", 0.5)]) as store:
        series = device_series(store, "dev-01")

    assert series.co2 is None
    assert series.co2_cumulative == ()
    assert series.co2_range_label == "n/a"


def test_mixed_sources_are_flagged_not_hidden() -> None:
    with store_with(
        [
            record("temperature", 30.0, hours=0, source="simulated"),
            record("temperature", 30.5, hours=1, source="measured"),
        ]
    ) as store:
        series = device_series(store, "dev-01")

    assert series.source == "mixed"
    assert series.is_simulated


def test_measured_only_device_is_not_simulated() -> None:
    with store_with([record("temperature", 30.0, source="measured")]) as store:
        series = device_series(store, "dev-01")

    assert series.source == "measured"
    assert not series.is_simulated


def test_unknown_device_raises() -> None:
    with (
        store_with([record("temperature", 30.0)]) as store,
        pytest.raises(ValueError, match="no readings for device"),
    ):
        device_series(store, "nope")


def test_payload_is_json_ready_and_omits_nothing_needed() -> None:
    with store_with(
        [
            record("optical_density", 0.5, hours=0),
            record("optical_density", 0.9, hours=24),
            record("temperature", 31.0, hours=24),
        ]
    ) as store:
        payload = device_series(store, "dev-01").to_payload()

    assert payload["device_id"] == "dev-01"
    assert payload["source"] == "simulated"
    assert payload["is_simulated"] is True
    assert payload["readings"] == 3
    assert set(payload["series"]) == {"optical_density", "temperature"}
    point = payload["series"]["optical_density"][0]
    assert set(point) == {"t", "v"}
    assert point["t"].endswith("Z")
    assert set(payload["co2"]["per_litre"]) == {"low", "central", "high"}
    assert payload["co2"]["per_litre"]["low"] <= payload["co2"]["per_litre"]["high"]
    assert payload["calibration_id"] == PLACEHOLDER_CALIBRATION.calibration_id


def test_payload_without_co2_is_explicit_none() -> None:
    with store_with([record("temperature", 30.0)]) as store:
        payload = device_series(store, "dev-01").to_payload()

    assert payload["co2"] is None
    assert payload["co2_cumulative"] == []


def test_payload_reports_the_configured_linear_limit() -> None:
    with store_with([record("temperature", 30.0)]) as store:
        default = device_series(store, "dev-01").to_payload()
        tighter = device_series(store, "dev-01", linear_limit=0.8).to_payload()

    assert default["linear_limit"] == DEFAULT_LINEAR_LIMIT
    assert tighter["linear_limit"] == 0.8


def test_placeholder_warning_is_not_leaked_by_aggregation() -> None:
    with (
        store_with(
            [
                record("optical_density", 0.5, hours=0),
                record("optical_density", 0.9, hours=24),
            ]
        ) as store,
        warnings.catch_warnings(record=True) as caught,
    ):
        warnings.simplefilter("always")
        device_series(store, "dev-01")

    categories = [item.category for item in caught]
    assert PlaceholderCalibrationWarning not in categories


def test_devices_lists_every_device_sorted() -> None:
    with store_with(
        [
            record("temperature", 30.0, device_id="b"),
            record("temperature", 30.0, device_id="a"),
            record("ph", 9.0, device_id="b"),
        ]
    ) as store:
        assert devices(store) == ("a", "b")


def test_payload_reports_the_calibration_actually_used() -> None:
    calibrated = Calibration(
        slope_g_per_l_per_od=0.42,
        intercept_g_per_l=0.01,
        calibration_id="test-cal-2026-05",
        is_placeholder=False,
    )
    with store_with(
        [
            record("optical_density", 0.5, hours=0),
            record("optical_density", 0.9, hours=24),
        ]
    ) as store:
        payload = device_series(store, "dev-01", calibration=calibrated).to_payload()

    assert payload["calibration_id"] == "test-cal-2026-05"
    assert payload["calibration_is_placeholder"] is False
