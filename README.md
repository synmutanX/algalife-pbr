# AlgaLife PBR

An open, low-cost, portable photobioreactor for growing microalgae on rooftops and in small spaces.

AlgaLife PBR is a community-owned photobioreactor project for rooftops, schools, and small
cooperatives in Indonesia. It is designed to grow Spirulina or Chlorella in a small culture
volume and to log the conditions that matter for growth: light, temperature, pH, optical
density, and CO2.
The data format is open and documented, so a household, a class, or a cooperative can keep its
own records and check them, including an estimate of how much CO2 the culture fixed. The design
uses cheap, easy-to-find parts so that a reactor can be built and repaired locally.

## Why

Indonesia holds some of the world's richest microalgae biodiversity, yet only a few people
know how to grow or use it, and researchers trained in microalgae cultivation struggle to find
work in the field. I first worked with microalgae in the lab, culturing *Euglena* and
*Navicula* for biomass [as a biology student at Universitas Gadjah Mada]. In 2023 I turned
that interest into AlgaLife, a capstone project at Bangkit Academy (Google Indonesia), and
later started Spiruchips, a small Spirulina-based snack business. Along the way I learned
that the barrier is rarely interest: the equipment is expensive and closed, and growers have
no simple way to measure their own results or to trust anyone else's numbers. AlgaLife PBR is
my answer: a low-cost reactor that a household, a school or a cooperative can build, repair
and own, with open data they can check for themselves. Microalgae can be harvested many times
from the same small space and stacked vertically without opening new land, and a network of
such reactors could also create work for the microalgae researchers Indonesia already has.

![Dashboard from a 7-day simulated run, with a red SIMULATED DATA banner](docs/img/dashboard.png)

The screenshot above shows the dashboard after the quickstart run. Its data is simulated.

## Status

The simulation and a reference hardware design are in place; the hardware build is next. No
physical reactor has been built or tested, and every reading in this repository is simulated.
Each simulated record says so through `source="simulated"`, and the dashboard shows a red
**SIMULATED DATA** banner. The OD to biomass calibration is a placeholder, 0.4 g/L per OD750
unit, until a dilution series is done on a real device. Treat every simulated reading and
model result here as illustrative, not as a fact about a real culture.

Device sharing is private by default. Each device has a sharing tier: private,
cooperative, or public, and only devices in the public tier appear in public exports.
Cooperative and public devices with an area code also feed area harvest totals; private
devices never do.

The software was built with an AI coding agent under Sofyan's direction; its task list and
logs are in [`dev-notes/`](dev-notes/README.md).

## Quickstart

From the repository root (Python 3.10 or newer):

```bash
python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
python -m pbr simulate --device demo-01 --days 7 --db pbr.db --publish
python -m pbr serve
```

Then open http://127.0.0.1:8000/ in a browser. Leave the server running, and press Ctrl+C when
done. On Windows, activate the environment with `.venv\Scripts\activate` instead of the
`. .venv/bin/activate` part of the first command.

The first command creates a virtual environment and installs the package plus development
tools. The second writes seven days of simulated readings for `demo-01` to `pbr.db` and
sets the device's sharing tier to public through the `--publish` alias, so the public
export endpoints include its readings. See [docs/data-governance.md](docs/data-governance.md)
for the three sharing tiers and how to withdraw data. The third starts the local API and
dashboard on port 8000. It binds to
127.0.0.1 only and has no authentication.

With the server still running in another terminal, try:

```bash
python -m pbr report --db pbr.db --out docs/img/
python -m pbr forecast --volume-l 20 --days 14
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/export.csv
```

## What it does

- **Growth simulator.** `python -m pbr simulate` runs an illustrative logistic model with
  day/night light, temperature swing, drifting pH, and seeded sensor noise. The presets are
  starting points, not measurements, and every record is marked `source="simulated"`.
- **Optical density from blank and sample.** `pbr.od.optical_density(I0, I)` computes
  `OD = log10(I0 / I)` from a blank (medium only) and a sample reading taken with the same LED
  and light path. Zero or negative readings are rejected, and results outside the linear range
  are flagged.
- **Open data format.** One reading is one row with eight fields: `timestamp`, `device_id`,
  `quantity`, `value`, `unit`, `source`, `calibration_id`, and `firmware_version`. `source` is
  mandatory and has no default. See [docs/data-schema.md](docs/data-schema.md) and
  [docs/data-schema.json](docs/data-schema.json).
- **SQLite storage.** Readings live in a local SQLite file, with JSON and CSV import/export.
- **API and dashboard.** The local FastAPI server exposes `GET /health`, `POST /readings`,
  `GET /readings`, `GET /devices`, `GET /export.csv`, `GET /forecast`, `GET /aggregates`,
  and `GET /api/device/{device_id}/series`. `GET /readings` without `device_id` returns only
  public-tier devices; `GET /readings?device_id=X` returns that device, whatever its
  tier. The dashboard is served at `/`.
- **CSV export.** `GET /export.csv` returns readings from public-tier devices only as CSV,
  so they can be opened in a spreadsheet or checked with other tools. See
  [docs/data-governance.md](docs/data-governance.md).
- **Area harvest totals.** `python -m pbr aggregate --area ID-JB-01 --period month` and
  `GET /aggregates` sum harvest masses per area code and period. A group is one area code
  in one week or month. Periods are UTC: weeks start on Monday and months are calendar
  months. Only cooperative and public devices with an area code are counted; private
  devices are never counted, and devices without an area code are excluded. Groups with
  fewer than 5 distinct devices (the default) are suppressed entirely, so their totals
  are not returned; the minimum is adjustable but cannot be below 2. This is a group
  view, not a public row export: it returns totals, never device ids or per-device rows.
  Simulated and measured harvest counts are reported separately, so simulated records stay
  visible. See [docs/harvests.md](docs/harvests.md#area-aggregates).
- **Your data, your choice.** Devices are private by default and have a sharing tier:
  private, cooperative, or public. Only devices in the public tier appear in public
  exports. Cooperative and public devices are counted in area harvest aggregates when
  they have an area code, but only as group totals. `python -m pbr share`
  sets the tier and an optional coarse area code such as a district code, never GPS
  coordinates. Every tier change appends a local consent record, and `publish` and
  `unpublish` are aliases for the public and private tiers. `withdraw` asks for
  confirmation, then deletes a device's readings, harvests, sharing setting, and
  consent records; add `--yes` in scripts. See
  [docs/data-governance.md](docs/data-governance.md).
- **CO2 estimate.** The central value is 1.83 g CO2 fixed per gram of dry biomass
  (Chisti, Y. (2007) Biodiesel from microalgae, Biotechnology Advances 25:294-306). The
  1.65 to 2.02 g/g range comes from an assumed 45 to 55 percent carbon content. It is an
  estimate with a range, not a certified carbon credit.
- **Forecast calculator.** `python -m pbr forecast` estimates biomass, CO2, and money for a
  planned run. Biomass price, electricity price, power draw, and setup cost are user inputs
  with no defaults. It is not financial advice.
- **Harvest forecast baselines.** `python -m pbr harvest-forecast --area demo-area`
  forecasts monthly harvest mass for a simulated six-reactor area and backtests two simple
  baselines. See [docs/harvest-forecast.md](docs/harvest-forecast.md); outputs are simulated
  illustrative baselines, not real-world accuracy claims.

## How it works

- **Optical density** uses Beer-Lambert, `OD = log10(I0 / I)`, with `I0` from a blank and `I`
  from the culture. See [docs/optical-density.md](docs/optical-density.md).
- **Growth** follows a logistic curve with light, temperature, and pH factors, so the growth
  trajectory reacts to its environment instead of drawing random numbers. See
  [docs/growth-model.md](docs/growth-model.md).
- **CO2 fixed** comes from the estimated change in dry biomass, converted with a carbon
  fraction. See [docs/co2-method.md](docs/co2-method.md). The OD to biomass step uses a
  placeholder calibration of 0.4 g/L per OD750 unit, marked `is_placeholder: true`; it must be
  replaced after a dilution series on a real device.

## Folder map

| Path | What is in it |
| --- | --- |
| `pbr/` | Python package: data schema, growth model, OD maths, SQLite store, API, CLI, dashboard |
| `tests/` | pytest suite for the package, API, CLI, and report code |
| `docs/` | Methods, data format, safety, calibration, and example images |
| `hardware/` | Reference BOM, wiring, and assembly notes for the 5 L bench reactor |
| `firmware/` | ESP32 MicroPython logger stub, marked UNTESTED ON HARDWARE |
| `legacy/OD/` | Historical v0 sketch from November 2024, kept unmodified |
| `legacy/nightlight/`, `legacy/nighlight-server/` | Earlier sketches, kept unmodified |
| `logs/` | Overnight runner logs, gitignored |
| `dev-notes/` | The AI coding agent's task list, logs, and reports, kept for transparency |

More detail: [hardware/BOM.md](hardware/BOM.md), [hardware/wiring.md](hardware/wiring.md),
[hardware/assembly.md](hardware/assembly.md), and [docs/sensors.md](docs/sensors.md).

## Original v0 sketch

`legacy/OD/` is the original v0 prototype from November 2024: a pure random-number simulation
whose OD formula (`2 - I0/I`) is wrong and can produce negative optical density. It is kept
unmodified for history. The correct method is in
[docs/optical-density.md](docs/optical-density.md).

## Roadmap

Apart from the simulator and the design documents, nothing here has been built or measured:
no reactor exists, and no reading in this repository comes from a real culture.

**Now**

- Simulation, CLI, API, dashboard, reports, and the documented data format.
- Reference hardware design: parts list, wiring, and assembly notes.
- A firmware stub that builds records in the open format.

**Next — the 12-month plan**

- Build two or three reference reactors from [hardware/BOM.md](hardware/BOM.md) and run them.
- Calibrate optical density to dry weight on each reactor with a dilution series, and replace
  the placeholder calibration.
- Run a pilot with community partners in Indonesia.
- Build a cooperative sync server so cooperative-tier data from many reactors can be
  aggregated.
- Record harvests from real runs.
- Run workshops and write Indonesian-language documentation.

**Later**

- Assemble and sell kits through a social enterprise.
- Train a time-series model once two to three years of measured data exist.
- Reach carbon-market-grade measurement.

## Reports

![Example report figure from a 7-day simulated Spirulina run](docs/img/demo-01-timeseries.png)

Example `python -m pbr report` output from a 7-day simulated Spirulina run. The command writes
one PNG per device with OD750, temperature, pH, light, and cumulative CO2 charts. Every figure
states whether its readings are simulated or measured, and the dashboard shows the same series.

## Contributing

- Run the tests: `.venv/bin/python -m pytest -q`
- Run the linter: `.venv/bin/ruff check .`
- Keep the honesty rule: simulated records must carry `source="simulated"`, and simulated data
  must never be relabelled as measured.
- Open an issue before large changes, so the design stays small and reviewable.
- The data format is documented in [docs/data-schema.md](docs/data-schema.md); update the
  schema, the doc, and the tests together when the format changes.

## Licences

- **Code** (`pbr/`, `firmware/`, `tests/`): MIT Licence, see [LICENSE](LICENSE).
- **Hardware design** (`hardware/`): CERN Open Hardware Licence v2, Strongly Reciprocal
  (CERN-OHL-S-2.0), see [hardware/LICENSE](hardware/LICENSE). Anyone may build, modify and
  sell the reactor; anyone who distributes a modified design must share it under the same licence.
- **Documentation and shared data** (`docs/`, demo data): Creative Commons Attribution 4.0
  (CC-BY-4.0), see [docs/DATA-LICENSE.txt](docs/DATA-LICENSE.txt). Data from each reactor
  belongs to whoever runs it, and they choose whether to share it
  (see [docs/data-governance.md](docs/data-governance.md)).

These licences cover the designs, code and data, not the AlgaLife name.
BOM prices are rough estimates, so check them locally.

## Ringkasan (Bahasa Indonesia)

AlgaLife PBR adalah photobioreactor murah dan portabel untuk menanam mikroalga (Spirulina atau
Chlorella) di atap, sekolah, dan koperasi kecil di Indonesia. Alat ini dirancang untuk dimiliki
bersama oleh komunitas dan untuk mencatat kondisi pertumbuhan seperti suhu, pH, cahaya, dan
optical density.
Data disimpan dalam format terbuka, jadi rumah tangga bisa memiliki dan memeriksa datanya
sendiri, termasuk perkiraan CO2 yang terikat. Penerbitan data bersifat pilihan (opt-in):
perangkat privat secara bawaan, dan pemilik dapat menarik kembali (withdraw) datanya kapan
saja. Panduan lengkapnya ada di [docs/data-governance.md](docs/data-governance.md). Saat ini
proyek masih di tahap simulasi dan desain hardware; belum ada reaktor fisik yang dibangun
atau diuji. Semua catatan pengukuran di repositori ini adalah data simulasi, dan setiap
catatan simulasi ditandai `source="simulated"`. Cara menjalankan dengan cepat, dari folder
repo: (1) buat virtualenv dan pasang paket, (2) jalankan simulasi 7 hari dan terbitkan
perangkat demo, (3) jalankan server. Setelah itu buka http://127.0.0.1:8000/ di browser, dan
tekan Ctrl+C untuk berhenti. Format data terbuka punya delapan kolom, dan kolom `source`
wajib diisi. Lisensi: kode MIT, desain hardware CERN-OHL-S-2.0, dokumentasi dan data bersama CC-BY-4.0. Harga di
BOM hanyalah perkiraan, jadi periksa harga di toko lokal.

Panduan langkah demi langkah dalam Bahasa Indonesia ada di
[docs/panduan-id.md](docs/panduan-id.md): cara mencoba simulator, membaca dashboard, arti
label SIMULATED, ringkasan kalibrasi, kepemilikan data, dan keselamatan.
