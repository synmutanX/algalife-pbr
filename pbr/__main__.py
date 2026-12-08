"""Command-line entry point: python -m pbr."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import uvicorn
from pydantic import ValidationError

from . import __version__
from .aggregate import (
    DEFAULT_MIN_DEVICES,
    PERIODS,
    aggregate_harvests,
    format_aggregate_report,
)
from .forecast import ForecastInput, MechanisticForecaster, Prices, format_forecast
from .harvest import harvests_from_simulation
from .harvest_forecast import (
    DEFAULT_BACKTEST_MONTHS,
    DEFAULT_FORECAST_MONTHS,
    DEFAULT_SCENARIO_DEVICES,
    DEFAULT_SCENARIO_SEED,
    DEFAULT_SCENARIO_START,
    DEFAULT_SCENARIO_YEARS,
    build_report,
    format_harvest_forecast,
    monthly_totals,
    simulate_area,
)
from .model import PRESETS, growth
from .schema import (
    SOURCES,
    HarvestRecord,
    ReadingRecord,
    format_timestamp,
    parse_timestamp,
)
from .sensors import simulated_sensors
from .storage import SHARING_TIERS, ReadingStore

DEFAULT_POST_URL = "http://127.0.0.1:8000"


def _timestamp(value: str) -> datetime:
    """Parse an ISO 8601 command-line timestamp into an aware UTC datetime."""
    try:
        return parse_timestamp(value)
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def _min_devices(value: str) -> int:
    """Parse a minimum device count that must be at least two."""
    try:
        count = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"expected an integer >= 2, got {value!r}"
        ) from None
    if count < 2:
        raise argparse.ArgumentTypeError(f"expected an integer >= 2, got {value!r}")
    return count


def _month_count(value: str) -> int:
    """Parse an integer month count between 1 and 12."""
    try:
        count = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"expected an integer between 1 and 12, got {value!r}"
        ) from None
    if not 1 <= count <= 12:
        raise argparse.ArgumentTypeError(
            f"expected an integer between 1 and 12, got {value!r}"
        )
    return count


def _counted(count: int, noun: str) -> str:
    """Format a count with a singular or plural noun."""
    return f"{count} {noun}{'' if count == 1 else 's'}"


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser and its subcommands."""
    parser = argparse.ArgumentParser(
        prog="pbr",
        description="AlgaLife PBR tools: simulations, sensor readings, and reports.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    simulate_parser = subparsers.add_parser(
        "simulate",
        help="simulate sensor readings from the growth model",
        description=(
            "Generate simulated sensor readings for one reactor. "
            "Every record is marked source=\"simulated\"."
        ),
    )
    simulate_parser.add_argument(
        "--device",
        default="sim-01",
        help="device id recorded with every reading (default: %(default)s)",
    )
    simulate_parser.add_argument(
        "--days",
        type=float,
        default=7.0,
        help="duration to simulate, in days (default: %(default)s)",
    )
    simulate_parser.add_argument(
        "--preset",
        choices=sorted(PRESETS),
        default="spirulina",
        help="growth preset to simulate (default: %(default)s)",
    )
    simulate_parser.add_argument(
        "--seed",
        type=int,
        default=0,
        help="random seed for reproducible sensor noise (default: %(default)s)",
    )
    simulate_parser.add_argument(
        "--start",
        type=_timestamp,
        default=None,
        metavar="TIMESTAMP",
        help="ISO 8601 start timestamp (default: --days before the current UTC time)",
    )
    destination = simulate_parser.add_mutually_exclusive_group()
    destination.add_argument(
        "--db",
        metavar="PATH",
        help="store the readings in this SQLite database",
    )
    destination.add_argument(
        "--post",
        nargs="?",
        const=DEFAULT_POST_URL,
        metavar="URL",
        help=(
            "POST the readings to URL/readings as one JSON array "
            f"(default URL: {DEFAULT_POST_URL})"
        ),
    )
    simulate_parser.add_argument(
        "--firmware-version",
        default=f"sim-{__version__}",
        help="firmware/simulator version recorded with every reading (default: %(default)s)",
    )

    simulate_parser.add_argument(
        "--harvest-threshold-g-per-l",
        type=float,
        default=None,
        metavar="F",
        help=(
            "also record one simulated harvest each time the simulated biomass "
            "crosses this threshold (requires --volume-l)"
        ),
    )
    simulate_parser.add_argument(
        "--volume-l",
        type=float,
        default=None,
        metavar="L",
        help="reactor volume in litres, required with --harvest-threshold-g-per-l",
    )

    simulate_parser.add_argument(
        "--publish",
        action="store_true",
        help="also publish the device after storing (requires --db)",
    )
    simulate_parser.set_defaults(handler=_simulate)

    publish_parser = subparsers.add_parser(
        "publish",
        help="mark a device as published in a local database",
        description="Mark a device as published so its readings can appear in public exports.",
    )
    publish_parser.add_argument("device", metavar="DEVICE", help="device id to publish")
    publish_parser.add_argument(
        "--db",
        default="pbr.db",
        metavar="PATH",
        help="SQLite database to update (default: %(default)s)",
    )
    publish_parser.add_argument(
        "--changed-by",
        default="owner",
        metavar="NAME",
        help="self-declared author recorded in the consent row (default: %(default)s)",
    )
    publish_parser.set_defaults(handler=_publish)

    unpublish_parser = subparsers.add_parser(
        "unpublish",
        help="exclude a device from public exports",
        description="Unpublish a device; its readings stay stored but leave public exports.",
    )
    unpublish_parser.add_argument("device", metavar="DEVICE", help="device id to unpublish")
    unpublish_parser.add_argument(
        "--db",
        default="pbr.db",
        metavar="PATH",
        help="SQLite database to update (default: %(default)s)",
    )
    unpublish_parser.add_argument(
        "--changed-by",
        default="owner",
        metavar="NAME",
        help="self-declared author recorded in the consent row (default: %(default)s)",
    )
    unpublish_parser.set_defaults(handler=_unpublish)

    share_parser = subparsers.add_parser(
        "share",
        help="set a device's sharing tier and coarse area code",
        description=(
            "Set a device's sharing tier and/or coarse area code. Each tier "
            "change appends a consent record; the area code is a coarse "
            "district-level label, never GPS coordinates."
        ),
    )
    share_parser.add_argument("device", metavar="DEVICE", help="device id to update")
    share_parser.add_argument(
        "--tier",
        choices=SHARING_TIERS,
        default=None,
        help="sharing tier to set (default: leave unchanged)",
    )
    share_parser.add_argument(
        "--area-code",
        default=None,
        metavar="TEXT",
        help=(
            "coarse area code such as a district code, never GPS coordinates; "
            "pass an empty string to clear (default: leave unchanged)"
        ),
    )
    share_parser.add_argument(
        "--changed-by",
        default="owner",
        metavar="NAME",
        help="self-declared author recorded in the consent row (default: %(default)s)",
    )
    share_parser.add_argument(
        "--db",
        default="pbr.db",
        metavar="PATH",
        help="SQLite database to update (default: %(default)s)",
    )
    share_parser.set_defaults(handler=_share)

    withdraw_parser = subparsers.add_parser(
        "withdraw",
        help="delete a device's readings, harvests, sharing, and consents",
        description=(
            "Delete every stored reading and harvest event for a device, its "
            "sharing setting, and its consent records. Other devices are untouched."
        ),
    )
    withdraw_parser.add_argument("device", metavar="DEVICE", help="device id to withdraw")
    withdraw_parser.add_argument(
        "--yes",
        action="store_true",
        help="skip the confirmation prompt (for scripts and unattended runs)",
    )
    withdraw_parser.add_argument(
        "--db",
        default="pbr.db",
        metavar="PATH",
        help="SQLite database to update (default: %(default)s)",
    )
    withdraw_parser.set_defaults(handler=_withdraw)

    harvest_parser = subparsers.add_parser(
        "harvest",
        help="record and list biomass harvest events",
        description="Record and list biomass harvest events in a local database.",
    )
    harvest_subparsers = harvest_parser.add_subparsers(
        dest="harvest_command", required=True, metavar="COMMAND"
    )

    harvest_add_parser = harvest_subparsers.add_parser(
        "add",
        help="record one harvest event",
        description=(
            "Record one biomass harvest event in an existing local database. "
            "There is no hardware yet, so the default source is simulated; pass "
            "--source measured only for real measurements."
        ),
    )
    harvest_add_parser.add_argument(
        "--device", required=True, metavar="ID", help="device id the biomass came from"
    )
    harvest_add_parser.add_argument(
        "--wet-mass-g", type=float, required=True, metavar="G", help="wet mass in grams"
    )
    harvest_add_parser.add_argument(
        "--dry-mass-g",
        type=float,
        default=None,
        metavar="G",
        help="dry mass in grams, when determined (default: not recorded)",
    )
    harvest_add_parser.add_argument(
        "--method",
        required=True,
        metavar="TEXT",
        help="how the harvest was taken, e.g. settling",
    )
    harvest_add_parser.add_argument(
        "--source",
        choices=SOURCES,
        default="simulated",
        help="provenance of this record (default: %(default)s)",
    )
    harvest_add_parser.add_argument(
        "--timestamp",
        default=None,
        metavar="TIMESTAMP",
        help="ISO 8601 harvest time (default: the current UTC time)",
    )
    harvest_add_parser.add_argument(
        "--db",
        default="pbr.db",
        metavar="PATH",
        help="existing SQLite database to update (default: %(default)s)",
    )
    harvest_add_parser.set_defaults(handler=_harvest_add)

    harvest_list_parser = harvest_subparsers.add_parser(
        "list",
        help="list harvest events",
        description="List harvest events from an existing local database, oldest first.",
    )
    harvest_list_parser.add_argument(
        "--device",
        default=None,
        metavar="ID",
        help="only this device (default: all devices)",
    )
    harvest_list_parser.add_argument(
        "--start",
        default=None,
        metavar="TIMESTAMP",
        help="only harvests at or after this ISO 8601 time",
    )
    harvest_list_parser.add_argument(
        "--end",
        default=None,
        metavar="TIMESTAMP",
        help="only harvests at or before this ISO 8601 time",
    )
    harvest_list_parser.add_argument(
        "--limit", type=int, default=None, metavar="N", help="show at most N harvests"
    )
    harvest_list_parser.add_argument(
        "--db",
        default="pbr.db",
        metavar="PATH",
        help="existing SQLite database to read (default: %(default)s)",
    )
    harvest_list_parser.set_defaults(handler=_harvest_list)

    aggregate_parser = subparsers.add_parser(
        "aggregate",
        help="total harvest per area and week or month",
        description=(
            "Total harvest per area and week or month. Only cooperative and "
            "public devices with an area code are counted; private devices are "
            "never counted. Groups with fewer than the minimum number of "
            "devices are suppressed and never shown."
        ),
    )
    aggregate_parser.add_argument(
        "--area",
        required=True,
        metavar="CODE",
        help="coarse area code to aggregate, such as a district code",
    )
    aggregate_parser.add_argument(
        "--period",
        required=True,
        choices=PERIODS,
        help="calendar period: week (ISO week) or month",
    )
    aggregate_parser.add_argument(
        "--min-devices",
        type=_min_devices,
        default=DEFAULT_MIN_DEVICES,
        metavar="K",
        help=(
            "minimum distinct devices before a group is shown "
            "(default: %(default)s; must be at least 2)"
        ),
    )
    aggregate_parser.add_argument(
        "--json",
        action="store_true",
        help="print the aggregate as JSON instead of text",
    )
    aggregate_parser.add_argument(
        "--db",
        default="pbr.db",
        metavar="PATH",
        help="existing SQLite database to read (default: %(default)s)",
    )
    aggregate_parser.set_defaults(handler=_aggregate)

    harvest_forecast_parser = subparsers.add_parser(
        "harvest-forecast",
        help="forecast monthly harvest from a seasonal baseline",
        description=(
            "Forecast monthly harvest mass for one area from the illustrative "
            "simulated scenario (the default) or from shared harvests stored in "
            "a local database (--db PATH). Reports a seasonal-naive and a "
            "mechanistic-climate baseline, with a backtest on the same "
            "simulated or stored history. Forecasts are estimates, not a "
            "real-world accuracy claim."
        ),
    )
    harvest_forecast_parser.add_argument(
        "--area",
        required=True,
        metavar="CODE",
        help="coarse area code to forecast, such as a district code",
    )
    source = harvest_forecast_parser.add_mutually_exclusive_group()
    source.add_argument(
        "--simulate",
        action="store_true",
        help="use the illustrative in-memory scenario (the default without --db)",
    )
    source.add_argument(
        "--db",
        default=None,
        metavar="PATH",
        help="read shared harvests from this SQLite database (default: simulate)",
    )
    harvest_forecast_parser.add_argument(
        "--devices",
        type=int,
        default=DEFAULT_SCENARIO_DEVICES,
        metavar="N",
        help="simulated devices (default: %(default)s; scenario only)",
    )
    harvest_forecast_parser.add_argument(
        "--years",
        type=float,
        default=DEFAULT_SCENARIO_YEARS,
        metavar="Y",
        help="simulated years (default: %(default)s; scenario only)",
    )
    harvest_forecast_parser.add_argument(
        "--start",
        type=_timestamp,
        default=DEFAULT_SCENARIO_START,
        metavar="TIMESTAMP",
        help="scenario start time (default: %(default)s; scenario only)",
    )
    harvest_forecast_parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SCENARIO_SEED,
        metavar="N",
        help="scenario random seed (default: %(default)s; scenario only)",
    )
    harvest_forecast_parser.add_argument(
        "--preset",
        choices=sorted(PRESETS),
        default="spirulina",
        help="growth preset (default: %(default)s)",
    )
    harvest_forecast_parser.add_argument(
        "--months",
        type=_month_count,
        default=DEFAULT_FORECAST_MONTHS,
        metavar="N",
        help="forecast horizon in months, 1-12 (default: %(default)s)",
    )
    harvest_forecast_parser.add_argument(
        "--backtest-months",
        type=_month_count,
        default=DEFAULT_BACKTEST_MONTHS,
        metavar="N",
        help="backtest horizon in months, 1-12 (default: %(default)s)",
    )
    harvest_forecast_parser.add_argument(
        "--min-devices",
        type=_min_devices,
        default=DEFAULT_MIN_DEVICES,
        metavar="K",
        help=(
            "minimum distinct devices before output is shown "
            "(default: %(default)s; must be at least 2)"
        ),
    )
    harvest_forecast_parser.add_argument(
        "--json",
        action="store_true",
        help="print the forecast as JSON instead of text",
    )
    harvest_forecast_parser.set_defaults(handler=_harvest_forecast)

    serve_parser = subparsers.add_parser(
        "serve",
        help="serve the local API and dashboard",
        description="Run the FastAPI API and dashboard with uvicorn.",
    )
    serve_parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="interface to bind (default: %(default)s)",
    )
    serve_parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="TCP port to listen on (default: %(default)s)",
    )
    serve_parser.add_argument(
        "--db",
        default="pbr.db",
        metavar="PATH",
        help="SQLite database used by the API (default: %(default)s)",
    )
    serve_parser.set_defaults(handler=_serve)

    report_parser = subparsers.add_parser(
        "report",
        help="write PNG time-series reports, one per device",
        description=(
            "Write one PNG time-series report per device: optical density, "
            "temperature, pH, light, and the cumulative CO2 estimate. "
            "Every figure states whether its readings are simulated or measured."
        ),
    )
    report_parser.add_argument(
        "--db",
        default="pbr.db",
        metavar="PATH",
        help="SQLite database to read (default: %(default)s)",
    )
    report_parser.add_argument(
        "--out",
        default="docs/img/",
        metavar="DIR",
        help="directory for the PNG files, created if missing (default: %(default)s)",
    )
    report_parser.add_argument(
        "--device",
        action="append",
        metavar="ID",
        help="only this device; repeat to report several (default: every device)",
    )
    report_parser.add_argument(
        "--days",
        type=float,
        metavar="N",
        help="only the last N days of each device's readings (default: all)",
    )
    report_parser.set_defaults(handler=_report)

    forecast_parser = subparsers.add_parser(
        "forecast",
        help="estimate biomass, CO2, and money for a planned run",
        description=(
            "Estimate biomass production, CO2 fixed, and, when prices are "
            "given, revenue, running cost, and simple payback for one reactor. "
            "Biomass and CO2 are simulated model output; money uses your prices."
        ),
    )
    forecast_parser.add_argument(
        "--strain",
        choices=sorted(PRESETS),
        default="spirulina",
        help="growth preset to forecast (default: %(default)s)",
    )
    forecast_parser.add_argument(
        "--volume-l",
        type=float,
        required=True,
        metavar="L",
        help="culture volume in litres",
    )
    forecast_parser.add_argument(
        "--days",
        type=float,
        required=True,
        metavar="D",
        help="length of the planned run in days",
    )
    forecast_parser.add_argument(
        "--biomass-price-per-kg",
        type=float,
        metavar="X",
        help="user-supplied biomass price; give all four price options or none",
    )
    forecast_parser.add_argument(
        "--electricity-price-per-kwh",
        type=float,
        metavar="Y",
        help="user-supplied electricity price; give all four price options or none",
    )
    forecast_parser.add_argument(
        "--power-w",
        type=float,
        metavar="W",
        help="reactor power draw in watts; give all four price options or none",
    )
    forecast_parser.add_argument(
        "--setup-cost",
        type=float,
        metavar="C",
        help="one-off setup cost; give all four price options or none",
    )
    forecast_parser.add_argument(
        "--currency",
        default="IDR",
        help="label for the money values; never converted (default: %(default)s)",
    )
    forecast_parser.add_argument(
        "--json",
        action="store_true",
        help="print the forecast as JSON instead of text",
    )
    forecast_parser.set_defaults(handler=_forecast)
    return parser


def _simulate(args: argparse.Namespace) -> int:
    """Run one simulation and store, post, or summarize its readings."""
    if args.publish and args.db is None:
        print(
            "error: --publish requires --db; publishing is a local database setting",
            file=sys.stderr,
        )
        return 1
    if args.harvest_threshold_g_per_l is not None and args.volume_l is None:
        print(
            "error: --harvest-threshold-g-per-l requires --volume-l",
            file=sys.stderr,
        )
        return 1
    try:
        start = args.start
        if start is None:
            start = datetime.now(timezone.utc) - timedelta(days=args.days)
        simulation = growth.simulate(
            PRESETS[args.preset],
            days=args.days,
            seed=args.seed,
            start=start,
        )
        records = [
            ReadingRecord(
                timestamp=reading.timestamp,
                device_id=args.device,
                quantity=reading.quantity,
                value=reading.value,
                unit=reading.unit,
                source=reading.source,
                calibration_id=None,
                firmware_version=args.firmware_version,
            )
            for sensor in simulated_sensors(simulation)
            for reading in sensor.readings()
        ]
        harvests: list[HarvestRecord] = []
        if args.harvest_threshold_g_per_l is not None:
            harvests = harvests_from_simulation(
                simulation,
                device_id=args.device,
                threshold_g_per_l=args.harvest_threshold_g_per_l,
                volume_l=args.volume_l,
            )
    except (TypeError, ValueError, OverflowError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    records.sort(key=lambda record: (record.timestamp, record.quantity))
    summary = (
        f"Simulated {len(records)} readings for device {args.device!r} "
        f"(preset={args.preset}, days={args.days}, seed={args.seed}, source=simulated)"
    )
    harvest_suffix = ""
    if args.harvest_threshold_g_per_l is not None:
        count = len(harvests)
        harvest_suffix = f"; recorded {count} harvest event" + (
            "" if count == 1 else "s"
        )

    if args.db is not None:
        try:
            with ReadingStore(args.db) as store:
                inserted = store.insert_many(records)
                if args.harvest_threshold_g_per_l is not None:
                    store.add_harvests(harvests)
                if args.publish:
                    store.set_sharing_tier(args.device, "public")
        except (OSError, sqlite3.Error, ValueError) as exc:
            print(f"error: could not write {args.db}: {exc}", file=sys.stderr)
            return 1
        published_suffix = "; device published" if args.publish else ""
        print(
            f"{summary}{harvest_suffix}; stored {inserted} in {args.db}"
            f"{published_suffix}"
        )
        return 0

    if args.post is not None:
        if args.harvest_threshold_g_per_l is not None:
            return _post_with_harvests(
                args.post, records, harvests, f"{summary}{harvest_suffix}"
            )
        return _post(args.post, records, summary)

    print(
        f"{summary}{harvest_suffix}. Status: nothing was stored; pass --db PATH to "
        "save to SQLite or --post to send the readings to a running API."
    )
    return 0


def _post_json(endpoint: str, payload: object) -> int | None:
    """POST one JSON payload; return the inserted count, or None on failure."""
    try:
        request = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            status = response.status
            body = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace").strip()
        message = f"error: {endpoint} returned HTTP {exc.code}"
        print(f"{message}: {detail}" if detail else message, file=sys.stderr)
        return None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        print(f"error: could not POST to {endpoint}: {exc}", file=sys.stderr)
        return None

    if status != 201:
        print(
            f"error: {endpoint} returned HTTP {status}, expected 201",
            file=sys.stderr,
        )
        return None

    try:
        inserted = json.loads(body)["inserted"]
    except (KeyError, TypeError, ValueError):
        print(f"error: invalid response from {endpoint}: {body!r}", file=sys.stderr)
        return None
    if not isinstance(inserted, int):
        print(f"error: invalid response from {endpoint}: {body!r}", file=sys.stderr)
        return None
    return inserted


def _post(url: str, records: list[ReadingRecord], summary: str) -> int:
    """POST all records to ``url`` as one JSON array and report the result."""
    endpoint = url.rstrip("/") + "/readings"
    payload = [record.model_dump(mode="json") for record in records]
    inserted = _post_json(endpoint, payload)
    if inserted is None:
        return 1
    print(f"{summary}; posted to {endpoint}; server inserted {inserted}")
    return 0


def _post_with_harvests(
    url: str,
    records: list[ReadingRecord],
    harvests: list[HarvestRecord],
    summary: str,
) -> int:
    """POST readings and harvests separately and report both inserted counts."""
    base = url.rstrip("/")
    readings_endpoint = base + "/readings"
    harvests_endpoint = base + "/harvests"
    readings_payload = [record.model_dump(mode="json") for record in records]
    inserted_readings = _post_json(readings_endpoint, readings_payload)
    if inserted_readings is None:
        return 1
    harvests_payload = [record.model_dump(mode="json") for record in harvests]
    inserted_harvests = _post_json(harvests_endpoint, harvests_payload)
    if inserted_harvests is None:
        return 1
    print(
        f"{summary}; posted to {readings_endpoint}; server inserted "
        f"{inserted_readings} readings; posted to {harvests_endpoint}; server "
        f"inserted {_counted(inserted_harvests, 'harvest')}"
    )
    return 0


def _missing_database(path: str) -> bool:
    if Path(path).exists():
        return False
    print(f"error: database {path} does not exist", file=sys.stderr)
    return True


def _share(args: argparse.Namespace) -> int:
    """Set a device's sharing tier and/or coarse area code."""
    if args.tier is None and args.area_code is None:
        print("error: supply --tier, --area-code, or both", file=sys.stderr)
        return 2
    if _missing_database(args.db):
        return 1
    try:
        with ReadingStore(args.db) as store:
            if args.tier is not None:
                store.set_sharing_tier(
                    args.device, args.tier, changed_by=args.changed_by
                )
            if args.area_code is not None:
                store.set_area_code(args.device, args.area_code)
            area_code = store.get_area_code(args.device)
            sharing_tier = store.get_sharing_tier(args.device)
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    area = "area_code not set" if area_code is None else f"area_code {area_code}"
    if args.tier is not None:
        print(
            f"device {args.device!r}: sharing tier {args.tier}; {area}; "
            f"consent recorded by {args.changed_by!r}"
        )
    else:
        print(
            f"device {args.device!r}: {area}; sharing tier unchanged at "
            f"{sharing_tier!r}"
        )
    return 0


def _apply_publication(args: argparse.Namespace, tier: str) -> int:
    """Set one device's sharing tier and report the publish/unpublish result."""
    if _missing_database(args.db):
        return 1
    try:
        with ReadingStore(args.db) as store:
            store.set_sharing_tier(args.device, tier, changed_by=args.changed_by)
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if tier == "public":
        print(f"device {args.device!r}: published; its readings can appear in public exports")
    else:
        print(f"device {args.device!r}: unpublished; excluded from public exports")
    return 0


def _publish(args: argparse.Namespace) -> int:
    """Mark a device as public (alias for the public sharing tier)."""
    return _apply_publication(args, "public")


def _unpublish(args: argparse.Namespace) -> int:
    """Set a device back to private (alias for the private sharing tier)."""
    return _apply_publication(args, "private")


def _withdraw(args: argparse.Namespace) -> int:
    """Delete a device's readings, harvests, sharing setting, and consents."""
    if _missing_database(args.db):
        return 1
    if not args.yes:
        try:
            answer = input(
                f"device {args.device!r}: delete all readings, harvests, sharing "
                "setting, and consent records? This cannot be undone. [y/N] "
            )
        except EOFError:
            print(
                "error: no answer on stdin; nothing was deleted "
                "(use --yes for non-interactive runs)",
                file=sys.stderr,
            )
            return 1
        if answer.strip().lower() not in {"y", "yes"}:
            print(f"device {args.device!r}: cancelled; nothing was deleted")
            return 0
    try:
        with ReadingStore(args.db) as store:
            deleted = store.withdraw(args.device)
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(
        f"device {args.device!r}: withdrew "
        f"{_counted(deleted.readings, 'reading')}, "
        f"{_counted(deleted.harvests, 'harvest')}, and its sharing and consent records"
    )
    return 0


def _format_dry_mass(value: float | None) -> str:
    return "dry not recorded" if value is None else f"{value:g} g dry"


def _validation_error_message(exc: ValidationError) -> str:
    """Return the first validation error as one CLI-sized line."""
    error = exc.errors()[0]
    message = str(error["msg"]).removeprefix("Value error, ")

    location = ".".join(str(part) for part in error["loc"])
    return f"{location}: {message}" if location else message


def _harvest_add(args: argparse.Namespace) -> int:
    """Record one harvest event in an existing database."""
    if _missing_database(args.db):
        return 1
    try:
        timestamp = (
            datetime.now(timezone.utc)
            if args.timestamp is None
            else parse_timestamp(args.timestamp)
        )
        record = HarvestRecord(
            timestamp=timestamp,
            device_id=args.device,
            wet_mass_g=args.wet_mass_g,
            dry_mass_g=args.dry_mass_g,
            method=args.method,
            source=args.source,
        )
    except ValidationError as exc:
        print(f"error: {_validation_error_message(exc)}", file=sys.stderr)
        return 1
    except (TypeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    try:
        with ReadingStore(args.db) as store:
            store.add_harvest(record)
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(
        f"device {record.device_id!r}: recorded harvest at "
        f"{format_timestamp(record.timestamp)}: {record.wet_mass_g:g} g wet, "
        f"{_format_dry_mass(record.dry_mass_g)}, method {record.method!r}, "
        f"source {record.source}"
    )
    return 0


def _harvest_list(args: argparse.Namespace) -> int:
    """List harvest events from an existing database, oldest first."""
    if _missing_database(args.db):
        return 1
    try:
        start = parse_timestamp(args.start) if args.start is not None else None
        end = parse_timestamp(args.end) if args.end is not None else None
        with ReadingStore(args.db) as store:
            records = store.harvests(
                device_id=args.device,
                start=start,
                end=end,
                limit=args.limit,
            )
    except (OSError, sqlite3.Error, TypeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    scope = "all devices" if args.device is None else args.device
    print(f"{_counted(len(records), 'harvest')} for {scope}")
    for record in records:
        print(
            f"{format_timestamp(record.timestamp)}  {record.device_id}  "
            f"{record.wet_mass_g:g} g wet  {_format_dry_mass(record.dry_mass_g)}  "
            f"{record.method}  {record.source}"
        )
    return 0


def _aggregate(args: argparse.Namespace) -> int:
    """Print suppression-safe harvest totals for one area and period."""
    if _missing_database(args.db):
        return 1
    try:
        with ReadingStore(args.db) as store:
            report = aggregate_harvests(
                store,
                area_code=args.area,
                period=args.period,
                min_devices=args.min_devices,
            )
    except (OSError, sqlite3.Error, TypeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report.to_payload()))
    else:
        print(format_aggregate_report(report))
    return 0


def _harvest_forecast(args: argparse.Namespace) -> int:
    """Forecast monthly harvest from a simulated scenario or shared history."""
    try:
        if args.simulate or args.db is None:
            if args.devices < args.min_devices:
                raise ValueError(
                    f"scenario has {args.devices} devices, fewer than the minimum "
                    f"of {args.min_devices} sharing devices"
                )
            harvests = simulate_area(
                area_code=args.area,
                devices=args.devices,
                years=args.years,
                start=args.start,
                seed=args.seed,
                preset=args.preset,
            )
            series = monthly_totals(harvests, area_code=args.area)
            source = "simulated_scenario"
            label = "simulated scenario"
        else:
            if _missing_database(args.db):
                return 1
            with ReadingStore(args.db) as store:
                shared = store.shared_harvests(area_code=args.area)
            if not shared:
                print(
                    f"error: no shared harvests for area {args.area!r}",
                    file=sys.stderr,
                )
                return 1
            harvests = [entry.harvest for entry in shared]
            distinct = len({record.device_id for record in harvests})
            if distinct < args.min_devices:
                raise ValueError(
                    f"area {args.area!r} has {distinct} distinct devices, fewer "
                    f"than the minimum of {args.min_devices}"
                )
            series = monthly_totals(harvests, area_code=args.area)
            source = "database"
            label = "database"
        report = build_report(
            series,
            months=args.months,
            backtest_months=args.backtest_months,
            preset=args.preset,
        )
    except (OSError, sqlite3.Error, TypeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.json:
        payload = report.to_payload()
        payload["source"] = source
        print(json.dumps(payload))
    else:
        print(format_harvest_forecast(report, source=label))
    return 0


def _serve(args: argparse.Namespace) -> int:
    """Start the ingestion API with uvicorn."""
    from .api import create_app

    uvicorn.run(create_app(args.db), host=args.host, port=args.port)
    return 0


def _report(args: argparse.Namespace) -> int:
    """Write PNG reports for the selected devices and print one path per file."""
    from .report import write_report

    try:
        paths = write_report(args.db, args.out, days=args.days, device_id=args.device)
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for path in paths:
        print(path)
    return 0


_PRICE_FLAGS: tuple[tuple[str, str], ...] = (
    ("biomass_price_per_kg", "--biomass-price-per-kg"),
    ("electricity_price_per_kwh", "--electricity-price-per-kwh"),
    ("power_w", "--power-w"),
    ("setup_cost", "--setup-cost"),
)


def _forecast(args: argparse.Namespace) -> int:
    """Estimate biomass, CO2, and money for one planned run."""
    supplied = [name for name, _ in _PRICE_FLAGS if getattr(args, name) is not None]
    if supplied and len(supplied) < len(_PRICE_FLAGS):
        missing = ", ".join(flag for name, flag in _PRICE_FLAGS if name not in supplied)
        print(
            f"error: price options must be given together; missing: {missing}",
            file=sys.stderr,
        )
        return 1
    try:
        request = ForecastInput(strain=args.strain, volume_l=args.volume_l, days=args.days)
        prices = (
            Prices(
                biomass_price_per_kg=args.biomass_price_per_kg,
                electricity_price_per_kwh=args.electricity_price_per_kwh,
                power_w=args.power_w,
                setup_cost=args.setup_cost,
                currency=args.currency,
            )
            if supplied
            else None
        )
        forecast = MechanisticForecaster().forecast(request, prices=prices)
    except (TypeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(forecast.to_payload()))
    else:
        print(format_forecast(forecast))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = sys.argv[1:] if argv is None else argv
    if not args:
        parser.print_help()
        return 0
    parsed = parser.parse_args(args)
    return parsed.handler(parsed)


if __name__ == "__main__":
    raise SystemExit(main())
