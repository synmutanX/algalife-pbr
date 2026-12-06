"""Illustrative logistic growth model for microalgae in a photobioreactor.

Everything in this module is a **simulation**. The parameters are illustrative
defaults for this project. They are not fitted to measurements from a real
reactor, and no number produced here should be read as a measured result.

The model is the logistic equation with multiplicative environmental factors:

    dX/dt = mu_max * f_light * f_temperature * f_pH * X * (1 - X / X_max)

where ``X`` is dry biomass (g/L), ``mu_max`` is the maximum specific growth rate
(1/h), ``f_light = I / (K_I + I)`` saturates with photosynthetic photon flux
density (PAR, µmol m⁻² s⁻¹), and ``f_temperature`` and ``f_pH`` are bell curves
around their optima.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

HOURS_PER_DAY = 24.0

# Fixed default start so runs share a reference time; override with ``start=``.
DEFAULT_START = datetime(2024, 1, 1, tzinfo=timezone.utc)

# Placeholder dry-weight conversion: OD750 units per (g/L) of dry biomass.
# This is a device- and strain-specific constant, not a calibration result.
PLACEHOLDER_OD_PER_BIOMASS = 2.5


def _number(name: str, value: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {number!r}")
    return number


def _positive(name: str, value: float) -> float:
    number = _number(name, value)
    if number <= 0.0:
        raise ValueError(f"{name} must be > 0, got {number!r}")
    return number


def _non_negative(name: str, value: float) -> float:
    number = _number(name, value)
    if number < 0.0:
        raise ValueError(f"{name} must be >= 0, got {number!r}")
    return number


def _ph_value(name: str, value: float) -> float:
    number = _number(name, value)
    if not 0.0 <= number <= 14.0:
        raise ValueError(f"{name} must be between 0 and 14, got {number!r}")
    return number


@dataclass(frozen=True)
class GrowthParameters:
    """Parameters of one logistic growth model.

    ``mu_max_per_hour`` is per hour. ``od_per_biomass`` converts dry biomass to an
    OD750 reading; it is a placeholder device constant, not a calibration.
    """

    mu_max_per_hour: float
    light_half_saturation_par: float
    temperature_optimum_c: float
    temperature_sigma_c: float
    ph_optimum: float
    ph_sigma: float
    biomass_max_g_per_l: float
    od_per_biomass: float = PLACEHOLDER_OD_PER_BIOMASS

    def __post_init__(self) -> None:
        object.__setattr__(self, "mu_max_per_hour", _positive("mu_max_per_hour", self.mu_max_per_hour))
        object.__setattr__(
            self,
            "light_half_saturation_par",
            _positive("light_half_saturation_par", self.light_half_saturation_par),
        )
        object.__setattr__(
            self,
            "temperature_optimum_c",
            _number("temperature_optimum_c", self.temperature_optimum_c),
        )
        object.__setattr__(
            self,
            "temperature_sigma_c",
            _positive("temperature_sigma_c", self.temperature_sigma_c),
        )
        object.__setattr__(self, "ph_optimum", _ph_value("ph_optimum", self.ph_optimum))
        object.__setattr__(self, "ph_sigma", _positive("ph_sigma", self.ph_sigma))
        object.__setattr__(
            self, "biomass_max_g_per_l", _positive("biomass_max_g_per_l", self.biomass_max_g_per_l)
        )
        object.__setattr__(self, "od_per_biomass", _positive("od_per_biomass", self.od_per_biomass))


@dataclass(frozen=True)
class Environment:
    """The growth-relevant conditions at one moment."""

    light_par: float
    temperature_c: float
    ph: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "light_par", _non_negative("light_par", self.light_par))
        object.__setattr__(self, "temperature_c", _number("temperature_c", self.temperature_c))
        object.__setattr__(self, "ph", _ph_value("ph", self.ph))


@dataclass(frozen=True)
class LightCycle:
    """Daily light cycle for an indoor reactor lit by LEDs.

    PAR follows ``sin²`` over the photoperiod: zero at sunrise and sunset, peak
    at midday. ``peak_par`` is the PAR at the culture surface, not at the lamp.
    """

    peak_par: float
    photoperiod_hours: float = 12.0
    sunrise_hour: float = 6.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "peak_par", _non_negative("peak_par", self.peak_par))
        photoperiod = _positive("photoperiod_hours", self.photoperiod_hours)
        if photoperiod > HOURS_PER_DAY:
            raise ValueError(
                f"photoperiod_hours must be <= {HOURS_PER_DAY:g}, got {photoperiod!r}"
            )
        object.__setattr__(self, "photoperiod_hours", photoperiod)
        sunrise = _number("sunrise_hour", self.sunrise_hour)
        if not 0.0 <= sunrise < HOURS_PER_DAY:
            raise ValueError(f"sunrise_hour must be in [0, 24), got {sunrise!r}")
        object.__setattr__(self, "sunrise_hour", sunrise)

    def par_at(self, hour_of_day: float) -> float:
        """Return PAR (µmol m⁻² s⁻¹) at a clock hour such as 13.5."""
        hour = _number("hour_of_day", hour_of_day)
        if self.photoperiod_hours >= HOURS_PER_DAY:
            return self.peak_par
        offset = (hour - self.sunrise_hour) % HOURS_PER_DAY
        if offset >= self.photoperiod_hours:
            return 0.0
        return self.peak_par * math.sin(math.pi * offset / self.photoperiod_hours) ** 2


@dataclass(frozen=True)
class TemperatureCycle:
    """Daily temperature swing: a cosine with its maximum at ``peak_hour``."""

    mean_c: float
    amplitude_c: float = 2.0
    peak_hour: float = 15.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "mean_c", _number("mean_c", self.mean_c))
        object.__setattr__(self, "amplitude_c", _non_negative("amplitude_c", self.amplitude_c))
        peak = _number("peak_hour", self.peak_hour)
        if not 0.0 <= peak < HOURS_PER_DAY:
            raise ValueError(f"peak_hour must be in [0, 24), got {peak!r}")
        object.__setattr__(self, "peak_hour", peak)

    def temperature_at(self, hour_of_day: float) -> float:
        """Return the air/culture temperature (°C) at a clock hour such as 15.0."""
        hour = _number("hour_of_day", hour_of_day)
        angle = 2.0 * math.pi * (hour - self.peak_hour) / HOURS_PER_DAY
        return self.mean_c + self.amplitude_c * math.cos(angle)


@dataclass(frozen=True)
class SensorNoise:
    """Standard deviations of the noise added to reported sensor readings.

    The defaults are illustrative, not measured sensor characteristics. Noise
    is applied to readings only. The hidden culture state (biomass) is
    deterministic for a fixed preset, start time, and timestep schedule.
    """

    temperature_sd_c: float = 0.2
    ph_sd: float = 0.05
    light_relative_sd: float = 0.03
    light_absolute_sd_par: float = 1.0
    optical_density_relative_sd: float = 0.02
    optical_density_absolute_sd: float = 0.01

    def __post_init__(self) -> None:
        for name in (
            "temperature_sd_c",
            "ph_sd",
            "light_relative_sd",
            "light_absolute_sd_par",
            "optical_density_relative_sd",
            "optical_density_absolute_sd",
        ):
            object.__setattr__(self, name, _non_negative(name, getattr(self, name)))


@dataclass(frozen=True)
class ReactorPreset:
    """A growth model plus the environmental schedule of one simulated reactor.

    ``ph_initial`` is the pH at ``initial_biomass_g_per_l``. As biomass grows,
    pH rises by ``ph_rise_per_biomass`` per g/L produced and is capped at
    ``ph_max``. This is a simplified proxy for CO2 consumption: the culture
    removes dissolved CO2, which raises pH.
    """

    name: str
    growth: GrowthParameters
    light: LightCycle
    temperature: TemperatureCycle
    ph_initial: float
    ph_rise_per_biomass: float
    ph_max: float = 11.0
    initial_biomass_g_per_l: float = 0.05
    noise: SensorNoise = SensorNoise()

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("name must be a non-empty string")
        if not isinstance(self.growth, GrowthParameters):
            raise TypeError("growth must be a GrowthParameters instance")
        if not isinstance(self.light, LightCycle):
            raise TypeError("light must be a LightCycle instance")
        if not isinstance(self.temperature, TemperatureCycle):
            raise TypeError("temperature must be a TemperatureCycle instance")
        if not isinstance(self.noise, SensorNoise):
            raise TypeError("noise must be a SensorNoise instance")
        object.__setattr__(self, "ph_initial", _ph_value("ph_initial", self.ph_initial))
        object.__setattr__(
            self,
            "ph_rise_per_biomass",
            _non_negative("ph_rise_per_biomass", self.ph_rise_per_biomass),
        )
        ph_max = _ph_value("ph_max", self.ph_max)
        if ph_max < self.ph_initial:
            raise ValueError(f"ph_max must be >= ph_initial, got {ph_max!r} < {self.ph_initial!r}")
        object.__setattr__(self, "ph_max", ph_max)
        object.__setattr__(
            self,
            "initial_biomass_g_per_l",
            _positive("initial_biomass_g_per_l", self.initial_biomass_g_per_l),
        )

    def ph_at(self, biomass_g_per_l: float) -> float:
        """Return the true (noise-free) pH at a given biomass."""
        biomass = _non_negative("biomass_g_per_l", biomass_g_per_l)
        produced = max(0.0, biomass - self.initial_biomass_g_per_l)
        return min(self.ph_initial + self.ph_rise_per_biomass * produced, self.ph_max)

    def environment_at(self, timestamp: datetime, biomass_g_per_l: float) -> Environment:
        """Return the true conditions at ``timestamp`` for the given biomass."""
        hour = _hour_of_day(timestamp)
        return Environment(
            light_par=self.light.par_at(hour),
            temperature_c=self.temperature.temperature_at(hour),
            ph=self.ph_at(biomass_g_per_l),
        )


@dataclass(frozen=True)
class GrowthSample:
    """One simulated observation: model state plus noisy sensor readings."""

    timestamp: datetime
    hours_since_start: float
    biomass_g_per_l: float
    optical_density: float
    temperature_c: float
    ph: float
    light_par: float


@dataclass(frozen=True)
class Simulation:
    """The result of one run. All values are simulated."""

    preset: ReactorPreset
    seed: int | None
    duration_hours: float
    timestep_hours: float
    samples: tuple[GrowthSample, ...]

    @property
    def initial(self) -> GrowthSample:
        """The first sample (t = 0)."""
        return self.samples[0]

    @property
    def final(self) -> GrowthSample:
        """The last sample."""
        return self.samples[-1]


def light_factor(light_par: float, parameters: GrowthParameters) -> float:
    """Monod light limitation ``I / (K_I + I)``, in [0, 1)."""
    light = _non_negative("light_par", light_par)
    return light / (parameters.light_half_saturation_par + light)


def temperature_factor(temperature_c: float, parameters: GrowthParameters) -> float:
    """Bell-shaped temperature response, 1.0 at the optimum."""
    temperature = _number("temperature_c", temperature_c)
    z = (temperature - parameters.temperature_optimum_c) / parameters.temperature_sigma_c
    return math.exp(-(z * z))


def ph_factor(ph: float, parameters: GrowthParameters) -> float:
    """Bell-shaped pH response, 1.0 at the optimum."""
    value = _ph_value("ph", ph)
    z = (value - parameters.ph_optimum) / parameters.ph_sigma
    return math.exp(-(z * z))


def _specific_rate_per_hour(
    environment: Environment,
    parameters: GrowthParameters,
) -> float:
    """Maximum specific growth rate after applying all environmental limits."""
    return (
        parameters.mu_max_per_hour
        * light_factor(environment.light_par, parameters)
        * temperature_factor(environment.temperature_c, parameters)
        * ph_factor(environment.ph, parameters)
    )


def growth_rate_per_hour(
    biomass_g_per_l: float,
    environment: Environment,
    parameters: GrowthParameters,
) -> float:
    """Return dX/dt (g/L per hour) at one moment.

    The rate is negative when ``biomass_g_per_l`` is above the carrying
    capacity, which lets the model relax back towards ``biomass_max_g_per_l``.
    """
    biomass = _non_negative("biomass_g_per_l", biomass_g_per_l)
    if biomass == 0.0:
        return 0.0
    rate = _specific_rate_per_hour(environment, parameters)
    return rate * biomass * (1.0 - biomass / parameters.biomass_max_g_per_l)


def advance_biomass(
    biomass_g_per_l: float,
    environment: Environment,
    parameters: GrowthParameters,
    hours: float,
) -> float:
    """Advance biomass by ``hours``, holding the environment constant.

    Uses the exact solution of the logistic equation rather than a finite
    difference step, so large timesteps stay positive and, starting below the
    carrying capacity, do not overshoot it.
    """
    biomass = _non_negative("biomass_g_per_l", biomass_g_per_l)
    duration = _non_negative("hours", hours)
    if biomass == 0.0 or duration == 0.0:
        return biomass
    rate = _specific_rate_per_hour(environment, parameters)
    if rate == 0.0:
        return biomass
    carry = parameters.biomass_max_g_per_l
    decay = math.exp(-rate * duration)
    denominator = biomass + (carry - biomass) * decay
    return carry * biomass / denominator


def simulate(
    preset: ReactorPreset,
    *,
    days: float = 7.0,
    timestep_hours: float = 1.0,
    seed: int | None = None,
    start: datetime = DEFAULT_START,
) -> Simulation:
    """Simulate one reactor for ``days`` days.

    Sampling starts at ``start`` (inclusive) and ends exactly ``days`` later.
    ``timestep_hours`` is a target; the actual step is adjusted so the run ends
    on the requested time. With the same arguments and an integer ``seed``, the
    output is reproducible.

    ``start`` must be timezone-aware. Sensor noise is seeded and affects only
    the reported readings, not the biomass state.

    Raises:
        ValueError: for invalid durations, a naive ``start``, or invalid
            parameters on the preset.
    """
    if not isinstance(preset, ReactorPreset):
        raise TypeError("preset must be a ReactorPreset instance")
    duration_hours = _positive("days", days) * HOURS_PER_DAY
    requested_step = _positive("timestep_hours", timestep_hours)
    if not isinstance(start, datetime):
        raise TypeError(f"start must be a datetime, got {start!r}")
    if start.tzinfo is None or start.utcoffset() is None:
        raise ValueError(f"start must be timezone-aware, got {start!r}")

    steps = max(1, round(duration_hours / requested_step))
    step_hours = duration_hours / steps
    rng = random.Random(seed)
    samples: list[GrowthSample] = []
    biomass = preset.initial_biomass_g_per_l

    for index in range(steps + 1):
        hours_since_start = index * step_hours
        timestamp = start + timedelta(hours=hours_since_start)
        environment = preset.environment_at(timestamp, biomass)
        samples.append(
            _sample(
                preset=preset,
                timestamp=timestamp,
                hours_since_start=hours_since_start,
                biomass=biomass,
                environment=environment,
                rng=rng,
            )
        )
        if index < steps:
            biomass = advance_biomass(biomass, environment, preset.growth, step_hours)

    return Simulation(
        preset=preset,
        seed=seed,
        duration_hours=duration_hours,
        timestep_hours=step_hours,
        samples=tuple(samples),
    )


def _hour_of_day(timestamp: datetime) -> float:
    return (
        timestamp.hour
        + timestamp.minute / 60.0
        + timestamp.second / 3600.0
        + timestamp.microsecond / 3_600_000_000.0
    )


def _sample(
    *,
    preset: ReactorPreset,
    timestamp: datetime,
    hours_since_start: float,
    biomass: float,
    environment: Environment,
    rng: random.Random,
) -> GrowthSample:
    noise = preset.noise
    light = max(
        0.0,
        environment.light_par * (1.0 + rng.gauss(0.0, noise.light_relative_sd))
        + rng.gauss(0.0, noise.light_absolute_sd_par),
    )
    temperature = environment.temperature_c + rng.gauss(0.0, noise.temperature_sd_c)
    ph = min(14.0, max(0.0, environment.ph + rng.gauss(0.0, noise.ph_sd)))
    true_optical_density = biomass * preset.growth.od_per_biomass
    optical_density = max(
        0.0,
        true_optical_density * (1.0 + rng.gauss(0.0, noise.optical_density_relative_sd))
        + rng.gauss(0.0, noise.optical_density_absolute_sd),
    )
    return GrowthSample(
        timestamp=timestamp,
        hours_since_start=hours_since_start,
        biomass_g_per_l=biomass,
        optical_density=optical_density,
        temperature_c=temperature,
        ph=ph,
        light_par=light,
    )