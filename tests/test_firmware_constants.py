"""The MicroPython firmware and the pH driver must agree on the input divider.

The firmware cannot import ``pbr`` on the board, so the resistor values are
repeated in both files. These tests load the firmware module on CPython (it
imports hardware libraries only inside functions) and check the shared values.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from pbr.sensors.drivers import analog_ph

FIRMWARE_PATH = Path(__file__).resolve().parents[1] / "firmware" / "esp32_micropython" / "main.py"


def _load_firmware():
    spec = importlib.util.spec_from_file_location("esp32_firmware_under_test", FIRMWARE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_firmware_divider_matches_driver() -> None:
    firmware = _load_firmware()
    assert firmware.PH_DIVIDER_R_SERIES_OHM == analog_ph.PH_DIVIDER_R_SERIES_OHM
    assert firmware.PH_DIVIDER_R_GROUND_OHM == analog_ph.PH_DIVIDER_R_GROUND_OHM
    assert firmware.PH_DIVIDER_RATIO == pytest.approx(analog_ph.PH_DIVIDER_RATIO)
    assert firmware.PH_DIVIDER_RATIO == pytest.approx(0.45)


def test_firmware_5v_board_output_stays_below_3v() -> None:
    firmware = _load_firmware()
    counts_at_5v = 5.0 * firmware.PH_DIVIDER_RATIO / firmware.ADC_VREF_V * firmware.ADC_MAX_COUNTS
    assert firmware.adc_counts_to_board_voltage(counts_at_5v) == pytest.approx(5.0)
    assert 5.0 * firmware.PH_DIVIDER_RATIO == pytest.approx(2.25)
    assert 5.0 * firmware.PH_DIVIDER_RATIO <= 3.0