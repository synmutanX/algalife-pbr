"""Tests for the PNG time-series report and its ``report`` subcommand."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from matplotlib.figure import Figure

import pbr.__main__ as cli
from pbr.model import PRESETS, growth
from pbr.report import FOOTNOTE, _provenance_text, _slug, write_report
from pbr.schema import ReadingRecord
from pbr.sensors import simulated_sensors
from pbr.series import device_series
from pbr.storage import ReadingStore

UTC = timezone.utc
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
DEVICE = "demo-01"


def _records(
    *, device_id: str = DEVICE, days: float = 2.0, seed: int = 0
) -> list[ReadingRecord]:
    """Simulated readings for one device, as ``pbr simulate`` would store them.

    Tests may relabel these synthetic records to exercise measured or mixed
    provenance; no real measurements exist.
    """
    simulation = growth.simulate(PRESETS["spirulina"], days=days, seed=seed)
    records = [
        ReadingRecord(
            timestamp=reading.timestamp,
            device_id=device_id,
            quantity=reading.quantity,
            value=reading.value,
            unit=reading.unit,
            source=reading.source,
            calibration_id=None,
            firmware_version="sim-test",
        )
        for sensor in simulated_sensors(simulation)
        for reading in sensor.readings()
    ]
    records.sort(key=lambda record: (record.timestamp, record.quantity))
    return records


def _seed_db(path: Path, records: list[ReadingRecord]) -> Path:
    with ReadingStore(path) as store:
        store.insert_many(records)
    return path


@dataclass
class DrawnFigure:
    """What one saved figure said, captured without reading the PNG back."""

    title: str = ""
    texts: list[str] = field(default_factory=list)
    panel_texts: list[str] = field(default_factory=list)

    @property
    def readings(self) -> int:
        match = re.search(r"(\d+) readings", self.title)
        assert match is not None, self.title
        return int(match.group(1))


@pytest.fixture
def drawn(monkeypatch: pytest.MonkeyPatch) -> list[DrawnFigure]:
    """Capture the title and on-figure texts of every figure ``write_report`` saves."""
    figures: list[DrawnFigure] = []
    original = Figure.savefig

    def spy(self: Figure, *args: object, **kwargs: object) -> None:
        figures.append(
            DrawnFigure(
                title=self._suptitle.get_text() if self._suptitle is not None else "",
                texts=[text.get_text() for text in self.texts],
                panel_texts=[text.get_text() for axis in self.axes for text in axis.texts],
            )
        )
        original(self, *args, **kwargs)

    monkeypatch.setattr(Figure, "savefig", spy)
    return figures


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return _seed_db(tmp_path / "readings.db", _records())


def test_writes_one_png_per_device(tmp_path: Path, db_path: Path) -> None:
    out_dir = tmp_path / "img"

    paths = write_report(db_path, out_dir)

    assert paths == [out_dir / "demo-01-timeseries.png"]
    png = paths[0].read_bytes()
    assert png.startswith(PNG_MAGIC)
    assert len(png) > 0


def test_title_states_device_period_and_readings(
    db_path: Path, tmp_path: Path, drawn: list[DrawnFigure]
) -> None:
    write_report(db_path, tmp_path / "img")

    assert len(drawn) == 1
    title = drawn[0].title
    assert DEVICE in title
    assert drawn[0].readings == len(_records())
    assert "2024-01-01 00:00" in title
    assert "2024-01-03 00:00 UTC" in title


def test_simulated_figure_banner_and_footnote(
    db_path: Path, tmp_path: Path, drawn: list[DrawnFigure]
) -> None:
    write_report(db_path, tmp_path / "img")

    texts = drawn[0].texts
    assert "SIMULATED DATA — not measured" in texts
    assert FOOTNOTE in texts
    assert "placeholder" in FOOTNOTE
    assert "not a certified carbon credit" in FOOTNOTE


def test_provenance_text_labels_each_source(db_path: Path) -> None:
    with ReadingStore(db_path) as store:
        simulated = device_series(store, DEVICE)

    assert simulated.source == "simulated"
    assert _provenance_text(simulated) == "SIMULATED DATA — not measured"


def test_measured_only_device_has_no_simulated_banner(
    tmp_path: Path, drawn: list[DrawnFigure]
) -> None:
    db_path = _seed_db(
        tmp_path / "measured.db",
        [
            record.model_copy(update={"source": "measured", "calibration_id": "cal-1"})
            for record in _records(days=1.0)
        ],
    )

    write_report(db_path, tmp_path / "img")

    with ReadingStore(db_path) as store:
        series = device_series(store, DEVICE)
    assert series.source == "measured"
    assert _provenance_text(series) == "Measured data"
    assert "Measured data" in drawn[0].texts
    assert all("SIMULATED" not in text for text in drawn[0].texts)


def test_mixed_device_is_labelled_mixed(
    tmp_path: Path, drawn: list[DrawnFigure]
) -> None:
    records = _records(days=1.0)
    records[0] = records[0].model_copy(
        update={"source": "measured", "calibration_id": "cal-1"}
    )
    db_path = _seed_db(tmp_path / "mixed.db", records)

    write_report(db_path, tmp_path / "img")

    with ReadingStore(db_path) as store:
        series = device_series(store, DEVICE)
    assert series.source == "mixed"
    assert _provenance_text(series).startswith("MIXED DATA")
    banners = [text for text in drawn[0].texts if "DATA" in text]
    assert len(banners) == 1
    assert banners[0].startswith("MIXED DATA")
    assert "SIMULATED DATA" not in banners[0]


def test_missing_quantities_render_labelled_empty_panels(
    tmp_path: Path, drawn: list[DrawnFigure]
) -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    records = [
        ReadingRecord(
            timestamp=start + timedelta(hours=hour),
            device_id="ph-only",
            quantity="ph",
            value=9.0 + 0.01 * hour,
            unit="pH",
            source="simulated",
            calibration_id=None,
            firmware_version="sim-test",
        )
        for hour in range(3)
    ]
    db_path = _seed_db(tmp_path / "ph-only.db", records)

    paths = write_report(db_path, tmp_path / "img")

    assert paths[0].read_bytes().startswith(PNG_MAGIC)
    notes = " | ".join(drawn[0].panel_texts)
    assert "no optical_density readings" in notes
    assert "no temperature readings" in notes
    assert "no light readings" in notes
    assert "n/a" in notes


def test_od_only_device_still_gets_co2_estimate(
    tmp_path: Path, drawn: list[DrawnFigure]
) -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    records = [
        ReadingRecord(
            timestamp=start + timedelta(hours=hour),
            device_id="od-only",
            quantity="optical_density",
            value=0.1 + 0.02 * hour,
            unit="OD750",
            source="simulated",
            calibration_id=None,
            firmware_version="sim-test",
        )
        for hour in range(4)
    ]
    db_path = _seed_db(tmp_path / "od-only.db", records)

    write_report(db_path, tmp_path / "img")

    with ReadingStore(db_path) as store:
        series = device_series(store, "od-only")
    assert series.series.keys() == {"optical_density"}
    assert series.co2 is not None
    notes = " | ".join(drawn[0].panel_texts)
    assert "whole series:" in notes
    assert "central" in notes


def test_single_od_reading_has_no_co2_estimate(
    tmp_path: Path, drawn: list[DrawnFigure]
) -> None:
    db_path = _seed_db(
        tmp_path / "thin.db",
        [
            ReadingRecord(
                timestamp=datetime(2026, 1, 1, tzinfo=UTC),
                device_id="thin",
                quantity="optical_density",
                value=0.12,
                unit="OD750",
                source="simulated",
                calibration_id=None,
                firmware_version="sim-test",
            )
        ],
    )

    paths = write_report(db_path, tmp_path / "img")

    assert paths[0].exists()
    with ReadingStore(db_path) as store:
        series = device_series(store, "thin")
    assert series.co2 is None
    assert series.co2_range_label == "n/a"
    assert any("n/a" in text for text in drawn[0].panel_texts)


def test_days_window_drops_older_readings(
    tmp_path: Path, drawn: list[DrawnFigure]
) -> None:
    db_path = _seed_db(tmp_path / "window.db", _records(days=4.0))

    write_report(db_path, tmp_path / "img")
    full_readings = drawn[-1].readings
    full_title = drawn[-1].title

    write_report(db_path, tmp_path / "img", days=1.5)
    windowed = drawn[-1]

    assert windowed.readings < full_readings
    assert windowed.title != full_title
    assert "2024-01-03 12:00" in windowed.title
    assert "2024-01-05 00:00 UTC" in windowed.title


def test_unknown_device_raises(db_path: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unknown device"):
        write_report(db_path, tmp_path / "img", device_id="nope")


def test_selected_devices_and_sanitised_names(tmp_path: Path) -> None:
    records = _records(days=1.0) + _records(days=1.0, device_id="roof unit/2")
    db_path = _seed_db(tmp_path / "two.db", records)

    paths = write_report(db_path, tmp_path / "img", device_id=["roof unit/2"])

    assert [path.name for path in paths] == ["roof_unit_2-timeseries.png"]
    assert paths[0].read_bytes().startswith(PNG_MAGIC)


def test_slug_never_escapes_the_output_directory() -> None:
    assert "/" not in _slug("a/b")
    assert _slug("...") == "device"
    assert _slug("demo-01") == "demo-01"


def test_missing_database_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        write_report(tmp_path / "absent.db", tmp_path / "img")


def test_non_positive_days_raises(db_path: Path) -> None:
    with pytest.raises(ValueError, match="positive"):
        write_report(db_path, Path("unused"), days=0)


def test_cli_report_writes_and_prints_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = _seed_db(tmp_path / "readings.db", _records(days=1.0))
    out_dir = tmp_path / "img"

    code = cli.main(["report", "--db", str(db_path), "--out", str(out_dir)])

    captured = capsys.readouterr()
    assert code == 0
    assert captured.err == ""
    assert captured.out.strip().splitlines() == [str(out_dir / "demo-01-timeseries.png")]
    assert (out_dir / "demo-01-timeseries.png").read_bytes().startswith(PNG_MAGIC)


def test_cli_report_days_and_device_options(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = _seed_db(tmp_path / "readings.db", _records(days=2.0))
    out_dir = tmp_path / "img"

    code = cli.main(
        [
            "report",
            "--db",
            str(db_path),
            "--out",
            str(out_dir),
            "--device",
            DEVICE,
            "--days",
            "1",
        ]
    )

    assert code == 0
    assert capsys.readouterr().out.strip() == str(out_dir / "demo-01-timeseries.png")


def test_cli_report_missing_database_returns_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    absent = tmp_path / "absent.db"

    code = cli.main(["report", "--db", str(absent), "--out", str(tmp_path / "img")])

    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == ""
    assert captured.err.startswith("error: ")
    assert "absent.db" in captured.err


def test_cli_report_unknown_device_returns_one(
    tmp_path: Path, db_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main(
        [
            "report",
            "--db",
            str(db_path),
            "--out",
            str(tmp_path / "img"),
            "--device",
            "no-such-device",
        ]
    )

    captured = capsys.readouterr()
    assert code == 1
    assert captured.err.startswith("error: ")
    assert "no-such-device" in captured.err


def test_cli_report_unreadable_database_returns_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    garbage = tmp_path / "garbage.db"
    garbage.write_bytes(b"not a sqlite database at all" * 100)

    code = cli.main(["report", "--db", str(garbage), "--out", str(tmp_path / "img")])

    captured = capsys.readouterr()
    assert code == 1
    assert captured.err.startswith("error: ")


def test_cli_report_without_readings_returns_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = tmp_path / "empty.db"
    ReadingStore(empty).close()

    code = cli.main(["report", "--db", str(empty), "--out", str(tmp_path / "img")])

    captured = capsys.readouterr()
    assert code == 1
    assert captured.err.startswith("error: ")
    assert "no readings" in captured.err
