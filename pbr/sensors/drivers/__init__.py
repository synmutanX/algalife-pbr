"""UNTESTED ON HARDWARE: hardware sensor drivers for a real AlgaLife reactor.

Each driver subclasses :class:`pbr.sensors.base.Sensor`, sets
``source = MEASURED``, and stores its wiring/calibration configuration. All of
them are stubs tonight: ``read()`` raises ``NotImplementedError`` until the
circuit exists, is calibrated, and is tested on a physical device.

Importing this package is safe on any machine because no driver imports a
hardware library at module import time.
"""

from .analog_ph import AnalogPHSensor
from .ds18b20 import DS18B20TemperatureSensor
from .photodiode_od import PhotodiodeODSensor
from .scd4x import SCD4xCO2Sensor

__all__ = [
    "AnalogPHSensor",
    "DS18B20TemperatureSensor",
    "PhotodiodeODSensor",
    "SCD4xCO2Sensor",
]
