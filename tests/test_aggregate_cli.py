"""Tests for the ``pbr aggregate`` command line."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

import pbr.__main__ as cli
from pbr.schema import HarvestRecord
from pbr.storage import ReadingStore

UTC = timezone.utc
AREA = "ID-JB-01"
JANUARY = datetime(2026, 1, 15, 12, tzinfo=UTC)


def _run(args: list[str]) -> int:
    return cli.main(args)


def _seed(
    db_path: Path,
    device_id: str,
    *,
    tier: str = "public",
    area_code: str = AREA,
    timestamp: datetime = JANUARY,
    wet_mass_g: float = 10.0,
    dry_mass_g: float | None = 2.0,
    source: str = "simulated",
) -> None:
    with ReadingStore(db_path) as store:
        store.set_sharing_tier(device_id, tier)
        store.set_area_code(device_id, area_code)
        store.add_harvest(
            HarvestRecord(
                timestamp=timestamp,
                device_id=device_id,
                wet_mass_g=wet_mass_g,
                dry_mass_g=dry_mass_g,
                method="simulated_threshold",
                source=source,
            )
        )


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "aggregate.db"


def test_text_output_totals_two_devices_in_one_month(
    db_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed(db_path, "demo-01")
    _seed(db_path, "demo-02")

    assert (
        _run(
            [
                "aggregate",
                "--area",
                AREA,
                "--period",
                "month",
                "--min-devices",
                "2",
                "--db",
                str(db_path),
            ]
        )
        == 0
    )

    captured = capsys.readouterr()
    assert captured.out == (
        f"area '{AREA}', period month, minimum 2 devices\n"
        "2026-01: 2 devices, 2 harvests, 20 g wet, 4 g dry (2 recorded); "
        "2 simulated, 0 measured\n"
    )
    assert captured.err == ""


def test_json_output_parses_and_has_no_device_identity(
    db_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed(db_path, "demo-01")
    _seed(db_path, "demo-02", wet_mass_g=12.5, dry_mass_g=2.5)

    assert (
        _run(
            [
                "aggregate",
                "--area",
                AREA,
                "--period",
                "month",
                "--min-devices",
                "2",
                "--json",
                "--db",
                str(db_path),
            ]
        )
        == 0
    )

    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out.count("\n") == 1
    payload = json.loads(captured.out)
    assert payload["area_code"] == AREA
    assert payload["period"] == "month"
    assert payload["min_devices"] == 2
    assert payload["suppressed_groups"] == 0
    assert len(payload["groups"]) == 1
    group = payload["groups"][0]
    assert group["devices"] == 2
    assert group["harvests"] == 2
    assert group["wet_mass_g"] == pytest.approx(22.5)
    assert group["dry_mass_g"] == pytest.approx(4.5)
    assert "device_id" not in json.dumps(payload)


def test_default_minimum_suppresses_two_device_group(
    db_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed(db_path, "demo-01")
    _seed(db_path, "demo-02")

    assert (
        _run(["aggregate", "--area", AREA, "--period", "month", "--db", str(db_path)])
        == 0
    )

    captured = capsys.readouterr()
    assert captured.out == (
        f"area '{AREA}', period month, minimum 5 devices\n"
        "no group met the minimum of 5 devices\n"
        "suppressed: 1 group with fewer than 5 devices\n"
    )
    assert captured.err == ""


def test_private_devices_are_never_counted(
    db_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed(db_path, "demo-01", tier="cooperative")
    _seed(db_path, "demo-02", tier="public")
    _seed(db_path, "demo-03", tier="private", wet_mass_g=1000.0, dry_mass_g=200.0)

    assert (
        _run(
            [
                "aggregate",
                "--area",
                AREA,
                "--period",
                "month",
                "--min-devices",
                "2",
                "--db",
                str(db_path),
            ]
        )
        == 0
    )

    captured = capsys.readouterr()
    assert captured.out == (
        f"area '{AREA}', period month, minimum 2 devices\n"
        "2026-01: 2 devices, 2 harvests, 20 g wet, 4 g dry (2 recorded); "
        "2 simulated, 0 measured\n"
    )
    assert captured.err == ""


def test_missing_database_returns_one_and_is_not_created(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "missing.db"

    assert (
        _run(["aggregate", "--area", AREA, "--period", "week", "--db", str(missing)])
        == 1
    )

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"error: database {missing} does not exist\n"
    assert not missing.exists()


def test_min_devices_below_two_exits_two(
    db_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        _run(
            [
                "aggregate",
                "--area",
                AREA,
                "--period",
                "month",
                "--min-devices",
                "1",
                "--db",
                str(db_path),
            ]
        )

    assert excinfo.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "--min-devices" in captured.err
    assert not db_path.exists()


def test_invalid_period_exits_two(
    db_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        _run(["aggregate", "--area", AREA, "--period", "day", "--db", str(db_path)])

    assert excinfo.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "invalid choice" in captured.err
    assert not db_path.exists()