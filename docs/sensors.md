# Sensors

**What this is:** the sensor interface behind AlgaLife PBR, the simulated sensors that
replay growth-model output, and what a reading means.
**Who it is for:** anyone reading sensor data, writing a hardware driver, or connecting
sensors to the rest of the reactor.

## The interface

Every sensor implements `read()` and returns a `Reading`. A reading carries one numeric
`value`, the `quantity` it measures, its `unit`, a timezone-aware `timestamp`, and its
`source`: `"simulated"` or `"measured"`. `Reading` rejects empty strings, non-finite
values, naive timestamps, and unknown sources.

`Sensor` is the common base class. Subclasses set `quantity`, `unit`, and `source` and
implement `read()`, so code that consumes readings does not change when a simulated
sensor is replaced by a real probe.

## Simulated sensors

The simulated sensors in `pbr.sensors.simulated` replay the samples produced by
`pbr.model.simulate`. They touch no hardware, and every reading they return is
`source="simulated"`.

| Sensor | `quantity` | `unit` |
| --- | --- | --- |
| `SimulatedODSensor` | `optical_density` | `OD750` |
| `SimulatedTemperatureSensor` | `temperature` | `°C` |
| `SimulatedPHSensor` | `ph` | `pH` |
| `SimulatedLightSensor` | `light` | `µmol m-2 s-1` |

`simulated_sensors(simulation)` returns one of each in that order. Each sensor holds a
cursor into `simulation.samples`: `read()` returns the current sample, `advance()` moves
forward, `reset()` returns to the first sample, and `readings()` replays every sample
from the start without moving the cursor.

The values are illustrative model output, not measurements. See
[the growth model](growth-model.md) for what the simulation does and does not include.

## Hardware drivers

Hardware drivers use the same interface but are untested stubs: they are not connected
to a real reactor and have not been validated against one.

The stubs live in `pbr.sensors.drivers`: `PhotodiodeODSensor`,
`DS18B20TemperatureSensor`, `AnalogPHSensor`, and `SCD4xCO2Sensor`. They import
without any hardware attached, but `read()` raises `NotImplementedError`. The ESP32
MicroPython logger in `firmware/esp32_micropython/main.py` is also untested on hardware.
