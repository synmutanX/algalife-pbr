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

# pH input divider: PH-4502C output -> 33 kOhm -> ADC pin -> 27 kOhm -> GND.
# Both resistors are standard E12 values. The ratio is 27 / (33 + 27) = 0.45,
# so a 5.0 V board output becomes 2.25 V at the pin: below the 3.0 V design
# limit and below the top of the ESP32 ADC range, where it is non-linear.
PH_DIVIDER_R_SERIES_OHM = 33_000
PH_DIVIDER_R_GROUND_OHM = 27_000
PH_DIVIDER_RATIO = PH_DIVIDER_R_GROUND_OHM / (PH_DIVIDER_R_SERIES_OHM + PH_DIVIDER_R_GROUND_OHM)
PH_BOARD_OUTPUT_MAX_V = 5.0
PH_ADC_PIN_MAX_V = PH_BOARD_OUTPUT_MAX_V * PH_DIVIDER_RATIO


def divider_output_voltage(board_voltage: float) -> float:
    """Return the ADC-pin voltage for a given PH-4502C output voltage.

    Raises:
        ValueError: if ``board_voltage`` is negative.
    """
    if board_voltage < 0:
        raise ValueError("board output voltage must not be negative")
    return board_voltage * PH_DIVIDER_RATIO


class AnalogPHSensor(Sensor):
    """Stub for an analog pH probe on an ADC pin.

    The probe's PH-4502C board runs on 5 V. Its output goes through the
    33 kOhm / 27 kOhm divider defined above before the ADC pin.

    Args:
        adc_pin: Board pin connected to the divider output.
        slope: pH per volt at the PH-4502C output, from a two-point
            calibration. Not a default: ``None`` means the probe is
            uncalibrated.
        offset: pH at 0 V at the PH-4502C output, from the same two-point
            calibration. Not a default: ``None`` means the probe is
            uncalibrated.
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
