"""Tests for optical density: known values, clamping, and input validation."""

import math
from collections.abc import Iterable

import pytest

from pbr.od import OpticalDensity, average_blank, optical_density


def test_blank_and_sample_equal_gives_zero() -> None:
    result = optical_density(1000.0, 1000.0)

    assert result.value == 0.0
    assert result.in_linear_range
    assert not result.below_detection


def test_one_tenth_transmission_is_one_od() -> None:
    result = optical_density(1000.0, 100.0)

    assert result.value == pytest.approx(1.0)
    assert result.in_linear_range
    assert not result.below_detection


def test_one_hundredth_transmission_is_two_od_and_flagged() -> None:
    result = optical_density(500.0, 5.0)

    assert result.value == pytest.approx(2.0)
    assert not result.in_linear_range


def test_custom_linear_limit_is_honoured() -> None:
    result = optical_density(1000.0, 10.0, linear_limit=2.5)

    assert result.value == pytest.approx(2.0)
    assert result.in_linear_range


@pytest.mark.parametrize("sample", [1000.0, 999.9, 500.0, 1.0, 1e-12])
def test_od_is_never_negative_for_sample_at_or_below_blank(sample: float) -> None:
    assert optical_density(1000.0, sample).value >= 0.0


def test_sample_brighter_than_blank_is_clamped_and_flagged() -> None:
    result = optical_density(1000.0, 1200.0)

    assert result.value == 0.0
    assert result.below_detection
    assert result.in_linear_range


def test_result_keeps_its_inputs() -> None:
    result = optical_density(800, 80, linear_limit=1.5)

    assert isinstance(result, OpticalDensity)
    assert (result.blank, result.sample) == (800.0, 80.0)
    assert result.linear_limit == 1.5


@pytest.mark.parametrize(
    ("blank", "sample"),
    [
        (0.0, 100.0),
        (-1.0, 100.0),
        (100.0, 0.0),
        (100.0, -5.0),
        (math.nan, 100.0),
        (100.0, math.nan),
        (math.inf, 100.0),
        (100.0, math.inf),
        ("abc", 100.0),
    ],
)
def test_invalid_intensity_raises(blank: float, sample: float) -> None:
    with pytest.raises(ValueError):
        optical_density(blank, sample)


@pytest.mark.parametrize("limit", [0.0, -1.0, math.nan, math.inf])
def test_invalid_linear_limit_raises(limit: float) -> None:
    with pytest.raises(ValueError):
        optical_density(100.0, 50.0, linear_limit=limit)


def test_average_blank_returns_mean() -> None:
    assert average_blank([100.0, 102.0, 98.0]) == pytest.approx(100.0)


def test_average_blank_accepts_any_iterable() -> None:
    readings: Iterable[float] = (i for i in (10.0, 11.0))

    assert average_blank(readings) == pytest.approx(10.5)


def test_average_blank_with_single_reading() -> None:
    assert average_blank([500.0]) == 500.0


@pytest.mark.parametrize(
    "readings",
    [[], [0.0], [-2.0, 5.0], [math.nan], [math.inf], [100.0, "bad"]],
)
def test_average_blank_rejects_bad_input(readings: list) -> None:
    with pytest.raises(ValueError):
        average_blank(readings)
