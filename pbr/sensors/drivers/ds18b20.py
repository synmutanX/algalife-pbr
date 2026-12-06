"""UNTESTED ON HARDWARE: DS18B20 one-wire temperature sensor driver.

The DS18B20 is a digital probe on a OneWire bus. This module stores the bus pin
only; no hardware library (``machine``, ``onewire``, ``ds18x20``) is imported
at module import time, so it imports on any machine.

``read()`` raises ``NotImplementedError`` until the driver is written and
tested on a physical device.
"""

from __future__ import annotations

from pbr.sensors.base import MEASURED, Reading, Sensor, Source


class DS18B20TemperatureSensor(Sensor):
    """Stub for a DS18B20 temperature probe.

    Args:
        pin: Board pin connected to the OneWire data line.
    """

    quantity = "temperature"
    unit = "°C"
    source: Source = MEASURED

    def __init__(self, pin: int | str) -> None:
        self.pin = pin

    def read(self) -> Reading:
        """Return one temperature reading; not implemented for hardware yet.

        Raises:
            NotImplementedError: always, until the OneWire scan/convert/read
                sequence is implemented and tested on hardware.
        """
        raise NotImplementedError(
            f"{type(self).__name__}.read() is untested on hardware; "
            "implement the OneWire conversion and read the DS18B20 scratchpad first."
        )
