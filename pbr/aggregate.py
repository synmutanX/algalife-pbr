"""Area harvest aggregates with minimum group size suppression.

Harvests are grouped by the harvesting device's coarse ``area_code`` and by a
UTC calendar period. Only devices that opted into sharing (``cooperative`` or
``public``) are included. A group is returned only when it contains at least
``min_devices`` distinct devices; smaller groups are omitted entirely and
counted, so the result never reveals one device's harvests.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .schema import parse_timestamp
from .storage import ReadingStore, _area_code_value

PERIODS: tuple[str, ...] = ("week", "month")
DEFAULT_MIN_DEVICES = 5


@dataclass(frozen=True)
class PeriodWindow:
    """The UTC half-open interval and label for one calendar period."""

    key: str
    start: datetime
    end: datetime


def _check_period(period: str) -> None:
    if period not in PERIODS:
        raise ValueError(f"period must be one of {', '.join(PERIODS)}, got {period!r}")


def period_window(timestamp: datetime | str, period: str) -> PeriodWindow:
    """Return the UTC week or month containing ``timestamp``.

    Weeks start on Monday and are labelled with the ISO 8601 week-year, so
    2025-12-29 belongs to ``2026-W01``. Months are calendar months in UTC.
    """
    _check_period(period)
    moment = parse_timestamp(timestamp)
    if period == "week":
        iso = moment.isocalendar()
        start = (moment - timedelta(days=moment.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        return PeriodWindow(
            key=f"{iso.year:04d}-W{iso.week:02d}",
            start=start,
            end=start + timedelta(days=7),
        )
    start = moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return PeriodWindow(
        key=f"{start.year:04d}-{start.month:02d}",
        start=start,
        end=end,
    )


@dataclass(frozen=True)
class AreaAggregate:
    """Suppression-safe totals for one area and one period."""

    area_code: str
    period_key: str
    devices: int
    harvests: int
    wet_mass_g: float
    dry_mass_g: float | None
    dry_mass_recorded: int
    harvests_simulated: int
    harvests_measured: int

    def to_payload(self) -> dict[str, object]:
        """Return the JSON-ready group; it never contains a device identity."""
        return {
            "area_code": self.area_code,
            "period": self.period_key,
            "devices": self.devices,
            "harvests": self.harvests,
            "wet_mass_g": self.wet_mass_g,
            "dry_mass_g": self.dry_mass_g,
            "dry_mass_recorded": self.dry_mass_recorded,
            "harvests_simulated": self.harvests_simulated,
            "harvests_measured": self.harvests_measured,
        }


@dataclass(frozen=True)
class AggregateReport:
    """Area-period aggregates after minimum group size suppression."""

    area_code: str | None
    period: str
    min_devices: int
    groups: tuple[AreaAggregate, ...]
    suppressed_groups: int

    def to_payload(self) -> dict[str, object]:
        """Return the JSON-ready report; it never contains a device identity."""
        return {
            "area_code": self.area_code,
            "period": self.period,
            "min_devices": self.min_devices,
            "groups": [group.to_payload() for group in self.groups],
            "suppressed_groups": self.suppressed_groups,
        }


@dataclass
class _Group:
    area_code: str
    period_key: str
    devices: set[str]
    harvests: int = 0
    wet_mass_g: float = 0.0
    dry_mass_g: float = 0.0
    dry_mass_recorded: int = 0
    harvests_simulated: int = 0
    harvests_measured: int = 0


def aggregate_harvests(
    store: ReadingStore,
    *,
    area_code: str | None = None,
    period: str,
    min_devices: int = DEFAULT_MIN_DEVICES,
) -> AggregateReport:
    """Aggregate shared harvests by area and period, suppressing small groups.

    Only cooperative and public devices with an area code contribute. Groups
    with fewer than ``min_devices`` distinct devices are omitted and counted
    in ``suppressed_groups``; their totals are never returned.
    """
    _check_period(period)
    if (
        isinstance(min_devices, bool)
        or not isinstance(min_devices, int)
        or min_devices < 2
    ):
        raise ValueError(f"min_devices must be an integer >= 2, got {min_devices!r}")
    cleaned_area: str | None = None
    if area_code is not None:
        cleaned_area = _area_code_value(area_code)
        if cleaned_area is None:
            raise ValueError("area_code must be a non-empty string")

    grouped: dict[tuple[str, str], _Group] = {}
    for shared in store.shared_harvests(area_code=cleaned_area):
        window = period_window(shared.harvest.timestamp, period)
        key = (shared.area_code, window.key)
        group = grouped.get(key)
        if group is None:
            group = _Group(
                area_code=shared.area_code,
                period_key=window.key,
                devices=set(),
            )
            grouped[key] = group
        group.devices.add(shared.harvest.device_id)
        group.harvests += 1
        group.wet_mass_g += shared.harvest.wet_mass_g
        if shared.harvest.dry_mass_g is not None:
            group.dry_mass_g += shared.harvest.dry_mass_g
            group.dry_mass_recorded += 1
        if shared.harvest.is_simulated:
            group.harvests_simulated += 1
        else:
            group.harvests_measured += 1

    groups: list[AreaAggregate] = []
    suppressed_groups = 0
    for group in grouped.values():
        if len(group.devices) < min_devices:
            suppressed_groups += 1
            continue
        groups.append(
            AreaAggregate(
                area_code=group.area_code,
                period_key=group.period_key,
                devices=len(group.devices),
                harvests=group.harvests,
                wet_mass_g=group.wet_mass_g,
                dry_mass_g=group.dry_mass_g if group.dry_mass_recorded else None,
                dry_mass_recorded=group.dry_mass_recorded,
                harvests_simulated=group.harvests_simulated,
                harvests_measured=group.harvests_measured,
            )
        )
    groups.sort(key=lambda group: (group.area_code, group.period_key))
    return AggregateReport(
        area_code=cleaned_area,
        period=period,
        min_devices=min_devices,
        groups=tuple(groups),
        suppressed_groups=suppressed_groups,
    )


def _counted(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def _format_group(group: AreaAggregate) -> str:
    parts = [
        _counted(group.devices, "device"),
        _counted(group.harvests, "harvest"),
        f"{group.wet_mass_g:g} g wet",
    ]
    if group.dry_mass_g is None:
        parts.append("no dry mass recorded")
    else:
        parts.append(f"{group.dry_mass_g:g} g dry ({group.dry_mass_recorded} recorded)")
    return (
        f"{group.period_key}: {', '.join(parts)}; "
        f"{group.harvests_simulated} simulated, {group.harvests_measured} measured"
    )


def format_aggregate_report(report: AggregateReport) -> str:
    """Render a report as the stable human-readable text used by the CLI."""
    if report.area_code is None:
        lines = [
            f"all areas, period {report.period}, minimum {report.min_devices} devices"
        ]
    else:
        lines = [
            (
                f"area '{report.area_code}', period {report.period}, "
                f"minimum {report.min_devices} devices"
            )
        ]
    if report.groups:
        for group in report.groups:
            prefix = "" if report.area_code is not None else f"{group.area_code} "
            lines.append(prefix + _format_group(group))
    else:
        lines.append(f"no group met the minimum of {report.min_devices} devices")
    if report.suppressed_groups:
        noun = "group" if report.suppressed_groups == 1 else "groups"
        lines.append(
            f"suppressed: {report.suppressed_groups} {noun} with fewer than "
            f"{report.min_devices} devices"
        )
    return "\n".join(lines)


__all__ = [
    "DEFAULT_MIN_DEVICES",
    "PERIODS",
    "AggregateReport",
    "AreaAggregate",
    "PeriodWindow",
    "aggregate_harvests",
    "format_aggregate_report",
    "period_window",
]