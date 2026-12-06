"""Tests for the shared sensor interface and the simulated sensors."""

from datetime import datetime, timezone

import pytest

from pbr.model import SPIRULINA, Simulation, simulate
from pbr.sensors import (
    SIMULATED,
    Reading,
    SimulatedLightSensor,
    SimulatedODSensor,
    SimulatedPHSensor,
    SimulatedSensor,
    SimulatedTemperatureSensor,
    simulated_sensors,
)


@pytest.fixture
def simulation() -> Simulation:
    return simulate(SPIRULINA, days=1, timestep_hours=3, seed=7)


def test_od_sensor_replays_every_sample(simulation) -> None:
    sensor = SimulatedODSensor(simulation)

    readings = list(sensor.readings())

    assert [reading.value for reading in readings] == [
        sample.optical_density for sample in simulation.samples
    ]
    assert [reading.timestamp for reading in readings] == [
        sample.timestamp for sample in simulation.samples
    ]
    assert {reading.quantity for reading in readings} == {"optical_density"}
    assert {reading.unit for reading in readings} == {"OD750"}
    assert {reading.source for reading in readings} == {SIMULATED}


def test_temperature_sensor_replays_every_sample(simulation) -> None:
    sensor = SimulatedTemperatureSensor(simulation)

    readings = list(sensor.readings())

    assert [reading.value for reading in readings] == [
        sample.temperature_c for sample in simulation.samples
    ]
    assert [reading.timestamp for reading in readings] == [
        sample.timestamp for sample in simulation.samples
    ]
    assert {reading.quantity for reading in readings} == {"temperature"}
    assert {reading.unit for reading in readings} == {"°C"}
    assert {reading.source for reading in readings} == {SIMULATED}


def test_ph_sensor_replays_every_sample(simulation) -> None:
    sensor = SimulatedPHSensor(simulation)

    readings = list(sensor.readings())

    assert [reading.value for reading in readings] == [
        sample.ph for sample in simulation.samples
    ]
    assert [reading.timestamp for reading in readings] == [
        sample.timestamp for sample in simulation.samples
    ]
    assert {reading.quantity for reading in readings} == {"ph"}
    assert {reading.unit for reading in readings} == {"pH"}
    assert {reading.source for reading in readings} == {SIMULATED}


def test_light_sensor_replays_every_sample(simulation) -> None:
    sensor = SimulatedLightSensor(simulation)

    readings = list(sensor.readings())

    assert [reading.value for reading in readings] == [
        sample.light_par for sample in simulation.samples
    ]
    assert [reading.timestamp for reading in readings] == [
        sample.timestamp for sample in simulation.samples
    ]
    assert {reading.quantity for reading in readings} == {"light"}
    assert {reading.unit for reading in readings} == {"µmol m-2 s-1"}
    assert {reading.source for reading in readings} == {SIMULATED}


def test_read_returns_the_first_sample(simulation) -> None:
    sensor = SimulatedODSensor(simulation)

    reading = sensor.read()

    assert reading.value == simulation.samples[0].optical_density
    assert reading.timestamp == simulation.samples[0].timestamp
    assert reading.source == SIMULATED


def test_advance_selects_the_next_sample(simulation) -> None:
    sensor = SimulatedTemperatureSensor(simulation)

    sensor.advance()

    assert sensor.index == 1
    assert sensor.sample == simulation.samples[1]
    assert sensor.read().value == simulation.samples[1].temperature_c

    sensor.advance(2)

    assert sensor.index == 3
    assert sensor.read().value == simulation.samples[3].temperature_c


def test_reset_returns_to_the_first_sample(simulation) -> None:
    sensor = SimulatedPHSensor(simulation)
    sensor.advance(4)

    sensor.reset()

    assert sensor.index == 0
    assert sensor.sample == simulation.samples[0]
    assert sensor.read().value == simulation.samples[0].ph


def test_readings_does_not_move_the_cursor(simulation) -> None:
    sensor = SimulatedODSensor(simulation)
    sensor.advance(2)
    cursor_before = sensor.index

    list(sensor.readings())

    assert sensor.index == cursor_before


def test_advance_past_the_last_sample_raises_and_keeps_the_cursor(simulation) -> None:
    sensor = SimulatedODSensor(simulation)
    last = len(simulation.samples) - 1
    sensor.advance(last)

    with pytest.raises(IndexError):
        sensor.advance()

    assert sensor.index == last


def test_advance_negative_steps_raises_value_error(simulation) -> None:
    sensor = SimulatedODSensor(simulation)

    with pytest.raises(ValueError):
        sensor.advance(-1)

    assert sensor.index == 0


def test_bad_index_is_rejected(simulation) -> None:
    with pytest.raises(ValueError):
        SimulatedODSensor(simulation, index=-1)
    with pytest.raises(ValueError):
        SimulatedODSensor(simulation, index=len(simulation.samples))


def test_non_simulation_is_rejected() -> None:
    with pytest.raises(TypeError):
        SimulatedODSensor("not a simulation")  # type: ignore[arg-type]


def test_reading_rejects_naive_timestamp() -> None:
    with pytest.raises(ValueError):
        Reading(
            quantity="ph",
            value=8.0,
            unit="pH",
            timestamp=datetime(2024, 1, 1),
            source=SIMULATED,
        )


def test_reading_rejects_non_finite_value() -> None:
    with pytest.raises(ValueError):
        Reading(
            quantity="ph",
            value=float("nan"),
            unit="pH",
            timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc),
            source=SIMULATED,
        )


def test_reading_rejects_empty_unit() -> None:
    with pytest.raises(ValueError):
        Reading(
            quantity="ph",
            value=8.0,
            unit=" ",
            timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc),
            source=SIMULATED,
        )


def test_reading_rejects_unknown_source() -> None:
    with pytest.raises(ValueError):
        Reading(
            quantity="ph",
            value=8.0,
            unit="pH",
            timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc),
            source="guessed",  # type: ignore[arg-type]
        )


def test_valid_reading_is_accepted() -> None:
    timestamp = datetime(2024, 1, 1, tzinfo=timezone.utc)

    reading = Reading(
        quantity="ph", value=8.0, unit="pH", timestamp=timestamp, source=SIMULATED
    )

    assert reading.quantity == "ph"
    assert reading.value == 8.0
    assert reading.unit == "pH"
    assert reading.timestamp == timestamp
    assert reading.source == SIMULATED


def test_factory_returns_four_sensors_at_the_first_sample(simulation) -> None:
    sensors = simulated_sensors(simulation)

    assert len(sensors) == 4
    assert [type(sensor) for sensor in sensors] == [
        SimulatedODSensor,
        SimulatedTemperatureSensor,
        SimulatedPHSensor,
        SimulatedLightSensor,
    ]
    assert all(isinstance(sensor, SimulatedSensor) for sensor in sensors)
    assert all(sensor.index == 0 for sensor in sensors)
    assert [sensor.read().value for sensor in sensors] == [
        simulation.samples[0].optical_density,
        simulation.samples[0].temperature_c,
        simulation.samples[0].ph,
        simulation.samples[0].light_par,
    ]

