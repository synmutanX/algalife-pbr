"""Tests for the ``python -m pbr`` command line: simulate, serve, and forecast."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

import pytest

import pbr.__main__ as cli
from pbr.forecast import ForecastInput, MechanisticForecaster
from pbr.storage import ReadingStore

UTC = timezone.utc
FIXED_START = "2024-01-01T00:00:00Z"
QUANTITIES = {"optical_density", "temperature", "ph", "light"}


def _run(args: list[str]) -> int:
    return cli.main(args)


def test_simulate_stores_one_day_in_sqlite(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "readings.db"

    code = _run(
        [
            "simulate",
            "--days",
            "1",
            "--start",
            FIXED_START,
            "--device",
            "bioreactor-7",
            "--seed",
            "3",
            "--db",
            str(db_path),
        ]
    )

    assert code == 0
    assert str(db_path) in capsys.readouterr().out
    with ReadingStore(db_path) as store:
        assert store.count() == 4 * (24 + 1)
        records = store.query()

    assert {record.device_id for record in records} == {"bioreactor-7"}
    assert {record.quantity for record in records} == QUANTITIES
    assert all(record.source == "simulated" for record in records)
    assert all(record.calibration_id is None for record in records)
    assert len(records) == 100


def test_simulate_same_seed_is_reproducible(tmp_path: Path) -> None:
    first_path = tmp_path / "first.db"
    second_path = tmp_path / "second.db"
    common = ["simulate", "--days", "1", "--start", FIXED_START, "--seed", "42"]

    assert _run([*common, "--db", str(first_path)]) == 0
    assert _run([*common, "--db", str(second_path)]) == 0

    with ReadingStore(first_path) as first, ReadingStore(second_path) as second:
        first_records = first.query()
        second_records = second.query()

    assert first_records == second_records
    assert len(first_records) == 100


def test_simulate_without_storage_says_nothing_was_stored(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert _run(["simulate", "--days", "1", "--start", FIXED_START]) == 0

    captured = capsys.readouterr()
    output = captured.out.lower()
    assert "100" in captured.out
    assert "nothing was stored" in output
    assert "--db" in captured.out
    assert "--post" in captured.out
    assert captured.err == ""


def test_simulate_start_offset_is_normalised_to_utc(tmp_path: Path) -> None:
    db_path = tmp_path / "offset.db"

    code = _run(
        [
            "simulate",
            "--days",
            "1",
            "--start",
            "2024-05-01T12:00:00+02:00",
            "--db",
            str(db_path),
        ]
    )

    assert code == 0
    with ReadingStore(db_path) as store:
        records = store.query()

    assert records[0].timestamp == datetime(2024, 5, 1, 10, 0, tzinfo=UTC)
    assert records[-1].timestamp == datetime(2024, 5, 2, 10, 0, tzinfo=UTC)
    assert all(record.timestamp.utcoffset() == timedelta(0) for record in records)


def test_simulate_default_start_is_days_before_now(tmp_path: Path) -> None:
    db_path = tmp_path / "dated.db"

    before = datetime.now(UTC)
    code = _run(["simulate", "--days", "1", "--device", "dated", "--db", str(db_path)])
    after = datetime.now(UTC)

    assert code == 0
    with ReadingStore(db_path) as store:
        records = store.query(device_id="dated")

    first = min(record.timestamp for record in records)
    last = max(record.timestamp for record in records)
    assert len(records) == 100
    assert last - first == timedelta(days=1)
    assert before - timedelta(seconds=1) <= last <= after + timedelta(seconds=1)


def test_simulate_invalid_start_exits_cleanly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "invalid.db"

    with pytest.raises(SystemExit) as excinfo:
        _run(["simulate", "--start", "not-a-timestamp", "--db", str(db_path)])

    assert excinfo.value.code != 0
    captured = capsys.readouterr()
    assert "Traceback" not in captured.err
    assert "not-a-timestamp" in captured.err
    assert not db_path.exists()


class _PostHandler(BaseHTTPRequestHandler):
    """A tiny stub of the ingestion API, recording the one POST it receives."""

    requests: ClassVar[list[dict[str, Any]]] = []

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length))
        type(self).requests.append(
            {
                "path": self.path,
                "method": self.command,
                "content_type": self.headers.get("Content-Type"),
                "payload": payload,
            }
        )
        body = json.dumps({"inserted": len(payload)}).encode("utf-8")
        self.send_response(201)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args: object) -> None:
        """Keep the test output quiet."""


def test_simulate_posts_one_json_array(capsys: pytest.CaptureFixture[str]) -> None:
    _PostHandler.requests.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _PostHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        code = _run(
            [
                "simulate",
                "--days",
                "1",
                "--start",
                FIXED_START,
                "--seed",
                "5",
                "--post",
                url,
            ]
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert code == 0
    assert len(_PostHandler.requests) == 1
    request = _PostHandler.requests[0]
    assert request["path"] == "/readings"
    assert request["method"] == "POST"
    assert request["content_type"] == "application/json"
    payload = request["payload"]
    assert isinstance(payload, list)
    assert len(payload) == 100
    assert all(item["source"] == "simulated" for item in payload)
    assert all(item["calibration_id"] is None for item in payload)
    assert "server inserted 100" in capsys.readouterr().out


def test_simulate_posts_readings_and_harvests_with_threshold(
    capsys: pytest.CaptureFixture[str],
) -> None:
    _PostHandler.requests.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _PostHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        code = _run(
            [
                "simulate",
                "--days",
                "2",
                "--start",
                FIXED_START,
                "--seed",
                "0",
                "--post",
                url,
                "--harvest-threshold-g-per-l",
                "0.1",
                "--volume-l",
                "20",
            ]
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert code == 0
    assert [request["path"] for request in _PostHandler.requests] == [
        "/readings",
        "/harvests",
    ]
    assert len(_PostHandler.requests[0]["payload"]) == 196
    harvests = _PostHandler.requests[1]["payload"]
    assert isinstance(harvests, list)
    assert len(harvests) == 1
    assert harvests[0]["source"] == "simulated"
    output = capsys.readouterr().out
    assert f"posted to {url}/readings; server inserted 196 readings" in output
    assert f"posted to {url}/harvests; server inserted 1 harvest" in output


def test_simulate_db_and_post_are_mutually_exclusive(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "unused.db"

    with pytest.raises(SystemExit) as excinfo:
        _run(
            [
                "simulate",
                "--start",
                FIXED_START,
                "--db",
                str(db_path),
                "--post",
                "http://127.0.0.1:8000",
            ]
        )

    assert excinfo.value.code != 0
    assert "not allowed with argument" in capsys.readouterr().err
    assert not db_path.exists()


def test_serve_wires_create_app_and_uvicorn(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import pbr.api as api_module

    sentinel = object()
    calls: dict[str, object] = {}

    def fake_create_app(db_path: str) -> object:
        calls["db"] = db_path
        return sentinel

    def fake_run(app: object, *, host: str, port: int) -> None:
        calls["app"] = app
        calls["host"] = host
        calls["port"] = port

    monkeypatch.setattr(api_module, "create_app", fake_create_app)
    monkeypatch.setattr(cli.uvicorn, "run", fake_run)
    db_path = tmp_path / "serve.db"

    code = _run(
        ["serve", "--host", "0.0.0.0", "--port", "9001", "--db", str(db_path)]
    )

    assert code == 0
    assert calls == {
        "db": str(db_path),
        "app": sentinel,
        "host": "0.0.0.0",
        "port": 9001,
    }
    assert not db_path.exists()


def test_forecast_json_matches_a_direct_forecast(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = _run(["forecast", "--volume-l", "20", "--days", "3", "--json"])

    assert code == 0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    expected = MechanisticForecaster().forecast(
        ForecastInput(strain="spirulina", volume_l=20.0, days=3.0)
    )

    assert payload["biomass_produced_g"]["central"] == pytest.approx(
        expected.biomass_produced_g.central
    )
    assert payload["source"] == "simulated"
    assert payload["money"] is None
    assert captured.err == ""


def test_forecast_text_mentions_biomass_and_co2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert _run(["forecast", "--volume-l", "20", "--days", "3"]) == 0

    captured = capsys.readouterr()
    output = captured.out.lower()
    assert "biomass" in output
    assert "co2" in output
    assert "simulated" in output
    assert captured.err == ""


def test_forecast_with_all_prices_reports_money(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = _run(
        [
            "forecast",
            "--volume-l",
            "20",
            "--days",
            "3",
            "--biomass-price-per-kg",
            "1000000",
            "--electricity-price-per-kwh",
            "1500",
            "--power-w",
            "10",
            "--setup-cost",
            "50000",
            "--currency",
            "IDR",
        ]
    )

    assert code == 0
    output = capsys.readouterr().out
    assert "IDR" in output
    assert "Revenue" in output
    assert "Payback" in output


def test_forecast_partial_prices_exit_with_an_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = _run(
        [
            "forecast",
            "--volume-l",
            "20",
            "--days",
            "3",
            "--biomass-price-per-kg",
            "1000",
        ]
    )

    assert code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error:")
    for flag in ("--electricity-price-per-kwh", "--power-w", "--setup-cost"):
        assert flag in captured.err
    assert "--biomass-price-per-kg" not in captured.err


def test_forecast_unknown_strain_is_an_argparse_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        _run(["forecast", "--volume-l", "20", "--days", "3", "--strain", "nostoc"])

    assert excinfo.value.code == 2
    captured = capsys.readouterr()
    assert "invalid choice" in captured.err
    assert "nostoc" in captured.err


def test_forecast_invalid_volume_exits_with_an_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert _run(["forecast", "--volume-l", "-5", "--days", "3"]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error:")


def test_simulate_publish_marks_device_published(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "published.db"

    code = _run(
        [
            "simulate",
            "--days",
            "1",
            "--start",
            FIXED_START,
            "--device",
            "demo-01",
            "--db",
            str(db_path),
            "--publish",
        ]
    )

    assert code == 0
    captured = capsys.readouterr()
    assert captured.out.rstrip().endswith("; device published")
    assert captured.err == ""
    with ReadingStore(db_path) as store:
        assert store.get_sharing_tier("demo-01") == "public"
        assert len(store.query(public_only=True)) == 100
        consents = store.consents(device_id="demo-01")
        assert len(consents) == 1
        assert consents[0].sharing_tier == "public"
        assert consents[0].changed_by == "owner"


def test_simulate_publish_requires_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)

    assert _run(["simulate", "--days", "1", "--start", FIXED_START, "--publish"]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "error: --publish requires --db; publishing is a local database setting\n"
    )
    assert not (tmp_path / "pbr.db").exists()


def test_simulated_device_is_private_by_default(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "private.db"

    assert (
        _run(
            [
                "simulate",
                "--days",
                "1",
                "--start",
                FIXED_START,
                "--db",
                str(db_path),
            ]
        )
        == 0
    )

    captured = capsys.readouterr()
    assert "device published" not in captured.out
    with ReadingStore(db_path) as store:
        assert store.get_sharing_tier("sim-01") == "private"
        assert store.query(public_only=True) == []
        assert store.consents() == []


def test_simulate_with_harvest_threshold_stores_readings_and_harvests(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "harvested.db"

    code = _run(
        [
            "simulate",
            "--days",
            "2",
            "--start",
            FIXED_START,
            "--device",
            "demo-01",
            "--seed",
            "0",
            "--db",
            str(db_path),
            "--harvest-threshold-g-per-l",
            "0.1",
            "--volume-l",
            "20",
        ]
    )

    assert code == 0
    captured = capsys.readouterr()
    assert captured.out == (
        "Simulated 196 readings for device 'demo-01' (preset=spirulina, days=2.0, "
        f"seed=0, source=simulated); recorded 1 harvest event; stored 196 in {db_path}\n"
    )
    assert captured.err == ""
    with ReadingStore(db_path) as store:
        assert store.count() == 196
        assert store.count_harvests() == 1
        harvest = store.harvests()[0]
    assert harvest.timestamp == datetime(2024, 1, 2, 10, 0, tzinfo=UTC)
    assert harvest.device_id == "demo-01"
    assert harvest.dry_mass_g is not None
    assert harvest.wet_mass_g == pytest.approx(harvest.dry_mass_g / 0.2)
    assert harvest.method == "simulated_threshold"
    assert harvest.source == "simulated"


def test_simulate_with_harvest_threshold_pluralizes_zero_events(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "no-harvests.db"

    code = _run(
        [
            "simulate",
            "--days",
            "2",
            "--start",
            FIXED_START,
            "--db",
            str(db_path),
            "--harvest-threshold-g-per-l",
            "5",
            "--volume-l",
            "20",
        ]
    )

    assert code == 0
    assert "recorded 0 harvest events" in capsys.readouterr().out
    with ReadingStore(db_path) as store:
        assert store.count_harvests() == 0


def test_simulate_harvest_threshold_requires_volume(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "unused.db"

    code = _run(
        [
            "simulate",
            "--days",
            "1",
            "--start",
            FIXED_START,
            "--db",
            str(db_path),
            "--harvest-threshold-g-per-l",
            "0.1",
        ]
    )

    assert code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "error: --harvest-threshold-g-per-l requires --volume-l\n"
    assert not db_path.exists()


def test_simulate_with_harvest_threshold_and_publish_keeps_published_last(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "harvested-published.db"

    code = _run(
        [
            "simulate",
            "--days",
            "2",
            "--start",
            FIXED_START,
            "--device",
            "demo-01",
            "--seed",
            "0",
            "--db",
            str(db_path),
            "--harvest-threshold-g-per-l",
            "0.1",
            "--volume-l",
            "20",
            "--publish",
        ]
    )

    assert code == 0
    output = capsys.readouterr().out
    assert "; recorded 1 harvest event; stored 196 in" in output
    assert output.rstrip().endswith("; device published")
    with ReadingStore(db_path) as store:
        assert store.get_sharing_tier("demo-01") == "public"
        assert store.count_harvests() == 1


def test_simulate_harvest_threshold_without_destination_reports_events(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = _run(
        [
            "simulate",
            "--days",
            "2",
            "--start",
            FIXED_START,
            "--seed",
            "0",
            "--harvest-threshold-g-per-l",
            "0.1",
            "--volume-l",
            "20",
        ]
    )

    assert code == 0
    output = capsys.readouterr().out
    assert "recorded 1 harvest event" in output
    assert "nothing was stored" in output


def test_publish_unpublish_withdraw_round_trip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def _no_prompt(prompt: str = "") -> str:
        raise AssertionError("--yes must not ask for confirmation")

    monkeypatch.setattr("builtins.input", _no_prompt)
    db_path = tmp_path / "round-trip.db"
    code = _run(
        [
            "simulate",
            "--days",
            "1",
            "--start",
            FIXED_START,
            "--device",
            "demo-01",
            "--db",
            str(db_path),
        ]
    )
    assert code == 0
    capsys.readouterr()

    assert _run(["publish", "demo-01", "--db", str(db_path)]) == 0
    captured = capsys.readouterr()
    assert captured.out == (
        "device 'demo-01': published; its readings can appear in public exports\n"
    )
    assert captured.err == ""
    with ReadingStore(db_path) as store:
        assert store.get_sharing_tier("demo-01") == "public"
        consents = store.consents(device_id="demo-01")
        assert [consent.sharing_tier for consent in consents] == ["public"]
        assert consents[0].changed_by == "owner"

    assert _run(["unpublish", "demo-01", "--db", str(db_path)]) == 0
    captured = capsys.readouterr()
    assert captured.out == "device 'demo-01': unpublished; excluded from public exports\n"
    assert captured.err == ""
    with ReadingStore(db_path) as store:
        assert store.get_sharing_tier("demo-01") == "private"
        consents = store.consents(device_id="demo-01")
        assert [consent.sharing_tier for consent in consents] == ["public", "private"]

    assert _run(["withdraw", "demo-01", "--db", str(db_path), "--yes"]) == 0
    captured = capsys.readouterr()
    assert captured.out == (
        "device 'demo-01': withdrew 100 readings, 0 harvests, "
        "and its sharing and consent records\n"
    )
    assert captured.err == ""
    with ReadingStore(db_path) as store:
        assert store.count() == 0
        assert store.consents() == []
    with sqlite3.connect(db_path) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM devices WHERE device_id = ?", ("demo-01",)
        ).fetchone()[0] == 0


def test_withdraw_deletes_device_harvests_with_readings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "withdraw-harvests.db"
    _seed_one_day(db_path)
    for device, timestamp in (
        ("demo-01", FIXED_START),
        ("demo-02", "2024-01-02T00:00:00Z"),
    ):
        assert (
            _run(
                [
                    "harvest",
                    "add",
                    "--device",
                    device,
                    "--wet-mass-g",
                    "10",
                    "--method",
                    "settling",
                    "--timestamp",
                    timestamp,
                    "--db",
                    str(db_path),
                ]
            )
            == 0
        )
    capsys.readouterr()

    assert _run(["withdraw", "demo-01", "--db", str(db_path), "--yes"]) == 0

    captured = capsys.readouterr()
    assert captured.out == (
        "device 'demo-01': withdrew 100 readings, 1 harvest, "
        "and its sharing and consent records\n"
    )
    assert captured.err == ""
    with ReadingStore(db_path) as store:
        assert store.count() == 0
        assert store.count_harvests() == 1
        assert [record.device_id for record in store.harvests()] == ["demo-02"]


@pytest.mark.parametrize("command", ["publish", "unpublish", "withdraw"])
def test_database_commands_reject_a_missing_database(
    command: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "missing.db"

    assert _run([command, "demo-01", "--db", str(db_path)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"error: database {db_path} does not exist\n"
    assert not db_path.exists()


def test_withdraw_unknown_device_deletes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "empty.db"
    with ReadingStore(db_path):
        pass

    assert _run(["withdraw", "unknown", "--db", str(db_path), "--yes"]) == 0

    captured = capsys.readouterr()
    assert captured.out == (
        "device 'unknown': withdrew 0 readings, 0 harvests, "
        "and its sharing and consent records\n"
    )
    assert captured.err == ""


@pytest.mark.parametrize("tier", ["private", "cooperative", "public"])
def test_share_sets_each_tier_and_records_one_consent(
    tier: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "tiers.db"
    with ReadingStore(db_path):
        pass

    assert _run(["share", "demo-01", "--tier", tier, "--db", str(db_path)]) == 0

    captured = capsys.readouterr()
    assert captured.out == (
        f"device 'demo-01': sharing tier {tier}; area_code not set; "
        "consent recorded by 'owner'\n"
    )
    assert captured.err == ""
    with ReadingStore(db_path) as store:
        assert store.get_sharing_tier("demo-01") == tier
        consents = store.consents(device_id="demo-01")
        assert len(consents) == 1
        assert consents[0].sharing_tier == tier
        assert consents[0].changed_by == "owner"


def test_share_records_changed_by_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "tiers.db"
    with ReadingStore(db_path):
        pass

    assert (
        _run(
            [
                "share",
                "demo-01",
                "--tier",
                "cooperative",
                "--changed-by",
                "tester",
                "--db",
                str(db_path),
            ]
        )
        == 0
    )

    captured = capsys.readouterr()
    assert captured.out == (
        "device 'demo-01': sharing tier cooperative; area_code not set; "
        "consent recorded by 'tester'\n"
    )
    assert captured.err == ""
    with ReadingStore(db_path) as store:
        consents = store.consents(device_id="demo-01")
        assert len(consents) == 1
        assert consents[0].changed_by == "tester"


def test_share_sets_tier_and_area_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "tier-area.db"
    with ReadingStore(db_path):
        pass

    assert (
        _run(
            [
                "share",
                "demo-01",
                "--tier",
                "cooperative",
                "--area-code",
                "ID-JB-01",
                "--db",
                str(db_path),
            ]
        )
        == 0
    )

    captured = capsys.readouterr()
    assert captured.out == (
        "device 'demo-01': sharing tier cooperative; area_code ID-JB-01; "
        "consent recorded by 'owner'\n"
    )
    assert captured.err == ""
    with ReadingStore(db_path) as store:
        assert store.get_sharing_tier("demo-01") == "cooperative"
        assert store.get_area_code("demo-01") == "ID-JB-01"
        assert len(store.consents(device_id="demo-01")) == 1


def test_share_area_only_keeps_tier_and_adds_no_consent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "area.db"
    with ReadingStore(db_path) as store:
        store.set_sharing_tier("demo-01", "cooperative")
    capsys.readouterr()

    assert _run(["share", "demo-01", "--area-code", "ID-JB-01", "--db", str(db_path)]) == 0

    captured = capsys.readouterr()
    assert captured.out == (
        "device 'demo-01': area_code ID-JB-01; sharing tier unchanged at "
        "'cooperative'\n"
    )
    assert captured.err == ""
    with ReadingStore(db_path) as store:
        assert store.get_sharing_tier("demo-01") == "cooperative"
        assert store.get_area_code("demo-01") == "ID-JB-01"
        assert len(store.consents(device_id="demo-01")) == 1


def test_share_empty_area_code_clears_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "clear-area.db"
    with ReadingStore(db_path) as store:
        store.set_sharing_tier("demo-01", "cooperative")
        store.set_area_code("demo-01", "ID-JB-01")
    capsys.readouterr()

    assert _run(["share", "demo-01", "--area-code", "", "--db", str(db_path)]) == 0

    captured = capsys.readouterr()
    assert captured.out == (
        "device 'demo-01': area_code not set; sharing tier unchanged at "
        "'cooperative'\n"
    )
    assert captured.err == ""
    with ReadingStore(db_path) as store:
        assert store.get_area_code("demo-01") is None
        assert store.get_sharing_tier("demo-01") == "cooperative"
        assert len(store.consents(device_id="demo-01")) == 1


def test_share_rejects_area_code_longer_than_64_characters(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "long-area.db"
    with ReadingStore(db_path) as store:
        store.set_sharing_tier("demo-01", "cooperative")
        store.set_area_code("demo-01", "ID-JB-01")
    capsys.readouterr()

    assert _run(["share", "demo-01", "--area-code", "x" * 65, "--db", str(db_path)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error:")
    with ReadingStore(db_path) as store:
        assert store.get_sharing_tier("demo-01") == "cooperative"
        assert store.get_area_code("demo-01") == "ID-JB-01"


def test_share_requires_tier_or_area_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "unused.db"

    assert _run(["share", "demo-01", "--db", str(db_path)]) == 2

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "error: supply --tier, --area-code, or both\n"
    assert not db_path.exists()


def test_share_rejects_a_missing_database(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "missing.db"

    assert _run(["share", "demo-01", "--tier", "public", "--db", str(db_path)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"error: database {db_path} does not exist\n"
    assert not db_path.exists()


def test_share_rejects_an_unknown_tier(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "unused.db"

    with pytest.raises(SystemExit) as excinfo:
        _run(["share", "demo-01", "--tier", "friends", "--db", str(db_path)])

    assert excinfo.value.code == 2
    captured = capsys.readouterr()
    assert "invalid choice" in captured.err
    assert not db_path.exists()


def test_harvest_add_then_list_round_trip(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "harvest.db"
    with ReadingStore(db_path):
        pass

    code = _run(
        [
            "harvest",
            "add",
            "--device",
            "demo-01",
            "--wet-mass-g",
            "120.5",
            "--dry-mass-g",
            "24.1",
            "--method",
            "settling",
            "--timestamp",
            FIXED_START,
            "--db",
            str(db_path),
        ]
    )

    assert code == 0
    captured = capsys.readouterr()
    assert captured.out == (
        "device 'demo-01': recorded harvest at 2024-01-01T00:00:00Z: "
        "120.5 g wet, 24.1 g dry, method 'settling', source simulated\n"
    )
    assert captured.err == ""
    with ReadingStore(db_path) as store:
        assert store.count() == 0
        assert store.count_harvests() == 1
        harvest = store.harvests()[0]
    assert harvest.timestamp == datetime(2024, 1, 1, tzinfo=UTC)
    assert harvest.device_id == "demo-01"
    assert harvest.wet_mass_g == 120.5
    assert harvest.dry_mass_g == 24.1
    assert harvest.method == "settling"
    assert harvest.source == "simulated"

    assert _run(["harvest", "list", "--db", str(db_path)]) == 0

    captured = capsys.readouterr()
    assert captured.out == (
        "1 harvest for all devices\n"
        "2024-01-01T00:00:00Z  demo-01  120.5 g wet  24.1 g dry  "
        "settling  simulated\n"
    )
    assert captured.err == ""


def test_harvest_list_filters_by_device_and_limit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "filters.db"
    with ReadingStore(db_path):
        pass
    for device, wet_mass, timestamp in (
        ("demo-01", "10", "2024-01-01T00:00:00Z"),
        ("demo-02", "20", "2024-01-02T00:00:00Z"),
        ("demo-01", "30", "2024-01-03T00:00:00Z"),
    ):
        assert (
            _run(
                [
                    "harvest",
                    "add",
                    "--device",
                    device,
                    "--wet-mass-g",
                    wet_mass,
                    "--dry-mass-g",
                    "1",
                    "--method",
                    "settling",
                    "--timestamp",
                    timestamp,
                    "--db",
                    str(db_path),
                ]
            )
            == 0
        )
    capsys.readouterr()

    assert _run(["harvest", "list", "--device", "demo-01", "--db", str(db_path)]) == 0

    captured = capsys.readouterr()
    assert captured.out == (
        "2 harvests for demo-01\n"
        "2024-01-01T00:00:00Z  demo-01  10 g wet  1 g dry  settling  simulated\n"
        "2024-01-03T00:00:00Z  demo-01  30 g wet  1 g dry  settling  simulated\n"
    )
    assert captured.err == ""

    assert _run(["harvest", "list", "--limit", "1", "--db", str(db_path)]) == 0

    captured = capsys.readouterr()
    assert captured.out == (
        "1 harvest for all devices\n"
        "2024-01-01T00:00:00Z  demo-01  10 g wet  1 g dry  settling  simulated\n"
    )
    assert captured.err == ""


def test_harvest_add_measured_without_dry_mass(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "measured.db"
    with ReadingStore(db_path):
        pass

    code = _run(
        [
            "harvest",
            "add",
            "--device",
            "demo-01",
            "--wet-mass-g",
            "80",
            "--method",
            "scooping",
            "--source",
            "measured",
            "--timestamp",
            FIXED_START,
            "--db",
            str(db_path),
        ]
    )

    assert code == 0
    captured = capsys.readouterr()
    assert captured.out == (
        "device 'demo-01': recorded harvest at 2024-01-01T00:00:00Z: "
        "80 g wet, dry not recorded, method 'scooping', source measured\n"
    )
    assert captured.err == ""
    with ReadingStore(db_path) as store:
        harvest = store.harvests()[0]
    assert harvest.dry_mass_g is None
    assert harvest.source == "measured"


def test_harvest_add_rejects_dry_mass_above_wet(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "invalid-dry.db"
    with ReadingStore(db_path):
        pass

    code = _run(
        [
            "harvest",
            "add",
            "--device",
            "demo-01",
            "--wet-mass-g",
            "10",
            "--dry-mass-g",
            "20",
            "--method",
            "settling",
            "--timestamp",
            FIXED_START,
            "--db",
            str(db_path),
        ]
    )

    assert code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "error: dry_mass_g must not exceed wet_mass_g, got 20.0 > 10.0\n"
    )
    with ReadingStore(db_path) as store:
        assert store.count_harvests() == 0


@pytest.mark.parametrize(
    ("mass_args", "message"),
    [
        (["--wet-mass-g", "0"], "wet_mass_g: Input should be greater than 0"),
        (["--wet-mass-g", "-5"], "wet_mass_g: Input should be greater than 0"),
        (
            ["--wet-mass-g", "10", "--dry-mass-g", "0"],
            "dry_mass_g: Input should be greater than 0",
        ),
    ],
)
def test_harvest_add_rejects_nonpositive_mass(
    mass_args: list[str],
    message: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "invalid-mass.db"
    with ReadingStore(db_path):
        pass

    code = _run(
        [
            "harvest",
            "add",
            "--device",
            "demo-01",
            *mass_args,
            "--method",
            "settling",
            "--timestamp",
            FIXED_START,
            "--db",
            str(db_path),
        ]
    )

    assert code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"error: {message}\n"
    with ReadingStore(db_path) as store:
        assert store.count_harvests() == 0


def test_harvest_add_rejects_bad_timestamp(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "invalid-timestamp.db"
    with ReadingStore(db_path):
        pass

    code = _run(
        [
            "harvest",
            "add",
            "--device",
            "demo-01",
            "--wet-mass-g",
            "10",
            "--method",
            "settling",
            "--timestamp",
            "yesterday",
            "--db",
            str(db_path),
        ]
    )

    assert code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "error: timestamp must be ISO 8601, got 'yesterday'\n"
    with ReadingStore(db_path) as store:
        assert store.count_harvests() == 0


def test_harvest_add_rejects_missing_database(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "missing-harvest.db"

    code = _run(
        [
            "harvest",
            "add",
            "--device",
            "demo-01",
            "--wet-mass-g",
            "10",
            "--method",
            "settling",
            "--timestamp",
            FIXED_START,
            "--db",
            str(db_path),
        ]
    )

    assert code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"error: database {db_path} does not exist\n"
    assert not db_path.exists()


def _seed_one_day(db_path: Path) -> None:
    code = _run(
        [
            "simulate",
            "--days",
            "1",
            "--start",
            FIXED_START,
            "--device",
            "demo-01",
            "--db",
            str(db_path),
        ]
    )
    assert code == 0


def test_withdraw_prompts_and_proceeds_on_yes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "confirm.db"
    _seed_one_day(db_path)
    capsys.readouterr()
    prompts: list[str] = []

    def _answer_yes(prompt: str = "") -> str:
        prompts.append(prompt)
        return "yes"

    monkeypatch.setattr("builtins.input", _answer_yes)

    assert _run(["withdraw", "demo-01", "--db", str(db_path)]) == 0

    captured = capsys.readouterr()
    assert captured.out == (
        "device 'demo-01': withdrew 100 readings, 0 harvests, "
        "and its sharing and consent records\n"
    )
    assert captured.err == ""
    assert len(prompts) == 1
    assert prompts == [
        (
            "device 'demo-01': delete all readings, harvests, sharing "
            "setting, and consent records? This cannot be undone. [y/N] "
        )
    ]
    with ReadingStore(db_path) as store:
        assert store.count() == 0


def test_withdraw_prompts_and_cancels_on_no(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "cancel.db"
    _seed_one_day(db_path)
    capsys.readouterr()
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")

    assert _run(["withdraw", "demo-01", "--db", str(db_path)]) == 0

    captured = capsys.readouterr()
    assert captured.out == "device 'demo-01': cancelled; nothing was deleted\n"
    assert captured.err == ""
    with ReadingStore(db_path) as store:
        assert store.count() == 100


def test_withdraw_without_stdin_answer_deletes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "eof.db"
    _seed_one_day(db_path)
    capsys.readouterr()

    def _raise_eof(prompt: str = "") -> str:
        raise EOFError

    monkeypatch.setattr("builtins.input", _raise_eof)

    assert _run(["withdraw", "demo-01", "--db", str(db_path)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "error: no answer on stdin; nothing was deleted "
        "(use --yes for non-interactive runs)\n"
    )
    with ReadingStore(db_path) as store:
        assert store.count() == 100
