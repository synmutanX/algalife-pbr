"""Tests for the yield and economics forecast: ranges, money, and payload."""

from __future__ import annotations

import json
import math

import pytest

from pbr.co2 import (
    CO2_PER_BIOMASS_CENTRAL,
    CO2_PER_BIOMASS_HIGH,
    CO2_PER_BIOMASS_LOW,
)
from pbr.forecast import (
    SCENARIO_MULTIPLIERS,
    Forecast,
    Forecaster,
    ForecastInput,
    MechanisticForecaster,
    MoneyForecast,
    Prices,
    SignedRange,
    format_forecast,
)

PAYLOAD_KEYS = {
    "strain",
    "preset_name",
    "volume_l",
    "days",
    "source",
    "scenario_multipliers",
    "biomass_start_g_per_l",
    "biomass_end_g_per_l",
    "biomass_produced_g",
    "co2_fixed_g",
    "notes",
    "money",
}
MONEY_PAYLOAD_KEYS = {
    "currency",
    "biomass_price_per_kg",
    "electricity_price_per_kwh",
    "power_w",
    "setup_cost",
    "revenue",
    "running_cost",
    "net_gain",
    "payback_days",
    "payback_note",
}
RANGE_KEYS = {"low", "central", "high"}

# Prices in these tests are arbitrary inputs, not market data.
# HIGH_PRICE is chosen only so the central run recovers its setup cost.
HIGH_PRICE = 1_000_000.0


def _forecast(
    *,
    strain: str = "spirulina",
    volume_l: float = 20.0,
    days: float = 7.0,
    prices: Prices | None = None,
) -> Forecast:
    request = ForecastInput(strain=strain, volume_l=volume_l, days=days)
    return MechanisticForecaster().forecast(request, prices=prices)


def test_more_days_produce_strictly_more_biomass() -> None:
    short = _forecast(days=3.0)
    long = _forecast(days=7.0)

    assert 0.0 < short.biomass_produced_g.central < long.biomass_produced_g.central
    assert short.biomass_end_g_per_l.central < long.biomass_end_g_per_l.central


def test_doubling_the_volume_doubles_produced_biomass() -> None:
    ten_litres = _forecast(volume_l=10.0)
    twenty_litres = _forecast(volume_l=20.0)

    for range_name in ("low", "central", "high"):
        small = getattr(ten_litres.biomass_produced_g, range_name)
        large = getattr(twenty_litres.biomass_produced_g, range_name)
        assert large == 2.0 * small


def test_fifty_litres_produce_two_and_a_half_times_the_20_litre_yield() -> None:
    twenty_litres = _forecast(volume_l=20.0)
    fifty_litres = _forecast(volume_l=50.0)

    for range_name in ("low", "central", "high"):
        small = getattr(twenty_litres.biomass_produced_g, range_name)
        large = getattr(fifty_litres.biomass_produced_g, range_name)
        assert large == pytest.approx(2.5 * small, rel=1e-12)


def test_biomass_and_co2_ranges_are_ordered() -> None:
    forecast = _forecast()

    for value in (
        forecast.biomass_end_g_per_l,
        forecast.biomass_produced_g,
        forecast.co2_fixed_g,
    ):
        assert value.low <= value.central <= value.high
        assert value.low >= 0.0


def test_co2_uses_the_biomass_factors() -> None:
    forecast = _forecast()
    produced = forecast.biomass_produced_g
    co2 = forecast.co2_fixed_g

    assert co2.low == pytest.approx(produced.low * CO2_PER_BIOMASS_LOW, abs=1e-9)
    assert co2.central == pytest.approx(produced.central * CO2_PER_BIOMASS_CENTRAL, abs=1e-9)
    assert co2.high == pytest.approx(produced.high * CO2_PER_BIOMASS_HIGH, abs=1e-9)
    # The central factor is 50 % carbon times 44/12, about 1.83 g CO2 per g.
    assert CO2_PER_BIOMASS_CENTRAL == pytest.approx(1.83, abs=0.01)


def test_same_input_gives_the_same_forecast() -> None:
    assert _forecast() == _forecast()


def test_forecast_echoes_the_request_and_marks_itself_simulated() -> None:
    forecast = _forecast(strain="Chlorella", volume_l=35.0, days=4.5)

    assert forecast.strain == "chlorella"
    assert forecast.preset_name
    assert forecast.volume_l == 35.0
    assert forecast.days == 4.5
    assert forecast.source == "simulated"
    assert forecast.scenario_multipliers == SCENARIO_MULTIPLIERS
    notes = " ".join(forecast.notes).lower()
    assert "illustrative growth model" in notes
    assert "simulated" in notes
    assert "not financial advice" in notes


def test_without_prices_money_is_absent_and_says_so() -> None:
    forecast = _forecast()

    assert forecast.money is None
    assert any(
        note == "No prices were supplied, so revenue, running cost, and payback are not calculated."
        for note in forecast.notes
    )


def test_money_maths_matches_a_hand_calculation() -> None:
    # Arbitrary test inputs, not market prices.
    prices = Prices(
        biomass_price_per_kg=1000.0,
        electricity_price_per_kwh=1500.0,
        power_w=10.0,
        setup_cost=50000.0,
        currency="IDR",
    )
    forecast = _forecast(volume_l=20.0, days=7.0, prices=prices)
    money = forecast.money
    produced = forecast.biomass_produced_g

    assert isinstance(money, MoneyForecast)
    assert money.currency == "IDR"
    assert money.biomass_price_per_kg == 1000.0
    assert money.revenue.low == produced.low / 1000.0 * 1000.0
    assert money.revenue.central == produced.central / 1000.0 * 1000.0
    assert money.revenue.high == produced.high / 1000.0 * 1000.0
    assert money.revenue.low <= money.revenue.central <= money.revenue.high
    assert money.running_cost == 10.0 / 1000.0 * (7.0 * 24.0) * 1500.0
    assert money.net_gain.central == money.revenue.central - money.running_cost - 50000.0
    assert money.net_gain.low <= money.net_gain.central <= money.net_gain.high
    assert money.net_gain.central < 0.0
    # At 1000 IDR per kg the run cannot recover 2520 IDR of electricity.
    assert money.payback_days is None
    assert money.payback_note
    assert "electricity" in money.payback_note.lower()


def test_payback_days_uses_the_central_daily_net() -> None:
    prices = Prices(
        biomass_price_per_kg=HIGH_PRICE,
        electricity_price_per_kwh=1500.0,
        power_w=10.0,
        setup_cost=50000.0,
    )
    forecast = _forecast(volume_l=20.0, days=7.0, prices=prices)
    money = forecast.money

    assert isinstance(money, MoneyForecast)
    revenue_central = forecast.biomass_produced_g.central / 1000.0 * HIGH_PRICE
    running_cost = 10.0 / 1000.0 * (7.0 * 24.0) * 1500.0
    daily_net = (revenue_central - running_cost) / 7.0
    assert daily_net > 0.0
    assert money.payback_days == 50000.0 / daily_net
    assert "labour" in money.payback_note.lower()
    assert "consumables" in money.payback_note.lower()
    assert "financing" in money.payback_note.lower()


def test_payback_is_none_when_the_central_run_loses_money() -> None:
    prices = Prices(
        biomass_price_per_kg=0.0,
        electricity_price_per_kwh=1500.0,
        power_w=10.0,
        setup_cost=0.0,
    )
    forecast = _forecast(prices=prices)
    money = forecast.money

    assert isinstance(money, MoneyForecast)
    assert money.revenue.central == 0.0
    assert money.net_gain.central < 0.0
    assert money.payback_days is None
    assert money.payback_note
    assert "does not recover" in money.payback_note


def test_prices_are_labelled_as_user_inputs() -> None:
    forecast = _forecast(prices=Prices(1000.0, 1500.0, 10.0, 50000.0))

    assert any(note == "Prices are user inputs, not market data." for note in forecast.notes)


def test_unknown_strain_lists_the_choices() -> None:
    with pytest.raises(ValueError, match="unknown strain") as excinfo:
        MechanisticForecaster().forecast(ForecastInput("nostoc", 20.0, 7.0))

    message = str(excinfo.value)
    assert "spirulina" in message
    assert "chlorella" in message


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("volume_l", 0.0),
        ("volume_l", -1.0),
        ("volume_l", math.nan),
        ("volume_l", math.inf),
        ("days", 0.0),
        ("days", -0.5),
        ("days", math.nan),
        ("days", math.inf),
    ],
)
def test_forecast_input_rejects_bad_volume_or_days(field: str, value: float) -> None:
    values: dict[str, object] = {"strain": "spirulina", "volume_l": 20.0, "days": 7.0}
    values[field] = value

    with pytest.raises(ValueError):
        ForecastInput(**values)


@pytest.mark.parametrize("strain", ["", "   "])
def test_forecast_input_rejects_a_blank_strain(strain: str) -> None:
    with pytest.raises(ValueError):
        ForecastInput(strain, 20.0, 7.0)


@pytest.mark.parametrize(
    "overrides",
    [
        {"biomass_price_per_kg": -1.0},
        {"electricity_price_per_kwh": -0.001},
        {"power_w": -10.0},
        {"setup_cost": -500.0},
        {"biomass_price_per_kg": math.nan},
        {"electricity_price_per_kwh": math.inf},
        {"setup_cost": math.nan},
    ],
)
def test_prices_reject_negative_or_non_finite_values(overrides: dict[str, float]) -> None:
    values = {
        "biomass_price_per_kg": 1000.0,
        "electricity_price_per_kwh": 1500.0,
        "power_w": 10.0,
        "setup_cost": 50000.0,
    }
    values.update(overrides)

    with pytest.raises(ValueError):
        Prices(**values)


@pytest.mark.parametrize("currency", ["", "   ", 123])
def test_prices_reject_a_blank_currency(currency: object) -> None:
    with pytest.raises(ValueError):
        Prices(1000.0, 1500.0, 10.0, 50000.0, currency=currency)


def test_mechanistic_forecaster_satisfies_the_protocol() -> None:
    forecaster = MechanisticForecaster()

    assert isinstance(forecaster, Forecaster)
    assert forecaster.multipliers == SCENARIO_MULTIPLIERS


def test_payload_has_the_exact_keys_without_prices() -> None:
    payload = _forecast().to_payload()

    assert set(payload) == PAYLOAD_KEYS
    assert payload["source"] == "simulated"
    assert isinstance(payload["strain"], str)
    assert isinstance(payload["preset_name"], str)
    assert isinstance(payload["volume_l"], float)
    assert isinstance(payload["days"], float)
    assert payload["scenario_multipliers"] == list(SCENARIO_MULTIPLIERS)
    assert isinstance(payload["notes"], list)
    assert payload["money"] is None
    for key in ("biomass_end_g_per_l", "biomass_produced_g", "co2_fixed_g"):
        section = payload[key]
        assert isinstance(section, dict)
        assert set(section) == RANGE_KEYS
        assert all(isinstance(value, float) for value in section.values())
    json.dumps(payload)


def test_money_payload_has_the_exact_keys_with_prices() -> None:
    prices = Prices(
        biomass_price_per_kg=HIGH_PRICE,
        electricity_price_per_kwh=1500.0,
        power_w=10.0,
        setup_cost=50000.0,
    )
    payload = _forecast(prices=prices).to_payload()
    money = payload["money"]

    assert isinstance(money, dict)
    assert set(money) == MONEY_PAYLOAD_KEYS
    assert money["currency"] == "IDR"
    assert money["biomass_price_per_kg"] == HIGH_PRICE
    assert money["electricity_price_per_kwh"] == 1500.0
    assert money["power_w"] == 10.0
    assert money["setup_cost"] == 50000.0
    assert isinstance(money["running_cost"], float)
    assert set(money["revenue"]) == RANGE_KEYS
    assert set(money["net_gain"]) == RANGE_KEYS
    assert isinstance(money["payback_days"], float)
    assert isinstance(money["payback_note"], str)
    json.dumps(payload)


def test_signed_range_allows_negative_values_but_keeps_the_order() -> None:
    value = SignedRange(-10.0, -5.0, 1.0)

    assert (value.low, value.central, value.high) == (-10.0, -5.0, 1.0)
    with pytest.raises(ValueError):
        SignedRange(0.0, -1.0, 2.0)
    with pytest.raises(ValueError):
        SignedRange(math.nan, 0.0, 1.0)


def test_format_forecast_mentions_biomass_and_co2() -> None:
    text = format_forecast(_forecast())
    lower = text.lower()

    assert text.count("\n") >= 3
    assert "biomass" in lower
    assert "co2" in lower
    assert "simulated" in lower
    assert "no prices" in lower
    assert "revenue:" not in lower


def test_format_forecast_adds_the_money_block_only_with_prices() -> None:
    prices = Prices(
        biomass_price_per_kg=HIGH_PRICE,
        electricity_price_per_kwh=1500.0,
        power_w=10.0,
        setup_cost=50000.0,
        currency="USD",
    )
    text = format_forecast(_forecast(prices=prices))

    assert "USD" in text
    assert "Revenue" in text
    assert "Running cost" in text
    assert "Net gain" in text
    assert "Payback" in text


def test_output_never_claims_real_world_results() -> None:
    forecast = _forecast(prices=Prices(1000.0, 1500.0, 10.0, 50000.0))
    text = (format_forecast(forecast) + json.dumps(forecast.to_payload())).lower()

    assert "simulated" in text
    assert "not measurements from a real reactor" in text
    for word in ("measured", "validated", "field-tested", "certified"):
        assert word not in text
