"""Simulated sensors that replay samples from the growth simulator.

Every reading produced here is simulated: values come from
``pbr.model.simulate`` and each ``Reading`` carries ``source="simulated"``.
No hardware is touched and nothing is measured.
"""

from __future__ import annotations

import operator
from abc import abstractmethod
from collections.abc import Iterator

from ..model import GrowthSample, Simulation
from .base import SIMULATED, Reading, Sensor


class SimulatedSensor(Sensor):
    """A sensor whose readings come from one ``Simulation``.

    The sensor keeps a cursor into ``simulation.samples``. ``read()`` returns
    the sample at that cursor; ``advance()`` moves the cursor forward and
    ``reset()`` moves it back to the first sample. ``readings()`` replays all
    samples without changing the cursor.
    """

    source = SIMULATED

    def __init__(self, simulation: Simulation, *, index: int = 0) -> None:
        """Create a sensor over ``simulation``, positioned at ``index``.

        Raises:
            TypeError: if ``simulation`` is not a ``Simulation``.
            ValueError: if ``index`` is outside ``0 .. len(samples) - 1``.
        """
        if not isinstance(simulation, Simulation):
            raise TypeError(f"simulation must be a Simulation, got {simulation!r}")
        if not isinstance(index, int):
            raise TypeError(f"index must be an int, got {index!r}")
        if not 0 <= index < len(simulation.samples):
            raise ValueError(
                f"index must be in 0..{len(simulation.samples) - 1}, got {index}"
            )
        self._simulation = simulation
        self._index = index

    @property
    def index(self) -> int:
        """Position of the sample returned by the next ``read()``."""
        return self._index

    @property
    def sample(self) -> GrowthSample:
        """The ``GrowthSample`` at the current cursor."""
        return self._simulation.samples[self._index]

    def advance(self, steps: int = 1) -> None:
        """Move the cursor forward by ``steps`` samples.

        Raises:
            TypeError: if ``steps`` is not an integer.
            ValueError: if ``steps`` is negative.
            IndexError: if the move would pass the last sample; the cursor is
                left unchanged in that case.
        """
        try:
            count = operator.index(steps)
        except TypeError:
            raise TypeError(f"steps must be an int, got {steps!r}") from None
        if count < 0:
            raise ValueError(f"steps must be >= 0, got {count}")
        target = self._index + count
        if target >= len(self._simulation.samples):
            raise IndexError(
                f"advance by {count} would pass the last sample "
                f"(index {len(self._simulation.samples) - 1})"
            )
        self._index = target

    def reset(self) -> None:
        """Move the cursor back to the first sample."""
        self._index = 0

    def read(self) -> Reading:
        """Return a reading for the sample at the current cursor."""
        return self._reading(self.sample)

    def readings(self) -> Iterator[Reading]:
        """Yield readings for every sample, starting at index 0.

        The cursor is not changed, so the caller can continue using
        ``read()`` and ``advance()`` as before.
        """
        for sample in self._simulation.samples:
            yield self._reading(sample)

    def _reading(self, sample: GrowthSample) -> Reading:
        """Build the simulated ``Reading`` for one sample."""
        return Reading(
            quantity=self.quantity,
            value=self._value(sample),
            unit=self.unit,
            timestamp=sample.timestamp,
            source=SIMULATED,
        )

    @abstractmethod
    def _value(self, sample: GrowthSample) -> float:
        """Extract this sensor's quantity from ``sample``."""


class SimulatedODSensor(SimulatedSensor):
    """Simulated optical density at 750 nm."""

    quantity = "optical_density"
    unit = "OD750"

    def _value(self, sample: GrowthSample) -> float:
        return sample.optical_density


class SimulatedTemperatureSensor(SimulatedSensor):
    """Simulated culture temperature in degrees Celsius."""

    quantity = "temperature"
    unit = "°C"

    def _value(self, sample: GrowthSample) -> float:
        return sample.temperature_c


class SimulatedPHSensor(SimulatedSensor):
    """Simulated culture pH."""

    quantity = "ph"
    unit = "pH"

    def _value(self, sample: GrowthSample) -> float:
        return sample.ph


class SimulatedLightSensor(SimulatedSensor):
    """Simulated photosynthetically active radiation on the culture."""

    quantity = "light"
    unit = "µmol m-2 s-1"

    def _value(self, sample: GrowthSample) -> float:
        return sample.light_par


def simulated_sensors(simulation: Simulation) -> tuple[SimulatedSensor, ...]:
    """Return one of each simulated sensor, all at the first sample.

    The order is OD, temperature, pH, and light.
    """
    return (
        SimulatedODSensor(simulation),
        SimulatedTemperatureSensor(simulation),
        SimulatedPHSensor(simulation),
        SimulatedLightSensor(simulation),
    )
