"""Tests for the ``python -m pbr`` command line: simulate, serve, and forecast."""

from __future__ import annotations

import json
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
    common = ["simulate", "--days", "1", "--seed", "42"]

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
    assert _run(["simulate", "--days", "1"]) == 0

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
        code = _run(["simulate", "--days", "1", "--seed", "5", "--post", url])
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


def test_simulate_db_and_post_are_mutually_exclusive(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "unused.db"

    with pytest.raises(SystemExit) as excinfo:
        _run(
            [
                "simulate",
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