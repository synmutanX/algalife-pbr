"""Tests for the simulated seasonal harvest forecast and its CLI."""

from __future__ import annotations

import json
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path

import pytest

import pbr.__main__ as cli
from pbr.harvest_forecast import (
    BASELINE_MECHANISTIC,
    BASELINE_SEASONAL_NAIVE,
    DEFAULT_SCENARIO_AREA,
    DEFAULT_SCENARIO_DEVICES,
    DEFAULT_SCENARIO_START,
    MASS_DRY,
    MASS_WET,
    MonthlySeries,
    MonthlyTotal,
    backtest_area,
    build_report,
    climate_growth_index,
    forecast_area,
    monthly_totals,
    simulate_area,
)
from pbr.model import get_preset
from pbr.schema import HarvestRecord
from pbr.storage import ReadingStore

UTC = timezone.utc
START = datetime(2024, 1, 1, tzinfo=UTC)


def harvest(
    timestamp: datetime,
    *,
    device_id: str = "demo-01",
    wet_mass_g: float = 10.0,
    dry_mass_g: float | None = 2.0,
    method: str = "simulated_threshold",
    source: str = "simulated",
) -> HarvestRecord:
    return HarvestRecord(
        timestamp=timestamp,
        device_id=device_id,
        wet_mass_g=wet_mass_g,
        dry_mass_g=dry_mass_g,
        method=method,
        source=source,
    )


def month_shift(moment: datetime, months: int) -> datetime:
    index = moment.year * 12 + (moment.month - 1) + months
    return datetime(index // 12, index % 12 + 1, 1, tzinfo=UTC)


def month_series(
    masses: list[float],
    *,
    start: datetime = START,
    area_code: str = "test-area",
) -> MonthlySeries:
    totals = []
    for offset, mass in enumerate(masses):
        moment = month_shift(start, offset)
        totals.append(
            MonthlyTotal(
                key=f"{moment.year:04d}-{moment.month:02d}",
                month_start=moment,
                harvests=1,
                devices=1,
                mass_g=float(mass),
                simulated_harvests=1,
                measured_harvests=0,
            )
        )
    return MonthlySeries(
        area_code=area_code,
        mass_basis=MASS_DRY,
        devices=1,
        totals=tuple(totals),
    )


def share_records(
    db_path: Path,
    records: list[HarvestRecord],
    *,
    area_code: str,
    tiers: tuple[str, ...] = ("cooperative", "public"),
) -> None:
    with ReadingStore(db_path) as store:
        for index, device_id in enumerate(
            sorted({record.device_id for record in records})
        ):
            store.set_sharing_tier(device_id, tiers[index % len(tiers)])
            store.set_area_code(device_id, area_code)
        assert store.add_harvests(records) == len(records)


def january_harvests() -> list[HarvestRecord]:
    return [
        harvest(
            datetime(2024, 1, 3, 12, tzinfo=UTC),
            device_id="area-01",
            wet_mass_g=10.0,
            dry_mass_g=2.0,
        ),
        harvest(
            datetime(2024, 1, 19, 9, tzinfo=UTC),
            device_id="area-02",
            wet_mass_g=12.0,
            dry_mass_g=3.0,
            source="measured",
        ),
        harvest(
            datetime(2024, 1, 25, 18, tzinfo=UTC),
            device_id="area-01",
            wet_mass_g=6.0,
            dry_mass_g=1.0,
        ),
        harvest(
            datetime(2024, 2, 7, 6, tzinfo=UTC),
            device_id="area-01",
            wet_mass_g=20.0,
            dry_mass_g=4.0,
        ),
    ]


@pytest.fixture(scope="module")
def scenario_records() -> list[HarvestRecord]:
    return simulate_area()


@pytest.fixture(scope="module")
def scenario_series(scenario_records: list[HarvestRecord]) -> MonthlySeries:
    return monthly_totals(scenario_records, area_code=DEFAULT_SCENARIO_AREA)


def test_default_scenario_shape_and_record_invariants(
    scenario_records: list[HarvestRecord],
    scenario_series: MonthlySeries,
) -> None:
    assert scenario_records
    expected_devices = {
        f"{DEFAULT_SCENARIO_AREA}-{index:02d}"
        for index in range(1, DEFAULT_SCENARIO_DEVICES + 1)
    }
    assert {record.device_id for record in scenario_records} == expected_devices
    assert all(record.source == "simulated" for record in scenario_records)
    assert all(
        record.method == "simulated_threshold" for record in scenario_records
    )
    assert all(record.dry_mass_g is not None for record in scenario_records)
    for record in scenario_records:
        assert record.dry_mass_g is not None
        assert record.dry_mass_g > 0.0
        assert record.dry_mass_g <= record.wet_mass_g
        assert DEFAULT_SCENARIO_START <= record.timestamp
        assert record.timestamp < datetime(2026, 1, 1, tzinfo=UTC)
    keys = [(record.timestamp, record.device_id) for record in scenario_records]
    assert len(keys) == len(set(keys))
    assert scenario_records == sorted(
        scenario_records, key=lambda record: (record.timestamp, record.device_id)
    )

    assert scenario_series.months == 36
    assert scenario_series.devices == DEFAULT_SCENARIO_DEVICES
    assert scenario_series.mass_basis == MASS_DRY
    assert scenario_series.totals[0].key == "2023-01"
    assert scenario_series.totals[-1].key == "2025-12"


def test_scenario_is_deterministic_per_seed_and_changes_with_seed() -> None:
    first = simulate_area(
        devices=2, years=0.1, seed=11, start=DEFAULT_SCENARIO_START
    )
    second = simulate_area(
        devices=2, years=0.1, seed=11, start=DEFAULT_SCENARIO_START
    )
    other = simulate_area(
        devices=2, years=0.1, seed=12, start=DEFAULT_SCENARIO_START
    )

    assert first == second
    assert first != other


@pytest.mark.parametrize(
    "kwargs",
    [
        {"area_code": ""},
        {"area_code": "   "},
        {"devices": 0},
        {"start": datetime(2023, 1, 1)},
        {"harvest_threshold_g_per_l": get_preset("spirulina").growth.biomass_max_g_per_l},
    ],
)
def test_scenario_rejects_invalid_arguments(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        simulate_area(**kwargs)


def test_scenario_has_stronger_dry_season_than_wet_season(
    scenario_series: MonthlySeries,
) -> None:
    mass_by_month: dict[int, list[float]] = {}
    for total in scenario_series.totals:
        mass_by_month.setdefault(total.month_start.month, []).append(total.mass_g)

    dry_season = [mass for month in (6, 7, 8, 9) for mass in mass_by_month[month]]
    wet_season = [mass for month in (12, 1, 2, 3) for mass in mass_by_month[month]]

    assert len(dry_season) == 12
    assert len(wet_season) == 12
    assert statistics.fmean(dry_season) > statistics.fmean(wet_season)


def test_monthly_totals_uses_dry_basis_with_exact_sums_and_counts() -> None:
    series = monthly_totals(january_harvests(), area_code="AREA")

    assert series.area_code == "AREA"
    assert series.mass_basis == MASS_DRY
    assert series.devices == 2
    assert [total.key for total in series.totals] == ["2024-01", "2024-02"]

    january = series.totals[0]
    assert january.month_start == datetime(2024, 1, 1, tzinfo=UTC)
    assert january.harvests == 3
    assert january.devices == 2
    assert january.mass_g == pytest.approx(6.0)
    assert january.simulated_harvests == 2
    assert january.measured_harvests == 1

    february = series.totals[1]
    assert february.harvests == 1
    assert february.devices == 1
    assert february.mass_g == pytest.approx(4.0)
    assert february.simulated_harvests == 1
    assert february.measured_harvests == 0


def test_monthly_totals_uses_wet_basis_when_any_dry_mass_is_missing() -> None:
    records = [
        harvest(
            datetime(2024, 1, 3, tzinfo=UTC),
            device_id="area-01",
            wet_mass_g=10.0,
            dry_mass_g=2.0,
        ),
        harvest(
            datetime(2024, 2, 3, tzinfo=UTC),
            device_id="area-01",
            wet_mass_g=25.0,
            dry_mass_g=None,
        ),
    ]

    series = monthly_totals(records, area_code="AREA")

    assert series.mass_basis == MASS_WET
    assert [total.mass_g for total in series.totals] == [10.0, 25.0]


def test_monthly_totals_fills_every_month_between_first_and_last() -> None:
    records = [
        harvest(
            datetime(2024, 1, 5, tzinfo=UTC),
            device_id="area-01",
            wet_mass_g=5.0,
            dry_mass_g=1.0,
        ),
        harvest(
            datetime(2024, 3, 5, tzinfo=UTC),
            device_id="area-01",
            wet_mass_g=15.0,
            dry_mass_g=3.0,
        ),
    ]

    series = monthly_totals(records, area_code="AREA")

    assert [total.key for total in series.totals] == [
        "2024-01",
        "2024-02",
        "2024-03",
    ]
    february = series.totals[1]
    assert february.month_start == datetime(2024, 2, 1, tzinfo=UTC)
    assert (
        february.harvests,
        february.devices,
        february.mass_g,
        february.simulated_harvests,
        february.measured_harvests,
    ) == (0, 0, 0.0, 0, 0)


def test_monthly_totals_rejects_empty_input() -> None:
    with pytest.raises(ValueError, match="empty"):
        monthly_totals([])


def test_monthly_totals_rejects_blank_area_code() -> None:
    with pytest.raises(ValueError, match="area_code"):
        monthly_totals(
            [harvest(datetime(2024, 1, 1, tzinfo=UTC))],
            area_code="   ",
        )


def test_monthly_totals_payload_has_documented_shape() -> None:
    series = monthly_totals(january_harvests(), area_code="AREA")
    payload = series.to_payload()

    assert set(payload) == {"area_code", "mass_basis", "history"}
    assert payload["area_code"] == "AREA"
    assert payload["mass_basis"] == MASS_DRY

    history = payload["history"]
    assert set(history) == {
        "months",
        "devices",
        "simulated_harvests",
        "measured_harvests",
        "first_month",
        "last_month",
        "totals",
    }
    assert history["months"] == 2
    assert history["devices"] == 2
    assert history["simulated_harvests"] == 3
    assert history["measured_harvests"] == 1
    assert history["first_month"] == "2024-01"
    assert history["last_month"] == "2024-02"
    assert history["totals"][0] == {
        "month": "2024-01",
        "harvests": 3,
        "devices": 2,
        "mass_g": 6.0,
        "simulated_harvests": 2,
        "measured_harvests": 1,
    }


def test_climate_growth_index_is_positive_and_higher_in_dry_season() -> None:
    indices = [climate_growth_index(month) for month in range(1, 13)]

    assert all(value > 0.0 for value in indices)
    dry_season = statistics.fmean(climate_growth_index(month) for month in (6, 7, 8, 9))
    wet_season = statistics.fmean(
        climate_growth_index(month) for month in (12, 1, 2, 3)
    )
    assert dry_season > wet_season


def test_forecast_seasonal_naive_copies_the_same_month_one_year_earlier() -> None:
    series = month_series([float(value) for value in range(1, 25)])

    forecast = forecast_area(series, months=3)

    assert [row.key for row in forecast] == ["2026-01", "2026-02", "2026-03"]
    assert [row.month_start for row in forecast] == [
        datetime(2026, 1, 1, tzinfo=UTC),
        datetime(2026, 2, 1, tzinfo=UTC),
        datetime(2026, 3, 1, tzinfo=UTC),
    ]
    assert [row.seasonal_naive_g for row in forecast] == [13.0, 14.0, 15.0]


def test_forecast_mechanistic_recovers_a_synthetic_constant_level() -> None:
    months = [month_shift(START, offset).month for offset in range(24)]
    series = month_series([2.0 * climate_growth_index(month) for month in months])

    forecast = forecast_area(series, months=3)

    for row in forecast:
        expected = 2.0 * climate_growth_index(row.month_start.month)
        assert row.mechanistic_g == pytest.approx(expected, rel=1e-12)

    report = backtest_area(series, horizon_months=12)
    mechanistic = report.scores[1]
    assert mechanistic.baseline == BASELINE_MECHANISTIC
    assert mechanistic.mae_g == pytest.approx(0.0, abs=1e-9)
    assert mechanistic.rmse_g == pytest.approx(0.0, abs=1e-9)


@pytest.mark.parametrize("months", [0, 13, -1, True])
def test_forecast_rejects_invalid_horizon(months: int) -> None:
    series = month_series([10.0] * 24)

    with pytest.raises(ValueError, match="months"):
        forecast_area(series, months=months)


def test_forecast_rejects_less_than_twelve_months_of_history() -> None:
    series = month_series([10.0] * 11)

    with pytest.raises(ValueError, match="at least 12 months"):
        forecast_area(series, months=1)


def test_backtest_seasonal_naive_scores_are_exact_on_known_history() -> None:
    masses = [100.0, 200.0, 300.0] + [50.0] * 9 + [110.0, 180.0, 330.0]
    report = backtest_area(month_series(masses), horizon_months=3)

    assert report.horizon_months == 3
    assert report.initial_train_months == 12
    seasonal, mechanistic = report.scores
    assert seasonal.baseline == BASELINE_SEASONAL_NAIVE
    assert mechanistic.baseline == BASELINE_MECHANISTIC
    assert seasonal.n == 3
    assert mechanistic.n == 3

    # Predictions are the masses 12 months earlier: 100, 200, 300.
    # Actuals are 110, 180, 330, so the errors are -10, +20, -30 g.
    assert seasonal.mae_g == pytest.approx(20.0)
    assert seasonal.rmse_g == pytest.approx(math.sqrt(1400.0 / 3.0))
    assert seasonal.relative_mae == pytest.approx(60.0 / 620.0)
    assert seasonal.bias_g == pytest.approx(-20.0 / 3.0)

    for score in report.scores:
        assert math.isfinite(score.mae_g)
        assert math.isfinite(score.rmse_g)
        assert math.isfinite(score.relative_mae)
        assert math.isfinite(score.bias_g)
        assert score.mae_g >= 0.0
        assert score.rmse_g >= 0.0


def test_backtest_expanding_window_ignores_a_later_level_shift() -> None:
    base_masses = [100.0] * 12 + [200.0] * 12
    shifted_masses = [100.0] * 12 + [200.0] * 11 + [1000.0]
    base_series = month_series(base_masses)
    shifted_series = month_series(shifted_masses)
    base = backtest_area(base_series, horizon_months=12)
    shifted = backtest_area(shifted_series, horizon_months=12)

    # The final target is predicted from the first 23 months, which are the
    # same in both series, so any score change must come from the changed
    # actual alone. If later data leaked into earlier training slices, those
    # earlier predictions would move and this exact transformation would fail.
    truncated = MonthlySeries(
        area_code=base_series.area_code,
        mass_basis=base_series.mass_basis,
        devices=base_series.devices,
        totals=base_series.totals[:23],
    )
    last_forecast = forecast_area(truncated, months=1)[0]
    predictions = [base_series.totals[11].mass_g, last_forecast.mechanistic_g]
    old_actual, new_actual = 200.0, 1000.0
    old_sum = sum(base_masses[-12:])
    new_sum = sum(shifted_masses[-12:])
    n = 12

    for score, shifted_score, prediction in zip(
        base.scores, shifted.scores, predictions
    ):
        assert shifted_score.baseline == score.baseline
        assert shifted_score.n == score.n == n
        old_error = prediction - old_actual
        new_error = prediction - new_actual
        expected_mae = (score.mae_g * n - abs(old_error) + abs(new_error)) / n
        expected_rmse = math.sqrt(
            (score.rmse_g**2 * n - old_error**2 + new_error**2) / n
        )
        expected_bias = (score.bias_g * n - old_error + new_error) / n
        expected_relative = (
            score.relative_mae * old_sum - abs(old_error) + abs(new_error)
        ) / new_sum
        assert shifted_score.mae_g == pytest.approx(expected_mae, rel=1e-12)
        assert shifted_score.rmse_g == pytest.approx(expected_rmse, rel=1e-12)
        assert shifted_score.bias_g == pytest.approx(expected_bias, abs=1e-12)
        assert shifted_score.relative_mae == pytest.approx(
            expected_relative, rel=1e-12
        )


@pytest.mark.parametrize("horizon_months", [0, 13, -1])
def test_backtest_rejects_invalid_horizon(horizon_months: int) -> None:
    series = month_series([10.0] * 24)

    with pytest.raises(ValueError, match="horizon_months"):
        backtest_area(series, horizon_months=horizon_months)


def test_backtest_rejects_too_little_history() -> None:
    series = month_series([10.0] * 13)

    with pytest.raises(ValueError, match="at least 14 months"):
        backtest_area(series, horizon_months=2)


def test_build_report_skips_backtest_with_only_twelve_months() -> None:
    series = month_series(
        [2.0 * climate_growth_index(month) for month in range(1, 13)]
    )

    report = build_report(series, months=3)

    assert report.backtest is None
    payload = report.to_payload()
    assert payload["backtest"] is None
    assert payload["history"]["months"] == 12
    assert len(payload["forecast"]) == 3


def test_build_report_contains_backtest_for_three_year_history(
    scenario_series: MonthlySeries,
) -> None:
    report = build_report(scenario_series)

    assert report.backtest is not None
    assert report.backtest.horizon_months == 12
    assert report.backtest.initial_train_months == 24
    assert [score.baseline for score in report.backtest.scores] == [
        BASELINE_SEASONAL_NAIVE,
        BASELINE_MECHANISTIC,
    ]
    payload = report.to_payload()
    assert payload["backtest"]["scores"][0]["baseline"] == BASELINE_SEASONAL_NAIVE


def test_cli_simulate_text_reports_the_scenario(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["harvest-forecast", "--area", "demo-area", "--simulate"]) == 0
    captured = capsys.readouterr()

    assert captured.err == ""
    output = captured.out
    assert "SIMULATED" in output
    assert "36 months" in output
    assert "devices: 6" in output
    assert "seasonal_naive" in output
    assert "mechanistic_climate" in output
    for month in ("2026-01", "2026-02", "2026-03"):
        assert month in output
    assert "mass basis: dry mass (dry_mass_g)" in output
    assert "harvests: 1603 total (simulated 1603, measured 0)" in output
    assert "backtest: 12 months" in output
    for metric in ("MAE", "RMSE", "relative MAE", "bias"):
        assert metric in output
    assert "note: illustrative simulated baselines" in output
    assert "not a real-world accuracy claim" in output
    assert "source: simulated scenario" in output


def test_cli_defaults_to_the_simulated_scenario(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["harvest-forecast", "--area", "demo-area"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "source: simulated scenario" in captured.out
    assert "SIMULATED" in captured.out


def test_cli_simulate_json_payload_is_deterministic(
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = ["harvest-forecast", "--area", "demo-area", "--simulate", "--json"]

    assert cli.main([*args, "--seed", "0"]) == 0
    first = capsys.readouterr()
    assert first.err == ""
    payload = json.loads(first.out)
    assert payload["source"] == "simulated_scenario"
    assert payload["mass_basis"] == MASS_DRY
    assert payload["history"]["months"] == 36
    assert payload["history"]["devices"] == 6
    assert [row["month"] for row in payload["forecast"]] == [
        "2026-01",
        "2026-02",
        "2026-03",
    ]
    scores = payload["backtest"]["scores"]
    assert [score["baseline"] for score in scores] == [
        BASELINE_SEASONAL_NAIVE,
        BASELINE_MECHANISTIC,
    ]
    assert all(score["n"] == 12 for score in scores)

    assert cli.main([*args, "--seed", "0"]) == 0
    second = capsys.readouterr()
    assert second.err == ""
    assert second.out == first.out

    assert cli.main([*args, "--seed", "7"]) == 0
    other = capsys.readouterr()
    assert other.err == ""
    assert other.out != first.out


def test_cli_database_mode_uses_shared_harvests(
    tmp_path: Path,
    scenario_records: list[HarvestRecord],
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "harvests.db"
    share_records(db_path, scenario_records, area_code=DEFAULT_SCENARIO_AREA)
    expected_mass = sum(record.dry_mass_g for record in scenario_records)

    args = [
        "harvest-forecast",
        "--area",
        DEFAULT_SCENARIO_AREA,
        "--db",
        str(db_path),
        "--json",
    ]
    assert cli.main(args) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    payload = json.loads(captured.out)

    assert payload["source"] == "database"
    assert payload["history"]["months"] == 36
    assert payload["history"]["devices"] == DEFAULT_SCENARIO_DEVICES
    total_mass = sum(row["mass_g"] for row in payload["history"]["totals"])
    assert total_mass == pytest.approx(expected_mass)

    assert cli.main([*args[:-1]]) == 0
    text = capsys.readouterr().out
    assert "source: database" in text
    assert "mass basis: dry mass (dry_mass_g)" in text
    assert "backtest: 12 months" in text
    assert "note: database-derived baselines" in text


def test_cli_database_mode_excludes_private_and_other_area_records(
    tmp_path: Path,
    scenario_records: list[HarvestRecord],
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "harvests.db"
    share_records(db_path, scenario_records, area_code=DEFAULT_SCENARIO_AREA)
    args = [
        "harvest-forecast",
        "--area",
        DEFAULT_SCENARIO_AREA,
        "--db",
        str(db_path),
        "--json",
    ]
    assert cli.main(args) == 0
    baseline = json.loads(capsys.readouterr().out)
    scenario_mass = sum(record.dry_mass_g for record in scenario_records)

    private_record = harvest(
        datetime(2024, 6, 15, 12, tzinfo=UTC),
        device_id="demo-area-99",
        wet_mass_g=2_000_000_000.0,
        dry_mass_g=1_000_000_000.0,
    )
    assert private_record.dry_mass_g > scenario_mass
    other_records = simulate_area(
        area_code="other-area",
        devices=2,
        years=0.1,
        seed=99,
    )
    with ReadingStore(db_path) as store:
        store.set_sharing_tier(private_record.device_id, "private")
        store.set_area_code(private_record.device_id, DEFAULT_SCENARIO_AREA)
        assert store.add_harvests([private_record]) == 1
        for device_id in sorted({record.device_id for record in other_records}):
            store.set_sharing_tier(device_id, "public")
            store.set_area_code(device_id, "other-area")
        assert store.add_harvests(other_records) == len(other_records)
        assert store.count_harvests() == (
            len(scenario_records) + 1 + len(other_records)
        )

    assert cli.main(args) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    payload = json.loads(captured.out)

    assert payload["source"] == "database"
    assert payload["history"]["devices"] == DEFAULT_SCENARIO_DEVICES
    assert payload["history"]["months"] == 36
    assert payload["history"]["totals"] == baseline["history"]["totals"]
    assert sum(
        row["mass_g"] for row in payload["history"]["totals"]
    ) == pytest.approx(sum(row["mass_g"] for row in baseline["history"]["totals"]))


def test_cli_database_mode_refuses_an_area_below_min_devices(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    records = simulate_area(area_code="small-area", devices=4, years=1.0, seed=5)
    db_path = tmp_path / "small.db"
    share_records(db_path, records, area_code="small-area", tiers=("public",))

    assert (
        cli.main(
            [
                "harvest-forecast",
                "--area",
                "small-area",
                "--db",
                str(db_path),
            ]
        )
        == 1
    )
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "4 distinct devices" in captured.err
    assert "minimum of 5" in captured.err


def test_cli_missing_database_returns_one(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    missing = tmp_path / "missing.db"

    assert (
        cli.main(
            [
                "harvest-forecast",
                "--area",
                "demo-area",
                "--db",
                str(missing),
            ]
        )
        == 1
    )
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "does not exist" in captured.err
    assert not missing.exists()


def test_cli_months_above_twelve_exits_two(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.main(
            [
                "harvest-forecast",
                "--area",
                "demo-area",
                "--simulate",
                "--months",
                "13",
            ]
        )

    assert excinfo.value.code == 2
    assert "1 and 12" in capsys.readouterr().err


def test_cli_devices_below_default_minimum_returns_one(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert (
        cli.main(
            [
                "harvest-forecast",
                "--area",
                "demo-area",
                "--simulate",
                "--devices",
                "4",
            ]
        )
        == 1
    )
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "fewer than the minimum" in captured.err