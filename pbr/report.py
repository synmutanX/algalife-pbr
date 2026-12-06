"""PNG time-series reports, one figure per device.

Each figure stacks five panels: optical density (OD750), temperature, pH,
light (PAR), and the cumulative CO2 estimate. Under the title every figure
carries a banner saying where its data came from (**SIMULATED DATA — not
measured** for simulated runs, **MIXED DATA** when a device has both kinds of
reading), and every figure repeats in its footer that the CO2 number comes
from a placeholder calibration and is not a certified carbon credit.

All aggregation comes from :func:`pbr.series.device_series`, the same function
the dashboard uses, so the two views cannot drift apart.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # non-interactive backend: no windows, works on a server

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.axes import Axes

from .schema import MEASURED, SIMULATED, ReadingRecord, parse_timestamp
from .series import DeviceSeries, SeriesPoint, device_series, devices
from .storage import ReadingStore

MIXED = "mixed"

#: Footnote carried by every figure.
FOOTNOTE = (
    "CO2 is an estimate from a placeholder OD→biomass calibration; "
    "not a certified carbon credit."
)

#: ``source -> banner text``; a mixed device is never labelled as measured.
_PROVENANCE = {
    SIMULATED: "SIMULATED DATA — not measured",
    MIXED: "MIXED DATA — simulated and measured; treat as simulated",
    MEASURED: "Measured data",
}

#: ``(quantity, panel title, y-axis unit)`` for the four measured panels.
_PANELS: tuple[tuple[str, str, str], ...] = (
    ("optical_density", "Optical density (OD750)", "OD750"),
    ("temperature", "Temperature", "°C"),
    ("ph", "pH", "pH"),
    ("light", "Light (PAR)", "µmol m⁻² s⁻¹"),
)

_PANEL_COLOUR = "#1f5fa8"
_CO2_COLOUR = "#2e8b57"
_GRID_COLOUR = "#dddddd"

#: ``source -> (edge/ink colour, fill colour)`` for the provenance banner.
_BANNERS: dict[str, tuple[str, str]] = {
    SIMULATED: ("#b3261e", "#fdecea"),
    MIXED: ("#8a5300", "#fff3e0"),
    MEASURED: ("#1e6b3a", "#eaf5ee"),
}

_UNSAFE_FILENAME = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass(frozen=True)
class _WindowedStore:
    """Read-only view of a store limited to readings at or after ``start``.

    ``device_series`` only knows how to query a store, so the ``--days`` window
    is applied here instead of re-implementing its aggregation.
    """

    store: ReadingStore
    start: datetime

    def query(
        self,
        *,
        device_id: str | None = None,
        quantity: str | None = None,
        start: datetime | str | None = None,
        end: datetime | str | None = None,
        limit: int | None = None,
    ) -> list[ReadingRecord]:
        """Return readings from the store, never earlier than the window."""
        cutoff = self.start
        if start is not None:
            requested = parse_timestamp(start)
            cutoff = max(cutoff, requested)
        return self.store.query(
            device_id=device_id,
            quantity=quantity,
            start=cutoff,
            end=end,
            limit=limit,
        )


def _provenance_text(series: DeviceSeries) -> str:
    """Banner text stating where the readings in ``series`` came from."""
    return _PROVENANCE[series.source]


def _title_text(series: DeviceSeries) -> str:
    """Figure title: the device, the number of readings, and the period."""
    period = _period(series)
    readings = f"{series.readings} readings"
    if period is None:
        return f"Device {series.device_id} — {readings}, no charted quantities"
    first, last = period
    return (
        f"Device {series.device_id} — {readings}, "
        f"{first:%Y-%m-%d %H:%M} to {last:%Y-%m-%d %H:%M} UTC"
    )


def _period(series: DeviceSeries) -> tuple[datetime, datetime] | None:
    timestamps = [point.timestamp for points in series.series.values() for point in points]
    if not timestamps:
        return None
    return min(timestamps), max(timestamps)


def _positive_days(days: float | None) -> float | None:
    if days is None:
        return None
    try:
        value = float(days)
    except (TypeError, ValueError):
        raise ValueError(f"days must be a number, got {days!r}") from None
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"days must be a positive number, got {days!r}")
    return value


def _select_devices(
    known: Sequence[str], device_id: str | Iterable[str] | None
) -> tuple[str, ...]:
    """Pick the devices to report, rejecting names the store does not know."""
    if device_id is None:
        return tuple(known)
    requested = [device_id] if isinstance(device_id, str) else list(device_id)
    if not requested:
        raise ValueError("device_id must name at least one device")
    unknown = [name for name in requested if name not in known]
    if unknown:
        available = ", ".join(known) if known else "none"
        names = ", ".join(repr(name) for name in unknown)
        raise ValueError(f"unknown device {names}; available devices: {available}")
    return tuple(dict.fromkeys(requested))


def _slug(device_id: str) -> str:
    """Turn a device id into a safe file name stem."""
    slug = _UNSAFE_FILENAME.sub("_", device_id).strip("._-")
    return slug or "device"


def _unique_stem(stem: str, used: set[str]) -> str:
    """Return ``stem``, suffixed if two device ids sanitise the same way."""
    candidate = stem
    suffix = 2
    while candidate in used:
        candidate = f"{stem}-{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def _plot_quantity(axis: Axes, points: Sequence[SeriesPoint], quantity: str) -> None:
    if not points:
        axis.text(
            0.5,
            0.5,
            f"no {quantity} readings",
            transform=axis.transAxes,
            ha="center",
            va="center",
            fontsize=10,
            style="italic",
            color="#666666",
        )
        axis.set_yticks([])
        return
    timestamps = [point.timestamp for point in points]
    marker = "o" if len(points) == 1 else None
    axis.plot(
        timestamps,
        [point.value for point in points],
        color=_PANEL_COLOUR,
        linewidth=1.3,
        marker=marker,
        markersize=3.0,
    )
    axis.margins(x=0.01, y=0.12)


def _plot_co2(axis: Axes, series: DeviceSeries) -> None:
    estimate = series.co2
    if estimate is None or not series.co2_cumulative:
        axis.text(
            0.5,
            0.5,
            "n/a — needs at least 2 optical density readings",
            transform=axis.transAxes,
            ha="center",
            va="center",
            fontsize=10,
            style="italic",
            color="#666666",
        )
        axis.set_yticks([])
        return
    points = series.co2_cumulative
    marker = "o" if len(points) == 1 else None
    axis.plot(
        [point.timestamp for point in points],
        [point.value for point in points],
        color=_CO2_COLOUR,
        linewidth=1.3,
        marker=marker,
        markersize=3.0,
    )
    axis.margins(x=0.01, y=0.15)
    fixed = estimate.co2_fixed_g_per_l
    note = (
        f"whole series: {fixed.low:.2f}–{fixed.high:.2f} g/L "
        f"(central {series.co2_range_label})"
    )
    if estimate.biomass_decreased:
        note += "\nnet biomass decreased: fixation counted as zero"
    axis.text(
        0.99,
        0.05,
        note,
        transform=axis.transAxes,
        ha="right",
        va="bottom",
        fontsize=8,
        bbox={"boxstyle": "round,pad=0.3", "facecolor": "#f4f4f4", "edgecolor": "#bbbbbb"},
    )


def _style_panel(axis: Axes, title: str, unit: str) -> None:
    axis.set_title(title, loc="left", fontsize=10, fontweight="bold")
    axis.set_ylabel(unit, fontsize=9)
    axis.grid(True, color=_GRID_COLOUR, linewidth=0.7)
    axis.tick_params(labelsize=8)
    for spine in ("top", "right"):
        axis.spines[spine].set_visible(False)


def _render(series: DeviceSeries, destination: Path) -> None:
    """Draw one five-panel figure and save it as a PNG."""
    figure, axes = plt.subplots(len(_PANELS) + 1, 1, figsize=(10.0, 12.0), sharex=True)
    try:
        for axis, (quantity, title, unit) in zip(axes, _PANELS):
            _style_panel(axis, title, unit)
            _plot_quantity(axis, series.series.get(quantity, ()), quantity)

        co2_axis = axes[-1]
        _style_panel(co2_axis, "CO2 fixed (cumulative central estimate)", "g/L")
        _plot_co2(co2_axis, series)

        locator = mdates.AutoDateLocator(minticks=4, maxticks=8)
        co2_axis.xaxis.set_major_locator(locator)
        co2_axis.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))

        figure.suptitle(_title_text(series), fontsize=13, y=0.975)
        ink, fill = _BANNERS[series.source]
        figure.text(
            0.5,
            0.937,
            _provenance_text(series),
            ha="center",
            va="center",
            fontsize=11,
            fontweight="bold",
            color=ink,
            bbox={
                "boxstyle": "round,pad=0.45",
                "facecolor": fill,
                "edgecolor": ink,
                "linewidth": 1.4,
            },
        )
        figure.text(
            0.5,
            0.012,
            FOOTNOTE,
            ha="center",
            va="bottom",
            fontsize=7.5,
            style="italic",
            color="#444444",
        )
        figure.subplots_adjust(left=0.08, right=0.985, top=0.90, bottom=0.075, hspace=0.32)
        destination.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(
            destination,
            format="png",
            dpi=120,
            metadata={"Software": "pbr report"},
        )
    finally:
        plt.close(figure)


def write_report(
    db_path: str | Path,
    out_dir: str | Path,
    *,
    days: float | None = None,
    device_id: str | Iterable[str] | None = None,
) -> list[Path]:
    """Write one PNG time-series report per device; return the paths written.

    Args:
        db_path: SQLite database of readings, as written by ``pbr simulate``.
        out_dir: directory for the PNGs; created if missing.
        days: only report the last ``days`` days of each device's readings.
        device_id: one device id, an iterable of them, or ``None`` for all.

    Raises:
        FileNotFoundError: if ``db_path`` does not exist.
        ValueError: for a non-positive ``days``, no readings, or an unknown device.
        sqlite3.Error: if ``db_path`` is not a readable readings database.
    """
    path = Path(db_path)
    if str(path) != ":memory:" and not path.exists():
        raise FileNotFoundError(f"database {str(db_path)!r} does not exist")
    window = _positive_days(days)
    out = Path(out_dir)

    written: list[Path] = []
    with ReadingStore(db_path) as store:
        known = devices(store)
        if not known:
            raise ValueError(f"no readings found in {str(db_path)!r}")
        selected = _select_devices(known, device_id)
        summaries = {summary.device_id: summary for summary in store.devices()}
        used: set[str] = set()
        out.mkdir(parents=True, exist_ok=True)
        for name in selected:
            source = store
            if window is not None:
                cutoff = summaries[name].last_timestamp - timedelta(days=window)
                source = _WindowedStore(store, cutoff)
            series = device_series(source, name)
            destination = out / f"{_unique_stem(_slug(name), used)}-timeseries.png"
            _render(series, destination)
            written.append(destination)
    return written


__all__ = ["FOOTNOTE", "write_report"]
