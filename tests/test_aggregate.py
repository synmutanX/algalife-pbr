"""Tests for area harvest aggregates and minimum group size suppression."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

import pytest

from pbr.aggregate import (
    DEFAULT_MIN_DEVICES,
    PERIODS,
    AggregateReport,
    AreaAggregate,
    aggregate_harvests,
    format_aggregate_report,
    period_window,
)
from pbr.schema import HarvestRecord
from pbr.storage import AreaHarvest, ReadingStore

UTC = timezone.utc


def harvest(
    timestamp: datetime,
    *,
    device_id: str = "demo-01",
    wet_mass_g: float = 10.0,
    dry_mass_g: float | None = 2.0,
    source: str = "simulated",
) -> HarvestRecord:
    return HarvestRecord(
        timestamp=timestamp,
        device_id=device_id,
        wet_mass_g=wet_mass_g,
        dry_mass_g=dry_mass_g,
        method="simulated_threshold",
        source=source,
    )


def device(
    store: ReadingStore,
    device_id: str,
    *,
    area_code: str | None = "ID-JB-01",
    tier: str = "public",
) -> None:
    store.set_sharing_tier(device_id, tier)
    if area_code is not None:
        store.set_area_code(device_id, area_code)


def seed_devices(
    store: ReadingStore,
    prefix: str,
    count: int,
    *,
    area_code: str = "ID-JB-01",
    tier: str = "public",
    timestamp: datetime | None = None,
    wet_mass_g: float = 10.0,
    dry_mass_g: float | None = 2.0,
    source: str = "simulated",
) -> None:
    moment = timestamp or datetime(2026, 1, 15, 12, tzinfo=UTC)
    for index in range(count):
        identifier = f"{prefix}-{index}"
        device(store, identifier, area_code=area_code, tier=tier)
        store.add_harvest(
            harvest(
                moment,
                device_id=identifier,
                wet_mass_g=wet_mass_g,
                dry_mass_g=dry_mass_g,
                source=source,
            )
        )


@pytest.fixture
def store() -> Iterator[ReadingStore]:
    with ReadingStore(":memory:") as opened:
        yield opened


def test_period_constants() -> None:
    assert PERIODS == ("week", "month")
    assert DEFAULT_MIN_DEVICES == 5


def test_week_window_uses_iso_week_year_at_boundary() -> None:
    window = period_window(datetime(2025, 12, 29, 12, tzinfo=UTC), "week")

    assert window.key == "2026-W01"
    assert window.start == datetime(2025, 12, 29, tzinfo=UTC)
    assert window.end == datetime(2026, 1, 5, tzinfo=UTC)
    assert period_window("2026-01-04T23:59:59Z", "week").key == "2026-W01"
    assert period_window("2026-01-05T00:00:00Z", "week").key == "2026-W02"


def test_month_window_uses_utc_calendar_month() -> None:
    window = period_window("2025-12-31T23:30:00-02:00", "month")

    assert window.key == "2026-01"
    assert window.start == datetime(2026, 1, 1, tzinfo=UTC)
    assert window.end == datetime(2026, 2, 1, tzinfo=UTC)
    assert period_window(datetime(2026, 2, 1, tzinfo=UTC), "month").key == "2026-02"


@pytest.mark.parametrize("period", ["day", "WEEK", ""])
def test_period_window_rejects_unknown_period(period: str) -> None:
    with pytest.raises(ValueError, match="period"):
        period_window(datetime(2026, 1, 1, tzinfo=UTC), period)


def test_shared_harvests_includes_only_cooperative_and_public(
    store: ReadingStore,
) -> None:
    device(store, "public-01", area_code="ID-JB-01", tier="public")
    device(store, "coop-01", area_code="ID-JB-02", tier="cooperative")
    device(store, "private-01", area_code="ID-JB-03", tier="private")
    device(store, "no-area-01", area_code=None, tier="public")
    public = harvest(datetime(2026, 1, 5, 8, tzinfo=UTC), device_id="public-01")
    coop = harvest(datetime(2026, 1, 6, 8, tzinfo=UTC), device_id="coop-01")
    store.add_harvests(
        [
            harvest(datetime(2026, 1, 7, 8, tzinfo=UTC), device_id="private-01"),
            harvest(datetime(2026, 1, 8, 8, tzinfo=UTC), device_id="no-area-01"),
            harvest(datetime(2026, 1, 9, 8, tzinfo=UTC)),
            public,
            coop,
        ]
    )

    assert store.shared_harvests() == [
        AreaHarvest(area_code="ID-JB-01", harvest=public),
        AreaHarvest(area_code="ID-JB-02", harvest=coop),
    ]


def test_shared_harvests_orders_by_timestamp_then_insertion(store: ReadingStore) -> None:
    device(store, "demo-01")
    later = harvest(datetime(2026, 1, 2, tzinfo=UTC))
    second = harvest(datetime(2026, 1, 1, tzinfo=UTC))
    first = harvest(datetime(2026, 1, 1, tzinfo=UTC))
    store.add_harvests([later, second, first])

    assert [item.harvest for item in store.shared_harvests()] == [
        second,
        first,
        later,
    ]


def test_shared_harvests_filters_and_trims_area(store: ReadingStore) -> None:
    device(store, "one", area_code="ID-JB-01")
    device(store, "two", area_code="ID-JB-02")
    store.add_harvests(
        [
            harvest(datetime(2026, 1, 5, tzinfo=UTC), device_id="one"),
            harvest(datetime(2026, 1, 5, tzinfo=UTC), device_id="two"),
        ]
    )

    assert [
        item.harvest.device_id
        for item in store.shared_harvests(area_code="  ID-JB-01  ")
    ] == ["one"]
    assert [
        item.harvest.device_id for item in store.shared_harvests(area_code="ID-JB-02")
    ] == ["two"]
    with pytest.raises(ValueError, match="area_code"):
        store.shared_harvests(area_code="   ")


def test_aggregate_counts_cooperative_and_public_but_never_private(
    store: ReadingStore,
) -> None:
    seed_devices(store, "public", 3, wet_mass_g=10.0, dry_mass_g=2.0)
    seed_devices(
        store,
        "coop",
        2,
        tier="cooperative",
        wet_mass_g=10.0,
        dry_mass_g=2.0,
    )
    seed_devices(
        store,
        "private",
        1,
        tier="private",
        wet_mass_g=1000.0,
        dry_mass_g=500.0,
    )

    report = aggregate_harvests(store, period="month")

    assert len(report.groups) == 1
    group = report.groups[0]
    assert group.area_code == "ID-JB-01"
    assert group.period_key == "2026-01"
    assert group.devices == 5
    assert group.harvests == 5
    assert group.wet_mass_g == pytest.approx(50.0)
    assert group.dry_mass_g == pytest.approx(10.0)
    assert group.dry_mass_recorded == 5


def test_groups_below_minimum_are_suppressed_while_full_groups_appear(
    store: ReadingStore,
) -> None:
    seed_devices(
        store,
        "small",
        4,
        area_code="ID-JB-02",
        wet_mass_g=100.0,
        dry_mass_g=50.0,
    )
    seed_devices(
        store,
        "full",
        5,
        area_code="ID-JB-01",
        wet_mass_g=10.0,
        dry_mass_g=2.0,
    )

    report = aggregate_harvests(store, period="month")

    assert [(group.area_code, group.period_key) for group in report.groups] == [
        ("ID-JB-01", "2026-01")
    ]
    assert report.suppressed_groups == 1
    assert report.groups[0].wet_mass_g == pytest.approx(50.0)


def test_distinct_devices_not_harvest_count_controls_the_minimum(
    store: ReadingStore,
) -> None:
    moment = datetime(2026, 1, 10, 12, tzinfo=UTC)
    for index in range(4):
        identifier = f"dev-{index}"
        device(store, identifier)
        store.add_harvests(
            [
                harvest(moment, device_id=identifier),
                harvest(moment + timedelta(days=1), device_id=identifier),
                harvest(moment + timedelta(days=2), device_id=identifier),
            ]
        )

    report = aggregate_harvests(store, period="month")

    assert report.groups == ()
    assert report.suppressed_groups == 1

    device(store, "dev-4")
    store.add_harvest(harvest(moment, device_id="dev-4"))
    report = aggregate_harvests(store, period="month")

    assert report.groups[0].devices == 5
    assert report.groups[0].harvests == 13


def test_area_filter_returns_only_the_requested_area(store: ReadingStore) -> None:
    seed_devices(store, "one", 5, area_code="ID-JB-01")
    seed_devices(store, "two", 5, area_code="ID-JB-02")

    report = aggregate_harvests(store, area_code="ID-JB-02", period="month")

    assert report.area_code == "ID-JB-02"
    assert [group.area_code for group in report.groups] == ["ID-JB-02"]
    assert report.suppressed_groups == 0
    assert format_aggregate_report(report).splitlines()[0] == (
        "area 'ID-JB-02', period month, minimum 5 devices"
    )


def test_devices_without_area_code_are_excluded(store: ReadingStore) -> None:
    for index in range(5):
        identifier = f"no-area-{index}"
        device(store, identifier, area_code=None)
        store.add_harvest(
            harvest(datetime(2026, 1, 10, tzinfo=UTC), device_id=identifier)
        )

    report = aggregate_harvests(store, period="month")

    assert report.groups == ()
    assert report.suppressed_groups == 0


def test_aggregate_week_uses_iso_week_year(store: ReadingStore) -> None:
    seed_devices(
        store,
        "dev",
        5,
        timestamp=datetime(2025, 12, 29, 12, tzinfo=UTC),
    )

    report = aggregate_harvests(store, period="week")

    assert report.groups[0].period_key == "2026-W01"


def test_groups_are_sorted_by_area_then_period(store: ReadingStore) -> None:
    january = datetime(2026, 1, 10, tzinfo=UTC)
    february = datetime(2026, 2, 10, tzinfo=UTC)
    for area in ("ID-JB-02", "ID-JB-01"):
        for index in range(5):
            identifier = f"{area}-{index}"
            device(store, identifier, area_code=area)
            store.add_harvests(
                [
                    harvest(january, device_id=identifier),
                    harvest(february, device_id=identifier),
                ]
            )

    report = aggregate_harvests(store, period="month")

    assert [(group.area_code, group.period_key) for group in report.groups] == [
        ("ID-JB-01", "2026-01"),
        ("ID-JB-01", "2026-02"),
        ("ID-JB-02", "2026-01"),
        ("ID-JB-02", "2026-02"),
    ]


def test_custom_minimum_is_honoured(store: ReadingStore) -> None:
    seed_devices(store, "dev", 2)

    assert aggregate_harvests(store, period="month").groups == ()
    report = aggregate_harvests(store, period="month", min_devices=2)

    assert report.min_devices == 2
    assert report.suppressed_groups == 0
    assert report.groups[0].devices == 2


@pytest.mark.parametrize("period", ["day", "WEEK", ""])
def test_aggregate_rejects_unknown_period(store: ReadingStore, period: str) -> None:
    with pytest.raises(ValueError, match="period"):
        aggregate_harvests(store, period=period)


@pytest.mark.parametrize("min_devices", [1, 0, -2])
def test_aggregate_rejects_minimum_below_two(
    store: ReadingStore, min_devices: int
) -> None:
    with pytest.raises(ValueError, match="min_devices"):
        aggregate_harvests(store, period="month", min_devices=min_devices)


def test_aggregate_rejects_bool_minimum(store: ReadingStore) -> None:
    with pytest.raises(ValueError, match="min_devices"):
        aggregate_harvests(store, period="month", min_devices=True)


@pytest.mark.parametrize("min_devices", [2.5, "5", None])
def test_aggregate_rejects_non_integer_minimum(
    store: ReadingStore, min_devices: object
) -> None:
    with pytest.raises(ValueError, match="min_devices"):
        aggregate_harvests(
            store, period="month", min_devices=min_devices  # type: ignore[arg-type]
        )


def test_aggregate_rejects_blank_area_filter(store: ReadingStore) -> None:
    with pytest.raises(ValueError, match="area_code"):
        aggregate_harvests(store, area_code="   ", period="month")


def test_missing_dry_masses_are_not_counted(store: ReadingStore) -> None:
    seed_devices(store, "dry", 2, wet_mass_g=10.0, dry_mass_g=2.0)
    seed_devices(store, "wet", 3, wet_mass_g=20.0, dry_mass_g=None)

    group = aggregate_harvests(store, period="month").groups[0]

    assert group.wet_mass_g == pytest.approx(80.0)
    assert group.dry_mass_g == pytest.approx(4.0)
    assert group.dry_mass_recorded == 2
    assert group.harvests == 5


def test_group_with_no_dry_mass_records_none(store: ReadingStore) -> None:
    seed_devices(store, "nodry", 5, wet_mass_g=10.0, dry_mass_g=None)

    group = aggregate_harvests(store, period="month").groups[0]

    assert group.dry_mass_g is None
    assert group.dry_mass_recorded == 0
    assert format_aggregate_report(
        AggregateReport(
            area_code=None,
            period="month",
            min_devices=5,
            groups=(group,),
            suppressed_groups=0,
        )
    ).splitlines()[1].endswith("no dry mass recorded; 5 simulated, 0 measured")


def test_source_counts_are_split(store: ReadingStore) -> None:
    seed_devices(store, "sim", 3, source="simulated")
    seed_devices(store, "meas", 2, source="measured")

    group = aggregate_harvests(store, period="month").groups[0]

    assert group.harvests_simulated == 3
    assert group.harvests_measured == 2


def test_payloads_have_exact_keys_without_device_identity(
    store: ReadingStore,
) -> None:
    seed_devices(store, "dev", 5)

    payload = aggregate_harvests(store, period="month").to_payload()

    assert set(payload) == {
        "area_code",
        "period",
        "min_devices",
        "groups",
        "suppressed_groups",
    }
    assert set(payload["groups"][0]) == {
        "area_code",
        "period",
        "devices",
        "harvests",
        "wet_mass_g",
        "dry_mass_g",
        "dry_mass_recorded",
        "harvests_simulated",
        "harvests_measured",
    }
    assert all("device_id" not in group for group in payload["groups"])
    assert "dev-0" not in repr(payload)


def test_format_report_exact_text_for_one_area() -> None:
    report = AggregateReport(
        area_code="ID-JB-01",
        period="month",
        min_devices=5,
        groups=(
            AreaAggregate(
                area_code="ID-JB-01",
                period_key="2026-01",
                devices=6,
                harvests=7,
                wet_mass_g=70.0,
                dry_mass_g=14.0,
                dry_mass_recorded=7,
                harvests_simulated=5,
                harvests_measured=2,
            ),
        ),
        suppressed_groups=0,
    )

    assert format_aggregate_report(report) == (
        "area 'ID-JB-01', period month, minimum 5 devices\n"
        "2026-01: 6 devices, 7 harvests, 70 g wet, 14 g dry (7 recorded); "
        "5 simulated, 2 measured"
    )


def test_format_report_all_areas_prefixes_area_and_uses_singulars() -> None:
    report = AggregateReport(
        area_code=None,
        period="week",
        min_devices=5,
        groups=(
            AreaAggregate(
                area_code="ID-JB-01",
                period_key="2026-W01",
                devices=1,
                harvests=1,
                wet_mass_g=1.5,
                dry_mass_g=None,
                dry_mass_recorded=0,
                harvests_simulated=0,
                harvests_measured=1,
            ),
            AreaAggregate(
                area_code="ID-JB-02",
                period_key="2026-W02",
                devices=2,
                harvests=2,
                wet_mass_g=12.5,
                dry_mass_g=3.25,
                dry_mass_recorded=2,
                harvests_simulated=1,
                harvests_measured=1,
            ),
        ),
        suppressed_groups=1,
    )

    assert format_aggregate_report(report) == (
        "all areas, period week, minimum 5 devices\n"
        "ID-JB-01 2026-W01: 1 device, 1 harvest, 1.5 g wet, no dry mass recorded; "
        "0 simulated, 1 measured\n"
        "ID-JB-02 2026-W02: 2 devices, 2 harvests, 12.5 g wet, 3.25 g dry "
        "(2 recorded); 1 simulated, 1 measured\n"
        "suppressed: 1 group with fewer than 5 devices"
    )


def test_format_report_with_no_qualifying_group() -> None:
    report = AggregateReport(
        area_code=None,
        period="month",
        min_devices=2,
        groups=(),
        suppressed_groups=2,
    )

    assert format_aggregate_report(report) == (
        "all areas, period month, minimum 2 devices\n"
        "no group met the minimum of 2 devices\n"
        "suppressed: 2 groups with fewer than 2 devices"
    )