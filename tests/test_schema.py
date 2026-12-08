"""Tests for the open reading schema: required provenance and UTC timestamps."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from pbr.schema import (
    HARVEST_FIELDS,
    HarvestRecord,
    ReadingRecord,
    format_timestamp,
    parse_timestamp,
)

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "docs" / "data-schema.json"
HARVEST_SCHEMA_PATH = (
    Path(__file__).resolve().parents[1] / "docs" / "harvest-schema.json"
)

UTC = timezone.utc
T0 = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
HT0 = datetime(2026, 1, 1, tzinfo=UTC)


def fields(**overrides: object) -> dict[str, object]:
    """A complete, valid reading payload, with optional overrides."""
    payload: dict[str, object] = {
        "timestamp": T0,
        "device_id": "demo-01",
        "quantity": "optical_density",
        "value": 0.42,
        "unit": "OD750",
        "source": "simulated",
        "calibration_id": None,
        "firmware_version": "sim-0.1.0",
    }
    payload.update(overrides)
    return payload


def harvest_fields(**overrides: object) -> dict[str, object]:
    """A complete, valid harvest payload, with optional overrides."""
    payload: dict[str, object] = {
        "timestamp": HT0,
        "device_id": "demo-01",
        "wet_mass_g": 2.5,
        "dry_mass_g": 0.5,
        "method": "simulated_threshold",
        "source": "simulated",
    }
    payload.update(overrides)
    return payload


def test_source_is_required() -> None:
    payload = fields()
    del payload["source"]
    with pytest.raises(ValidationError, match="source"):
        ReadingRecord.model_validate(payload)


def test_source_is_required_in_json_too() -> None:
    payload = fields()
    del payload["source"]
    with pytest.raises(ValidationError, match="source"):
        ReadingRecord.model_validate_json(
            '{"timestamp": "2026-01-02T03:04:05Z", "device_id": "demo-01",'
            ' "quantity": "ph", "value": 9.1, "unit": "pH",'
            ' "calibration_id": null, "firmware_version": "sim-0.1.0"}'
        )


def test_unknown_source_is_rejected() -> None:
    with pytest.raises(ValidationError, match="source"):
        ReadingRecord.model_validate(fields(source="estimated"))


def test_timestamp_is_normalised_to_utc() -> None:
    reading = ReadingRecord.model_validate(
        fields(timestamp=datetime(2026, 1, 2, 10, 4, 5, tzinfo=timezone(timedelta(hours=7))))
    )
    assert reading.timestamp == T0
    assert reading.timestamp.tzinfo is UTC
    assert format_timestamp(reading.timestamp) == "2026-01-02T03:04:05Z"
    assert reading.model_dump(mode="json")["timestamp"] == "2026-01-02T03:04:05Z"


def test_naive_timestamp_is_rejected() -> None:
    with pytest.raises(ValidationError, match="timezone-aware"):
        ReadingRecord.model_validate(fields(timestamp=datetime(2026, 1, 2, 3, 4, 5)))


def test_parse_timestamp_accepts_z_and_offsets() -> None:
    assert parse_timestamp("2026-01-02T03:04:05Z") == T0
    assert parse_timestamp("2026-01-02T10:04:05+07:00") == T0
    assert parse_timestamp("2026-01-02T03:04:05+00:00") == T0
    assert parse_timestamp(T0) == T0


def test_parse_timestamp_rejects_bad_input() -> None:
    with pytest.raises(ValueError, match="ISO 8601"):
        parse_timestamp("yesterday")
    with pytest.raises(ValueError, match="empty"):
        parse_timestamp("  ")
    with pytest.raises(TypeError):
        parse_timestamp(1735787045)  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_values_are_rejected(value: float) -> None:
    with pytest.raises(ValidationError):
        ReadingRecord.model_validate(fields(value=value))


@pytest.mark.parametrize("name", ["device_id", "quantity", "unit", "firmware_version"])
@pytest.mark.parametrize("value", ["", "   "])
def test_blank_text_fields_are_rejected(name: str, value: str) -> None:
    with pytest.raises(ValidationError, match=name):
        ReadingRecord.model_validate(fields(**{name: value}))


def test_calibration_id_is_nullable_but_not_blank() -> None:
    assert ReadingRecord.model_validate(fields()).calibration_id is None
    reading = ReadingRecord.model_validate(fields(calibration_id="cal-od-2026-01"))
    assert reading.calibration_id == "cal-od-2026-01"
    for blank in ("", "  "):
        with pytest.raises(ValidationError, match="calibration_id"):
            ReadingRecord.model_validate(fields(calibration_id=blank))


def test_extra_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        ReadingRecord.model_validate(fields(note="not part of the schema"))


def test_json_round_trip_preserves_every_field() -> None:
    reading = ReadingRecord.model_validate(
        fields(
            timestamp=datetime(2026, 1, 2, 10, 4, 5, 123456, tzinfo=timezone(timedelta(hours=7))),
            device_id="demo-02",
            quantity="temperature",
            value=24.6,
            unit="°C",
            source="measured",
            calibration_id="cal-temp-2026-01",
            firmware_version="pbr-fw-0.1.0",
        )
    )
    restored = ReadingRecord.model_validate_json(reading.model_dump_json())
    assert restored == reading


def test_is_simulated_tracks_source() -> None:
    assert ReadingRecord.model_validate(fields(source="simulated")).is_simulated
    assert not ReadingRecord.model_validate(fields(source="measured")).is_simulated


def test_published_json_schema_matches_model() -> None:
    published = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert published == ReadingRecord.model_json_schema()


def test_harvest_fields_are_in_export_order() -> None:
    assert HARVEST_FIELDS == (
        "timestamp",
        "device_id",
        "wet_mass_g",
        "dry_mass_g",
        "method",
        "source",
    )


def test_harvest_parses_and_normalises_timestamp() -> None:
    harvest = HarvestRecord.model_validate(
        harvest_fields(timestamp="2026-01-01T07:00:00+07:00")
    )
    assert harvest.timestamp == HT0
    assert harvest.dry_mass_g == 0.5
    assert harvest.model_dump(mode="json") == {
        "timestamp": "2026-01-01T00:00:00Z",
        "device_id": "demo-01",
        "wet_mass_g": 2.5,
        "dry_mass_g": 0.5,
        "method": "simulated_threshold",
        "source": "simulated",
    }


def test_harvest_dry_mass_is_optional() -> None:
    payload = harvest_fields()
    del payload["dry_mass_g"]
    assert HarvestRecord.model_validate(payload).dry_mass_g is None
    assert HarvestRecord.model_validate(harvest_fields(dry_mass_g=None)).dry_mass_g is None


def test_harvest_source_is_required() -> None:
    payload = harvest_fields()
    del payload["source"]
    with pytest.raises(ValidationError, match="source"):
        HarvestRecord.model_validate(payload)


def test_harvest_unknown_source_is_rejected() -> None:
    with pytest.raises(ValidationError, match="source"):
        HarvestRecord.model_validate(harvest_fields(source="estimated"))


def test_harvest_dry_mass_above_wet_mass_is_rejected() -> None:
    with pytest.raises(ValidationError, match="dry_mass_g"):
        HarvestRecord.model_validate(harvest_fields(wet_mass_g=0.5, dry_mass_g=0.6))
    HarvestRecord.model_validate(harvest_fields(wet_mass_g=0.5, dry_mass_g=0.5))


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("wet_mass_g", 0.0),
        ("wet_mass_g", -1.0),
        ("dry_mass_g", 0.0),
        ("dry_mass_g", -0.1),
        ("wet_mass_g", float("nan")),
        ("wet_mass_g", float("inf")),
        ("dry_mass_g", float("nan")),
        ("dry_mass_g", float("inf")),
    ],
)
def test_invalid_harvest_masses_are_rejected(name: str, value: float) -> None:
    with pytest.raises(ValidationError, match=name):
        HarvestRecord.model_validate(harvest_fields(**{name: value}))


@pytest.mark.parametrize("name", ["device_id", "method"])
@pytest.mark.parametrize("value", ["", "   "])
def test_blank_harvest_text_fields_are_rejected(name: str, value: str) -> None:
    with pytest.raises(ValidationError, match=name):
        HarvestRecord.model_validate(harvest_fields(**{name: value}))


def test_harvest_extra_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        HarvestRecord.model_validate(harvest_fields(note="not part of the schema"))


def test_harvest_naive_timestamp_is_rejected() -> None:
    with pytest.raises(ValidationError, match="timezone-aware"):
        HarvestRecord.model_validate(
            harvest_fields(timestamp=datetime(2026, 1, 1, 0, 0, 0))
        )


def test_harvest_json_round_trip_preserves_every_field() -> None:
    harvest = HarvestRecord.model_validate(harvest_fields(dry_mass_g=None))
    assert HarvestRecord.model_validate_json(harvest.model_dump_json()) == harvest


def test_harvest_is_simulated_tracks_source() -> None:
    assert HarvestRecord.model_validate(harvest_fields(source="simulated")).is_simulated
    assert not HarvestRecord.model_validate(
        harvest_fields(source="measured")
    ).is_simulated


def test_published_harvest_json_schema_matches_model() -> None:
    published = json.loads(HARVEST_SCHEMA_PATH.read_text(encoding="utf-8"))
    assert published == HarvestRecord.model_json_schema()