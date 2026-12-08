"""Open data schema for photobioreactor readings and harvest events.

The reading format is long/tidy: one record per reading, with the time, device,
quantity, value, unit, provenance (``source``), calibration, and firmware
version. A record is either ``source="simulated"`` or ``source="measured"``;
the field is required so every record declares whether it is simulated model
output or a measured value.

A harvest record is one biomass removal from a reactor, with wet and dry mass
and the same required provenance.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_serializer,
    field_validator,
    model_validator,
)

SIMULATED = "simulated"
MEASURED = "measured"
Source = Literal["simulated", "measured"]
SOURCES: tuple[str, ...] = (SIMULATED, MEASURED)
HARVEST_FIELDS: tuple[str, ...] = (
    "timestamp",
    "device_id",
    "wet_mass_g",
    "dry_mass_g",
    "method",
    "source",
)

Text = Annotated[str, StringConstraints(min_length=1)]


def as_utc(value: datetime) -> datetime:
    """Return ``value`` converted to UTC, rejecting naive datetimes."""
    if not isinstance(value, datetime):
        raise TypeError(f"timestamp must be a datetime, got {value!r}")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"timestamp must be timezone-aware, got {value!r}")
    return value.astimezone(timezone.utc)


def parse_timestamp(value: str | datetime) -> datetime:
    """Parse an ISO 8601 string (or accept a datetime) and return UTC.

    ``Z`` is accepted as a UTC suffix, including on Python 3.10 where
    ``datetime.fromisoformat`` does not understand it.
    """
    if isinstance(value, datetime):
        return as_utc(value)
    if not isinstance(value, str):
        raise TypeError(f"timestamp must be a string or datetime, got {value!r}")
    text = value.strip()
    if not text:
        raise ValueError("timestamp must not be empty")
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f"timestamp must be ISO 8601, got {value!r}") from None
    return as_utc(parsed)


def format_timestamp(value: datetime) -> str:
    """Format a datetime as canonical ISO 8601 UTC, e.g. ``...T12:00:00Z``."""
    return as_utc(value).isoformat().replace("+00:00", "Z")


class ReadingRecord(BaseModel):
    """One reading in the open PBR data format.

    ``timestamp`` is normalised to UTC. ``source`` is required: a record
    without it is invalid, so every record declares whether it is simulated
    or measured.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        title="PBR reading",
        json_schema_extra={"$schema": "https://json-schema.org/draft/2020-12/schema"},
    )

    timestamp: datetime = Field(
        description="Reading time. Normalised to UTC; ISO 8601 when serialised.",
    )
    device_id: Text = Field(
        description="Identifier of the reactor or logger that produced the reading.",
    )
    quantity: Text = Field(
        description=(
            "Physical quantity, e.g. optical_density, temperature, ph, light, "
            "co2_ppm."
        ),
    )
    value: float = Field(
        allow_inf_nan=False,
        description="Numeric value in the unit given by the unit field.",
    )
    unit: Text = Field(
        description="Unit label, e.g. OD750, °C, pH, µmol m-2 s-1, ppm.",
    )
    source: Source = Field(
        description=(
            "Provenance: simulated (from pbr.model) or measured (from hardware). "
            "Required; there is no default."
        ),
    )
    calibration_id: Text | None = Field(
        default=None,
        description=(
            "Identifier of the calibration used, or null when the quantity was "
            "not calibrated."
        ),
    )
    firmware_version: Text = Field(
        description=(
            "Firmware or simulator version that produced the reading. For "
            "simulated data this identifies the simulator, not a device."
        ),
    )

    @field_validator("timestamp")
    @classmethod
    def _normalise_timestamp(cls, value: datetime) -> datetime:
        return as_utc(value)

    @field_validator("device_id", "quantity", "unit", "firmware_version")
    @classmethod
    def _reject_blank(cls, value: str, info: ValidationInfo) -> str:
        if not value.strip():
            raise ValueError(f"{info.field_name} must not be blank")
        return value

    @field_validator("calibration_id")
    @classmethod
    def _reject_blank_calibration(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("calibration_id must be null or a non-empty string")
        return value

    @field_serializer("timestamp", when_used="json")
    def _serialise_timestamp(self, value: datetime) -> str:
        return format_timestamp(value)

    @property
    def is_simulated(self) -> bool:
        """Whether this record came from the simulator."""
        return self.source == SIMULATED


class HarvestRecord(BaseModel):
    """One harvest event in the open PBR data format.

    ``timestamp`` is normalised to UTC. ``source`` is required, exactly as for
    readings. ``dry_mass_g`` is optional, but when both masses are given the
    dry mass must not exceed the wet mass.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        title="PBR harvest",
        json_schema_extra={"$schema": "https://json-schema.org/draft/2020-12/schema"},
    )

    timestamp: datetime = Field(
        description="Harvest time. Normalised to UTC; ISO 8601 when serialised.",
    )
    device_id: Text = Field(
        description="Identifier of the reactor the biomass came from.",
    )
    wet_mass_g: float = Field(
        gt=0,
        allow_inf_nan=False,
        description="Wet mass collected, in grams.",
    )
    dry_mass_g: float | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
        description=(
            "Dry mass, in grams, or null when it was not determined. Must not "
            "exceed wet_mass_g."
        ),
    )
    method: Text = Field(
        description="How the harvest was taken, e.g. simulated_threshold.",
    )
    source: Source = Field(
        description=(
            "Provenance: simulated (from pbr.model) or measured (from hardware). "
            "Required; there is no default."
        ),
    )

    @field_validator("timestamp")
    @classmethod
    def _normalise_timestamp(cls, value: datetime) -> datetime:
        return as_utc(value)

    @field_validator("device_id", "method")
    @classmethod
    def _reject_blank(cls, value: str, info: ValidationInfo) -> str:
        if not value.strip():
            raise ValueError(f"{info.field_name} must not be blank")
        return value

    @model_validator(mode="after")
    def _dry_mass_not_above_wet(self) -> HarvestRecord:
        if self.dry_mass_g is not None and self.dry_mass_g > self.wet_mass_g:
            raise ValueError(
                "dry_mass_g must not exceed wet_mass_g, got "
                f"{self.dry_mass_g!r} > {self.wet_mass_g!r}"
            )
        return self

    @field_serializer("timestamp", when_used="json")
    def _serialise_timestamp(self, value: datetime) -> str:
        return format_timestamp(value)

    @property
    def is_simulated(self) -> bool:
        """Whether this record came from the simulator."""
        return self.source == SIMULATED