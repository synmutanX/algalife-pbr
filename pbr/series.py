"""Per-device time series derived from stored readings.

The dashboard and the PNG report both need the same numbers, so the
aggregation lives here once. Everything returned is derived from stored
readings and carries the readings' ``source``: simulated data stays labelled
simulated all the way to the chart.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from datetime import datetime

from .co2 import (
    PLACEHOLDER_CALIBRATION,
    Calibration,
    CO2Estimate,
    PlaceholderCalibrationWarning,
    estimate_co2,
)
from .od import DEFAULT_LINEAR_LIMIT
from .schema import MEASURED, SIMULATED, format_timestamp
from .storage import ReadingStore

# Quantities charted by the dashboard and the PNG report.
CHART_QUANTITIES: tuple[str, ...] = ("optical_density", "temperature", "ph", "light")

# A device is treated as simulated if any of its readings is simulated:
# mixing the two in one chart would misrepresent provenance.
_MIXED_SOURCES = "mixed"


@dataclass(frozen=True)
class SeriesPoint:
    """One point of a single quantity's time series."""

    timestamp: datetime
    value: float


@dataclass(frozen=True)
class DeviceSeries:
    """Charted readings and the CO2 estimate for one device."""

    device_id: str
    source: str
    """``simulated``, ``measured``, or ``mixed`` when the device has both."""
    readings: int
    quantities: tuple[str, ...]
    series: dict[str, tuple[SeriesPoint, ...]]
    co2: CO2Estimate | None
    """Net CO2 fixed over the OD series, or None with fewer than two OD readings."""
    co2_cumulative: tuple[SeriesPoint, ...]
    """CO2 fixed so far (g/L, central estimate) after the first OD reading.

    The first OD reading is the baseline, so it has no cumulative point.
    """
    calibration_id: str | None = None
    """Identifier of the calibration behind ``co2``, exactly as supplied."""
    calibration_is_placeholder: bool = False
    """Whether ``co2`` came from a placeholder (uncalibrated) conversion."""
    linear_limit: float = DEFAULT_LINEAR_LIMIT
    """OD above which Beer-Lambert is assumed non-linear for this device."""

    @property
    def is_simulated(self) -> bool:
        """Whether any reading on this device is simulated."""
        return self.source in (SIMULATED, _MIXED_SOURCES)

    @property
    def co2_range_label(self) -> str:
        """Central CO2 estimate in g/L as a short label, or ``n/a``."""
        if self.co2 is None:
            return "n/a"
        return f"{self.co2.co2_fixed_g_per_l.central:.2f} g/L"

    @property
    def first_timestamp(self) -> datetime:
        """Timestamp of the earliest charted point."""
        for points in self.series.values():
            if points:
                return min(point.timestamp for point in points)
        raise ValueError(f"device {self.device_id!r} has no charted readings")

    def to_payload(self) -> dict[str, object]:
        """JSON-ready dict shared by ``GET /api/device/{id}/series`` and the page."""
        co2 = self.co2
        return {
            "device_id": self.device_id,
            "source": self.source,
            "is_simulated": self.is_simulated,
            "readings": self.readings,
            "quantities": list(self.quantities),
            "series": {
                quantity: [
                    {"t": format_timestamp(point.timestamp), "v": point.value}
                    for point in points
                ]
                for quantity, points in self.series.items()
            },
            "co2_cumulative": [
                {"t": format_timestamp(point.timestamp), "v": point.value}
                for point in self.co2_cumulative
            ],
            "co2": None
            if co2 is None
            else {
                "od_start": co2.od_start,
                "od_end": co2.od_end,
                "biomass_change_g_per_l": co2.biomass_change_g_per_l,
                "per_litre": {
                    "low": co2.co2_fixed_g_per_l.low,
                    "central": co2.co2_fixed_g_per_l.central,
                    "high": co2.co2_fixed_g_per_l.high,
                },
                "biomass_decreased": co2.biomass_decreased,
            },
            "calibration_id": self.calibration_id,
            "calibration_is_placeholder": self.calibration_is_placeholder,
            "linear_limit": self.linear_limit,
        }


def _co2_series(
    od_points: tuple[SeriesPoint, ...], calibration: Calibration
) -> tuple[CO2Estimate | None, tuple[SeriesPoint, ...]]:
    if len(od_points) < 2:
        return None, ()
    # estimate_co2 takes plain values; the placeholder warning is suppressed
    # because the dashboard and report label the placeholder themselves.

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PlaceholderCalibrationWarning)
        estimate = estimate_co2((point.value for point in od_points), calibration=calibration)
        cumulative: list[SeriesPoint] = []
        for index in range(1, len(od_points)):
            running = estimate_co2(
                (od_points[0].value, od_points[index].value), calibration=calibration
            )
            cumulative.append(
                SeriesPoint(
                    timestamp=od_points[index].timestamp,
                    value=running.co2_fixed_g_per_l.central,
                )
            )
    return estimate, tuple(cumulative)


def device_series(
    store: ReadingStore,
    device_id: str,
    *,
    calibration: Calibration = PLACEHOLDER_CALIBRATION,
    linear_limit: float = DEFAULT_LINEAR_LIMIT,
) -> DeviceSeries:
    """Build chart series and the CO2 estimate for one device."""
    records = store.query(device_id=device_id)
    if not records:
        raise ValueError(f"no readings for device {device_id!r}")

    grouped: dict[str, list[SeriesPoint]] = {}
    sources: set[str] = set()
    for record in records:
        sources.add(record.source)
        grouped.setdefault(record.quantity, []).append(
            SeriesPoint(timestamp=record.timestamp, value=record.value)
        )

    series = {
        quantity: tuple(points)
        for quantity, points in grouped.items()
        if quantity in CHART_QUANTITIES
    }
    od_points = tuple(grouped.get("optical_density", ()))
    co2, cumulative = _co2_series(od_points, calibration)

    if sources == {SIMULATED}:
        source = SIMULATED
    elif sources == {MEASURED}:
        source = MEASURED
    else:
        source = _MIXED_SOURCES

    return DeviceSeries(
        device_id=device_id,
        source=source,
        readings=len(records),
        quantities=tuple(sorted(grouped)),
        series=series,
        co2=co2,
        co2_cumulative=cumulative,
        calibration_id=calibration.calibration_id,
        calibration_is_placeholder=calibration.is_placeholder,
        linear_limit=linear_limit,
    )


def devices(store: ReadingStore) -> tuple[str, ...]:
    """Return every device id in the store, sorted."""
    return tuple(summary.device_id for summary in store.devices())


__all__ = [
    "CHART_QUANTITIES",
    "DeviceSeries",
    "SeriesPoint",
    "device_series",
    "devices",
]
