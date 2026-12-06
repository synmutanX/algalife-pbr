"""Optical density from light-intensity readings (Beer-Lambert law).

OD = log10(I0 / I), where I0 is the detector reading through a blank
(medium only) and I is the reading through the culture, taken with the same
LED, wavelength, and light path. OD750 is common because it avoids
chlorophyll absorption; OD680 is also used.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

# A 1 cm path length is roughly linear up to OD 1. Above that, dilution is
# needed. The limit is a device property, so callers may override it.
DEFAULT_LINEAR_LIMIT = 1.0


@dataclass(frozen=True)
class OpticalDensity:
    """One OD result together with the inputs needed to interpret it."""

    value: float
    blank: float
    sample: float
    linear_limit: float = DEFAULT_LINEAR_LIMIT
    below_detection: bool = False
    """True when the sample was at least as bright as the blank.

    Sensor noise can make a culture read brighter than the blank; OD is then
    clamped to 0.0 instead of returning a physically meaningless negative value.
    """

    @property
    def in_linear_range(self) -> bool:
        """Whether the reading is expected to follow Beer-Lambert linearly."""
        return self.value <= self.linear_limit


def _positive_finite(name: str, value: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {number!r}")
    if number <= 0.0:
        raise ValueError(f"{name} must be > 0, got {number!r}")
    return number


def optical_density(
    blank: float,
    sample: float,
    *,
    linear_limit: float = DEFAULT_LINEAR_LIMIT,
) -> OpticalDensity:
    """Compute OD from one blank reading and one sample reading.

    ``blank`` is the intensity through medium only (I0), ``sample`` the
    intensity through the culture (I). Both must be positive and finite.

    Raises:
        ValueError: for non-numeric, non-finite, or non-positive intensities,
            or for a non-positive/non-finite ``linear_limit``.
    """
    i0 = _positive_finite("blank", blank)
    i = _positive_finite("sample", sample)
    limit = _positive_finite("linear_limit", linear_limit)

    if i >= i0:
        return OpticalDensity(
            value=0.0,
            blank=i0,
            sample=i,
            linear_limit=limit,
            below_detection=i > i0,
        )
    return OpticalDensity(
        value=math.log10(i0 / i),
        blank=i0,
        sample=i,
        linear_limit=limit,
    )


def average_blank(readings: Iterable[float]) -> float:
    """Average replicate blank readings (medium only) into one I0.

    Take several readings (three or more is a good habit) with the culture
    removed but the LED, detector, and path unchanged. Every reading must be
    positive and finite.

    Raises:
        ValueError: if ``readings`` is empty or contains an invalid value.
    """
    values = [_positive_finite("blank reading", reading) for reading in readings]
    if not values:
        raise ValueError("average_blank needs at least one reading")
    return math.fsum(values) / len(values)
