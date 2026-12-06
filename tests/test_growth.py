"""Tests for the illustrative growth simulator."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from itertools import pairwise

import pytest

from pbr.model import (
    CHLORELLA,
    SPIRULINA,
    Environment,
    LightCycle,
    SensorNoise,
    TemperatureCycle,
    advance_biomass,
    get_preset,
    growth_rate_per_hour,
    light_factor,
    ph_factor,
    simulate,
    temperature_factor,
)


def test_biomass_rises_then_plateaus_near_carrying_capacity() -> None:
    simulation = simulate(SPIRULINA, days=18, seed=42)
    biomass = [sample.biomass_g_per_l for sample in simulation.samples]
    capacity = SPIRULINA.growth.biomass_max_g_per_l

    assert biomass[0] == pytest.approx(SPIRULINA.initial_biomass_g_per_l)
    assert all(later >= earlier for earlier, later in pairwise(biomass))
    assert biomass[-1] > 0.95 * capacity
    assert biomass[-1] <= capacity

    last_day = [
        sample
        for sample in simulation.samples
        if sample.hours_since_start >= simulation.duration_hours - 24.0
    ]
    growth_in_last_day = last_day[-1].biomass_g_per_l - last_day[0].biomass_g_per_l
    assert growth_in_last_day < 0.005 * capacity


def test_same_seed_gives_identical_output() -> None:
    first = simulate(CHLORELLA, days=2, seed=2024)
    second = simulate(CHLORELLA, days=2, seed=2024)

    assert first.samples == second.samples


def test_different_seed_changes_readings_but_not_the_culture_state() -> None:
    first = simulate(CHLORELLA, days=1, seed=7)
    second = simulate(CHLORELLA, days=1, seed=8)

    assert [s.biomass_g_per_l for s in first.samples] == [
        s.biomass_g_per_l for s in second.samples
    ]
    assert [s.optical_density for s in first.samples] != [
        s.optical_density for s in second.samples
    ]


@pytest.mark.parametrize("temperature", [0.0, 10.0, 20.0, 44.0])
def test_temperature_factor_is_lower_away_from_optimum(temperature: float) -> None:
    parameters = SPIRULINA.growth

    assert temperature_factor(temperature, parameters) < temperature_factor(
        parameters.temperature_optimum_c, parameters
    )


def test_cool_reactor_produces_less_biomass_than_one_near_optimum() -> None:
    warm = simulate(SPIRULINA, days=4, seed=3)
    cool_preset = replace(
        SPIRULINA,
        temperature=replace(SPIRULINA.temperature, mean_c=18.0, amplitude_c=0.0),
    )
    cool = simulate(cool_preset, days=4, seed=3)

    assert cool.final.biomass_g_per_l < warm.final.biomass_g_per_l * 0.5


def test_ph_drifts_up_with_biomass_and_is_capped() -> None:
    assert SPIRULINA.ph_at(SPIRULINA.initial_biomass_g_per_l) == SPIRULINA.ph_initial

    dense = SPIRULINA.ph_at(SPIRULINA.growth.biomass_max_g_per_l)

    assert SPIRULINA.ph_initial < dense <= SPIRULINA.ph_max
    assert SPIRULINA.ph_at(100.0) == SPIRULINA.ph_max


def test_ph_factor_peaks_at_optimum() -> None:
    parameters = CHLORELLA.growth

    assert ph_factor(parameters.ph_optimum, parameters) == 1.0
    assert ph_factor(6.0, parameters) < ph_factor(7.0, parameters)
    assert ph_factor(9.0, parameters) < ph_factor(8.0, parameters)


def test_light_factor_is_zero_in_darkness_and_saturates() -> None:
    parameters = CHLORELLA.growth
    values = [light_factor(par, parameters) for par in (0.0, 10.0, 100.0, 1000.0)]

    assert values[0] == 0.0
    assert values == sorted(values)
    assert len(set(values)) == len(values)
    assert values[-1] < 1.0


def test_light_cycle_has_dark_night_and_peak_at_midday() -> None:
    cycle = LightCycle(peak_par=500.0, photoperiod_hours=12.0, sunrise_hour=6.0)

    assert cycle.par_at(0.0) == 0.0
    assert cycle.par_at(6.0) == 0.0
    assert cycle.par_at(12.0) == pytest.approx(500.0)
    assert cycle.par_at(18.0) == 0.0


def test_temperature_cycle_peaks_in_the_afternoon() -> None:
    cycle = TemperatureCycle(mean_c=26.0, amplitude_c=3.0, peak_hour=15.0)

    assert cycle.temperature_at(15.0) == pytest.approx(29.0)
    assert cycle.temperature_at(3.0) == pytest.approx(23.0)


def test_growth_rate_is_zero_at_zero_and_at_carrying_capacity() -> None:
    environment = Environment(light_par=500.0, temperature_c=32.0, ph=9.5)
    capacity = SPIRULINA.growth.biomass_max_g_per_l

    assert growth_rate_per_hour(0.0, environment, SPIRULINA.growth) == 0.0
    assert growth_rate_per_hour(capacity, environment, SPIRULINA.growth) == pytest.approx(0.0)


def test_advance_biomass_does_not_overshoot_carrying_capacity() -> None:
    parameters = SPIRULINA.growth
    environment = Environment(
        light_par=10000.0,
        temperature_c=parameters.temperature_optimum_c,
        ph=parameters.ph_optimum,
    )

    grown = advance_biomass(0.1, environment, parameters, hours=1000.0)

    assert grown == pytest.approx(parameters.biomass_max_g_per_l, rel=1e-6)
    assert grown <= parameters.biomass_max_g_per_l


def test_advance_biomass_with_zero_hours_is_identity() -> None:
    environment = Environment(light_par=500.0, temperature_c=30.0, ph=9.2)

    assert advance_biomass(0.2, environment, SPIRULINA.growth, 0.0) == 0.2


def test_samples_span_requested_duration() -> None:
    start = datetime(2024, 6, 1, 12, 0, tzinfo=timezone.utc)

    simulation = simulate(SPIRULINA, days=1, timestep_hours=2, start=start)

    assert len(simulation.samples) == 13
    assert simulation.samples[0].timestamp == start
    assert simulation.samples[-1].timestamp == start + timedelta(hours=24)
    assert simulation.samples[1].hours_since_start == pytest.approx(2.0)


def test_default_start_is_utc() -> None:
    simulation = simulate(SPIRULINA, days=1)

    assert simulation.initial.timestamp.utcoffset() == timedelta(0)


@pytest.mark.parametrize("name", ["spirulina", "SPIRULINA", " Spirulina "])
def test_get_preset_is_case_and_space_insensitive(name: str) -> None:
    assert get_preset(name) is SPIRULINA


def test_get_preset_rejects_unknown_name() -> None:
    with pytest.raises(ValueError, match="unknown preset"):
        get_preset("nope")


@pytest.mark.parametrize(
    "change",
    [
        {"mu_max_per_hour": 0.0},
        {"light_half_saturation_par": -1.0},
        {"temperature_optimum_c": float("nan")},
        {"temperature_sigma_c": 0.0},
        {"ph_optimum": 15.0},
        {"ph_sigma": 0.0},
        {"biomass_max_g_per_l": 0.0},
        {"od_per_biomass": -1.0},
    ],
)
def test_invalid_growth_parameters_raise(change: dict) -> None:
    with pytest.raises(ValueError):
        replace(SPIRULINA.growth, **change)


@pytest.mark.parametrize(
    "change",
    [
        {"peak_par": -1.0},
        {"photoperiod_hours": 0.0},
        {"photoperiod_hours": 25.0},
        {"sunrise_hour": 24.0},
    ],
)
def test_invalid_light_cycle_raises(change: dict) -> None:
    with pytest.raises(ValueError):
        LightCycle(**{"peak_par": 400.0, **change})


@pytest.mark.parametrize("change", [{"amplitude_c": -1.0}, {"peak_hour": 24.0}])
def test_invalid_temperature_cycle_raises(change: dict) -> None:
    with pytest.raises(ValueError):
        TemperatureCycle(**{"mean_c": 26.0, **change})


def test_invalid_sensor_noise_raises() -> None:
    with pytest.raises(ValueError):
        SensorNoise(ph_sd=-0.1)


@pytest.mark.parametrize(
    ("light", "ph"),
    [(-1.0, 7.0), (100.0, -0.1), (100.0, 14.1)],
)
def test_invalid_environment_raises(light: float, ph: float) -> None:
    with pytest.raises(ValueError):
        Environment(light_par=light, temperature_c=25.0, ph=ph)


def test_preset_rejects_ph_cap_below_start() -> None:
    with pytest.raises(ValueError):
        replace(SPIRULINA, ph_max=8.0)


def test_advance_biomass_rejects_negative_biomass() -> None:
    environment = Environment(light_par=500.0, temperature_c=30.0, ph=9.2)

    with pytest.raises(ValueError):
        advance_biomass(-0.1, environment, SPIRULINA.growth, 1.0)


@pytest.mark.parametrize(
    "change",
    [
        {"days": 0.0},
        {"days": -1.0},
        {"timestep_hours": 0.0},
        {"start": datetime(2024, 1, 1)},
    ],
)
def test_simulate_rejects_invalid_arguments(change: dict) -> None:
    with pytest.raises(ValueError):
        simulate(SPIRULINA, **change)


def test_simulate_rejects_wrong_types() -> None:
    with pytest.raises(TypeError):
        simulate("spirulina")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        simulate(SPIRULINA, start="2024-01-01")  # type: ignore[arg-type]