"""Tests for the CO2 estimate: the 1.83 factor, the range, and the warning."""

import math
import warnings

import pytest

from pbr.co2 import (
    CARBON_FRACTION_HIGH,
    CARBON_FRACTION_LOW,
    CO2_PER_BIOMASS_CENTRAL,
    PLACEHOLDER_CALIBRATION,
    Calibration,
    EstimateRange,
    PlaceholderCalibrationWarning,
    biomass_from_od,
    co2_from_biomass,
    estimate_co2,
)
from pbr.model import PLACEHOLDER_OD_PER_BIOMASS, SPIRULINA, simulate

# Example values for the tests only; this is not a measured calibration.
STRAIN_CALIBRATION = Calibration(
    slope_g_per_l_per_od=0.5, intercept_g_per_l=0.05, calibration_id="demo-strain-a"
)


def test_central_co2_factor_is_1_83() -> None:
    assert CO2_PER_BIOMASS_CENTRAL == pytest.approx(0.5 * 44.0 / 12.0)
    assert CO2_PER_BIOMASS_CENTRAL == pytest.approx(1.8333, abs=1e-4)


def test_one_gram_of_biomass_gives_the_1_83_factor() -> None:
    estimate = co2_from_biomass(1.0)

    assert estimate.central == pytest.approx(1.83, abs=0.01)
    assert estimate.low == pytest.approx(0.45 * 44.0 / 12.0)
    assert estimate.high == pytest.approx(0.55 * 44.0 / 12.0)


def test_co2_range_is_ordered_and_brackets_the_central_value() -> None:
    estimate = co2_from_biomass(4.2)

    assert estimate.low <= estimate.central <= estimate.high
    assert estimate.low == pytest.approx(estimate.central * CARBON_FRACTION_LOW / 0.5)
    assert estimate.high == pytest.approx(estimate.central * CARBON_FRACTION_HIGH / 0.5)


def test_co2_scales_linearly_with_biomass() -> None:
    one = co2_from_biomass(1.0)
    two = co2_from_biomass(2.0)

    assert two.central == pytest.approx(2.0 * one.central)
    assert two.low == pytest.approx(2.0 * one.low)
    assert two.high == pytest.approx(2.0 * one.high)


def test_zero_biomass_gives_zero_co2() -> None:
    estimate = co2_from_biomass(0.0)

    assert estimate == EstimateRange(0.0, 0.0, 0.0)


@pytest.mark.parametrize("value", [-1e-9, -5.0, math.nan, math.inf])
def test_co2_rejects_impossible_biomass(value: float) -> None:
    with pytest.raises(ValueError):
        co2_from_biomass(value)


def test_estimate_uses_od_change_and_calibration() -> None:
    estimate = estimate_co2([0.1, 0.2, 0.5], calibration=STRAIN_CALIBRATION)

    # 0.5 * 0.5 + 0.05 = 0.30 g/L at the end, 0.5 * 0.1 + 0.05 = 0.10 at the start.
    assert estimate.biomass_start_g_per_l == pytest.approx(0.10)
    assert estimate.biomass_end_g_per_l == pytest.approx(0.30)
    assert estimate.biomass_change_g_per_l == pytest.approx(0.20)
    assert estimate.co2_fixed_g_per_l.central == pytest.approx(0.20 * 1.8333, abs=1e-3)
    assert not estimate.biomass_decreased


def test_estimate_per_litre_only_without_volume() -> None:
    estimate = estimate_co2([0.2, 0.6], calibration=STRAIN_CALIBRATION)

    assert estimate.volume_l is None
    assert estimate.co2_fixed_g is None
    assert estimate.biomass_change_g is None


def test_estimate_totals_when_volume_is_given() -> None:
    per_litre = estimate_co2([0.2, 0.6], calibration=STRAIN_CALIBRATION)
    total = estimate_co2([0.2, 0.6], calibration=STRAIN_CALIBRATION, volume_l=20.0)

    assert total.volume_l == 20.0
    assert total.biomass_change_g == pytest.approx(per_litre.biomass_change_g_per_l * 20.0)
    assert total.co2_fixed_g is not None
    assert total.co2_fixed_g == pytest.approx(
        EstimateRange(
            per_litre.co2_fixed_g_per_l.low * 20.0,
            per_litre.co2_fixed_g_per_l.central * 20.0,
            per_litre.co2_fixed_g_per_l.high * 20.0,
        )
    )
    assert total.co2_fixed_g.low <= total.co2_fixed_g.central <= total.co2_fixed_g.high


def test_estimate_uses_first_and_last_reading_only() -> None:
    monotonic = estimate_co2([0.2, 0.3, 0.4, 0.6], calibration=STRAIN_CALIBRATION)
    spiky = estimate_co2([0.2, 0.45, 0.3, 0.6], calibration=STRAIN_CALIBRATION)

    assert spiky == monotonic


def test_falling_od_gives_zero_co2_and_a_flag() -> None:
    estimate = estimate_co2([0.6, 0.2], calibration=STRAIN_CALIBRATION, volume_l=5.0)

    assert estimate.biomass_decreased
    assert estimate.biomass_change_g_per_l < 0.0
    assert estimate.co2_fixed_g_per_l == EstimateRange(0.0, 0.0, 0.0)
    assert estimate.co2_fixed_g is not None
    assert estimate.co2_fixed_g.central == 0.0


def test_flat_series_fixes_no_co2() -> None:
    estimate = estimate_co2([0.4, 0.4, 0.4], calibration=STRAIN_CALIBRATION)

    assert estimate.biomass_change_g_per_l == pytest.approx(0.0)
    assert estimate.co2_fixed_g_per_l == EstimateRange(0.0, 0.0, 0.0)
    assert not estimate.biomass_decreased


def test_placeholder_warning_fires_on_biomass_conversion() -> None:
    with pytest.warns(PlaceholderCalibrationWarning, match="Placeholder"):
        biomass_from_od(0.5)


def test_placeholder_warning_fires_on_estimate() -> None:
    with pytest.warns(PlaceholderCalibrationWarning):
        estimate_co2([0.2, 0.6])


def test_placeholder_warning_fires_once_per_estimate() -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        estimate_co2([0.2, 0.6])

    assert len(caught) == 1
    assert issubclass(caught[0].category, PlaceholderCalibrationWarning)


def test_no_warning_with_a_non_placeholder_calibration() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error", PlaceholderCalibrationWarning)
        biomass_from_od(0.5, calibration=STRAIN_CALIBRATION)
        estimate_co2([0.2, 0.6], calibration=STRAIN_CALIBRATION)


def test_placeholder_calibration_matches_documented_values() -> None:
    assert PLACEHOLDER_CALIBRATION.is_placeholder
    # README and docs/co2-method.md quote these placeholder values; pin them
    # here so the code and the documentation cannot silently drift apart.
    assert PLACEHOLDER_OD_PER_BIOMASS == pytest.approx(2.5)
    assert PLACEHOLDER_CALIBRATION.slope_g_per_l_per_od == pytest.approx(0.4)
    assert PLACEHOLDER_CALIBRATION.intercept_g_per_l == 0.0


def test_calibration_rejects_bad_slope_and_intercept() -> None:
    with pytest.raises(ValueError):
        Calibration(slope_g_per_l_per_od=0.0)
    with pytest.raises(ValueError):
        Calibration(slope_g_per_l_per_od=-1.0)
    with pytest.raises(ValueError):
        Calibration(slope_g_per_l_per_od=1.0, intercept_g_per_l=math.nan)
    with pytest.raises(ValueError):
        Calibration(slope_g_per_l_per_od=1.0, calibration_id="   ")


def test_calibration_clamps_negative_dry_weight_to_zero() -> None:
    calibration = Calibration(slope_g_per_l_per_od=0.5, intercept_g_per_l=-0.1)

    assert biomass_from_od(0.0, calibration=calibration) == 0.0
    assert biomass_from_od(0.4, calibration=calibration) == pytest.approx(0.1)


def test_estimate_rejects_too_few_readings() -> None:
    with pytest.raises(ValueError, match="at least 2"):
        estimate_co2([])
    with pytest.raises(ValueError, match="at least 2"):
        estimate_co2([0.3])


def test_estimate_accepts_any_iterable() -> None:
    readings = (value for value in (0.2, 0.6))

    assert estimate_co2(readings, calibration=STRAIN_CALIBRATION).od_end == 0.6


@pytest.mark.parametrize("bad", [-0.1, math.nan, math.inf])
def test_estimate_rejects_bad_od(bad: float) -> None:
    with pytest.raises(ValueError):
        estimate_co2([0.1, bad], calibration=STRAIN_CALIBRATION)


@pytest.mark.parametrize("volume", [0.0, -3.0, math.nan, math.inf])
def test_estimate_rejects_bad_volume(volume: float) -> None:
    with pytest.raises(ValueError):
        estimate_co2([0.1, 0.2], calibration=STRAIN_CALIBRATION, volume_l=volume)


def test_range_must_be_ordered() -> None:
    with pytest.raises(ValueError):
        EstimateRange(2.0, 1.0, 3.0)
    with pytest.raises(ValueError):
        EstimateRange(0.0, 1.0, 0.5)


def test_biomass_rejects_negative_od() -> None:
    with pytest.raises(ValueError):
        biomass_from_od(-0.01)


def test_estimate_follows_a_seven_day_spirulina_run() -> None:
    run = simulate(SPIRULINA, days=7, seed=42)
    od_values = [sample.optical_density for sample in run.samples]

    with pytest.warns(PlaceholderCalibrationWarning):
        estimate = estimate_co2(od_values, calibration=PLACEHOLDER_CALIBRATION, volume_l=10.0)

    assert estimate.od_end > estimate.od_start
    assert 0.0 < estimate.co2_fixed_g.central
    assert estimate.co2_fixed_g.low < estimate.co2_fixed_g.central < estimate.co2_fixed_g.high
    # The simulated culture produced under 2 g/L, i.e. under 20 g in 10 L, so
    # the high bound stays below 20 g * 2.02 g/g.
    assert estimate.co2_fixed_g.high < 20.0 * 2.02