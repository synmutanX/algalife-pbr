"""UNTESTED ON HARDWARE: analog pH probe driver.

An analog pH probe with a signal-conditioning board feeds an ADC pin. The ADC
counts will be converted to pH with a linear calibration.

``slope`` and ``offset`` are two-point calibration **inputs, not defaults**.
Measure two buffers of known pH (for example pH 4.0 and pH 7.0), fit the line,
and pass the result in. There is deliberately no shipped calibration: an
uncalibrated pH number is meaningless, so ``None`` means "not calibrated".

No hardware library is imported here, so this module imports on any machine.
``read()`` raises ``NotImplementedError`` until the driver is written and
tested on a physical probe.
"""

from __future__ import annotations

from pbr.sensors.base import MEASURED, Reading, Sensor, Source


class AnalogPHSensor(Sensor):
    """Stub for an analog pH probe on an ADC pin.

    Args:
        adc_pin: Board pin connected to the probe's analog output.
        slope: pH per ADC count from a two-point calibration. Not a default:
            ``None`` means the probe is uncalibrated.
        offset: pH intercept from the same two-point calibration. Not a
            default: ``None`` means the probe is uncalibrated.
    """

    quantity = "ph"
    unit = "pH"
    source: Source = MEASURED

    def __init__(
        self,
        adc_pin: int | str,
        *,
        slope: float | None = None,
        offset: float | None = None,
    ) -> None:
        self.adc_pin = adc_pin
        self.slope = slope
        self.offset = offset

    def read(self) -> Reading:
        """Return one pH reading; not implemented for hardware yet.

        Raises:
            NotImplementedError: always, until the ADC sampling and two-point
                calibration maths are implemented and tested on hardware.
        """
        raise NotImplementedError(
            f"{type(self).__name__}.read() is untested on hardware; "
            "implement ADC sampling and the two-point calibration first."
        )
