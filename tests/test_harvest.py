"""Tests for harvest events derived from simulated growth runs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from itertools import pairwise
from pathlib import Path

import pytest

from pbr.harvest import DEFAULT_DRY_FRACTION, harvests_from_simulation
from pbr.model import SPIRULINA, GrowthSample, Simulation, simulate
from pbr.storage import ReadingStore

UTC = timezone.utc
T0 = datetime(2026, 1, 1, tzinfo=UTC)


def seven_day_run() -> Simulation:
    return simulate(SPIRULINA, days=7, timestep_hours=6, seed=0, start=T0)


def sample(hours: float, biomass_g_per_l: float) -> GrowthSample:
    return GrowthSample(
        timestamp=T0 + timedelta(hours=hours),
        hours_since_start=hours,
        biomass_g_per_l=biomass_g_per_l,
        optical_density=biomass_g_per_l * 2.5,
        temperature_c=32.0,
        ph=9.5,
        light_par=400.0,
    )


def test_threshold_crossing_emits_one_harvest() -> None:
    simulation = seven_day_run()
    threshold = 0.1
    volume_l = 1.0

    index = next(
        i
        for i, item in enumerate(simulation.samples)
        if item.biomass_g_per_l >= threshold
    )
    assert index > 0
    assert simulation.samples[index - 1].biomass_g_per_l < threshold
    expected_sample = simulation.samples[index]

    harvests = harvests_from_simulation(
        simulation,
        device_id="demo-01",
        threshold_g_per_l=threshold,
        volume_l=volume_l,
    )

    assert len(harvests) == 1
    [harvest] = harvests
    dry_mass = expected_sample.biomass_g_per_l * volume_l
    assert harvest.timestamp == expected_sample.timestamp
    assert harvest.device_id == "demo-01"
    assert harvest.dry_mass_g == dry_mass
    assert harvest.wet_mass_g == dry_mass / DEFAULT_DRY_FRACTION
    assert harvest.method == "simulated_threshold"
    assert harvest.source == "simulated"
    assert harvest.is_simulated


def test_dry_fraction_and_method_can_be_overridden() -> None:
    simulation = seven_day_run()
    harvests = harvests_from_simulation(
        simulation,
        device_id="demo-01",
        threshold_g_per_l=0.1,
        volume_l=1.0,
        dry_fraction=0.5,
        method="custom",
    )

    [harvest] = harvests
    assert harvest.method == "custom"
    assert harvest.wet_mass_g == harvest.dry_mass_g / 0.5


def test_no_harvest_when_threshold_is_above_final_biomass() -> None:
    simulation = seven_day_run()

    assert (
        harvests_from_simulation(
            simulation,
            device_id="demo-01",
            threshold_g_per_l=simulation.final.biomass_g_per_l + 1.0,
            volume_l=1.0,
        )
        == []
    )


def test_no_harvest_when_already_above_threshold_at_start() -> None:
    simulation = seven_day_run()
    assert simulation.initial.biomass_g_per_l > 0.01

    assert (
        harvests_from_simulation(
            simulation,
            device_id="demo-01",
            threshold_g_per_l=0.01,
            volume_l=1.0,
        )
        == []
    )


def test_two_upward_crossings_emit_two_harvests() -> None:
    simulation = Simulation(
        preset=SPIRULINA,
        seed=None,
        duration_hours=3.0,
        timestep_hours=1.0,
        samples=(
            sample(0, 0.05),
            sample(1, 0.3),
            sample(2, 0.1),
            sample(3, 0.4),
        ),
    )

    harvests = harvests_from_simulation(
        simulation,
        device_id="demo-01",
        threshold_g_per_l=0.2,
        volume_l=2.0,
    )

    assert [harvest.timestamp for harvest in harvests] == [
        T0 + timedelta(hours=1),
        T0 + timedelta(hours=3),
    ]
    assert [harvest.dry_mass_g for harvest in harvests] == [0.6, 0.8]
    assert [harvest.wet_mass_g for harvest in harvests] == [
        0.6 / DEFAULT_DRY_FRACTION,
        0.8 / DEFAULT_DRY_FRACTION,
    ]


def test_same_seed_and_arguments_give_identical_harvests() -> None:
    first = harvests_from_simulation(
        seven_day_run(), device_id="demo-01", threshold_g_per_l=0.1, volume_l=1.0
    )
    second = harvests_from_simulation(
        seven_day_run(), device_id="demo-01", threshold_g_per_l=0.1, volume_l=1.0
    )

    assert first == second
    assert len(first) == 1


@pytest.mark.parametrize(
    ("overrides", "name"),
    [
        ({"threshold_g_per_l": 0}, "threshold_g_per_l"),
        ({"threshold_g_per_l": -0.1}, "threshold_g_per_l"),
        ({"threshold_g_per_l": float("nan")}, "threshold_g_per_l"),
        ({"threshold_g_per_l": float("inf")}, "threshold_g_per_l"),
        ({"threshold_g_per_l": "0.1"}, "threshold_g_per_l"),
        ({"volume_l": 0}, "volume_l"),
        ({"volume_l": -1}, "volume_l"),
        ({"volume_l": float("nan")}, "volume_l"),
        ({"volume_l": float("inf")}, "volume_l"),
        ({"volume_l": "1"}, "volume_l"),
        ({"dry_fraction": 0}, "dry_fraction"),
        ({"dry_fraction": -0.2}, "dry_fraction"),
        ({"dry_fraction": 1.1}, "dry_fraction"),
        ({"dry_fraction": float("nan")}, "dry_fraction"),
        ({"dry_fraction": float("inf")}, "dry_fraction"),
        ({"dry_fraction": "0.2"}, "dry_fraction"),
    ],
)
def test_invalid_arguments_raise_value_error(
    overrides: dict[str, object], name: str
) -> None:
    arguments: dict[str, object] = {
        "threshold_g_per_l": 0.1,
        "volume_l": 1.0,
    }
    arguments.update(overrides)
    with pytest.raises(ValueError, match=name):
        harvests_from_simulation(
            seven_day_run(), device_id="demo-01", **arguments
        )


def test_harvests_round_trip_through_storage(tmp_path: Path) -> None:
    harvests = harvests_from_simulation(
        seven_day_run(), device_id="demo-01", threshold_g_per_l=0.1, volume_l=1.0
    )
    assert len(harvests) == 1
    json_path = tmp_path / "harvests.json"
    csv_path = tmp_path / "harvests.csv"

    with ReadingStore(tmp_path / "source.db") as source:
        assert source.add_harvests(harvests) == len(harvests)
        source.set_sharing_tier("demo-01", "public")
        assert source.harvests() == harvests
        assert source.export_harvests_json(json_path) == len(harvests)
        assert source.export_harvests_csv(csv_path) == len(harvests)

    with ReadingStore(tmp_path / "json.db") as target:
        assert target.import_harvests_json(json_path) == len(harvests)
        assert target.harvests() == harvests

    with ReadingStore(tmp_path / "csv.db") as target:
        assert target.import_harvests_csv(csv_path) == len(harvests)
        assert target.harvests() == harvests


def test_crossing_samples_are_counted_once_each() -> None:
    simulation = seven_day_run()
    threshold = 0.1
    expected = sum(
        1
        for previous, current in pairwise(simulation.samples)
        if previous.biomass_g_per_l < threshold <= current.biomass_g_per_l
    )

    harvests = harvests_from_simulation(
        simulation, device_id="demo-01", threshold_g_per_l=threshold, volume_l=1.0
    )

    assert len(harvests) == expected