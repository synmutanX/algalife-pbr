# Yield calculator: biomass, CO2, and money

**What this is:** how `python -m pbr forecast` estimates the dry biomass a reactor of a
given size and strain could produce over a number of days, and — only when you supply the
money inputs — what that biomass might earn and what running it might cost. Every result is an
estimate from a simulation, not a measurement and not a business plan.
**Who it is for:** a household, school, or cooperative asking "how much would this reactor
make?", and anyone checking what the estimate includes and what it leaves out.

## Inputs

The calculator starts from one of the two growth presets described in
[growth-model.md](growth-model.md). You choose the strain, the culture volume, and the
length of the run. The money inputs are optional.

| Input | What it means | Default |
| --- | --- | --- |
| strain | growth preset to simulate: `spirulina` or `chlorella` | `spirulina` |
| volume in litres | culture volume the biomass estimate is scaled to | required |
| days | length of the run, in days | required |
| biomass price per kg | money you would receive for one kilogram of dry biomass | none |
| electricity price per kWh | money you pay for one kilowatt-hour | none |
| average power W | average electrical power the reactor draws while running | none |
| setup cost | one-off money spent to build or buy the reactor | none |
| currency | short label printed with money results, for example `IDR` | `IDR` |

The volume and the number of days must be finite and greater than zero. The strain must
be one of the names above; an unknown name is rejected with a message listing the
choices.

In the HTTP API, `GET /forecast` also caps the volume at 1,000,000 L and the run at
365 days as a resource guard. The CLI applies no such cap.

**There are no default prices.** The tool never looks up market prices, electricity
tariffs, or exchange rates. A price is only the number you type. The currency is a label
only: it is printed with the results and never converted. Supplying prices does not make
the result a market quote.

## How the biomass estimate works

Biomass follows the logistic growth model in [growth-model.md](growth-model.md). That
model is illustrative: its parameters are starting points, not values measured from a
reactor.

For one request, the calculator runs the model three times:

1. copy the chosen preset and set its maximum specific growth rate to 0.8 times the
   preset value;
2. run it again at 1.0 times the preset value;
3. run it once more at 1.2 times the preset value.

Each run uses a one-hour timestep and the same fixed seed (`seed=0`). The first run gives
the low estimate, the second the central estimate, and the third the high estimate. The
same request always produces the same numbers.

For each run, the dry biomass produced is:

```
biomass produced [g] = (final concentration [g/L] − initial concentration [g/L]) × volume [L]
```

If a run ends below its starting concentration, the produced biomass for that scenario is
reported as zero rather than a negative mass. The starting concentration comes from the
preset, and the final concentration is the last simulated value.

The three results form a **scenario band**, not a confidence interval. A confidence
interval would need repeated real runs, a measured spread, and a statistical model. This
band exists only because the growth rate was varied by a fixed amount; it says "the
answer moves roughly this much if growth is slower or faster than the preset", nothing
more. There is no measured variance behind it.

## How the CO2 estimate works

The CO2 estimate reuses the biomass result. Each scenario's produced biomass, in grams,
is multiplied by a CO2-per-biomass factor:

| Carbon content of dry biomass | CO2 fixed per gram of dry biomass |
| --- | --- |
| 45 % | 1.65 g/g |
| 50 % | 1.83 g/g |
| 55 % | 2.02 g/g |

So the low biomass scenario is paired with 1.65 g/g, the central with 1.83 g/g, and the
high with 2.02 g/g. The factors come from assuming that dry microalgal biomass contains
45/50/55 % carbon and converting carbon to CO2 with the molar mass ratio 44/12. The
central 1.83 g/g figure is the Chisti (2007) reference already cited in
[co2-method.md](co2-method.md); the 45–55 % range is an assumption used to widen it.

This is an estimate of carbon bound in biomass. It is not a certified carbon credit, not
a verified emission reduction, and not a measurement of gas exchange.

## Money estimates

The money block is calculated only when **all four** money inputs are supplied: biomass
price per kg, electricity price per kWh, average power in watts, and setup cost. When none
of them is supplied, the money section is omitted entirely — no rows, no zeros, no guessed
prices. The tool has no price data of its own, and showing a zero or a placeholder would
look like a result. The notes attached to the forecast say that no prices were supplied.
Supplying only some of the four money inputs is an error rather than a partial money
block; see [How to run it](#how-to-run-it).

With all four money inputs, the formulas are:

```
revenue        = biomass produced [g] / 1000 × biomass price per kg
running cost   = average power [W] / 1000 × (days × 24) × electricity price per kWh
net gain       = revenue − running cost − setup cost
payback [days] = setup cost / ((central revenue − running cost) / days)
```

Revenue is calculated once per scenario, so it too is a low/central/high range.
Running cost is a single number for the whole run: the assumed power draw is constant.
Net gain can be negative — the reactor may cost more to run than the biomass is worth —
so it is reported as a signed low/central/high range without a floor at zero.

Simple payback uses the central revenue, subtracts the electricity cost, and divides by
the number of days to get an average daily net gain. If that daily net gain is zero or
negative, no payback time is reported; the forecast says the central run does not
recover its electricity cost. Payback ignores labour, consumables, and financing, and
the tool says so next to the number.

Payback is a repeat-run calculation: it assumes the same batch is repeated and that
the average daily net gain stays the same, so the payback time can be longer than the
run you asked about.

## What the estimate leaves out

- **Labour, consumables, land, maintenance, depreciation, taxes, financing, inflation,
  and currency conversion.** None of these are modelled or priced. Running cost is
  electricity only, next to a one-off setup cost.
- **Power is an average you supply.** The calculator does not know your pump, lamp, or
  controller. A real reactor's draw changes with light schedule, aeration, and weather.
- **The growth model is illustrative.** It omits light penetration, nutrient limits,
  CO2 transfer, contamination, and other effects listed in
  [growth-model.md](growth-model.md).
- **Simulation cannot tell you how a real reactor will behave.** Simulated output cannot
  validate a real reactor, a real yield, or a real electricity bill.
- **Money results are estimates, not financial advice or investment returns.** A positive
  net gain in the model is not a promise that a physical reactor will earn it.

## Changing the model later

There is no machine-learning model here, and nothing has been trained on simulated data.
The default is `MechanisticForecaster`, which runs the growth model described above.

`pbr/forecast.py` defines a `Forecaster` interface with one method:
`forecast(request, *, prices=None) -> Forecast`. Any object with that method can be
passed to code that expects a forecaster. If real, experimentally measured data become
available, a model trained on those data can implement the same interface and replace
`MechanisticForecaster` without changing the inputs, the output fields, or the CLI. Until
then, the mechanistic calculator is the only implementation, and its `source` field stays
`"simulated"`.

## How to run it

### Command line

The smallest request:

```
python -m pbr forecast --volume-l 20 --days 7 --strain spirulina
```

With all four money inputs, add the four flags (and optionally the currency label).
Replace the `YOUR_...` placeholders with your own numbers; the tool has no default prices
to fall back on:

```
python -m pbr forecast --volume-l 20 --days 7 --strain spirulina \
  --biomass-price-per-kg YOUR_PRICE_PER_KG \
  --electricity-price-per-kwh YOUR_PRICE_PER_KWH \
  --power-w YOUR_AVERAGE_WATTS \
  --setup-cost YOUR_SETUP_COST \
  --currency IDR
```

`--json` prints one JSON object instead of the plain-text summary, for scripts and
dashboards. Its `source` field is `"simulated"` and its `money` field is `null` when no
prices were given.

If only some of the four money flags are present, the command stops with
`error: ...` on stderr, names the missing flags, and returns exit code 1. An unknown
strain or a non-numeric value is rejected by the argument parser. A numeric value that
is zero, negative, or not finite is rejected by the calculator, which prints
`error: ...` on stderr and returns 1.

### HTTP API

Start the API and request the endpoint:

```
python -m pbr serve
GET /forecast?strain=spirulina&volume_l=20&days=7
```

The optional money query parameters are `biomass_price_per_kg`,
`electricity_price_per_kwh`, `power_w`, and `setup_cost`, plus `currency`. Supplying only
some of the four money inputs is a **422 error**; the request is rejected rather than
returning a money block built from a partial set of inputs.
Supplying none returns a forecast with `money: null`.

### Dashboard

The dashboard has a small forecast form that sends the same request and shows the
resulting summary on the page:

```
python -m pbr serve
```

Then open `http://127.0.0.1:8000/`. The form takes the same inputs as the command line —
strain, volume, days, prices, power, setup cost, and the currency label — and, like the
CLI, it has no default money values: the four optional money fields start blank.
