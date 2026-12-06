"""Illustrative growth presets for Spirulina and Chlorella.

These numbers are starting points for simulation and teaching. They are **not**
calibrated to any real reactor or strain, and they are not measurements.

The optimum temperatures and pH values follow the project brief: Spirulina
around 32 °C and pH 9.5, Chlorella around 27 °C and pH 7.5. Growth rates, light
half-saturation constants, and carrying capacities are illustrative guesses.
"""

from __future__ import annotations

from .growth import (
    GrowthParameters,
    LightCycle,
    ReactorPreset,
    TemperatureCycle,
)

SPIRULINA = ReactorPreset(
    name="Spirulina (illustrative defaults)",
    growth=GrowthParameters(
        mu_max_per_hour=0.09,
        light_half_saturation_par=150.0,
        temperature_optimum_c=32.0,
        temperature_sigma_c=8.0,
        ph_optimum=9.5,
        ph_sigma=0.9,
        biomass_max_g_per_l=1.2,
    ),
    light=LightCycle(peak_par=450.0, photoperiod_hours=12.0, sunrise_hour=6.0),
    temperature=TemperatureCycle(mean_c=30.0, amplitude_c=2.5, peak_hour=15.0),
    ph_initial=9.2,
    ph_rise_per_biomass=0.7,
    ph_max=10.8,
    initial_biomass_g_per_l=0.06,
)

CHLORELLA = ReactorPreset(
    name="Chlorella (illustrative defaults)",
    growth=GrowthParameters(
        mu_max_per_hour=0.11,
        light_half_saturation_par=120.0,
        temperature_optimum_c=27.0,
        temperature_sigma_c=7.0,
        ph_optimum=7.5,
        ph_sigma=0.8,
        biomass_max_g_per_l=2.0,
    ),
    light=LightCycle(peak_par=400.0, photoperiod_hours=12.0, sunrise_hour=6.0),
    temperature=TemperatureCycle(mean_c=26.0, amplitude_c=3.0, peak_hour=15.0),
    ph_initial=7.1,
    ph_rise_per_biomass=0.6,
    ph_max=9.0,
    initial_biomass_g_per_l=0.08,
)

PRESETS: dict[str, ReactorPreset] = {
    "spirulina": SPIRULINA,
    "chlorella": CHLORELLA,
}


def get_preset(name: str) -> ReactorPreset:
    """Look up a preset by name, case-insensitively.

    Raises:
        ValueError: if the name is unknown.
    """
    try:
        return PRESETS[name.strip().lower()]
    except (AttributeError, KeyError):
        choices = ", ".join(sorted(PRESETS))
        raise ValueError(f"unknown preset {name!r}; choose one of: {choices}") from None