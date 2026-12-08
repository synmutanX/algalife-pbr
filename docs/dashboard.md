# Dashboard and reports

**What this is:** how to look at a run's data — the live dashboard served by the
API, and the PNG reports written by `python -m pbr report`.
**Who it is for:** anyone checking a run, and anyone who wants a picture to share.

## Honesty rule

Every record in the database carries `source`: `simulated` or `measured`. The dashboard
and every report keep that label visible:

- The dashboard shows a fixed red banner **SIMULATED DATA** whenever the selected device
  has any simulated reading. It also labels data mixed from both sources as
  `simulated + measured (mixed)` instead of quietly treating it as measured.
- Every report figure has a provenance box: **SIMULATED DATA — not measured** for
  simulated runs, and a **Measured data** note for real readings. A device with both kinds
  is labelled as mixed.
- The CO2 panel shows an **estimate** from the OD→biomass calibration whenever there are
  at least two OD readings. The shipped calibration is a placeholder marked
  `is_placeholder: true`, and the footer of the page and of every figure says so.

Never present a simulated chart as evidence about a real reactor. It shows what the
model does, nothing more.

## Dashboard

Start the API and open `http://127.0.0.1:8000/`:

```
python -m pbr serve --db pbr.db
```

The page lists the devices in that database and draws five charts for the selected one:

| Panel | Quantity | Unit |
| --- | --- | --- |
| Optical density | `optical_density` | OD750 |
| Temperature | `temperature` | °C |
| pH | `ph` | pH |
| Light | `light` | µmol m⁻² s⁻¹ (PAR) |
| CO2 fixed (cumulative) | derived from `optical_density` | g per litre, central estimate |

The CO2 number under the last panel gives the low, central, and high estimate for the
whole series, using the 45/50/55 % carbon-content range explained in
[co2-method.md](co2-method.md). A device with fewer than two OD readings shows `n/a`.

The page is one static file (`pbr/dashboard/index.html`) with Chart.js loaded from a CDN,
so there is no build step. If the CDN is unreachable, the tables under the charts still
show the numbers.

On the optical-density chart, a dashed red line marks the configured linear-range limit
(`pbr.od.DEFAULT_LINEAR_LIMIT`, OD 1.0 by default for a 1 cm path). Points above it are
drawn as red triangles; dilute those samples before using them as biomass. Every x-axis
spans exactly the first to the last reading on that chart, and every number uses a dot
decimal (for example `0.75` and `24.5`), whatever the browser's language.

### Data source

The page reads `GET /devices` and `GET /api/device/{device_id}/series`. The second
endpoint returns the same aggregation the PNG report uses (`pbr.series.device_series`),
so the two views cannot drift apart. Its `calibration_id` and
`calibration_is_placeholder` fields describe the calibration actually used for the CO2
estimate: the shipped one is the placeholder `placeholder-od750`, and the page says so
under the CO2 panel.

The `linear_limit` field is the OD above which Beer-Lambert is assumed non-linear; the
OD chart draws it as the dashed line.

## PNG reports

```
python -m pbr report --db pbr.db --out docs/img/
```

Writes one image per device, named `<device_id>-timeseries.png` (the device id is sanitised
for the file system, and a numeric suffix avoids collisions). Options:

| Option | Meaning |
| --- | --- |
| `--db PATH` | SQLite database to read (default `pbr.db`) |
| `--out DIR` | output directory, created if missing (default `docs/img/`) |
| `--device ID` | only this device; repeatable |
| `--days N` | only the last `N` days of readings |

The demo image in `docs/img/demo-01-timeseries.png` comes from a 7-day Spirulina
simulation:

```
python -m pbr simulate --device demo-01 --days 7 --preset spirulina --seed 0 --db pbr.db
python -m pbr report --db pbr.db --out docs/img/
```

By default the run ends at the current UTC time, so the figure is dated today. Add
`--start 2024-01-01T00:00:00Z` (or another ISO 8601 time) for reproducible timestamps.

It is simulated data, and the figure says so.

## What a chart does not tell you

- A rising OD line means the model (or the probe) reports more light scattering. It
  becomes biomass only through the calibration, and the shipped calibration is a
  placeholder.
- Many readings sit above the linear range of Beer–Lambert (OD > 1 for a 1 cm path).
  Those points should be diluted and measured again before being used for biomass.
- The CO2 line is an estimate from an assumed carbon fraction. It is not a measurement of
  gas exchange and not a certified carbon credit.
