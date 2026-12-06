"""Sensor interface shared by simulated and real PBR sensors.

Every reading is one numeric ``value`` with a ``unit``, a ``quantity`` name, a
timestamp, and its provenance: ``source="simulated"`` or ``source="measured"``.
Simulated and hardware sensors implement the same ``Sensor.read()`` method, so
callers do not change when a real probe replaces a simulated one.
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

SIMULATED = "simulated"
MEASURED = "measured"
Source = Literal["simulated", "measured"]
SOURCES: tuple[str, ...] = (SIMULATED, MEASURED)


def _text(name: str, value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string, got {value!r}")
    return value


@dataclass(frozen=True)
class Reading:
    """One sensor reading: a value, its unit, and where it came from.

    ``timestamp`` must be timezone-aware. ``source`` is ``"simulated"`` for
    readings produced by the growth simulator and ``"measured"`` for readings
    from hardware.
    """

    quantity: str
    value: float
    unit: str
    timestamp: datetime
    source: Source

    def __post_init__(self) -> None:
        object.__setattr__(self, "quantity", _text("quantity", self.quantity))
        try:
            value = float(self.value)
        except (TypeError, ValueError):
            raise ValueError(f"value must be a number, got {self.value!r}") from None
        if not math.isfinite(value):
            raise ValueError(f"value must be finite, got {value!r}")
        object.__setattr__(self, "value", value)
        object.__setattr__(self, "unit", _text("unit", self.unit))
        if not isinstance(self.timestamp, datetime):
            raise TypeError(f"timestamp must be a datetime, got {self.timestamp!r}")
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise ValueError(f"timestamp must be timezone-aware, got {self.timestamp!r}")
        if self.source not in SOURCES:
            raise ValueError(f"source must be one of {SOURCES}, got {self.source!r}")


class Sensor(ABC):
    """One sensor measuring one quantity in one unit.

    Subclasses set ``quantity``, ``unit``, and ``source`` and implement
    ``read()``. Reading may fail with ``NotImplementedError`` for hardware
    drivers that are still stubs.
    """

    quantity: str
    unit: str
    source: Source

    @abstractmethod
    def read(self) -> Reading:
        """Return one reading taken now."""

    def __repr__(self) -> str:
        return f"{type(self).__name__}(quantity={self.quantity!r}, unit={self.unit!r})"