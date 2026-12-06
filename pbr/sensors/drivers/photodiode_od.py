"""UNTESTED ON HARDWARE: LED + photodiode optical-density sensor driver.

The measurement is OD750 = log10(I0 / I), where I0 is the detector intensity
through a blank (medium only) and I is the intensity through the culture with
the same LED, wavelength, and light path. The calculation itself lives in
``pbr.od``; this module only holds the pin configuration and will grow the
hardware code once the circuit exists.

No hardware library is imported here, so this module imports on any machine.
``read()`` raises ``NotImplementedError`` until the driver is written,
calibrated, and tested on a physical device.
"""

from __future__ import annotations

from pbr.sensors.base import MEASURED, Reading, Sensor, Source


class PhotodiodeODSensor(Sensor):
    """Stub for an LED/photodiode OD sensor.

    Args:
        led_pin: Board pin driving the measurement LED.
        photodiode_pin: Analog input connected to the photodiode amplifier.
        blank_intensity: Detector intensity through medium only (I0), if a
            blank has already been taken. ``None`` means no blank is stored.
        wavelength_nm: LED wavelength in nanometres. 750 nm is the default
            because OD750 avoids most chlorophyll absorption. The class
            ``unit`` label is fixed at ``OD750``; subclass and override it if
            the LED is not 750 nm.
    """

    quantity = "optical_density"
    unit = "OD750"
    source: Source = MEASURED

    def __init__(
        self,
        led_pin: int | str,
        photodiode_pin: int | str,
        *,
        blank_intensity: float | None = None,
        wavelength_nm: int = 750,
    ) -> None:
        self.led_pin = led_pin
        self.photodiode_pin = photodiode_pin
        self.blank_intensity = blank_intensity
        self.wavelength_nm = wavelength_nm

    def read(self) -> Reading:
        """Return one OD750 reading; not implemented for hardware yet.

        Raises:
            NotImplementedError: always, until the LED/photodiode measurement
                and blank procedure are implemented and tested on hardware.
        """
        raise NotImplementedError(
            f"{type(self).__name__}.read() is untested on hardware; "
            "implement the LED and photodiode measurement with a blank first."
        )
