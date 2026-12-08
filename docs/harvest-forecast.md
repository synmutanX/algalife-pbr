# Harvest forecast: two simple baselines for a simulated area

**What this is:** how `python -m pbr harvest-forecast` turns a monthly harvest history into a
short forecast for one area, and how two simple baseline models scored on the last 12 months
of simulated history.
**Who it is for:** a household, school, cooperative, or reviewer who wants to see what the
forecast does, how it is checked, and what it cannot tell you.

Every number shown in this document is **simulated**. No physical reactor was built, no
harvest was weighed, and every mass here is model arithmetic from the illustrative growth
model in [growth-model.md](growth-model.md). All generated harvest records carry
`source="simulated"`. Nothing here is a real-world result or a claim of real-world accuracy.

## The simulated area scenario

The simulated scenario (the default when `--db` is not given; `--simulate` forces it)
fills one area code with six reactors for three simulated years, January 2023 through
December 2025 (36 calendar months). The area code is `demo-area` and the device ids run
from `demo-area-01` to `demo-area-06`.

Each reactor has a nominal volume of 100 L. The simulation gives each one a different seeded
volume between 80 L and 120 L, a slightly different light level, and a slightly different
temperature offset, so the six reactors do not behave identically.

The climate is an invented tropical-lowland pattern with a wet season from November to
April. Every day in a month uses that month's mean daylight PAR and mean temperature, plus
small seeded weather noise. The table is illustrative, not a climate record:

| Month | Mean daylight PAR (µmol m⁻² s⁻¹) | Mean temperature (°C) | Season |
| --- | --- | --- | --- |
| January | 380 | 27.0 | wet |
| February | 400 | 27.2 | wet |
| March | 430 | 27.5 | wet |
| April | 470 | 27.8 | wet |
| May | 530 | 28.0 | dry |
| June | 580 | 28.2 | dry |
| July | 620 | 28.2 | dry |
| August | 640 | 28.1 | dry |
| September | 610 | 28.0 | dry |
| October | 560 | 28.0 | dry |
| November | 460 | 27.6 | wet |
| December | 390 | 27.2 | wet |

The default strain is Spirulina. pH is not an independent weather input: the simulation ties
pH to the biomass in each reactor. You can switch the growth preset with `--preset chlorella`.

### Batch harvest cycles

Each reactor grows as a batch. It starts at 0.06 g/L dry biomass. When a day's simulated
biomass reaches 0.9 g/L, the simulation records one harvest for that reactor, resets it to
0.06 g/L, and starts the next batch. At most one harvest is recorded per reactor per day.

A harvest's dry mass is the simulated biomass concentration at harvest times that reactor's
volume. The wet mass is the dry mass divided by 0.2, the illustrative dry fraction (20 %
dry matter). Every event has method `simulated_threshold` and `source="simulated"`.

## The two baselines

Both baselines work on one monthly mass total for the whole area. In the simulated
scenario every harvest has a dry mass, so that total is dry mass. In database mode the
command uses dry mass only when every harvest in the history has a recorded dry mass; if
any record lacks it, the whole history uses wet mass instead. The `mass basis` line in the
output says which one is in use. They use plain `numpy` arithmetic for the sums and
errors. There is no machine-learning library and no trained model.

### Seasonal naive

The forecast for a target month is the area's harvest mass in the same calendar month one
year earlier:

```
forecast(month) = observed mass(month − 12 months)
```

This is the standard seasonal-naive baseline. It needs at least 12 months of history.

### Mechanistic climate

This baseline assumes harvest mass follows a simple climate index, scaled by one fitted
level. The climate growth index for a month is:

```
g(month) = f_light(mean PAR) × f_temperature(mean temperature)

f_light(I) = I / (K_I + I)

f_temperature(T) = exp(−((T − T_opt) / σ_T)²)
```

For the default Spirulina preset, `K_I` is 150 µmol m⁻² s⁻¹, `T_opt` is 32 °C, and `σ_T` is
8 °C. These are illustrative preset values, not measurements.

The fit uses every month in the training history and produces one non-negative number:

```
level = sum of observed monthly mass over the training months
        ÷ sum of g(month) over the same months

forecast(month) = level × g(target month)
```

pH is deliberately not part of the index. In this simulation pH follows the biomass, and an
operator manages culture pH; it is not a climate input.

## Expanding-window backtest

The command backtests both baselines on the last 12 months of history: 2025-01 through
2025-12. The first training window is the 24 months before that. For each target month, the
baseline is trained only on the months before that target, then asked to predict it. The
window grows by one month per step, and no future month is used in training.

The four error measures are:

```
MAE          = mean(|predicted − actual|)
RMSE         = square root of mean((predicted − actual)²)
relative MAE = sum(|predicted − actual|) ÷ sum(actual)
bias         = mean(predicted − actual)
```

The actual value is the area's monthly harvest mass on the basis shown in the output
(dry mass in the simulated scenario). MAE, RMSE, and bias are in grams of that basis per
month; relative MAE is a fraction of the actual mass. A positive bias means the baseline
predicted too much on average.

## Run the simulated scenario

From the repository root, with the virtual environment active:

```bash
python -m pbr harvest-forecast --area demo-area
```

Its real output on this checkout is:

```text
harvest forecast — source: simulated scenario
SIMULATED scenario output; illustrative, not measured field data
area: demo-area
history: 36 months (2023-01 to 2025-12)
mass basis: dry mass (dry_mass_g)
devices: 6
harvests: 1603 total (simulated 1603, measured 0)
backtest: 12 months, initial training window 24 months
  seasonal_naive: n=12, MAE 117.769 g, RMSE 148.531 g, relative MAE 0.026, bias +39.506 g
  mechanistic_climate: n=12, MAE 115.162 g, RMSE 138.720 g, relative MAE 0.026, bias +21.521 g
forecast: 3 months after 2025-12
  2026-01: seasonal_naive 3810.345 g, mechanistic_climate 3804.043 g
  2026-02: seasonal_naive 3719.042 g, mechanistic_climate 3978.646 g
  2026-03: seasonal_naive 4407.514 g, mechanistic_climate 4236.537 g
note: illustrative simulated baselines are estimates, not a real-world accuracy claim.
```

How to read it:

- `history` and `devices` describe the simulated record: 36 months and six reactors.
- `harvests` counts harvest events over the whole history. Here all 1603 are simulated and
  none are from real hardware.
- `backtest` is the 12-month check described above, with one line per baseline.
- `forecast` lists the next three months and both baseline predictions.

On this simulated history, both baselines have a relative MAE of about 2.6 %. The mechanistic
baseline has the lower MAE (115.162 g against 117.769 g), the lower RMSE (138.720 g against
148.531 g), and the smaller bias (+21.521 g against +39.506 g). These are errors on simulated
data. They are not evidence of real-world accuracy.

## The same result as JSON

Add `--json` to print one JSON object instead of the text report:

```bash
python -m pbr harvest-forecast --area demo-area --json
```

The output is one line. The excerpt below is shortened with `...`, but every value shown is
copied from the command's output:

```json
{"area_code": "demo-area", "mass_basis": "dry_mass_g", "history": {"months": 36, "devices": 6, "simulated_harvests": 1603, "measured_harvests": 0, "first_month": "2023-01", "last_month": "2025-12", "totals": [{"month": "2023-01", "harvests": 37, "devices": 6, "mass_g": 3722.69252473947, "simulated_harvests": 37, "measured_harvests": 0}, ...]}, "forecast": [{"month": "2026-01", "seasonal_naive_g": 3810.3453567720226, "mechanistic_g": 3804.043399004091}, ...], "backtest": {"horizon_months": 12, "initial_train_months": 24, "scores": [{"baseline": "seasonal_naive", "n": 12, "mae_g": 117.76864752035317, "rmse_g": 148.53061075368666, "relative_mae": 0.0261105916860521, "bias_g": 39.50648585413137}, {"baseline": "mechanistic_climate", "n": 12, "mae_g": 115.16241030038184, "rmse_g": 138.7197066041303, "relative_mae": 0.02553276051179239, "bias_g": 21.520658301846577}]}, "source": "simulated_scenario"}
```

`history.totals` has one object per month, and `forecast` has one object per forecast month.
`source` is `simulated_scenario` for the simulated scenario and `database` for a `--db` run.

## Read shared harvests from a database

By default the command uses the illustrative simulated scenario. Pass `--db PATH` to read
harvests from an existing SQLite database instead. The form is
`python -m pbr harvest-forecast --area AREA --db PATH`. `AREA` is a coarse area code such
as a district code. `PATH` has no default, and the command does not create the database.

For the check below, a throwaway database in `/tmp` was filled with the same six-reactor
simulated scenario under area code `ID-JB-01`. Each device was set to the cooperative tier
and given that area code. The command and its real output were:

```bash
python -m pbr harvest-forecast --area ID-JB-01 --db /tmp/hf-demo.db
```

```text
harvest forecast — source: database
area: ID-JB-01
history: 36 months (2023-01 to 2025-12)
mass basis: dry mass (dry_mass_g)
devices: 6
harvests: 1603 total (simulated 1603, measured 0)
backtest: 12 months, initial training window 24 months
  seasonal_naive: n=12, MAE 117.769 g, RMSE 148.531 g, relative MAE 0.026, bias +39.506 g
  mechanistic_climate: n=12, MAE 115.162 g, RMSE 138.720 g, relative MAE 0.026, bias +21.521 g
forecast: 3 months after 2025-12
  2026-01: seasonal_naive 3810.345 g, mechanistic_climate 3804.043 g
  2026-02: seasonal_naive 3719.042 g, mechanistic_climate 3978.646 g
  2026-03: seasonal_naive 4407.514 g, mechanistic_climate 4236.537 g
note: database-derived baselines are estimates, not a real-world accuracy claim.
```

The numbers match the simulated scenario because the database was filled with that same
simulated history. A database filled from real records would produce whatever its own history
contains.

## Privacy: area totals only

In database mode, the command follows the same area-sharing rule as `pbr aggregate`:

- only devices whose sharing tier is `cooperative` or `public` are read;
- the device must have an area code, and the command filters on the area you give;
- private devices are never counted, even if they share the area code;
- a cooperative or public device with no area code is not counted;
- at least `--min-devices` distinct devices must have shared harvests in the area. The default
  is 5, and the option itself must be at least 2. With fewer devices, the command prints an
  error and exits 1.

The output is area-level only. It reports the number of devices, the number of harvests, and
summed mass. It never prints device ids or per-device rows, in text or in JSON. The same rule
is described in [harvests.md](harvests.md#area-aggregates) and
[data-governance.md](data-governance.md).

## Limits and why there is no machine learning

The model is deliberately small:

- **Monthly climate steps.** Every day in a month uses the same mean PAR and temperature,
  plus small seeded noise. There are no heat waves, cloudy weeks, or other weather changes
  inside a month.
- **Daily timestep.** Each day is one 24-hour step at the month's mean daylight PAR. The
  day/night cycle is not resolved, and a reactor can have at most one harvest per day.
- **Illustrative parameters.** The climate table, the growth preset, the 100 L nominal
  volume, and the 0.2 dry fraction are invented starting points. They are not values from a
  built reactor.
- **One area, one history.** Both baselines use only the area's own past monthly totals. The
  mechanistic baseline fits a single level; it does not learn per-device behaviour.

A trained model would need roughly two to three years of measured harvest data from real
reactors, with real volumes, real dry fractions, and real weather. That data does not exist in
this project. Until it does, these two baselines are the benchmark any later model must beat
on the same backtest.

These numbers are simulated. They show that the code runs and that the backtest arithmetic is
consistent with the history it is given; they are not evidence of real-world accuracy. The
command forecasts one harvest mass per month, on the dry or wet basis shown in its
output. It makes no financial claim, no income estimate, and no CO2 or carbon-credit
claim.