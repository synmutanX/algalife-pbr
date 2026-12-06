"""Tests for the untested-on-hardware sensor drivers.

Each driver module must import on a normal CPython machine (no ``machine``,
``board``, or ``adafruit_*`` imports), follow the shared ``Sensor`` contract,
keep its constructor configuration, and refuse to return invented readings.
The MicroPython firmware is deliberately not imported here.
"""

from __future__ import annotations

import importlib

import pytest

from pbr.sensors.base import MEASURED, Sensor

DRIVER_CASES = (
    pytest.param(
        "pbr.sensors.drivers.photodiode_od",
        "PhotodiodeODSensor",
        {
            "led_pin": 25,
            "photodiode_pin": 34,
            "blank_intensity": 512.0,
            "wavelength_nm": 750,
        },
        "optical_density",
        "OD750",
        id="photodiode-od",
    ),
    pytest.param(
        "pbr.sensors.drivers.ds18b20",
        "DS18B20TemperatureSensor",
        {"pin": 4},
        "temperature",
        "°C",
        id="ds18b20",
    ),
    pytest.param(
        "pbr.sensors.drivers.analog_ph",
        "AnalogPHSensor",
        {"adc_pin": 35, "slope": -0.012, "offset": 14.2},
        "ph",
        "pH",
        id="analog-ph",
    ),
    pytest.param(
        "pbr.sensors.drivers.scd4x",
        "SCD4xCO2Sensor",
        {"i2c_address": 0x61, "i2c_bus": "i2c-0"},
        "co2_ppm",
        "ppm",
        id="scd4x",
    ),
)


@pytest.mark.parametrize(("module_name", "class_name", "kwargs", "quantity", "unit"), DRIVER_CASES)
def test_driver_follows_sensor_contract(
    module_name: str,
    class_name: str,
    kwargs: dict,
    quantity: str,
    unit: str,
) -> None:
    module = importlib.import_module(module_name)
    driver_class = getattr(module, class_name)

    assert issubclass(driver_class, Sensor)
    assert driver_class.quantity == quantity
    assert driver_class.unit == unit
    assert driver_class.source == MEASURED

    driver = driver_class(**kwargs)
    assert isinstance(driver, Sensor)
    assert (driver.quantity, driver.unit, driver.source) == (quantity, unit, MEASURED)
    for name, value in kwargs.items():
        assert getattr(driver, name) == value

    with pytest.raises(NotImplementedError, match=rf"{class_name}.*untested on hardware"):
        driver.read()