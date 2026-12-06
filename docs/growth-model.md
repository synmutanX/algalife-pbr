# Growth model

**What this is:** the illustrative growth model behind `pbr simulate`, how its
environment changes over a day, and what it does not include.
**Who it is for:** anyone reading the simulated data, teachers using the simulator in a
class, and developers calibrating the model against a real reactor later.

Everything in this document describes a **simulation**. No growth data from a real
reactor was used. The parameters are illustrative starting points, not measurements.

## The equation

Biomass `X` (dry mass, g/L) follows a logistic growth equation with three
environmental limits:

```
dX/dt = mu_max · f_light · f_temperature · f_pH · X · (1 − X / X_max)
```

- `mu_max` (1/h) is the specific growth rate when light, temperature, and pH are all
  ideal.
- `f_light = I / (K_I + I)` rises and then saturates as light `I`
  (µmol m⁻² s⁻¹, PAR) increases. `K_I` is the light level where growth is half of
  its light-saturated value.
- `f_temperature = exp(−((T − T_opt) / σ_T)²)` is a bell curve around the optimum
  temperature `T_opt`.
- `f_pH = exp(−((pH − pH_opt) / σ_pH)²)` is a bell curve around the optimum pH.
- `X_max` is the carrying capacity in the model (g/L). It stands in for nutrient,
  light-penetration, and CO2 limits that are not modelled separately.

The code advances the logistic part with its exact solution for each timestep, so
biomass never becomes negative and, starting below `X_max`, does not overshoot it.

## Presets

`pbr.model.presets` ships two presets. The optimum temperature and pH values come
from the project brief; the other values are guesses chosen to make a seven-day
simulation readable.

| Preset | `mu_max` (1/h) | `K_I` (µmol m⁻² s⁻¹) | `T_opt` | `σ_T` | `pH_opt` | `σ_pH` | `X_max` | Start biomass |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Spirulina | 0.09 | 150 | 32 °C | 8 °C | 9.5 | 0.9 | 1.2 g/L | 0.06 g/L |
| Chlorella | 0.11 | 120 | 27 °C | 7 °C | 7.5 | 0.8 | 2.0 g/L | 0.08 g/L |

`python -m pbr simulate` uses these presets. To change a value, copy the preset and
edit the fields; do not tune the shipped defaults to make one experiment look good.

## Day and night

Each simulated day has a light period of 12 hours starting at 06:00. PAR follows
`sin²`, so it is zero at sunrise and sunset and peaks at midday. The default peak is
450 µmol m⁻² s⁻¹ for Spirulina and 400 for Chlorella, specified at the culture
surface. These are model inputs, not lamp specs; a real reactor needs a light
measurement.

Temperature follows a cosine: the default means are 30 °C (Spirulina) and 26 °C
(Chlorella), with a daily swing of ±2.5 °C and ±3 °C. The maximum is at 15:00.

## pH drift

The culture removes dissolved CO2 as it grows. That raises pH. The model ties pH to
biomass produced:

```
pH = min(pH_initial + k_pH · max(0, X − X_initial), pH_max)
```

`k_pH` is `ph_rise_per_biomass` in the preset. It is a simplification: real pH also
depends on alkalinity, aeration, and the CO2 supply. The cap `pH_max` stands in for a
carbonate buffer or a controller that prevents further rise.

The `max(0, ...)` keeps pH at its starting value if biomass falls below the
starting biomass.

Because pH feeds back into growth, a reactor can slow down even before it reaches
`X_max`. The Spirulina preset starts at pH 9.2, close to its optimum of 9.5, and
drifts towards 10 as the culture densifies.

## Sensor noise

Readings of light, temperature, pH, and OD750 carry Gaussian noise with the standard
deviations in `SensorNoise`. Noise affects only the readings. The hidden biomass
trajectory is deterministic, so two runs with the same preset, start time, and
timestep schedule have identical biomass; the seed changes only the readings.

Every sample has a timestamp (UTC by default), `hours_since_start`, the true biomass,
and the four noisy readings: OD750, temperature, pH, and PAR. The OD conversion is a
placeholder (`od_per_biomass = 2.5` OD750 units per g/L, equivalent to 0.4 g/L per OD750
unit). It is a device- and strain-specific number and **must be replaced by a
calibration** before any reading is used for real biomass.

## What is not modelled

The model is deliberately small. It does **not** include:

- photoinhibition or light penetration into a dense culture;
- nutrient limitation (nitrogen, phosphorus), salinity, or evaporation;
- CO2 mass transfer, aeration, or mixing;
- contamination, grazing, or biofilm on the walls;
- a feedback controller for pH, temperature, or light.

Simulated values are useful for software testing, teaching, and comparing scenarios.
They are not evidence that a physical reactor will behave the same way.

## Try it

```python
from pbr.model import SPIRULINA, simulate

run = simulate(SPIRULINA, days=7, seed=42)
print(run.final.biomass_g_per_l, run.final.optical_density, run.final.ph)
```

The result is a `Simulation` with one `GrowthSample` per timestep. All values are
simulated; the `source` field for these readings is `simulated` when they are stored
or published.

## Checks

`tests/test_growth.py` verifies the three promises of this model:

- biomass rises and then plateaus near `X_max`;
- the same seed gives the same output;
- growth is slower at temperatures far from the optimum.

It also checks day/night light, the daily temperature swing, the pH cap, input
validation, and that noise changes readings but not the culture state.