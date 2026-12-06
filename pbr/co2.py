"""Estimate CO2 fixed by a culture from optical-density readings.

The pipeline is:

1. convert each OD750 reading to dry biomass with a device calibration
   (``dry weight [g/L] = slope * OD + intercept``);
2. take the net biomass produced between the first and last reading;
3. multiply by a carbon fraction and by 44/12 (CO2 per carbon) to get grams
   of CO2 fixed.

The carbon fractions are assumptions: dry microalgal biomass is assumed to
contain 45-55 % carbon, with 50 % as the central value. The result is an
**estimate with a range**, not a measurement and not a certified carbon credit.
The default OD-to-biomass calibration is a placeholder and warns when used.
"""

from __future__ import annotations

import math
import warnings
from collections.abc import Iterable
from dataclasses import dataclass

from .model.growth import PLACEHOLDER_OD_PER_BIOMASS

# Carbon content of dry microalgal biomass as a fraction of dry weight.
# 50 % is the central assumption; 45-55 % gives the low-high range.
CARBON_FRACTION_LOW = 0.45
CARBON_FRACTION_CENTRAL = 0.50
CARBON_FRACTION_HIGH = 0.55

# Molar mass ratio: 44 g CO2 per 12 g C.
CO2_PER_CARBON = 44.0 / 12.0

# Grams of CO2 fixed per gram of dry biomass, for each carbon fraction.
# The central value is about 1.83 g/g (Chisti, 2007, see docs/co2-method.md).
CO2_PER_BIOMASS_LOW = CARBON_FRACTION_LOW * CO2_PER_CARBON
CO2_PER_BIOMASS_CENTRAL = CARBON_FRACTION_CENTRAL * CO2_PER_CARBON
CO2_PER_BIOMASS_HIGH = CARBON_FRACTION_HIGH * CO2_PER_CARBON

PLACEHOLDER_CALIBRATION_ID = "placeholder-od750"


class PlaceholderCalibrationWarning(UserWarning):
    """Warning emitted when the placeholder OD-to-biomass calibration is used."""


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


@dataclass(frozen=True)
class Calibration:
    """Linear OD-to-dry-weight calibration for one device and strain.

    ``dry weight [g/L] = slope_g_per_l_per_od * OD + intercept_g_per_l``.
    Both values are device- and strain-specific and must come from a dilution
    series on the real reactor. ``is_placeholder`` marks the shipped default,
    which is not a calibration result.
    """

    slope_g_per_l_per_od: float
    intercept_g_per_l: float = 0.0
    is_placeholder: bool = False
    calibration_id: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "slope_g_per_l_per_od", _positive("slope_g_per_l_per_od", self.slope_g_per_l_per_od)
        )
        object.__setattr__(
            self, "intercept_g_per_l", _number("intercept_g_per_l", self.intercept_g_per_l)
        )
        if self.calibration_id is not None and (
            not isinstance(self.calibration_id, str) or not self.calibration_id.strip()
        ):
            raise ValueError("calibration_id must be a non-blank string or None")


PLACEHOLDER_CALIBRATION = Calibration(
    slope_g_per_l_per_od=1.0 / PLACEHOLDER_OD_PER_BIOMASS,
    intercept_g_per_l=0.0,
    is_placeholder=True,
    calibration_id=PLACEHOLDER_CALIBRATION_ID,
)


@dataclass(frozen=True)
class EstimateRange:
    """Low, central, and high values of one estimate."""

    low: float
    central: float
    high: float

    def __post_init__(self) -> None:
        low = _non_negative("low", self.low)
        central = _non_negative("central", self.central)
        high = _non_negative("high", self.high)
        if not low <= central <= high:
            raise ValueError(f"estimate range must be ordered low <= central <= high, got {self!r}")


@dataclass(frozen=True)
class CO2Estimate:
    """CO2 fixed between the first and last OD reading of one series.

    Per-litre amounts are always present. Total amounts (``*_g``) are present
    only when a culture volume was supplied. ``biomass_decreased`` is true when
    the calibrated dry biomass at the last reading is below the first; the CO2
    fields are then zero because a net loss cannot be used to estimate fixation.
    """

    od_start: float
    od_end: float
    biomass_start_g_per_l: float
    biomass_end_g_per_l: float
    biomass_change_g_per_l: float
    co2_fixed_g_per_l: EstimateRange
    volume_l: float | None = None
    biomass_change_g: float | None = None
    co2_fixed_g: EstimateRange | None = None
    biomass_decreased: bool = False


def _warn_placeholder(calibration: Calibration) -> None:
    warnings.warn(
        f"Placeholder OD-to-biomass calibration {calibration.calibration_id!r} in use: "
        f"dry weight = {calibration.slope_g_per_l_per_od:.3f} * OD "
        f"{calibration.intercept_g_per_l:+.3f} g/L. This is not a real calibration; "
        "run a dilution series on the reactor before relying on these numbers.",
        PlaceholderCalibrationWarning,
        stacklevel=3,
    )


def _linear_biomass(od: float, calibration: Calibration) -> float:
    """Calibration line, clamped at zero because dry weight cannot be negative."""
    return max(0.0, calibration.slope_g_per_l_per_od * od + calibration.intercept_g_per_l)


def biomass_from_od(
    od: float, calibration: Calibration = PLACEHOLDER_CALIBRATION
) -> float:
    """Convert one OD750 reading to dry biomass in g/L.

    Warns with :class:`PlaceholderCalibrationWarning` when ``calibration`` is
    marked as a placeholder.
    The result is clamped at zero, because dry weight cannot be negative.

    Raises:
        ValueError: if the OD is negative or not a finite number.
    """
    concentration = _linear_biomass(_non_negative("optical density", od), calibration)
    if calibration.is_placeholder:
        _warn_placeholder(calibration)
    return concentration


def co2_from_biomass(dry_biomass_g: float) -> EstimateRange:
    """Grams of CO2 fixed for a given dry biomass mass, as a range.

    The central value uses 50 % carbon content (about 1.83 g CO2 per g dry
    biomass); the low and high values use 45 % and 55 %.

    Raises:
        ValueError: if ``dry_biomass_g`` is negative or not a finite number.
    """
    biomass = _non_negative("dry_biomass_g", dry_biomass_g)
    return EstimateRange(
        biomass * CO2_PER_BIOMASS_LOW,
        biomass * CO2_PER_BIOMASS_CENTRAL,
        biomass * CO2_PER_BIOMASS_HIGH,
    )


def estimate_co2(
    od_values: Iterable[float],
    *,
    calibration: Calibration = PLACEHOLDER_CALIBRATION,
    volume_l: float | None = None,
) -> CO2Estimate:
    """Estimate CO2 fixed from a series of OD750 readings.

    Only the first and the last reading determine the net biomass change; the
    values in between are validated but not integrated. This keeps the
    estimate conservative when OD falls and rises again (for example after a
    dilution or a sensor glitch).

    Args:
        od_values: Two or more OD750 readings in chronological order.
        calibration: Linear OD-to-dry-weight calibration.
        volume_l: Culture volume in litres. When omitted, only per-litre
            results are returned.

    Raises:
        ValueError: if fewer than two readings are given, any reading is
            negative or not finite, or the volume is not positive.
    """
    if volume_l is not None:
        volume_l = _positive("volume_l", volume_l)

    first: float | None = None
    last = 0.0
    count = 0
    for value in od_values:
        od = _non_negative("optical density", value)
        if first is None:
            first = od
        last = od
        count += 1
    if count < 2 or first is None:
        raise ValueError(f"need at least 2 OD readings to estimate a change, got {count}")

    if calibration.is_placeholder:
        _warn_placeholder(calibration)

    start = _linear_biomass(first, calibration)
    end = _linear_biomass(last, calibration)
    change_per_l = end - start
    decreased = change_per_l < 0.0
    produced_per_l = max(0.0, change_per_l)
    co2_per_l = co2_from_biomass(produced_per_l)

    if volume_l is None:
        return CO2Estimate(
            od_start=first,
            od_end=last,
            biomass_start_g_per_l=start,
            biomass_end_g_per_l=end,
            biomass_change_g_per_l=change_per_l,
            co2_fixed_g_per_l=co2_per_l,
            biomass_decreased=decreased,
        )

    return CO2Estimate(
        od_start=first,
        od_end=last,
        biomass_start_g_per_l=start,
        biomass_end_g_per_l=end,
        biomass_change_g_per_l=change_per_l,
        co2_fixed_g_per_l=co2_per_l,
        volume_l=volume_l,
        biomass_change_g=change_per_l * volume_l,
        co2_fixed_g=EstimateRange(
            co2_per_l.low * volume_l,
            co2_per_l.central * volume_l,
            co2_per_l.high * volume_l,
        ),
        biomass_decreased=decreased,
    )


__all__ = [
    "CARBON_FRACTION_CENTRAL",
    "CARBON_FRACTION_HIGH",
    "CARBON_FRACTION_LOW",
    "CO2_PER_BIOMASS_CENTRAL",
    "CO2_PER_BIOMASS_HIGH",
    "CO2_PER_BIOMASS_LOW",
    "CO2_PER_CARBON",
    "PLACEHOLDER_CALIBRATION",
    "PLACEHOLDER_CALIBRATION_ID",
    "CO2Estimate",
    "Calibration",
    "EstimateRange",
    "PlaceholderCalibrationWarning",
    "biomass_from_od",
    "co2_from_biomass",
    "estimate_co2",
]