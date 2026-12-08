"""HTTP API for reading ingestion, querying, export, and forecasting.

``create_app`` builds a FastAPI application over a SQLite database. Each
request gets its own :class:`~pbr.storage.ReadingStore`; SQLite connections
are never shared across requests.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime
from importlib.resources import files
from io import StringIO
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse

from . import __version__
from .aggregate import DEFAULT_MIN_DEVICES, aggregate_harvests
from .forecast import ForecastInput, MechanisticForecaster, Prices
from .schema import HarvestRecord, ReadingRecord, format_timestamp, parse_timestamp
from .series import device_series
from .storage import ReadingStore

ReadingPayload = ReadingRecord | list[ReadingRecord]
HarvestPayload = HarvestRecord | list[HarvestRecord]

# The forecaster is deterministic and stateless, so one instance serves all requests.
_forecaster = MechanisticForecaster()

_FORECAST_PRICE_PARAMS = (
    "biomass_price_per_kg",
    "electricity_price_per_kwh",
    "power_w",
    "setup_cost",
)


async def _get_store(request: Request) -> AsyncIterator[ReadingStore]:
    with ReadingStore(request.app.state.db_path) as store:
        yield store


Store = Annotated[ReadingStore, Depends(_get_store)]


def _query_timestamp(value: str | None, name: str) -> datetime | None:
    if value is None:
        return None
    try:
        return parse_timestamp(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"invalid {name}: {exc}") from exc


def create_app(db_path: str | Path = "pbr.db") -> FastAPI:
    """Build an application that stores readings at ``db_path``."""
    app = FastAPI(title="PBR readings API", version=__version__)
    app.state.db_path = db_path

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.post("/readings", status_code=201)
    async def create_readings(payload: ReadingPayload, store: Store) -> dict[str, int]:
        records = [payload] if isinstance(payload, ReadingRecord) else payload
        return {"inserted": store.insert_many(records)}

    @app.get("/readings")
    async def list_readings(
        store: Store,
        device_id: str | None = None,
        quantity: str | None = None,
        start: str | None = None,
        end: str | None = None,
        limit: int | None = Query(default=None, ge=0),
    ) -> list[dict[str, object]]:
        start_time = _query_timestamp(start, "start")
        end_time = _query_timestamp(end, "end")
        records = store.query(
            device_id=device_id,
            quantity=quantity,
            start=start_time,
            end=end_time,
            limit=limit,
            public_only=device_id is None,
        )
        return [record.model_dump(mode="json") for record in records]

    @app.post("/harvests", status_code=201)
    async def create_harvests(payload: HarvestPayload, store: Store) -> dict[str, int]:
        records = [payload] if isinstance(payload, HarvestRecord) else payload
        return {"inserted": store.add_harvests(records)}

    @app.get("/harvests")
    async def list_harvests(
        store: Store,
        device_id: str | None = None,
        start: str | None = None,
        end: str | None = None,
        limit: int | None = Query(default=None, ge=0),
    ) -> list[dict[str, object]]:
        start_time = _query_timestamp(start, "start")
        end_time = _query_timestamp(end, "end")
        records = store.harvests(
            device_id=device_id,
            start=start_time,
            end=end_time,
            limit=limit,
            public_only=device_id is None,
        )
        return [record.model_dump(mode="json") for record in records]

    @app.get("/aggregates")
    async def list_aggregates(
        store: Store,
        period: Literal["week", "month"],
        area: str | None = None,
        min_devices: int = Query(default=DEFAULT_MIN_DEVICES, ge=2),
    ) -> dict[str, object]:
        try:
            report = aggregate_harvests(
                store, area_code=area, period=period, min_devices=min_devices
            )
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return report.to_payload()

    @app.get("/devices")
    async def list_devices(store: Store) -> list[dict[str, object]]:
        return [
            {
                "device_id": summary.device_id,
                "readings": summary.readings,
                "first_timestamp": format_timestamp(summary.first_timestamp),
                "last_timestamp": format_timestamp(summary.last_timestamp),
                "quantities": list(summary.quantities),
                "sharing_tier": summary.sharing_tier,
                "area_code": summary.area_code,
            }
            for summary in store.devices()
        ]

    @app.get("/export.csv", response_class=Response)
    async def export_csv(store: Store) -> Response:
        buffer = StringIO()
        store.export_csv(buffer)
        return Response(
            content=buffer.getvalue(),
            media_type="text/csv",
            headers={
                "Content-Disposition": 'attachment; filename="pbr-readings.csv"',
            },
        )

    @app.get("/api/device/{device_id}/series")
    async def get_device_series(device_id: str, store: Store) -> dict[str, object]:
        try:
            series = device_series(store, device_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=404,
                detail=f"unknown device {device_id!r}: no readings stored for it",
            ) from exc
        return series.to_payload()

    @app.get("/", response_class=HTMLResponse)
    async def dashboard() -> HTMLResponse:
        html = files("pbr.dashboard").joinpath("index.html").read_text(encoding="utf-8")
        return HTMLResponse(content=html)


    @app.get("/forecast")
    async def get_forecast(
        volume_l: float = Query(gt=0, le=1_000_000),
        days: float = Query(gt=0, le=365),
        strain: str = "spirulina",
        biomass_price_per_kg: float | None = Query(default=None, ge=0),
        electricity_price_per_kwh: float | None = Query(default=None, ge=0),
        power_w: float | None = Query(default=None, ge=0),
        setup_cost: float | None = Query(default=None, ge=0),
        currency: str = "IDR",
    ) -> dict[str, object]:
        provided = [
            value is not None
            for value in (biomass_price_per_kg, electricity_price_per_kwh, power_w, setup_cost)
        ]
        if any(provided) and not all(provided):
            missing = [
                name
                for name, given in zip(_FORECAST_PRICE_PARAMS, provided, strict=True)
                if not given
            ]
            raise HTTPException(
                status_code=422,
                detail=f"supply all four price parameters or none; missing: {', '.join(missing)}",
            )
        try:
            prices = None
            if all(provided):
                prices = Prices(
                    biomass_price_per_kg=biomass_price_per_kg,
                    electricity_price_per_kwh=electricity_price_per_kwh,
                    power_w=power_w,
                    setup_cost=setup_cost,
                    currency=currency,
                )
            request = ForecastInput(strain=strain, volume_l=volume_l, days=days)
            forecast = _forecaster.forecast(request, prices=prices)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return forecast.to_payload()

    return app


__all__ = ["create_app"]
