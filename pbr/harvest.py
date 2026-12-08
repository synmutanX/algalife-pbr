"""Harvest events derived from a simulated growth run.

Every record produced here is **simulated**: the biomass comes from
``pbr.model``, not from a real reactor. The default dry fraction (0.2) is an
illustrative placeholder, not a measurement. Dry mass is the simulated biomass
concentration times the reactor volume; wet mass is dry mass divided by the dry
fraction.
"""

from __future__ import annotations

import math
from itertools import pairwise

from pbr.model import Simulation
from pbr.schema import HarvestRecord

DEFAULT_DRY_FRACTION = 0.2


def _positive_finite(name: str, value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(  # noqa: TRY004 - contract requires ValueError here
            f"{name} must be a positive finite number, got {value!r}"
        )
    try:
        number = float(value)
    except (OverflowError, ValueError):
        raise ValueError(
            f"{name} must be a positive finite number, got {value!r}"
        ) from None
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError(f"{name} must be a positive finite number, got {value!r}")
    return number


def _dry_fraction(value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(  # noqa: TRY004 - contract requires ValueError here
            f"dry_fraction must be in (0, 1], got {value!r}"
        )
    try:
        number = float(value)
    except (OverflowError, ValueError):
        raise ValueError(
            f"dry_fraction must be in (0, 1], got {value!r}"
        ) from None
    if not math.isfinite(number) or not 0.0 < number <= 1.0:
        raise ValueError(f"dry_fraction must be in (0, 1], got {value!r}")
    return number


def harvests_from_simulation(
    simulation: Simulation,
    *,
    device_id: str,
    threshold_g_per_l: float,
    volume_l: float,
    dry_fraction: float = DEFAULT_DRY_FRACTION,
    method: str = "simulated_threshold",
) -> list[HarvestRecord]:
    """Return one simulated harvest per upward crossing of a biomass threshold.

    A crossing is counted at sample ``i`` when the previous sample was below
    ``threshold_g_per_l`` and the current one is at or above it. A run that
    already starts at or above the threshold therefore emits nothing for that
    first sample. ``dry_mass_g`` is the sample's biomass concentration times
    ``volume_l``; ``wet_mass_g`` is dry mass divided by ``dry_fraction``.

    Raises:
        ValueError: if ``threshold_g_per_l`` or ``volume_l`` is not a positive
            finite number, or ``dry_fraction`` is not in ``(0, 1]``.
    """
    threshold = _positive_finite("threshold_g_per_l", threshold_g_per_l)
    volume = _positive_finite("volume_l", volume_l)
    fraction = _dry_fraction(dry_fraction)

    harvests: list[HarvestRecord] = []
    for previous, sample in pairwise(simulation.samples):
        if previous.biomass_g_per_l < threshold <= sample.biomass_g_per_l:
            dry_mass = sample.biomass_g_per_l * volume
            harvests.append(
                HarvestRecord(
                    timestamp=sample.timestamp,
                    device_id=device_id,
                    wet_mass_g=dry_mass / fraction,
                    dry_mass_g=dry_mass,
                    method=method,
                    source="simulated",
                )
            )
    return harvests


__all__ = ["DEFAULT_DRY_FRACTION", "harvests_from_simulation"]