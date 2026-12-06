"""Yield and economics forecast for one planned photobioreactor run.

The forecast is built from the **illustrative** logistic growth model in
:mod:`pbr.model.growth`. A low/central/high band comes from scaling the
maximum specific growth rate by :data:`SCENARIO_MULTIPLIERS`.

Every model number is simulated output (``source="simulated"``). Nothing here
is a measurement from a real reactor, and the money section is an estimate, not
financial advice. Prices are always user inputs: no market price is assumed.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Protocol, runtime_checkable

from .co2 import (
    CO2_PER_BIOMASS_CENTRAL,
    CO2_PER_BIOMASS_HIGH,
    CO2_PER_BIOMASS_LOW,
    EstimateRange,
)
from .model import PRESETS, ReactorPreset, simulate

# The growth-rate multipliers that produce the low, central, and high band.
SCENARIO_MULTIPLIERS: tuple[float, float, float] = (0.8, 1.0, 1.2)

# Hours in one day, kept local so the money formula reads literally.
_HOURS_PER_DAY = 24.0

_SIMULATED_NOTE = (
    "Biomass and CO2 are simulated output from the illustrative growth model, not "
    "measurements from a real reactor. Money figures, when prices are supplied, "
    "apply your own prices to that simulated biomass."
)
_SCENARIO_NOTE = (
    "Low/central/high is a scenario band from varying the preset maximum growth rate; "
    "it is not a confidence interval."
)
_ESTIMATE_NOTE = "Results are estimates, not financial advice."
_CO2_NOTE = "CO2 fixed is an estimate with a range, not a carbon credit."
_NO_PRICES_NOTE = (
    "No prices were supplied, so revenue, running cost, and payback are not calculated."
)
_PRICES_NOTE = "Prices are user inputs, not market data."
_PAYBACK_NOTE = "Simple payback; it ignores labour, consumables, and financing."
_NO_PAYBACK_NOTE = (
    "The central run does not recover its electricity cost, so payback is not calculated."
)


def _number(name: str, value: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {number!r}")
    return number


def _positive(name: str, value: float) -> float:
    number = _number(name, value)
    if number <= 0.0:
        raise ValueError(f"{name} must be > 0, got {number!r}")
    return number


def _non_negative(name: str, value: float) -> float:
    number = _number(name, value)
    if number < 0.0:
        raise ValueError(f"{name} must be >= 0, got {number!r}")
    return number


def _text(name: str, value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-blank string, got {value!r}")
    return value.strip()


@dataclass(frozen=True)
class ForecastInput:
    """The question: strain, culture volume, and run length."""

    strain: str
    volume_l: float
    days: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "strain", _text("strain", self.strain))
        object.__setattr__(self, "volume_l", _positive("volume_l", self.volume_l))
        object.__setattr__(self, "days", _positive("days", self.days))


@dataclass(frozen=True)
class Prices:
    """User-supplied prices and power draw. ``currency`` is a label only.

    No value is a default market price: all four numbers must come from the
    user. ``currency`` is never converted; it only labels the money output.
    """

    biomass_price_per_kg: float
    electricity_price_per_kwh: float
    power_w: float
    setup_cost: float
    currency: str = "IDR"

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "biomass_price_per_kg",
            _non_negative("biomass_price_per_kg", self.biomass_price_per_kg),
        )
        object.__setattr__(
            self,
            "electricity_price_per_kwh",
            _non_negative("electricity_price_per_kwh", self.electricity_price_per_kwh),
        )
        object.__setattr__(self, "power_w", _non_negative("power_w", self.power_w))
        object.__setattr__(self, "setup_cost", _non_negative("setup_cost", self.setup_cost))
        object.__setattr__(self, "currency", _text("currency", self.currency))


@dataclass(frozen=True)
class SignedRange:
    """Low, central, and high values of one signed estimate.

    Unlike :class:`~pbr.co2.EstimateRange`, values may be negative: a run can
    lose money after electricity and setup costs.
    """

    low: float
    central: float
    high: float

    def __post_init__(self) -> None:
        low = _number("low", self.low)
        central = _number("central", self.central)
        high = _number("high", self.high)
        if not low <= central <= high:
            raise ValueError(f"range must be ordered low <= central <= high, got {self!r}")


def _range_payload(value: EstimateRange) -> dict[str, float]:
    return {"low": value.low, "central": value.central, "high": value.high}


def _signed_payload(value: SignedRange) -> dict[str, float]:
    return {"low": value.low, "central": value.central, "high": value.high}


@dataclass(frozen=True)
class MoneyForecast:
    """Revenue, running cost, net gain, and simple payback for one run."""

    currency: str
    biomass_price_per_kg: float
    electricity_price_per_kwh: float
    power_w: float
    setup_cost: float
    revenue: EstimateRange
    running_cost: float
    net_gain: SignedRange
    payback_days: float | None
    payback_note: str

    def to_payload(self) -> dict[str, object]:
        """Return the money section as a JSON-ready dict."""
        return {
            "currency": self.currency,
            "biomass_price_per_kg": self.biomass_price_per_kg,
            "electricity_price_per_kwh": self.electricity_price_per_kwh,
            "power_w": self.power_w,
            "setup_cost": self.setup_cost,
            "revenue": _range_payload(self.revenue),
            "running_cost": self.running_cost,
            "net_gain": _signed_payload(self.net_gain),
            "payback_days": self.payback_days,
            "payback_note": self.payback_note,
        }


@dataclass(frozen=True)
class Forecast:
    """The answer for one planned run.

    Biomass and CO2 are simulated estimates; money values, when prices are
    supplied, apply user prices to that simulated output.
    """

    strain: str
    preset_name: str
    volume_l: float
    days: float
    biomass_start_g_per_l: float
    biomass_end_g_per_l: EstimateRange
    biomass_produced_g: EstimateRange
    co2_fixed_g: EstimateRange
    money: MoneyForecast | None
    notes: tuple[str, ...]
    scenario_multipliers: tuple[float, float, float]
    source: str = "simulated"

    def to_payload(self) -> dict[str, object]:
        """Return the forecast as the exact JSON-ready dict the CLI prints."""
        return {
            "strain": self.strain,
            "preset_name": self.preset_name,
            "volume_l": self.volume_l,
            "days": self.days,
            "source": self.source,
            "scenario_multipliers": list(self.scenario_multipliers),
            "biomass_start_g_per_l": self.biomass_start_g_per_l,
            "biomass_end_g_per_l": _range_payload(self.biomass_end_g_per_l),
            "biomass_produced_g": _range_payload(self.biomass_produced_g),
            "co2_fixed_g": _range_payload(self.co2_fixed_g),
            "notes": list(self.notes),
            "money": None if self.money is None else self.money.to_payload(),
        }


@runtime_checkable
class Forecaster(Protocol):
    """Anything that can answer a :class:`ForecastInput`.

    A future implementation trained on real data can replace
    :class:`MechanisticForecaster` without changing callers.
    """

    def forecast(self, request: ForecastInput, *, prices: Prices | None = None) -> Forecast:
        """Return the forecast for one planned run."""


def _money_forecast(
    days: float, produced_g: EstimateRange, prices: Prices
) -> MoneyForecast:
    """Apply user prices to a produced-biomass estimate."""
    revenue = EstimateRange(
        produced_g.low / 1000.0 * prices.biomass_price_per_kg,
        produced_g.central / 1000.0 * prices.biomass_price_per_kg,
        produced_g.high / 1000.0 * prices.biomass_price_per_kg,
    )
    running_cost = (
        prices.power_w / 1000.0 * (days * _HOURS_PER_DAY) * prices.electricity_price_per_kwh
    )
    net_gain = SignedRange(
        revenue.low - running_cost - prices.setup_cost,
        revenue.central - running_cost - prices.setup_cost,
        revenue.high - running_cost - prices.setup_cost,
    )
    daily_net = (revenue.central - running_cost) / days
    if daily_net > 0.0:
        payback_days: float | None = prices.setup_cost / daily_net
        payback_note = _PAYBACK_NOTE
    else:
        payback_days = None
        payback_note = _NO_PAYBACK_NOTE
    return MoneyForecast(
        currency=prices.currency,
        biomass_price_per_kg=prices.biomass_price_per_kg,
        electricity_price_per_kwh=prices.electricity_price_per_kwh,
        power_w=prices.power_w,
        setup_cost=prices.setup_cost,
        revenue=revenue,
        running_cost=running_cost,
        net_gain=net_gain,
        payback_days=payback_days,
        payback_note=payback_note,
    )


class MechanisticForecaster:
    """Forecast from the illustrative growth model, with a scenario band.

    Each scenario reruns the simulation with
    ``mu_max_per_hour * multiplier``; ``seed=0`` and a one-hour step make the
    result reproducible.
    """

    def __init__(
        self,
        presets: Mapping[str, ReactorPreset] = PRESETS,
        multipliers: tuple[float, float, float] = SCENARIO_MULTIPLIERS,
    ) -> None:
        self.presets: dict[str, ReactorPreset] = {}
        for name, preset in presets.items():
            key = _text("preset name", name).lower()
            if not isinstance(preset, ReactorPreset):
                raise TypeError(
                    f"preset {key!r} must be a ReactorPreset, got {type(preset).__name__}"
                )
            self.presets[key] = preset
        values = tuple(
            _positive(f"multiplier {index}", value)
            for index, value in enumerate(multipliers)
        )
        if len(values) != 3:
            raise ValueError(f"multipliers must contain exactly 3 values, got {len(values)}")
        if not values[0] <= values[1] <= values[2]:
            raise ValueError("multipliers must be ordered low <= central <= high")
        self.multipliers: tuple[float, float, float] = (values[0], values[1], values[2])

    def forecast(self, request: ForecastInput, *, prices: Prices | None = None) -> Forecast:
        """Run the growth model once per scenario and assemble the forecast."""
        if not isinstance(request, ForecastInput):
            raise TypeError(f"request must be a ForecastInput, got {request!r}")
        if prices is not None and not isinstance(prices, Prices):
            raise TypeError(f"prices must be a Prices instance or None, got {prices!r}")
        key = request.strain.lower()
        try:
            preset = self.presets[key]
        except KeyError:
            choices = ", ".join(sorted(self.presets))
            raise ValueError(
                f"unknown strain {request.strain!r}; choose one of: {choices}"
            ) from None

        runs = []
        for multiplier in self.multipliers:
            scaled = replace(
                preset,
                growth=replace(
                    preset.growth,
                    mu_max_per_hour=preset.growth.mu_max_per_hour * multiplier,
                ),
            )
            runs.append(simulate(scaled, days=request.days, timestep_hours=1.0, seed=0))

        start = runs[1].initial.biomass_g_per_l
        ends = [run.final.biomass_g_per_l for run in runs]
        produced = [
            max(0.0, (run.final.biomass_g_per_l - run.initial.biomass_g_per_l) * request.volume_l)
            for run in runs
        ]
        biomass_end = EstimateRange(ends[0], ends[1], ends[2])
        biomass_produced = EstimateRange(produced[0], produced[1], produced[2])
        co2_fixed = EstimateRange(
            biomass_produced.low * CO2_PER_BIOMASS_LOW,
            biomass_produced.central * CO2_PER_BIOMASS_CENTRAL,
            biomass_produced.high * CO2_PER_BIOMASS_HIGH,
        )

        notes = [_SIMULATED_NOTE, _SCENARIO_NOTE, _CO2_NOTE, _ESTIMATE_NOTE]
        if prices is None:
            notes.append(_NO_PRICES_NOTE)
        else:
            notes.append(_PRICES_NOTE)

        return Forecast(
            strain=key,
            preset_name=preset.name,
            volume_l=request.volume_l,
            days=request.days,
            biomass_start_g_per_l=start,
            biomass_end_g_per_l=biomass_end,
            biomass_produced_g=biomass_produced,
            co2_fixed_g=co2_fixed,
            money=(
                None
                if prices is None
                else _money_forecast(request.days, biomass_produced, prices)
            ),
            notes=tuple(notes),
            scenario_multipliers=self.multipliers,
        )


def format_forecast(forecast: Forecast) -> str:
    """Render one forecast as a short, plain-text, multi-line summary."""
    end = forecast.biomass_end_g_per_l
    produced = forecast.biomass_produced_g
    co2 = forecast.co2_fixed_g
    lines = [
        f"AlgaLife PBR forecast (source: {forecast.source}; illustrative growth model)",
        f"Strain: {forecast.strain} (preset: {forecast.preset_name})",
        f"Volume: {forecast.volume_l:g} L for {forecast.days:g} days",
        (
            f"Biomass: {forecast.biomass_start_g_per_l:.3f} g/L start, "
            f"{end.central:.3f} g/L end (low {end.low:.3f}, high {end.high:.3f})"
        ),
        (
            f"Biomass produced: {produced.central:.2f} g "
            f"(low {produced.low:.2f}, high {produced.high:.2f})"
        ),
        (
            f"CO2 fixed estimate: {co2.central:.2f} g "
            f"(low {co2.low:.2f}, high {co2.high:.2f})"
        ),
    ]
    money = forecast.money
    if money is None:
        lines.append("Money: not calculated (no prices supplied)")
    else:
        lines.extend(
            [
                f"Money ({money.currency}; prices are user inputs, not market data):",
                (
                    f"  Revenue: {money.revenue.central:.2f} "
                    f"(low {money.revenue.low:.2f}, high {money.revenue.high:.2f})"
                ),
                f"  Running cost (electricity): {money.running_cost:.2f}",
                f"  Setup cost (one-off): {money.setup_cost:.2f}",
                (
                    f"  Net gain: {money.net_gain.central:.2f} "
                    f"(low {money.net_gain.low:.2f}, high {money.net_gain.high:.2f})"
                ),
            ]
        )
        if money.payback_days is None:
            lines.append("  Payback: not calculated (see note)")
        else:
            lines.append(f"  Payback: {money.payback_days:.1f} days")
        lines.append(f"  Note: {money.payback_note}")
    lines.append("Notes:")
    lines.extend(f"  - {note}" for note in forecast.notes)
    return "\n".join(lines)


__all__ = [
    "SCENARIO_MULTIPLIERS",
    "Forecast",
    "ForecastInput",
    "Forecaster",
    "MechanisticForecaster",
    "MoneyForecast",
    "Prices",
    "SignedRange",
    "format_forecast",
]