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

from . import __version__
from .forecast import ForecastInput, MechanisticForecaster, Prices, format_forecast
from .model import PRESETS, growth
from .schema import ReadingRecord, parse_timestamp
from .sensors import simulated_sensors
from .storage import ReadingStore

DEFAULT_POST_URL = "http://127.0.0.1:8000"


def _timestamp(value: str) -> datetime:
    """Parse an ISO 8601 command-line timestamp into an aware UTC datetime."""
    try:
        return parse_timestamp(value)
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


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
    unpublish_parser.set_defaults(handler=_unpublish)

    withdraw_parser = subparsers.add_parser(
        "withdraw",
        help="delete a device's readings and publish setting",
        description=(
            "Delete every stored reading for a device and its publish setting. "
            "Other devices are untouched."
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
    except (TypeError, ValueError, OverflowError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    records.sort(key=lambda record: (record.timestamp, record.quantity))
    summary = (
        f"Simulated {len(records)} readings for device {args.device!r} "
        f"(preset={args.preset}, days={args.days}, seed={args.seed}, source=simulated)"
    )

    if args.db is not None:
        try:
            with ReadingStore(args.db) as store:
                inserted = store.insert_many(records)
                if args.publish:
                    store.set_published(args.device)
        except (OSError, sqlite3.Error) as exc:
            print(f"error: could not write {args.db}: {exc}", file=sys.stderr)
            return 1
        published_suffix = "; device published" if args.publish else ""
        print(f"{summary}; stored {inserted} in {args.db}{published_suffix}")
        return 0

    if args.post is not None:
        return _post(args.post, records, summary)

    print(
        f"{summary}. Status: nothing was stored; pass --db PATH to save to SQLite "
        "or --post to send the readings to a running API."
    )
    return 0


def _post(url: str, records: list[ReadingRecord], summary: str) -> int:
    """POST all records to ``url`` as one JSON array and report the result."""
    endpoint = url.rstrip("/") + "/readings"
    payload = [record.model_dump(mode="json") for record in records]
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
        return 1
    except (urllib.error.URLError, OSError, ValueError) as exc:
        print(f"error: could not POST to {endpoint}: {exc}", file=sys.stderr)
        return 1

    if status != 201:
        print(f"error: {endpoint} returned HTTP {status}, expected 201", file=sys.stderr)
        return 1

    try:
        inserted = json.loads(body)["inserted"]
    except (KeyError, TypeError, ValueError):
        print(f"error: invalid response from {endpoint}: {body!r}", file=sys.stderr)
        return 1

    print(f"{summary}; posted to {endpoint}; server inserted {inserted}")
    return 0


def _missing_database(path: str) -> bool:
    if Path(path).exists():
        return False
    print(f"error: database {path} does not exist", file=sys.stderr)
    return True


def _apply_publication(args: argparse.Namespace, published: bool) -> int:
    """Set one device's publish flag and report the result."""
    if _missing_database(args.db):
        return 1
    try:
        with ReadingStore(args.db) as store:
            store.set_published(args.device, published)
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if published:
        print(f"device {args.device!r}: published; its readings can appear in public exports")
    else:
        print(f"device {args.device!r}: unpublished; excluded from public exports")
    return 0


def _publish(args: argparse.Namespace) -> int:
    """Mark a device as published."""
    return _apply_publication(args, True)


def _unpublish(args: argparse.Namespace) -> int:
    """Exclude a device from public exports."""
    return _apply_publication(args, False)


def _withdraw(args: argparse.Namespace) -> int:
    """Delete a device's readings and publish setting, after confirmation."""
    if _missing_database(args.db):
        return 1
    if not args.yes:
        try:
            answer = input(
                f"device {args.device!r}: delete all readings and the publish setting? "
                "This cannot be undone. [y/N] "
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
    print(f"device {args.device!r}: withdrew {deleted} readings and its publish setting")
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
