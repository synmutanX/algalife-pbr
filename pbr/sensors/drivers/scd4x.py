"""UNTESTED ON HARDWARE: Sensirion SCD4x CO2 sensor driver (I2C).

The SCD4x family (SCD40/SCD41 and similar) reports CO2 concentration in ppm
over I2C. This module stores the bus address and an optional, injected bus
object; no hardware library is imported at module import time, so it imports
on any machine.

``read()`` raises ``NotImplementedError`` until the driver is written and
tested on a physical sensor.
"""

from __future__ import annotations

from pbr.sensors.base import MEASURED, Reading, Sensor, Source

DEFAULT_I2C_ADDRESS = 0x62


class SCD4xCO2Sensor(Sensor):
    """Stub for an SCD4x CO2 sensor.

    Args:
        i2c_address: I2C address of the sensor; 0x62 is the SCD4x default.
        i2c_bus: Already-initialised I2C bus object, or ``None`` to let a future
            implementation create one from board configuration. Kept as an
            injected ``object`` so this module needs no hardware library.
    """

    quantity = "co2_ppm"
    unit = "ppm"
    source: Source = MEASURED

    def __init__(
        self,
        *,
        i2c_address: int = DEFAULT_I2C_ADDRESS,
        i2c_bus: object | None = None,
    ) -> None:
        self.i2c_address = i2c_address
        self.i2c_bus = i2c_bus

    def read(self) -> Reading:
        """Return one CO2 reading; not implemented for hardware yet.

        Raises:
            NotImplementedError: always, until the SCD4x command sequence and
                CRC check are implemented and tested on hardware.
        """
        raise NotImplementedError(
            f"{type(self).__name__}.read() is untested on hardware; "
            "implement the SCD4x measurement command, CRC check, and conversion first."
        )
