"""Seasonal harvest forecasting for a simulated multi-reactor area.

Everything in this module is illustrative and simulated. The monthly climate
table is invented for the scenario, the biomass comes from the illustrative
``pbr.model`` presets, and the baselines are fitted to that simulated history.
No number here is a measured, validated, field-tested, or certified result, and
none of it is a claim about real-world accuracy.
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import numpy as np

from .aggregate import period_window
from .harvest import DEFAULT_DRY_FRACTION
from .model import (
    Environment,
    advance_biomass,
    get_preset,
    light_factor,
    temperature_factor,
)
from .schema import HarvestRecord

MASS_DRY = "dry_mass_g"
MASS_WET = "wet_mass_g"
BASELINE_SEASONAL_NAIVE = "seasonal_naive"
BASELINE_MECHANISTIC = "mechanistic_climate"
DEFAULT_SCENARIO_AREA = "demo-area"
DEFAULT_SCENARIO_DEVICES = 6
DEFAULT_SCENARIO_YEARS = 3.0
DEFAULT_SCENARIO_SEED = 0
DEFAULT_SCENARIO_START = datetime(2023, 1, 1, tzinfo=timezone.utc)
DEFAULT_FORECAST_MONTHS = 3
DEFAULT_BACKTEST_MONTHS = 12
DEFAULT_HARVEST_THRESHOLD_G_PER_L = 0.9


@dataclass(frozen=True)
class MonthlyClimate:
    """One month of an illustrative climate pattern (not measured data)."""

    month: int
    mean_par: float
    mean_temperature_c: float


# Illustrative tropical-lowland climate pattern, wet season November-April.
# The values are invented for the simulation. They are not measured climate
# records and must not be used as real-world data.
MONTHLY_CLIMATE: tuple[MonthlyClimate, ...] = (
    MonthlyClimate(month=1, mean_par=380.0, mean_temperature_c=27.0),
    MonthlyClimate(month=2, mean_par=400.0, mean_temperature_c=27.2),
    MonthlyClimate(month=3, mean_par=430.0, mean_temperature_c=27.5),
    MonthlyClimate(month=4, mean_par=470.0, mean_temperature_c=27.8),
    MonthlyClimate(month=5, mean_par=530.0, mean_temperature_c=28.0),
    MonthlyClimate(month=6, mean_par=580.0, mean_temperature_c=28.2),
    MonthlyClimate(month=7, mean_par=620.0, mean_temperature_c=28.2),
    MonthlyClimate(month=8, mean_par=640.0, mean_temperature_c=28.1),
    MonthlyClimate(month=9, mean_par=610.0, mean_temperature_c=28.0),
    MonthlyClimate(month=10, mean_par=560.0, mean_temperature_c=28.0),
    MonthlyClimate(month=11, mean_par=460.0, mean_temperature_c=27.6),
    MonthlyClimate(month=12, mean_par=390.0, mean_temperature_c=27.2),
)


def climate_for(month: int) -> MonthlyClimate:
    """Return the illustrative climate of one calendar month (1-12).

    Raises:
        ValueError: if ``month`` is not an integer between 1 and 12.
    """
    if not isinstance(month, int) or isinstance(month, bool) or not 1 <= month <= 12:
        raise ValueError(f"month must be an integer between 1 and 12, got {month!r}")
    return MONTHLY_CLIMATE[month - 1]


def _finite(name: str, value: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def _positive(name: str, value: float) -> float:
    number = _finite(name, value)
    if number <= 0.0:
        raise ValueError(f"{name} must be > 0, got {value!r}")
    return number


@dataclass
class _DeviceState:
    device_id: str
    volume_l: float
    light_multiplier: float
    temperature_offset_c: float
    biomass_g_per_l: float


def simulate_area(
    *,
    area_code: str = DEFAULT_SCENARIO_AREA,
    devices: int = DEFAULT_SCENARIO_DEVICES,
    years: float = DEFAULT_SCENARIO_YEARS,
    start: datetime = DEFAULT_SCENARIO_START,
    seed: int = DEFAULT_SCENARIO_SEED,
    preset: str = "spirulina",
    volume_l: float = 100.0,
    harvest_threshold_g_per_l: float = DEFAULT_HARVEST_THRESHOLD_G_PER_L,
) -> list[HarvestRecord]:
    """Simulate a multi-reactor area and return its harvest events.

    This is a simulation only. It simplifies the daily light cycle to a monthly
    mean daylight PAR, treats each month as a step change in climate, and resets
    a device to the preset initial biomass after every threshold harvest.

    Each device gets a seeded light multiplier, temperature offset, and volume.
    One area-wide weather multiplier is drawn per day and shared by all devices.
    Raises:
        ValueError: for invalid arguments, an unknown preset, or a harvest
            threshold at or above the preset biomass maximum.
    """
    if not isinstance(area_code, str) or not area_code.strip():
        raise ValueError("area_code must be a non-empty string")
    if not isinstance(devices, int) or isinstance(devices, bool) or devices < 1:
        raise ValueError(f"devices must be an integer >= 1, got {devices!r}")
    years_value = _positive("years", years)
    if not isinstance(start, datetime) or start.tzinfo is None or start.utcoffset() is None:
        raise ValueError("start must be a timezone-aware datetime")
    volume = _positive("volume_l", volume_l)
    threshold = _positive("harvest_threshold_g_per_l", harvest_threshold_g_per_l)
    preset_obj = get_preset(preset)
    growth = preset_obj.growth
    if threshold >= growth.biomass_max_g_per_l:
        raise ValueError(
            "harvest_threshold_g_per_l must be below the preset biomass maximum "
            f"{growth.biomass_max_g_per_l!r}, got {threshold!r}"
        )

    rng = random.Random(seed)
    states: list[_DeviceState] = []
    for index in range(1, devices + 1):
        states.append(
            _DeviceState(
                device_id=f"{area_code}-{index:02d}",
                volume_l=volume * rng.uniform(0.8, 1.2),
                light_multiplier=min(1.5, max(0.5, rng.gauss(1.0, 0.06))),
                temperature_offset_c=rng.gauss(0.0, 0.4),
                biomass_g_per_l=preset_obj.initial_biomass_g_per_l,
            )
        )

    days = max(1, round(years_value * 365))
    harvests: list[HarvestRecord] = []
    for day in range(days):
        moment = start + timedelta(days=day)
        climate = climate_for(moment.month)
        weather = rng.lognormvariate(0.0, 0.12)
        for state in states:
            light = climate.mean_par * weather * state.light_multiplier
            temperature = (
                climate.mean_temperature_c
                + state.temperature_offset_c
                + rng.gauss(0.0, 0.25)
            )
            biomass = advance_biomass(
                state.biomass_g_per_l,
                Environment(
                    light_par=max(0.0, light),
                    temperature_c=temperature,
                    ph=preset_obj.ph_at(state.biomass_g_per_l),
                ),
                growth,
                24.0,
            )
            if biomass >= threshold:
                dry_mass = biomass * state.volume_l
                harvests.append(
                    HarvestRecord(
                        timestamp=moment,
                        device_id=state.device_id,
                        wet_mass_g=dry_mass / DEFAULT_DRY_FRACTION,
                        dry_mass_g=dry_mass,
                        method="simulated_threshold",
                        source="simulated",
                    )
                )
                state.biomass_g_per_l = preset_obj.initial_biomass_g_per_l
            else:
                state.biomass_g_per_l = biomass

    harvests.sort(key=lambda record: (record.timestamp, record.device_id))
    return harvests


@dataclass(frozen=True)
class MonthlyTotal:
    """One calendar month of summed harvest mass for an area."""

    key: str
    month_start: datetime
    harvests: int
    devices: int
    mass_g: float
    simulated_harvests: int
    measured_harvests: int

    def to_payload(self) -> dict[str, object]:
        """Return the JSON-ready month row."""
        return {
            "month": self.key,
            "harvests": self.harvests,
            "devices": self.devices,
            "mass_g": self.mass_g,
            "simulated_harvests": self.simulated_harvests,
            "measured_harvests": self.measured_harvests,
        }


@dataclass(frozen=True)
class MonthlySeries:
    """A gap-filled monthly harvest history for one area."""

    area_code: str | None
    mass_basis: str
    devices: int
    totals: tuple[MonthlyTotal, ...]

    @property
    def months(self) -> int:
        """Number of calendar months in the series, gaps included."""
        return len(self.totals)

    def to_payload(self) -> dict[str, object]:
        """Return the JSON-ready history block."""
        return {
            "area_code": self.area_code,
            "mass_basis": self.mass_basis,
            "history": {
                "months": self.months,
                "devices": self.devices,
                "simulated_harvests": sum(total.simulated_harvests for total in self.totals),
                "measured_harvests": sum(total.measured_harvests for total in self.totals),
                "first_month": self.totals[0].key,
                "last_month": self.totals[-1].key,
                "totals": [total.to_payload() for total in self.totals],
            },
        }


@dataclass
class _MonthAccumulator:
    month_start: datetime
    devices: set[str] = field(default_factory=set)
    harvests: int = 0
    mass_g: float = 0.0
    simulated_harvests: int = 0
    measured_harvests: int = 0


def _next_month_start(start: datetime) -> datetime:
    if start.month == 12:
        return start.replace(year=start.year + 1, month=1)
    return start.replace(month=start.month + 1)


def _month_key(moment: datetime) -> str:
    return f"{moment.year:04d}-{moment.month:02d}"


def monthly_totals(
    harvests: Iterable[HarvestRecord],
    *,
    area_code: str | None = None,
) -> MonthlySeries:
    """Sum harvests by UTC calendar month, filling months with no harvests.

    Every record with a dry mass uses the dry-mass basis; if any record lacks
    dry mass, the whole series uses the wet-mass basis instead. The two bases
    are never mixed. Raises:
        ValueError: if ``harvests`` is empty or ``area_code`` is blank.
    """
    records = list(harvests)
    if not records:
        raise ValueError("harvests must not be empty")
    if area_code is not None and (
        not isinstance(area_code, str) or not area_code.strip()
    ):
        raise ValueError("area_code must be a non-empty string")

    mass_basis = (
        MASS_DRY if all(record.dry_mass_g is not None for record in records) else MASS_WET
    )
    buckets: dict[str, _MonthAccumulator] = {}
    for record in records:
        window = period_window(record.timestamp, "month")
        bucket = buckets.get(window.key)
        if bucket is None:
            bucket = _MonthAccumulator(month_start=window.start)
            buckets[window.key] = bucket
        bucket.harvests += 1
        bucket.devices.add(record.device_id)
        if mass_basis == MASS_DRY:
            bucket.mass_g += float(record.dry_mass_g)
        else:
            bucket.mass_g += float(record.wet_mass_g)
        if record.is_simulated:
            bucket.simulated_harvests += 1
        else:
            bucket.measured_harvests += 1

    starts = [bucket.month_start for bucket in buckets.values()]
    first = min(starts)
    last = max(starts)
    totals: list[MonthlyTotal] = []
    cursor = first
    while cursor <= last:
        key = _month_key(cursor)
        bucket = buckets.get(key)
        if bucket is None:
            totals.append(
                MonthlyTotal(
                    key=key,
                    month_start=cursor,
                    harvests=0,
                    devices=0,
                    mass_g=0.0,
                    simulated_harvests=0,
                    measured_harvests=0,
                )
            )
        else:
            totals.append(
                MonthlyTotal(
                    key=key,
                    month_start=bucket.month_start,
                    harvests=bucket.harvests,
                    devices=len(bucket.devices),
                    mass_g=bucket.mass_g,
                    simulated_harvests=bucket.simulated_harvests,
                    measured_harvests=bucket.measured_harvests,
                )
            )
        cursor = _next_month_start(cursor)

    devices = len({record.device_id for record in records})
    return MonthlySeries(
        area_code=area_code,
        mass_basis=mass_basis,
        devices=devices,
        totals=tuple(totals),
    )


def climate_growth_index(month: int, preset: str = "spirulina") -> float:
    """Return the illustrative climate growth index for a calendar month.

    The index is ``light_factor(mean_par) * temperature_factor(mean_temperature)``
    on the preset's growth parameters. pH is deliberately excluded: culture pH is
    managed by the operator and is not a climate input.
    """
    climate = climate_for(month)
    growth = get_preset(preset).growth
    return light_factor(climate.mean_par, growth) * temperature_factor(
        climate.mean_temperature_c, growth
    )


@dataclass(frozen=True)
class MonthlyForecast:
    """One forecast month with both baseline predictions."""

    key: str
    month_start: datetime
    seasonal_naive_g: float
    mechanistic_g: float

    def to_payload(self) -> dict[str, object]:
        """Return the JSON-ready forecast row."""
        return {
            "month": self.key,
            "seasonal_naive_g": self.seasonal_naive_g,
            "mechanistic_g": self.mechanistic_g,
        }


def forecast_area(
    series: MonthlySeries,
    *,
    months: int = DEFAULT_FORECAST_MONTHS,
    preset: str = "spirulina",
) -> tuple[MonthlyForecast, ...]:
    """Forecast the months after ``series`` with both baselines.

    Seasonal naive copies the same calendar month one year earlier. The
    mechanistic baseline fits one non-negative level over the whole history with
    the climate growth index, then applies that level to the target months.
    Raises:
        ValueError: for an invalid horizon, fewer than 12 history months, or a
            zero climate-index sum.
    """
    if not isinstance(months, int) or isinstance(months, bool) or not 1 <= months <= 12:
        raise ValueError(f"months must be an integer between 1 and 12, got {months!r}")
    if series.months < 12:
        raise ValueError(
            f"seasonal naive needs at least 12 months of history, got {series.months}"
        )

    observed = np.asarray([total.mass_g for total in series.totals], dtype=float)
    index = np.asarray(
        [climate_growth_index(total.month_start.month, preset) for total in series.totals],
        dtype=float,
    )
    index_sum = float(np.sum(index))
    if index_sum == 0.0:
        raise ValueError("climate growth index sum is zero; cannot fit a level")
    level = float(np.sum(observed)) / index_sum

    last_start = series.totals[-1].month_start
    forecasts: list[MonthlyForecast] = []
    for offset in range(months):
        month_start = last_start
        for _ in range(offset + 1):
            month_start = _next_month_start(month_start)
        seasonal = max(0.0, float(series.totals[-12 + offset].mass_g))
        mechanistic = max(
            0.0, level * climate_growth_index(month_start.month, preset)
        )
        forecasts.append(
            MonthlyForecast(
                key=_month_key(month_start),
                month_start=month_start,
                seasonal_naive_g=seasonal,
                mechanistic_g=mechanistic,
            )
        )
    return tuple(forecasts)


@dataclass(frozen=True)
class BaselineScore:
    """Backtest error metrics for one baseline."""

    baseline: str
    n: int
    mae_g: float
    rmse_g: float
    relative_mae: float
    bias_g: float

    def to_payload(self) -> dict[str, object]:
        """Return the JSON-ready score."""
        return {
            "baseline": self.baseline,
            "n": self.n,
            "mae_g": self.mae_g,
            "rmse_g": self.rmse_g,
            "relative_mae": self.relative_mae,
            "bias_g": self.bias_g,
        }


@dataclass(frozen=True)
class BacktestReport:
    """Expanding-window backtest of both baselines on one history."""

    horizon_months: int
    initial_train_months: int
    scores: tuple[BaselineScore, ...]

    def to_payload(self) -> dict[str, object]:
        """Return the JSON-ready backtest block."""
        return {
            "horizon_months": self.horizon_months,
            "initial_train_months": self.initial_train_months,
            "scores": [score.to_payload() for score in self.scores],
        }


def _score(
    baseline: str, actual: list[float], predicted: list[float]
) -> BaselineScore:
    actuals = np.asarray(actual, dtype=float)
    predictions = np.asarray(predicted, dtype=float)
    errors = predictions - actuals
    actual_sum = float(np.sum(actuals))
    return BaselineScore(
        baseline=baseline,
        n=int(actuals.size),
        mae_g=float(np.mean(np.abs(errors))),
        rmse_g=float(np.sqrt(np.mean(np.square(errors)))),
        relative_mae=(
            float(np.sum(np.abs(errors))) / actual_sum if actual_sum != 0.0 else 0.0
        ),
        bias_g=float(np.mean(errors)),
    )


def backtest_area(
    series: MonthlySeries,
    *,
    horizon_months: int = DEFAULT_BACKTEST_MONTHS,
    preset: str = "spirulina",
) -> BacktestReport:
    """Backtest both baselines on the last ``horizon_months`` months.

    An expanding window is used: each target month is predicted from the months
    before it only, so there is no future leakage. This is a backtest on
    simulated illustrative history, not a real-world accuracy claim.
    Raises:
        ValueError: for an invalid horizon, too little history, or a zero
            climate-index sum in a training slice.
    """
    if (
        not isinstance(horizon_months, int)
        or isinstance(horizon_months, bool)
        or not 1 <= horizon_months <= 12
    ):
        raise ValueError(
            f"horizon_months must be an integer between 1 and 12, got {horizon_months!r}"
        )
    if series.months < horizon_months + 12:
        raise ValueError(
            f"backtest needs at least {horizon_months + 12} months of history, "
            f"got {series.months}"
        )

    actual: list[float] = []
    seasonal: list[float] = []
    mechanistic: list[float] = []
    first_target = series.months - horizon_months
    for index in range(first_target, series.months):
        target = series.totals[index]
        training = series.totals[:index]
        actual.append(float(target.mass_g))
        seasonal.append(max(0.0, float(series.totals[index - 12].mass_g)))

        observed = np.asarray([total.mass_g for total in training], dtype=float)
        climate_index = np.asarray(
            [climate_growth_index(total.month_start.month, preset) for total in training],
            dtype=float,
        )
        index_sum = float(np.sum(climate_index))
        if index_sum == 0.0:
            raise ValueError("climate growth index sum is zero in the training slice")
        level = float(np.sum(observed)) / index_sum
        mechanistic.append(
            max(0.0, level * climate_growth_index(target.month_start.month, preset))
        )

    return BacktestReport(
        horizon_months=horizon_months,
        initial_train_months=series.months - horizon_months,
        scores=(
            _score(BASELINE_SEASONAL_NAIVE, actual, seasonal),
            _score(BASELINE_MECHANISTIC, actual, mechanistic),
        ),
    )


@dataclass(frozen=True)
class HarvestForecastReport:
    """A monthly history with its forecast and optional backtest."""

    series: MonthlySeries
    forecast: tuple[MonthlyForecast, ...]
    backtest: BacktestReport | None

    def to_payload(self) -> dict[str, object]:
        """Return the combined JSON-ready report."""
        payload = self.series.to_payload()
        payload["forecast"] = [forecast.to_payload() for forecast in self.forecast]
        payload["backtest"] = (
            self.backtest.to_payload() if self.backtest is not None else None
        )
        return payload


def build_report(
    series: MonthlySeries,
    *,
    months: int = DEFAULT_FORECAST_MONTHS,
    backtest_months: int = DEFAULT_BACKTEST_MONTHS,
    preset: str = "spirulina",
) -> HarvestForecastReport:
    """Build the forecast and, when history allows, the backtest."""
    forecast = forecast_area(series, months=months, preset=preset)
    backtest = (
        backtest_area(series, horizon_months=backtest_months, preset=preset)
        if series.months >= backtest_months + 12
        else None
    )
    return HarvestForecastReport(series=series, forecast=forecast, backtest=backtest)


def format_harvest_forecast(report: HarvestForecastReport, *, source: str) -> str:
    """Render a forecast report as stable plain text for the CLI."""
    series = report.series
    area = series.area_code if series.area_code is not None else "all areas"
    basis = "dry mass" if series.mass_basis == MASS_DRY else "wet mass"
    simulated_source = "simulated" in source.lower()
    lines = [f"harvest forecast — source: {source}"]
    if simulated_source:
        lines.append(
            "SIMULATED scenario output; illustrative, not measured field data"
        )
    lines.append(f"area: {area}")
    lines.append(
        f"history: {series.months} months "
        f"({series.totals[0].key} to {series.totals[-1].key})"
    )
    lines.append(f"mass basis: {basis} ({series.mass_basis})")
    lines.append(f"devices: {series.devices}")
    simulated = sum(total.simulated_harvests for total in series.totals)
    measured = sum(total.measured_harvests for total in series.totals)
    lines.append(
        f"harvests: {simulated + measured} total "
        f"(simulated {simulated}, measured {measured})"
    )
    if report.backtest is None:
        lines.append("backtest skipped: not enough history for the requested window")
    else:
        lines.append(
            f"backtest: {report.backtest.horizon_months} months, "
            f"initial training window {report.backtest.initial_train_months} months"
        )
        for score in report.backtest.scores:
            lines.append(
                f"  {score.baseline}: n={score.n}, MAE {score.mae_g:.3f} g, "
                f"RMSE {score.rmse_g:.3f} g, relative MAE {score.relative_mae:.3f}, "
                f"bias {score.bias_g:+.3f} g"
            )
    lines.append(
        f"forecast: {len(report.forecast)} months after {series.totals[-1].key}"
    )
    for forecast in report.forecast:
        lines.append(
            f"  {forecast.key}: seasonal_naive {forecast.seasonal_naive_g:.3f} g, "
            f"mechanistic_climate {forecast.mechanistic_g:.3f} g"
        )
    if simulated_source:
        lines.append(
            "note: illustrative simulated baselines are estimates, "
            "not a real-world accuracy claim."
        )
    else:
        lines.append(
            "note: database-derived baselines are estimates, "
            "not a real-world accuracy claim."
        )
    return "\n".join(lines)


__all__ = [
    "BASELINE_MECHANISTIC",
    "BASELINE_SEASONAL_NAIVE",
    "DEFAULT_BACKTEST_MONTHS",
    "DEFAULT_FORECAST_MONTHS",
    "DEFAULT_HARVEST_THRESHOLD_G_PER_L",
    "DEFAULT_SCENARIO_AREA",
    "DEFAULT_SCENARIO_DEVICES",
    "DEFAULT_SCENARIO_SEED",
    "DEFAULT_SCENARIO_START",
    "DEFAULT_SCENARIO_YEARS",
    "MASS_DRY",
    "MASS_WET",
    "MONTHLY_CLIMATE",
    "BacktestReport",
    "BaselineScore",
    "HarvestForecastReport",
    "MonthlyClimate",
    "MonthlyForecast",
    "MonthlySeries",
    "MonthlyTotal",
    "backtest_area",
    "build_report",
    "climate_for",
    "climate_growth_index",
    "forecast_area",
    "format_harvest_forecast",
    "monthly_totals",
    "simulate_area",
]