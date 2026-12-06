# CO2 fixed: method and assumptions

**What this is:** how `pbr.co2` turns optical-density readings into an estimate of how
much CO2 the culture fixed, with a low–central–high range.
**Who it is for:** anyone reading a report or dashboard from a simulated run, and
anyone checking whether the numbers are trustworthy.

Everything here describes an **estimate**. It is not a measurement of CO2 uptake, not a
verified emission reduction, and **not a certified carbon credit**. Simulated records are
marked `source="simulated"` and make no claim about a real reactor.

## The pipeline

```
OD750 readings ──calibration──▶ dry biomass (g/L) ──net change──▶ biomass produced
                                                                         │
                                           carbon fraction × 44/12 ◀────┘
                                                                         │
                                                            CO2 fixed (g), low–central–high
```

1. **OD to biomass.** Dry weight follows the device-specific calibration line:

   ```
   X [g/L] = slope [g/L per OD] × OD750 + intercept [g/L]
   ```
   Calibrated values below zero are clamped to zero, because dry weight cannot
   be negative.

   The shipped default is a placeholder: 0.4 g/L per OD750 unit (the inverse of the
   simulator's 2.5 OD units per g/L). It is marked `is_placeholder=True`, and each
   conversion or estimate emits `PlaceholderCalibrationWarning`. It must be replaced by
   a dilution-series calibration on the real device before the numbers mean anything.

2. **Net biomass produced.** For a series of readings, the estimate uses the first and
   the last reading: `ΔX = X_last − X_first`. Values in between are checked but not
   integrated. Using endpoints is deliberately conservative: if OD falls after a
   dilution and then recovers, the intermediate rise is not counted as new biomass.

3. **CO2 fixed.** Microalgal dry biomass is assumed to contain 45–55 % carbon, with 50 %
   as the central value. Converting carbon to CO2 uses the molar mass ratio
   `44 g CO2 / 12 g C ≈ 3.667`. Therefore:

   ```
   CO2 fixed [g] = biomass produced [g] × carbon fraction × 44/12
   ```

   | Carbon fraction | CO2 per g dry biomass |
   | --- | --- |
   | 45 % | 1.65 g |
   | 50 % | 1.83 g |
   | 55 % | 2.02 g |

   The 1.83 g/g central figure comes from Chisti, Y. (2007) Biodiesel from microalgae.
   *Biotechnology Advances* 25:294–306. The 45–55 % band is the assumption used to turn
   that single figure into a range.

4. **Total grams.** A per-litre result is always returned. If a culture volume is given,
   the result also includes grams: `net biomass change [g/L] × volume [L]`.

## Using it

```python
from pbr.co2 import Calibration, estimate_co2

# Example values only: not a calibration result. Replace this with a dilution
# series from your own device; is_placeholder=True keeps the warning on until
# you do.
calibration = Calibration(
    slope_g_per_l_per_od=0.42,
    intercept_g_per_l=-0.01,
    is_placeholder=True,
    calibration_id="example-illustrative",
)
estimate = estimate_co2([0.12, 0.35, 0.61], calibration=calibration, volume_l=20.0)

print(estimate.biomass_change_g_per_l)   # g/L
print(estimate.biomass_change_g)         # g in 20 L
print(estimate.co2_fixed_g)              # EstimateRange(low=..., central=..., high=...)
```

Without `volume_l`, `co2_fixed_g` and `biomass_change_g` are `None`, because the data
format does not record reactor volume.

`co2_from_biomass(grams)` converts a known dry biomass mass directly. `biomass_from_od(od,
calibration=...)` converts a single reading.

## Assumptions and limitations

- **Carbon content is an assumption, not a measurement.** The 45–55 % band is an assumed
  range for microalgae; the true value depends on strain, growth phase, and nutrient
  supply. A measured carbon content would narrow the range.
- **The calibration dominates the error.** A wrong slope changes the result
  proportionally. The placeholder slope is not a calibration result.
- **OD must be in its linear range.** Above roughly OD 1 for a 1 cm path, dilute the
  sample. `pbr.od` flags readings outside the configured limit; this module accepts
  only non-negative OD and does not re-check linearity.
- **Net, not gross, fixation.** If biomass is harvested, diluted, or dies between the
  first and last reading, the estimate undercounts gross fixation. A net decrease gives
  zero CO2 fixed (and `biomass_decreased=True`) rather than a negative number.
- **No CO2 accounting for the supply side.** CO2 added from a bottle, carbonate buffers,
  and CO2 leaving the reactor are not tracked. This is biomass-based fixation only.
- **Not a carbon credit.** There is no verification, additionality test, permanence
  guarantee, or registry submission here. Do not present these numbers as tradable
  credits or as audited climate benefits.

## Checks

`tests/test_co2.py` verifies the central 1.83 g/g factor, the 1.65–2.02 g/g range, the
ordering `low ≤ central ≤ high`, that the placeholder warning fires, calibration maths,
volume scaling, endpoint use, and that invalid inputs raise `ValueError`.