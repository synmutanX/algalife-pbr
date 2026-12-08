# NIGHT_LOG

## Log

### Task 1 — Project skeleton

- Created `pyproject.toml` (setuptools package `pbr`; deps fastapi, uvicorn, pydantic,
  numpy, matplotlib; dev extra pytest, httpx, ruff), `pbr/__init__.py`,
  `pbr/__main__.py`, `tests/test_smoke.py`, empty `docs/`, `hardware/`, `firmware/`
  (with `.gitkeep`), and root `.gitignore`.
- Created `.venv` with Python 3.14.4 and installed the package editable with dev extras.
- Checks: `.venv/bin/python -m pytest -q` → 3 passed; `.venv/bin/python -m pbr --help`
  → exit 0.
- Uncertain: only Python 3.14 is installed here, so `requires-python = ">=3.10"` is not
  tested on older versions. The old top-level README is untouched (Task 11 rewrites it).

### Task 2 — Correct optical density

- Added `pbr/od.py`: `optical_density(blank, sample, *, linear_limit=1.0)` returns an
  `OpticalDensity` (value, inputs, `in_linear_range`, `below_detection`), and
  `average_blank()` averages replicate blank readings. Zero/negative/NaN/infinite
  intensities and non-positive limits raise `ValueError`.
- Added `tests/test_od.py` (33 cases): I = I0 → 0, I = I0/10 → 1.0, I = I0/100 → 2.0
  flagged out of range, OD never negative for I ≤ I0, invalid input raises.
- Added `docs/optical-density.md`, including why the v0 `2 - I0/I` formula was wrong
  (blank returns 1, negative for I > I0/2, inverted response).
- Checks: `.venv/bin/python -m pytest -q` → 36 passed; `ruff check pbr tests` → clean.
- Uncertain: samples brighter than the blank are clamped to OD 0.0 and flagged
  (`below_detection=True`) instead of raising, to tolerate sensor noise. Say if you would
  rather the measurement be rejected outright.

### Task 3 — Growth simulator

- Added `pbr/model/`: `growth.py` (logistic model, Monod light, bell-shaped
  temperature and pH responses, 12 h sin² day/night cycle, daily temperature swing,
  pH drift tied to biomass, exact logistic step), `presets.py` (`SPIRULINA`,
  `CHLORELLA`, `get_preset`), and `__init__.py`.
- Seeded Gaussian noise is applied to reported OD750, temperature, pH, and PAR; the
  biomass state stays deterministic, so the same seed reproduces a run exactly.
- Added `tests/test_growth.py` (47 cases), added `docs/growth-model.md`, and updated
  `pyproject.toml` to package all `pbr.*` subpackages.
- Checks: `.venv/bin/python -m pytest -q` → 83 passed; `ruff check pbr tests` →
  clean; the built wheel contains `pbr/model/*`.
- Uncertain: the 7-day Spirulina run reaches ~0.77 g/L of a 1.2 g/L carrying
  capacity; the plateau test uses 18 days. Kept the illustrative growth rate rather
  than speeding it up to make a 7-day chart look saturated.

### Task 4 — Sensor interface, simulated sensors, hardware stubs

- Added `pbr/sensors/base.py` (`Sensor` ABC + frozen `Reading` with quantity, value,
  unit, aware timestamp, `source` simulated/measured) and `pbr/sensors/__init__.py`.
- Added `pbr/sensors/simulated.py`: cursor-based `SimulatedSensor` plus OD750,
  temperature, pH, and PAR sensors and a `simulated_sensors()` factory; every reading
  comes from `pbr.model` and is `source="simulated"`.
- Added `pbr/sensors/drivers/` stubs (`PhotodiodeODSensor`, `DS18B20TemperatureSensor`,
  `AnalogPHSensor`, `SCD4xCO2Sensor`). Each module starts with `UNTESTED ON HARDWARE`,
  imports no hardware library, and `read()` raises `NotImplementedError`.
- Added `firmware/esp32_micropython/main.py`: untested MicroPython logger that POSTs one
  measured record per sensor to `POST /readings`; pH stays uncalibrated until a two-point
  calibration is filled in; the stub calls `ntptime.settime()` before logging.
- Added `tests/test_sensors.py` (18 tests), `tests/test_drivers.py` (4 tests), and
  `docs/sensors.md`.
- Checks: `.venv/bin/python -m pytest -q` → 105 passed; `ruff check pbr tests` and
  `ruff check firmware/esp32_micropython/main.py` clean; firmware byte-compiles.
- Uncertain: unit labels (`OD750`, `°C`, `pH`, `µmol m-2 s-1`, `ppm`) are display
  strings, not UCUM; Task 5's schema should reuse them verbatim. The firmware posts a
  single record per request, so Task 6's `POST /readings` must accept single records.

### Task 5 — Open data schema and storage

- Added `pbr/schema.py`: `ReadingRecord` pydantic model with the eight fields from
  AGENTS.md, required `source`, UTC-normalised ISO 8601 timestamps, finite values,
  non-blank text, and rejected unknown fields. The canonical source constants
  (`simulated`, `measured`) now live here; `pbr/sensors/base.py` imports them.
- Added `pbr/storage.py`: SQLite `readings` table with a source check and indexes;
  `insert`/`insert_many`, `count`, filtered `query` (device, quantity, inclusive time
  range, limit), `export_json`/`export_csv`, `import_json`/`import_csv`, and context
  manager support including `":memory:"`.
- Added generated `docs/data-schema.json` (JSON Schema draft 2020-12) and
  `docs/data-schema.md` (field table, JSON and CSV examples, SQLite layout, and why
  `source` is mandatory).
- Added `tests/test_schema.py` and `tests/test_storage.py`: missing/unknown source
  rejected, UTC normalisation, finite values, blank text, extra fields, JSON and CSV
  round trips, query filters, and a check that the published JSON Schema matches the
  model.
- Checks: `.venv/bin/python -m pytest -q` → 137 passed;
  `.venv/bin/ruff check pbr tests` → clean; the docs example ran successfully.
- Uncertain: `firmware_version` is required for simulated records too (AGENTS.md marks
  only `calibration_id` as nullable); tests use `sim-0.1.0`. JSON export is a bare
  array and CSV import requires all eight columns but ignores extras.

### Task 6 — Ingestion API

- Added `pbr/api.py`: `create_app(db_path)` builds the FastAPI app. Routes: `GET /health`
  (`{"status": "ok", "version": ...}`), `POST /readings` (one record or an array,
  atomic via `insert_many`, 201 `{"inserted": N}`, any invalid record rejects the whole
  request with 422), `GET /readings` (device, quantity, inclusive start/end, limit >= 0;
  malformed timestamps are 422), `GET /devices` (per-device count, first/last timestamp,
  sorted quantities), `GET /export.csv` (`text/csv`, attachment filename
  `pbr-readings.csv`). One `ReadingStore` per request through a dependency, so SQLite
  connections are never shared; no database is opened at import.
- Added `DeviceSummary` and `ReadingStore.devices()` in `pbr/storage.py`, one
  `GROUP BY device_id` query instead of loading every row in Python.
- Added `simulate` and `serve` subcommands in `pbr/__main__.py`. `simulate` builds
  `ReadingRecord`s from `pbr.sensors.simulated` (always `source="simulated"`,
  `calibration_id=None`), with `--device`, `--days`, `--preset`, `--seed`, `--start`,
  `--firmware-version`, and exactly one of `--db PATH` or `--post [URL]`; posting uses
  stdlib `urllib` and one JSON array. `serve` runs `uvicorn.run(create_app(db), ...)`.
- Added `tests/test_api.py` (15 tests), `tests/test_cli.py` (8 tests), and three
  `devices()` tests in `tests/test_storage.py`.
- Checks: `.venv/bin/python -m pytest -q` → 163 passed; `.venv/bin/ruff check pbr tests` →
  clean. End-to-end: started `python -m pbr serve` on a free port, ran
  `python -m pbr simulate --device demo-01 --days 7 --post`, which reported 676 inserted;
  `GET /health`, `GET /devices`, filtered `GET /readings`, `GET /export.csv` (676 rows),
  and a missing-`source` POST answered 422; `simulate --db` stored 100 rows for one day.
- Uncertain: `--post` sends one batch in a single request, so a large multi-week run is one
  big JSON body (676 records for 7 days). Task 8's dashboard and Task 7's CO2 estimate can
  read the same SQLite file. No authentication: the API is for a local or trusted LAN only.

### Task 7 — CO2 estimate module

- Added `pbr/co2.py`: `Calibration` (linear `g/L = slope * OD + intercept`, clamped at
  zero, `is_placeholder`), `PLACEHOLDER_CALIBRATION` (0.4 g/L per OD750, the inverse of
  the growth model's 2.5 OD/g), `PlaceholderCalibrationWarning` (once per conversion or
  estimate), `EstimateRange`, `CO2Estimate`, `biomass_from_od`, `co2_from_biomass`, and
  `estimate_co2(od_values, *, calibration, volume_l=None)`.
- Carbon fractions 45/50/55 % × 44/12 give 1.65/1.83/2.02 g CO2 per g dry biomass.
  `estimate_co2` uses the first and last reading only, always returns per-litre results,
  returns total grams only with `volume_l`, and reports `biomass_decreased` with zero
  CO2 rather than a negative value.
- Added `tests/test_co2.py` (34 tests): 1.83 central factor and 1.65–2.02 range,
  low ≤ central ≤ high ordering, linear scaling, calibration maths and clamping, volume
  scaling, endpoint use, falling/flat series, placeholder warning fires exactly once and
  not at all for a real calibration, and invalid OD/volume/calibration input raises.
- Added `docs/co2-method.md`: method diagram, formula, the 1.65/1.83/2.02 table, the
  Chisti (2007) reference, limitations, and an explicit "not a certified carbon credit".
- Checks: `.venv/bin/python -m pytest -q` → 197 passed; `.venv/bin/ruff check pbr tests` →
  clean; the `docs/co2-method.md` example printed 0.206 g/L, 4.116 g in 20 L, and CO2
  6.79–8.30 g (central 7.55 g).
- Uncertain: no CLI or API exposure yet, since the task did not ask for it. `estimate_co2`
  takes raw OD floats; Task 8's dashboard and Task 9's forecaster must supply the OD
  series (from `pbr.storage`) and a calibration.

### Task 8 — Dashboard + report

- Added `pbr/series.py`: one per-device aggregation shared by the page and the PNGs.
  `device_series(store, device_id)` returns a `DeviceSeries` with the four charted
  quantities (`optical_density`, `temperature`, `ph`, `light`), the net CO2 estimate from
  `pbr.co2.estimate_co2`, a cumulative central-estimate series, and a `source` of
  `simulated`, `measured`, or `mixed` (mixed is flagged as simulated, never as measured).
  `to_payload()` is the JSON contract behind `GET /api/device/{id}/series`.
- Added `pbr/dashboard/index.html` (+ `pbr/dashboard/__init__.py`), served at `GET /`
  through `importlib.resources`: device picker, five Chart.js charts (OD750, temperature,
  pH, PAR, cumulative CO2), sticky red **SIMULATED DATA** banner for simulated or mixed
  devices, CO2 low/central/high text with `n/a` fallback, empty-state card, per-panel number
  tables, and a plain-English footer (estimate, placeholder calibration, not a carbon
  credit). Chart.js comes from a CDN; no build step. Package data added to `pyproject.toml`.
- Added `pbr/report.py`: `write_report(db_path, out_dir, *, days=None, device_id=None)`
  writes one PNG per device with five stacked panels, a provenance banner
  (`SIMULATED DATA — not measured` / `MIXED DATA` / `Measured data`), a period title, and
  the placeholder-calibration footnote. Matplotlib Agg only; output is deterministic.
  `python -m pbr report [--db PATH] [--out DIR] [--device ID] [--days N]` prints one path
  per PNG, and exits 1 with `error: ...` on a missing DB or unknown device.
- Added `tests/test_series.py` (11), `tests/test_dashboard.py` (12), `tests/test_report.py`
  (21): aggregation and payload contract, measured/mixed labelling, 404 and empty-state
  paths, PNG magic bytes and banner text, `--days` window, deterministic output, CLI exit
  codes.
- Committed `docs/img/demo-01-timeseries.png` from a 7-day Spirulina run (seed 0, 676
  readings): OD750 0.15 → 2.0, 27–33 °C daily swing, pH 9.2 → 9.7, seven light cycles,
  cumulative CO2 0 → 1.34 g/L (range 1.21–1.47).
- Added `docs/dashboard.md`: how to run the page and the report, the honesty rules, and what
  a chart does not tell you.
- Checks: `.venv/bin/python -m pytest -q` → 234 passed; `.venv/bin/ruff check pbr tests` →
  clean; live `pbr serve` + seeded DB checked in a browser (page renders, banner visible,
  series endpoint valid, unknown device 404, empty DB 200); `pbr simulate` → `pbr report`
  reproduced the committed PNG path; 192 KB PNG opened and read.
- Uncertain: the `--days` window is counted back from each device's **last** reading, not
  from now, because the demo data is dated 2024. Chart.js is unpinned on the CDN. The
  dashboard has no authentication either.

### Task 9 — Yield & economics calculator

- Added `pbr/forecast.py`: `ForecastInput` (strain, volume in litres, days), `Prices`
  (biomass price per kg, electricity price per kWh, average power W, setup cost,
  currency label; no defaults), `SignedRange`, `MoneyForecast`, `Forecast.to_payload()`,
  `format_forecast()`, a runtime-checkable `Forecaster` protocol, and
  `MechanisticForecaster`.
- Mechanistic forecast: runs `pbr.model.growth.simulate` three times with `mu_max`
  scaled by 0.8 / 1.0 / 1.2 (seed 0, 1 h step); net dry biomass = (end - start
  concentration) x volume, clamped at zero; CO2 range uses the 1.65 / 1.83 / 2.02 g
  CO2 per g factors from `pbr.co2`. Both ranges are low <= central <= high. Every
  payload carries `source="simulated"`.
- Money block only when all four price/power/setup inputs are supplied: revenue =
  produced g / 1000 x price per kg; running cost = W / 1000 x days x 24 x price per
  kWh; net gain = revenue - running cost - setup cost; simple payback = setup cost /
  ((central revenue - running cost) / days), none when daily net <= 0. Missing prices
  give `money: null` plus a note; partial prices exit 1 in the CLI and 422 in the API.
- Added `python -m pbr forecast --volume-l --days --strain [price flags] [--currency]
  [--json]`, `GET /forecast` (volume <= 1,000,000 L, days <= 365), and a forecast form
  plus result panel on the dashboard. Added `docs/yield-calculator.md`.
- Files: `pbr/forecast.py`, `pbr/__main__.py`, `pbr/api.py`,
  `pbr/dashboard/index.html`, `docs/yield-calculator.md`, `tests/test_forecast.py`,
  `tests/test_cli.py`, `tests/test_api.py`, `tests/test_dashboard.py`.
- Checks: `.venv/bin/python -m pytest -q` -> 291 passed; `.venv/bin/ruff check pbr
  tests` -> clean; live `pbr serve`: `/forecast` 200 with valid JSON with and without
  prices, partial prices 422 naming the missing parameters; dashboard rendered in a
  headless browser with the form visible (not submitted there because the repo browser
  rule is read-only); CLI text and `--json` checked with and without prices.
- Uncertain: the 0.8-1.2x growth-rate band is a scenario band, not a confidence
  interval (there is no measured variance); payback assumes the same batch repeats;
  the forecast uses the growth model's biomass directly and does not read stored OD
  readings or a calibration; the API limits are my choice.

### Task 10 — Open hardware + calibration docs

- Added `hardware/BOM.md`: required electronics about Rp 553,000 (stated as about
  550,000), optional SCD4x about 450,000, vessel/air about 115,000, calibration
  consumables about 340,000. Every price column is marked "estimate, check locally";
  lab balance/oven and tools are excluded.
- Added `hardware/wiring.md`: Mermaid system map, pin table matching the firmware
  (GPIO25 LED, GPIO34 OD, GPIO4 DS18B20, GPIO35 pH, GPIO21/22 I2C), power/ground
  star, per-sensor circuit notes, optical path, and pre-power checks.
- Added `hardware/assembly.md`: stages 0-9 with checkpoints, dry electrical checks,
  water-only leak test, wet run, calibration, and maintenance.
- Added `docs/calibration-protocol.md`: blank I0 with `pbr.od.average_blank`, a
  five-level OD750-to-dry-weight dilution series with GF/C filters and a 0.1 mg
  balance, dilution-correction rules, fit/acceptance checks, `pbr.co2.Calibration`
  input, pH two-point plus third-buffer check, DS18B20 ice/warm-bath check, and
  record sheets.
- Added `docs/safety.md`: electricity + water, RCD/GFCI, pH chemicals, biological
  and food safety, NIR eye safety, CO2/pressure, siting, batteries, emergency
  response, and a pre-flight checklist.
- Design correction during integration: the TIA non-inverting input is tied to GND
  (0 V reference), the BPW34 anode goes to GND and its cathode to the inverting
  input, and the LED series resistor is 10 kOhm. The earlier 1.65 V bias and 100 Ohm
  drive would have halved the ADC range (OD limited to about 0.3) and saturated the
  1 MOhm TIA. All five docs now agree; the firmware is unchanged and needs no
  dark-count subtraction with the 0 V reference.
- Files: `hardware/BOM.md`, `hardware/wiring.md`, `hardware/assembly.md`,
  `docs/calibration-protocol.md`, `docs/safety.md`.
- Checks: `.venv/bin/python -m pytest -q` -> 291 passed;
  `.venv/bin/ruff check pbr tests` -> clean; all relative links resolve; BOM rows
  sum to the stated subtotals; the Mermaid block was inspected; the first three
  intro lines were checked in every file.
- Uncertain: prices are rough 2026 Indonesia retail estimates, not checked with any
  seller. The 10 kOhm LED drive and 1 MOhm TIA are a starting point, not a tested
  combination: a builder must tune the resistor so the blank lands in 1500-3500
  counts. The pH divider maps 5 V to 3.33 V, at the ESP32 pin limit; measure before
  connecting. No physical hardware exists.

### Task 11 — README, licences, CI

- Rewrote `README.md` (170 lines): pitch (community-owned reactor + open, verifiable CO2
  data), the real dashboard screenshot, Status ("simulation + hardware design; hardware
  build next", no physical reactor), 3-command quickstart, "what to try next", what it
  does, how it works with doc links, folder map, "Original v0 sketch lives in `OD/`",
  roadmap (now/next/later), example report figure, contributing, licences, and a
  "Ringkasan (Bahasa Indonesia)" section.
- Added `LICENSE` (MIT, "Copyright (c) 2026 Sofyan"). README states hardware and data
  licences are to be decided by Sofyan, suggesting CERN-OHL-P and CC-BY-4.0 without
  choosing.
- Added `.github/workflows/ci.yml`: on push and pull_request, matrix Python 3.10/3.13,
  `pip install -e ".[dev]"`, `python -m ruff check .`, `python -m pytest -q`,
  `contents: read`, concurrency cancel-in-progress.
- Added `docs/img/dashboard.png` (1280x2000, 256 KB): real headless-Chromium screenshot of
  `/` after `pbr simulate --device demo-01 --days 7` (676 simulated readings); red
  SIMULATED DATA banner, five charts with data, forecast panel. Captured by a subagent
  that installed libnspr4/libnss3/libasound2t64 into `/tmp` (no sudo, system untouched).
- `pyproject.toml`: `license = {text = "MIT"}`, dev extra pins `ruff==0.17.6`, and
  `[tool.ruff].extend-exclude = ["OD", "nightlight", "nighlight-server"]` so repo-wide
  `ruff check .` no longer lints the unmaintained legacy sketches (8 pre-existing errors
  there, not fixed because those folders must stay unmodified); `target-version = "py310"`.
- Checks after the last edit: `.venv/bin/ruff check .` -> "All checks passed!";
  `.venv/bin/python -m pytest -q` -> 291 passed, 1 warning; `ruff check OD nightlight
  nighlight-server` still reports 8 (confirms the exclude is what makes `.` clean);
  README's 15 relative links all resolve; only citation is Chisti (2007).
- Fresh-shell quickstart, tested in a `/tmp` copy with a separate venv, exactly as
  written: `python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"`
  (installs ruff 0.17.6), `python -m pbr simulate --device demo-01 --days 7 --db pbr.db`
  -> 676 stored, `python -m pbr serve` -> `/health` ok, `/` 200 with the banner,
  `/devices` 676 readings, `/export.csv` 676 rows; `pbr report` wrote a PNG and
  `pbr forecast --volume-l 20 --days 14` ran with "Money: not calculated".
- Uncertain: CI has never run (no remote exists, push is forbidden); the workflow is
  validated by YAML parse + a local run of the same two commands. The README cannot show a
  clone URL because the final repo name is unknown, so it starts from the repo root.
  `docs/img/dashboard.png` is a screenshot of simulated data and says so in the banner,
  its alt text, and the caption.

### Task 12 — Self-review

- Reviewed every file added in Tasks 1-11 in five parallel slices: source, tests, docs,
  hardware, firmware, README, CI. Goal: no claim of real-world testing, no invented number
  presented as measured, and no citation outside AGENTS.md.
- Honesty/wording fixes: README status now says a reference hardware design is "in place"
  (not "done") and describes the figures as simulated. The Chisti (2007) citation is
  complete, and the 45-55 % carbon band is labelled an assumption rather than sourced to
  it. Docs and docstrings now distinguish model inputs from measurements, label placeholder
  calibrations and illustrative examples, and say "a real device" instead of implying one
  exists. Reports and the dashboard keep explicit simulated/mixed provenance labels.
- Fixed: the v0 formula explanation had the sign range backwards. `2 - I0/I` goes negative
  for `I < I0/2`, not `I > I0/2` (checked against
  `OD/microalgae_photobioreactor_iot.py` and the -2.5 values in `OD/od_data.csv`).
- Fixed: SQLite stored timestamps with variable precision, so text ordering and start/end
  filters were wrong for fractional seconds. Storage now uses fixed-width UTC microseconds
  internally; JSON/CSV exports keep the shorter ISO form.
- Fixed: `docs/data-schema.md` examples used a fake calibration id for simulated records;
  they now use null, matching `pbr simulate`. Schema, JSON Schema, and docs agree.
- Fixed: firmware was missing the SCD4x read-measurement command (0xEC05), and converted a
  brighter-than-blank sample into a fabricated OD 0.0; it now raises and posts no record.
  Stop-periodic is best-effort. Firmware remains UNTESTED ON HARDWARE.
- Fixed: the calibration example is labelled "completely made up"; a driver-test pH pin now
  matches the wiring table (GPIO35); dashboard 422 errors render the validation message
  instead of `[object Object]`; the API forecast caps (1,000,000 L, 365 days) are documented.
- Tests: added a sub-second storage regression test and a mixed simulated+measured
  provenance test; strengthened the report CO2 assertion and the no-real-world-claims test.
- Files changed (40): `.github/workflows/ci.yml`, `README.md`, `docs/` (calibration, co2,
  dashboard, data-schema md/json, growth, optical-density, safety, yield),
  `firmware/esp32_micropython/main.py`, `hardware/` (BOM, assembly, wiring), `pbr/`
  (`__main__`, api, co2, dashboard/index.html, forecast, model/growth, od, report, schema,
  sensors/base + drivers, series, storage), and 10 test files.
- Verification: `.venv/bin/python -m pytest -q` -> 293 passed, 1 warning
  (Starlette/httpx deprecation); `.venv/bin/ruff check .` -> clean. Quickstart re-run
  exactly as README in a fresh `/tmp` copy with a new venv: install, `simulate` stored 676,
  `serve` -> `/health`, `/devices`, `/api/device/demo-01/series`, `/forecast`, `/export.csv`
  (677 lines), invalid POST 422; `report` wrote a PNG; `forecast` ran with and without
  money inputs. Dashboard rendered in headless Chrome (676 readings, red SIMULATED DATA
  banner, five charts). All relative Markdown links resolve; only citation is Chisti (2007).
- Uncertain: no old database exists, but any pre-change DB would need re-import for correct
  sub-second ordering. Test fixtures labelled `measured` are synthetic provenance tests, not
  measurements. Firmware fixes cannot be checked without a physical ESP32/SCD4x.

### Task 13 — Morning report

- Added `MORNING_REPORT.md`: what was built by task, a five-minute verification path,
  open decisions, known limitations, and a suggested first physical build sequence.
- Every claim was checked against the repo: 293 tests pass, `ruff check .` is clean,
  `simulate` stored 676 readings, a live server returned `/health`, `/devices`,
  `/export.csv`, and `/` for that database, `forecast` printed "Money: not calculated",
  `report` wrote its PNG, and all 12 relative links resolve.
- Files changed: `MORNING_REPORT.md`, `TASKS.md`, `NIGHT_LOG.md`.
- Uncertain: none. The report repeats the open decisions listed below; it does not
  resolve them.

### Task 14 — Fresh-clone verification

- Cloned committed `HEAD` to `/tmp/pbr-verify`, made a new `.venv`, and followed the README
  quickstart and MORNING_REPORT.md section 2 exactly in that clone.
- Verified: install, `simulate` stored 676 readings, server bound `127.0.0.1:8000`,
  `/health` returned the exact JSON, `/devices` showed one device with 676 readings,
  `report` wrote the stated PNG path, 293 tests passed with 1 Starlette warning, and
  `ruff check .` was clean. The dashboard rendered in a browser with the red SIMULATED
  DATA banner, five charts, and the forecast form. Every command in the README quickstart
  ran. Regenerating `docs/img/demo-01-timeseries.png` produced a byte-identical file.
- Fixed: MORNING_REPORT.md section 2 said `forecast` "ends with" the
  `Money: not calculated (no prices supplied)` line; the output continues with `Notes:`.
  The sentence now says the line is present. No other command, number, or file name differed.
- Files changed: `MORNING_REPORT.md`, `TASKS.md`, `NIGHT_LOG.md`.
- Uncertain: the browser check used omp's headless WebKit with internet for the Chart.js CDN;
  Windows activation (`.venv\Scripts\activate`) was not tested. This commit also carries the
  uncommitted "Round 2" section of `TASKS.md` that was already in the worktree.

### Task 15 — Python 3.10, 3.13 and 3.14

- Installed `uv` into `.venv` (0.13.13), then downloaded uv-managed CPython 3.10.22,
  3.13.18 and 3.14.10. No sudo; nothing outside `~/.local/share/uv` was touched.
- Made throwaway venvs `/tmp/pbr-py310`, `/tmp/pbr-py313` and `/tmp/pbr-py314`, installed
  `-e ".[dev]"` in each, and ran `python -m pytest -q -p no:cacheprovider` from the repo:
  293 passed on all three (6.8 s, 6.4 s, 6.7 s). The only warnings were Starlette's
  `httpx` deprecation notice, plus an opentelemetry deprecation from FastAPI on 3.10.
- No code changes were needed. The package already avoids 3.11+ APIs (`datetime.UTC`,
  `StrEnum`, `typing.Self`) and converts a trailing `Z` itself because 3.10's
  `datetime.fromisoformat` rejects it.
- Files changed: `TASKS.md`, `NIGHT_LOG.md`.
- Uncertain: dependencies are unpinned, so each interpreter got different versions
  (numpy 2.2.6 on 3.10 vs 2.5.5 on 3.13; matplotlib 3.10.9 vs 3.11.2). CI still tests
  only 3.10 and 3.13; 3.14 is verified locally only.

### Task 16 — Safer pH input voltage

- Replaced the pH divider's 10 kΩ / 20 kΩ (5.0 V → 3.33 V) with 33 kΩ in series and
  27 kΩ to ground, both E12 values. Ratio 0.45: 5.0 V → 2.25 V at GPIO35; a 5.25 V
  supply → 2.36 V. That is below the 3.0 V design limit and keeps the signal out of the
  non-linear top of the ESP32 ADC range.
- Updated `hardware/wiring.md` (mermaid, pin table, pH section, power-up checklist),
  `hardware/BOM.md` (resistor set), `hardware/assembly.md` (new divider build step and
  voltage-based calibration), `docs/calibration-protocol.md`, `docs/safety.md`, and the
  stale 3.33 V line in `MORNING_REPORT.md`.
- Firmware now reconstructs the PH-4502C output voltage from ADC counts
  (`adc_counts_to_board_voltage`) and calibrates as `pH = slope × board_volts + offset`;
  the constants are renamed to `PH_SLOPE_PH_PER_VOLT`. The driver stub exposes the same
  divider constants and `divider_output_voltage()`.
- Tests: `tests/test_drivers.py` checks E12 membership and that 5.0 V maps to 2.25 V;
  `tests/test_firmware_constants.py` loads the firmware on CPython and checks that its
  divider constants and conversion agree with the driver. 297 passed; `ruff check .` clean.
- Files changed: the hardware docs, calibration protocol, safety page, MORNING_REPORT,
  driver, firmware, tests, TASKS.md, NIGHT_LOG.md.
- Uncertain: resistor values and the 3.3 V / 4095-count conversion are design values, not
  measured. The divider and firmware remain UNTESTED ON HARDWARE. The ADC reference is
  nominal; actual ESP32 ADC gain varies per board and needs the two-point calibration.

### Task 17 — Data ownership: publishing is the owner's choice

- Added a `devices` table (`device_id`, `published` 0/1) to the SQLite store. A
  device with no row is private, so existing and new databases default to private.
  `ReadingStore` gained `set_published`, `is_published`, `withdraw`, a
  `published_only` filter on `query`, published-only defaults on `export_json` and
  `export_csv`, and `DeviceSummary.published`.
- Public surfaces now include published devices only: `GET /readings` without a
  `device_id`, `GET /export.csv`, `ReadingStore.export_json` and
  `ReadingStore.export_csv` (defaults). `GET /readings?device_id=X`, `/devices`,
  the dashboard, and `pbr report` remain local/owner views and show every device.
  `GET /devices` gained `"published": true|false`.
- Added `python -m pbr publish DEVICE`, `unpublish DEVICE`, and `withdraw DEVICE`
  (positional id, `--db` default `pbr.db`). The three commands refuse a missing
  database instead of creating an empty one. `withdraw` deletes that device's
  readings and publish row in one transaction. `simulate --publish` publishes the
  simulated device after storing and requires `--db`.
- Added `docs/data-governance.md` (ownership, opt-in publishing, withdrawal,
  backups, licence). Updated `README.md` (quickstart `--publish`, API/CSV bullets,
  a "Your data, your choice" bullet, Ringkasan) and `docs/data-schema.md` (two
  SQLite tables, published-only export defaults).
- Tests: 16 new tests in `tests/test_storage.py`, `tests/test_api.py`, and
  `tests/test_cli.py`; existing round-trip and API tests were updated for the new
  defaults.
- Checks: `.venv/bin/python -m pytest -q` -> 313 passed, 1 warning;
  `.venv/bin/ruff check .` -> clean. Live smoke on `pbr serve`: a private device
  gave 0 unfiltered readings and a header-only CSV but 676 rows with
  `?device_id=`; after `publish` the public views showed 676 readings and a
  677-line CSV, and `/devices` flipped to true; `unpublish` hid them again;
  `withdraw` deleted 676 readings and the flag; `simulate --publish` stored 100
  and published; both guards exited 1 without creating a database. The README
  quickstart with `--publish` returned 676 public readings and a 677-line CSV
  from a fresh database.
- Files changed: `pbr/storage.py`, `pbr/api.py`, `pbr/__main__.py`,
  `tests/test_storage.py`, `tests/test_api.py`, `tests/test_cli.py`,
  `docs/data-governance.md` (new), `docs/data-schema.md`, `README.md`,
  `TASKS.md`, `NIGHT_LOG.md`.
- Uncertain: publishing is not access control. Anyone who can reach the API can
  fetch a device by id (`?device_id=` or the dashboard series endpoint), and
  `/devices` lists every device. The flag only decides export membership. There
  is no HTTP publish or delete endpoint, and no confirmation prompt on `withdraw`.

### Task 18 — Panduan Bahasa Indonesia

- Added `docs/panduan-id.md`: what AlgaLife PBR is and who it is for, a
  step-by-step simulator walkthrough, how to read the dashboard, the meaning of
  `SIMULATED`, a calibration summary, data ownership (publish, unpublish,
  withdraw), safety notes, troubleshooting, a glossary, and links to the
  detailed docs.
- Linked the guide from the README's "Ringkasan (Bahasa Indonesia)" section.
- Verification: every command in the guide was run in a fresh copy at
  `/tmp/panduan-verify` with a new `.venv`, installed with
  `pip install -e ".[dev]"`. `simulate` stored 676 readings; `serve` answered
  `/health`, `/` (red SIMULATED DATA banner), and `/export.csv` (677 lines
  including the header); `report` wrote `docs/img/demo-01-timeseries.png`;
  `forecast` ran with and without prices; `publish`, `unpublish`, `withdraw`
  (676 readings deleted), and `serve --port 8001` worked; the missing-database
  guard printed the exact error quoted in the guide.
- Checks after the last edit: `.venv/bin/python -m pytest -q` -> 313 passed,
  1 warning; `.venv/bin/ruff check .` -> clean. All 15 links in the guide and
  all 20 links in README resolve.
- Files changed: `docs/panduan-id.md` (new), `README.md`, `TASKS.md`,
  `NIGHT_LOG.md`.
- Uncertain: I am not a native Indonesian speaker, so a native speaker should
  review the wording before the guide is shared widely. Commands, output, and
  numbers were verified against the current code. The Windows activation line
  (`.venv\Scripts\activate`) was not run because this machine is Linux; it is
  the same command already documented in README.

### Task 19 — Demo dated today

- `simulate` now defaults `--start` to the current UTC time minus `--days`, so a
  default 7-day demo ends today. `--start` still accepts an ISO 8601 timestamp for
  reproducible runs. The library default in `pbr.model.growth` stays fixed at
  2024-01-01 UTC for direct calls, the forecast, and deterministic tests.
- Updated every `simulate` CLI test to pass a fixed `--start`, and added a test that
  the default window is exactly `--days` long and its last reading is within one
  second of the current UTC time.
- Regenerated `docs/img/demo-01-timeseries.png` from a fresh 7-day Spirulina run
  (seed 0, 676 readings, 2026-11-30 04:12 to 2026-12-07 04:12 UTC) and
  `docs/img/dashboard.png` at 1280x2000 from a headless Chrome screenshot of that
  database. Both still show the SIMULATED DATA banner.
- Updated `MORNING_REPORT.md` (the fixed-2024 default is gone) and
  `docs/dashboard.md` (how to get reproducible timestamps).
- Files changed: `pbr/__main__.py`, `tests/test_cli.py`, `docs/dashboard.md`,
  `MORNING_REPORT.md`, `docs/img/demo-01-timeseries.png`, `docs/img/dashboard.png`,
  `TASKS.md`, `NIGHT_LOG.md`.
- Checks after the last code edit: `.venv/bin/python -m pytest -q` -> 314 passed,
  1 warning; `.venv/bin/ruff check .` -> clean. The default run stored 676 readings
  ending at the current UTC time; both PNGs were opened and inspected.
- Uncertain: the dashboard screenshot uses this machine's local timezone for chart
  tick labels (UTC+9), while the report title and the data are UTC. Both images
  become stale again unless regenerated; that is expected for a dated demo.

### Task 20 — Round 2 report

- Appended "Round 2" (section 8) to `MORNING_REPORT.md`: a table of tasks 14-19,
  new open decisions, and the three corrections this round made. Nothing failed.
- Updated stale Round 1 claims in the same file: 293 -> 314 tests (sections 1, 2, 7),
  CI now records local runs on 3.10/3.13/3.14, the task count is 20, and the build
  line says the work continued during the day.
- Checks after the last edit: `.venv/bin/python -m pytest -q` -> 314 passed, 1
  warning; `.venv/bin/ruff check .` -> clean; 314 passed on the /tmp venvs for
  3.10, 3.13 and 3.14; a default `simulate --db` stored 676 readings ending at the
  current UTC time; `forecast` printed "Money: not calculated (no prices
  supplied)"; `report` wrote its PNG. Every file path named in the new section
  exists.
- Files changed: `MORNING_REPORT.md`, `TASKS.md`, `NIGHT_LOG.md`.
- Uncertain: the Round 2 open decisions are restated, none resolved.

### Task 21 — Dashboard polish

- `DeviceSeries` now carries `linear_limit` (default `pbr.od.DEFAULT_LINEAR_LIMIT`,
  overridable per call) and the series payload exposes it. The dashboard draws a dashed
  red line at that limit on the OD chart, labels it, and draws readings above it as red
  triangles; the tooltip says to dilute them.
- Every chart sets the x-axis `min`/`max` from its own points (a single reading gets a
  30-second window so it stays visible), so the axis spans exactly the data range.
- One `fmtNumber` function now formats every number (tables, tooltips, y-axis ticks, CO2
  summary, forecast) with `toFixed`, so the decimal separator is a dot regardless of
  browser locale. Removed the duplicate formatter.
- Added an inline SVG favicon (`data:image/svg+xml`) so the page has an icon without a
  second request or file.
- Regenerated `docs/img/demo-01-timeseries.png` from a fresh 7-day Spirulina run (676
  readings, 2026-12-01 12:44 UTC to 2026-12-08 12:44 UTC) and `docs/img/dashboard.png`
  (1280x2000) with headless Chromium from that run; both still show SIMULATED DATA.
- Files changed: `pbr/series.py`, `pbr/dashboard/index.html`, `docs/dashboard.md`,
  `tests/test_dashboard.py`, `tests/test_series.py`, `docs/img/`, `TASKS.md`,
  `NIGHT_LOG.md`.
- Checks after the last edit: `.venv/bin/python -m pytest -q` -> 319 passed, 1 warning;
  `.venv/bin/ruff check .` -> clean. The screenshot shows the dashed limit at OD 1.00,
  red triangles above it, a dot-decimal y-axis, and the x-axis starting and ending at
  the data.
- Uncertain: date tick labels still use the browser's language and timezone; only
  numbers were pinned to dot decimals. The OD triangles sit on the line and are small,
  so at 1280 px they are visible but not prominent.

### Task 22 — Safer withdraw + CI

- `python -m pbr withdraw DEVICE` now asks before deleting:
  `device 'demo-01': delete all readings and the publish setting? This cannot be undone. [y/N]`.
  `y` or `yes` (any case) proceeds. Any other answer prints
  `device 'demo-01': cancelled; nothing was deleted` and exits 0 without touching the
  database. Closed stdin prints an error, exits 1, and deletes nothing. `--yes` skips the
  prompt for scripts and unattended runs; the tests use it.
- Added tests for the prompt accepting `y`/`yes`, cancelling on another answer, and
  failing safely with no stdin answer. The round-trip test asserts that `--yes` never
  calls `input`.
- CI matrix now tests Python 3.14 as well as 3.10 and 3.13.
- Updated `docs/data-governance.md`, `docs/panduan-id.md`, `README.md` and
  `MORNING_REPORT.md` (decision 2 had said there was no prompt), plus the Task 17
  decision note above.
- Files changed: `pbr/__main__.py`, `tests/test_cli.py`, `.github/workflows/ci.yml`,
  `docs/data-governance.md`, `docs/panduan-id.md`, `README.md`, `MORNING_REPORT.md`,
  `TASKS.md`, `NIGHT_LOG.md`.
- Checks after the last edit: `.venv/bin/python -m pytest -q` -> 322 passed, 1 warning;
  `.venv/bin/ruff check .` -> clean. End-to-end: `printf 'n\n' | ... withdraw` printed
  the prompt then cancelled, exit 0, all 100 readings kept; closed stdin gave the error
  and exit 1; `printf 'yes\n' | ... withdraw` deleted 100 readings; `--yes` on the now
  empty device reported 0.
- Uncertain: the prompt does not preview the reading count, and a cancelled withdraw
  exits 0, so a script must not read exit 0 as "deleted". `--yes` is the scriptable path.

### Task 23 — Harvest events

- Added `HarvestRecord` and `HARVEST_FIELDS` to `pbr/schema.py`: timestamp (UTC),
  device_id, wet_mass_g, optional dry_mass_g, method, source (`simulated` or
  `measured`). Dry mass must not exceed wet mass. Published as
  `docs/harvest-schema.json` (generated from the pydantic model) and described in
  `docs/data-schema.md`.
- `pbr/storage.py` gained a `harvests` table and `add_harvest(s)`, `count_harvests`,
  `harvests()`, `export_harvests_json/csv`, `import_harvests_json/csv` with the same
  published-only default as readings. `withdraw()` now deletes the device's harvests
  too and returns `Withdrawal(readings, harvests)`; the CLI prints both counts.
- Added `pbr/harvest.py`: `harvests_from_simulation()` emits one simulated harvest per
  upward crossing of a biomass threshold, with dry mass = biomass × volume and wet mass =
  dry mass / 0.2. The 0.2 dry fraction is an illustrative placeholder.
- CLI: `pbr harvest add|list` and `simulate --harvest-threshold-g-per-l F --volume-l L`
  (stores harvests with readings, or POSTs them to `URL/harvests`). Singular/plural output
  is fixed to `1 harvest` / `N harvests`.
- API: `POST /harvests` (single or array, 201, `{"inserted": N}`) and `GET /harvests`
  with device/start/end/limit filters; unfiltered GET is published-only, per-device GET is
  an owner view, mirroring `/readings`.
- Docs: new `docs/harvests.md`; updated `docs/data-governance.md` (harvests follow the
  same publish/withdraw rules) and `docs/panduan-id.md` (withdraw also deletes harvest
  records).
- Files changed: `pbr/schema.py`, `pbr/storage.py`, `pbr/harvest.py` (new), `pbr/api.py`,
  `pbr/__main__.py`, `docs/harvest-schema.json` (new), `docs/harvests.md` (new),
  `docs/data-schema.md`, `docs/data-governance.md`, `docs/panduan-id.md`,
  `tests/test_schema.py`, `tests/test_storage.py`, `tests/test_harvest.py` (new),
  `tests/test_api.py`, `tests/test_cli.py`, `TASKS.md`, `NIGHT_LOG.md`.
- Checks after the last edit: `.venv/bin/python -m pytest -q` -> 407 passed, 1 warning;
  `.venv/bin/python -m ruff check .` -> clean. Ran the documented commands in temp dirs:
  1-day simulate -> 100 readings; harvest add/list outputs match `docs/harvests.md`;
  dry > wet -> `error: dry_mass_g must not exceed wet_mass_g, got 20.0 > 10.0`, exit 1;
  withdraw with one harvest -> `withdrew 100 readings, 1 harvest, and its publish setting`;
  7-day threshold run -> 676 readings, `1 harvest`, `20.3365 g wet`, `4.0673 g dry`.
- Uncertain: the harvest record has no `firmware_version` or `calibration_id`; the public
  export has no HTTP endpoint for harvests (JSON/CSV export is the Python storage API);
  and `harvest add` defaults to `source=simulated`, so a real measurement must pass
  `--source measured`.

### Task 24 — Sharing tiers and coarse area

- Replaced the boolean `published` flag with a per-device `sharing_tier`: `private`
  (default), `cooperative`, `public`. Public exports (`GET /readings` unfiltered,
  `GET /harvests` unfiltered, `GET /export.csv`, and the JSON/CSV export defaults) now
  include only public-tier devices. `public_only=True` replaces the old
  `published_only` parameter; cooperative and private data stay out of public views but
  remain available in owner views.
- Added an optional coarse `area_code` per device: trimmed free text, at most 64
  characters, empty clears it, never GPS coordinates. Added a `consents` table and
  `Consent` dataclass; every `set_sharing_tier` call appends one row with the new tier,
  a UTC timestamp, and a trimmed self-declared `changed_by`. `withdraw` now deletes the
  device row and its consent rows too.
- Opening an old database migrates `devices(device_id, published)` in one transaction:
  `published=1` becomes public, `published=0` becomes private, and the old column is
  dropped. No consent rows are fabricated for the old flags.
- CLI: new `pbr share DEVICE [--tier ...] [--area-code ...] [--changed-by NAME]`
  (at least one of tier/area); `publish`/`unpublish` remain aliases for public/private
  and now accept `--changed-by`; `simulate --publish` sets the public tier; withdraw
  wording now says `sharing and consent records`. Tests cover each tier, area handling,
  the aliases, migration, and consent history.
- API: `GET /devices` now returns `sharing_tier` and `area_code` instead of `published`.
- Docs: updated `README.md`, `docs/data-governance.md`, `docs/data-schema.md`, and
  `docs/harvests.md` for tiers, area code, consent, migration, and `public_only`.
- Files changed: `pbr/storage.py`, `pbr/api.py`, `pbr/__main__.py`,
  `tests/test_storage.py`, `tests/test_api.py`, `tests/test_cli.py`,
  `tests/test_harvest.py`, `README.md`, `docs/data-governance.md`,
  `docs/data-schema.md`, `docs/harvests.md`, `TASKS.md`, `NIGHT_LOG.md`.
- Checks after the last edit: `.venv/bin/python -m pytest -q` -> 442 passed, 1 warning;
  `.venv/bin/ruff check .` -> clean; `git diff --check` -> clean. In temp dirs, a 1-day
  simulate stored 100 readings; `share` produced all three tiers with the documented
  output, area set/clear, and consent rows; `publish`/`unpublish` flipped the tier;
  `simulate --publish` made demo-02 public; withdraw removed 100 readings plus its
  device and consent rows. A manual legacy DB migrated public/private correctly,
  reopened without the old column, and created no consent rows. API `GET /devices`
  showed cooperative + `ID-JB-01`, while public views stayed empty for that device.
- Uncertain: cooperative is currently a stored label with no aggregate endpoint or data
  transfer; Task 25 is expected to add the aggregate view. `changed_by` is self-declared
  and not authenticated. Migration deliberately leaves old choices without consent rows.

### Task 25 — Area aggregates with a minimum group size

- Added `pbr/aggregate.py`: UTC period windows (`week` = ISO Monday-start week keyed by
  ISO week-year, e.g. `2026-W01`; `month` = calendar month keyed `2026-01`), grouping by
  `(area_code, period)`, and minimum group size suppression. A group's size is the number
  of distinct devices with at least one harvest in that area-period. Groups below K are
  omitted entirely and only counted in `suppressed_groups`; their totals are never
  returned. Default K=5, configurable but never below 2. Output also splits harvest
  counts by source and reports recorded dry mass separately, since some harvests have no
  dry mass.
- Added `ReadingStore.shared_harvests()` and an `AreaHarvest` dataclass: an inner join
  keeps only `cooperative` and `public` devices with a non-empty `area_code`. Private
  devices and devices without an area code never reach the aggregation.
- Added `python -m pbr aggregate --area CODE --period week|month [--min-devices K]
  [--json] [--db PATH]` and `GET /aggregates?period=...&area=...&min_devices=...`.
  `area` is required on the CLI and optional over HTTP (omitted = all areas). Both paths
  return aggregates only: no device ids or per-device rows.
- Updated `README.md`, `docs/data-governance.md`, and `docs/harvests.md`; removed the
  old statements that cooperative was only for future work and that no aggregate
  endpoint existed.
- Files changed: `pbr/aggregate.py` (new), `pbr/storage.py`, `pbr/api.py`,
  `pbr/__main__.py`, `tests/test_aggregate.py` (new), `tests/test_aggregate_api.py`
  (new), `tests/test_aggregate_cli.py` (new), `README.md`,
  `docs/data-governance.md`, `docs/harvests.md`, `TASKS.md`, `NIGHT_LOG.md`.
- Checks after the last edit: `.venv/bin/python -m pytest -q` -> 498 passed, 1 warning;
  `.venv/bin/ruff check .` -> clean. Manual smoke on a temp DB: 6 public/cooperative
  devices in `ID-JB-01` produced `70 g wet, 14 g dry (7 recorded)`; two private devices
  with 1000 g each were absent; two devices in `ID-JB-02` were suppressed with
  `suppressed: 1 group`; `GET /aggregates` had no `device_id` in its body; `min_devices=1`
  returned 422.
- Uncertain: aggregation uses each device's current area code, because no area history is
  stored; a later area change moves all of that device's earlier harvests. Groups count
  only devices that actually harvested in the period, not every device registered with
  that area. There is no date-range filter; the whole local database is bucketed.

### Task 26 — Seasonal harvest forecast baseline

- Added `pbr/harvest_forecast.py`: an illustrative 12-month climate table (daylight
  PAR and temperature, wet season Nov–Apr), a seeded daily-step multi-reactor scenario
  (default 6 reactors × 3 years × 100 L, batch harvest at 0.9 g/L, reset to 0.06 g/L,
  every record `source="simulated"`), gap-filled monthly totals, two numpy-only
  baselines (seasonal-naive and a mechanistic climate-index fit), an expanding-window
  backtest with MAE/RMSE/relative MAE/bias, JSON payloads, and a text report.
- Added `python -m pbr harvest-forecast --area CODE [--simulate] [--db PATH] ...`.
  The simulated scenario is the default; `--db PATH` reads only cooperative/public
  harvests for that area and refuses fewer than `--min-devices` (default 5) distinct
  devices, matching the aggregate privacy rule. `--simulate` forces the scenario.
- Added `tests/test_harvest_forecast.py` (39 tests), `docs/harvest-forecast.md`, and a
  README bullet.
- Files changed: `pbr/harvest_forecast.py` (new), `pbr/__main__.py`,
  `tests/test_harvest_forecast.py` (new), `docs/harvest-forecast.md` (new), `README.md`,
  `TASKS.md`, `NIGHT_LOG.md`.
- Checks after the last edit: `.venv/bin/python -m pytest -q` -> 537 passed, 1 warning;
  `.venv/bin/ruff check .` -> clean. `harvest-forecast --area demo-area` (default
  simulation) -> 36 months, 1603 simulated harvests, backtest n=12 for both baselines;
  `--json` parsed and had `source=simulated_scenario`. DB mode is covered by tests with
  private/other-area exclusion and a 4-device refusal.
- Uncertain: the scenario is deliberately simple (monthly climate steps, daily timestep,
  one harvest per device per day) and is not evidence of real-world accuracy. The
  default scenario start is fixed at 2023-01-01 for reproducibility, not the current date.
### Task 27 — Governance docs

- Updated `docs/data-governance.md`: "Cooperative in practice" (what a member gets
  back: area-period totals only, never per-device rows), a "Minimum group size"
  subsection (default 5, floor 2, ISO Monday weeks and calendar months in UTC,
  suppressed groups), a verified `share --changed-by`/consent example, a link to the
  template, and the decided licences (MIT, CERN-OHL-S-2.0, CC-BY-4.0) in place of
  "not decided".
- Rewrote section 7 of `docs/panduan-id.md`: three-tier table, `share` examples with
  verified outputs, `publish`/`unpublish` aliases, area-code rules, minimum group
  size with a runnable `harvest add` + `aggregate` suppression example, consent
  records and Python snippet, expanded `withdraw`, licence update, template link.
  Also updated Langkah 2, troubleshooting, glossary and section 11.
- Added `docs/data-cooperative-agreement-template.md`: full English and Bahasa
  Indonesia template, marked "template, not legal advice"; what members share, what
  they get back, licence, leaving and withdrawing, limits, signatures.
- Checks after the last edit: `.venv/bin/python -m pytest -q` -> 537 passed,
  1 warning; `.venv/bin/ruff check .` -> clean; link/anchor and fence check on the
  three docs -> 0 problems; every quoted governance command run in `/tmp`
  (`simulate`, all `share` variants including clearing the area, `publish`/
  `unpublish`, `harvest add`, `aggregate` shown and suppressed, consent snippet,
  `withdraw` prompt/cancel/`--yes`, `serve` + `/export.csv` line counts 1 -> 677 ->
  1, `report` PNG, `forecast` with and without prices, template `share`/`withdraw`).
  All outputs matched the docs.
- Files changed: `docs/data-governance.md`, `docs/panduan-id.md`,
  `docs/data-cooperative-agreement-template.md` (new), `TASKS.md`, `NIGHT_LOG.md`.
- Uncertain: the Indonesian text still needs a native-speaker review. The template is
  a starting point, not legal advice, and describes current software: tiers are local
  labels, there is no upload or sync, and aggregates come from a local database.

### Task 28 — Round 4 report

- Appended section 9 to `MORNING_REPORT.md`: Round 3 and Round 4 in one section
  (tasks 21-27 and the licence commit `fdaf0af`), a table of changes, verified
  command outputs, open decisions, and the corrections the round needed. Round 3
  never had its own report, so it is covered here.
- Updated stale claims in the same file: test count 314 -> 537 (sections 1, 2, 7),
  the CI matrix now 3.10/3.13/3.14, the licence decision, the task count 20 -> 28,
  the `public_only` parameter name, and Round 2 wording moved to the past tense.
  Added harvest, cooperative and forecast limitations.
- Checks after the last edit: `.venv/bin/python -m pytest -q` -> 537 passed, 1
  warning; `.venv/bin/ruff check .` -> clean; link/path check on the report -> no
  broken relative links; every quoted command run in `/tmp` on 9 Dec (0.4 g/L
  threshold simulation, harvest add/list, share, aggregate suppression,
  harvest-forecast text and JSON, withdraw prompt/cancel).
- Files changed: `MORNING_REPORT.md`, `TASKS.md`, `NIGHT_LOG.md`.
- Uncertain: the suite's 537 tests were run on Python 3.14.4 only; 3.10 and 3.13
  last ran at 314 tests in Round 2. The report says so rather than claiming all
  three versions.

## Decisions for Sofyan

- Task 6: `POST /readings` returns 201 with `{"inserted": N}` and validates the whole batch
  before writing, so one bad record means nothing is stored. Say if you would rather skip
  bad records and report them.
- Task 6: the API has no auth, TLS, or rate limiting; it is meant for `127.0.0.1` or a
  trusted LAN. `serve` binds `127.0.0.1` by default.
- Task 3: the OD750-to-biomass factor (2.5 OD units per g/L) in both presets is a
  placeholder. Task 7's calibration should replace it when it exists.
- Task 3: the 7-day Spirulina demo does not reach the plateau (about day 18). Say if
  you prefer faster illustrative growth for the demo.
- Task 5: `firmware_version` is mandatory for every record, including simulated ones.
  Simulated records should carry a simulator version such as `sim-0.1.0`. If you prefer
  simulated records to omit it, the schema must change before the API is built.
- Task 5: JSON exports are a bare array of reading objects; CSV exports use the fixed
  eight-column header in `pbr.storage.FIELDS`. Extra CSV columns are ignored on import.
- Task 7: the shipped calibration is a placeholder (0.4 g/L per OD750) because no
  dilution series exists for a physical device. Replace `pbr.co2.PLACEHOLDER_CALIBRATION`
  with a measured slope/intercept and `calibration_id` before trusting any biomass or
  CO2 number.
- Task 7: the 45–55 % carbon band comes from the project brief, not from a measurement.
  If you measure the carbon content of the harvested biomass, narrow the band and update
  `CARBON_FRACTION_LOW/HIGH` in `pbr/co2.py`.
- Task 7: `estimate_co2` uses endpoints only, so a harvest mid-series makes the estimate
  undercount gross fixation. Say if you want an option to sum positive step-to-step
  increases instead.
- Task 8: `docs/img/demo-01-timeseries.png` is the figure Task 11's README should link.
  It is simulated data and says so; do not reuse it as evidence about a physical reactor.
- Task 8: the placeholder calibration is surfaced in the page, the figure, and the docs.
  The page shows the `calibration_id` and `calibration_is_placeholder` of the calibration
  actually passed to `pbr.series.device_series`; replacing
  `pbr.co2.PLACEHOLDER_CALIBRATION` (or passing a real `Calibration`) is enough. The PNG
  report has no calibration option yet, so it always uses the placeholder and says so.
- Task 9: the low/high band is +/-20 % on `mu_max` only. If you want uncertainty from
  temperature, light, or calibration instead, change `SCENARIO_MULTIPLIERS` or add a
  second axis.
- Task 9: there are no default prices, and partial price input is rejected rather than
  computed partially. API limits: volume <= 1,000,000 L, days <= 365.
- Task 9: payback is a repeat-batch calculation on central revenue and ignores labour,
  consumables, depreciation, and financing. It is not financial advice.
- Task 10: the docs use a 0 V TIA reference rather than the earlier 1.65 V bias so the
  ADC keeps its full range. The firmware is unchanged; check the blank count and the
  saturation behaviour on the first physical build before trusting OD.
- Task 10: BOM prices are estimates only. No seller, shipping cost, or exchange rate
  was checked.
- Task 10: pH uses pH 4/7 buffers for neutral cultures and pH 7/10 for Spirulina,
  with the remaining buffer as a third check. The PH-4502C trimpots are not part of
  the calibration record; verify their setting before the two-point fit.
- Task 12: SQLite timestamps are now stored with fixed-width microseconds so text order
  matches time order. A database written before this change would sort fractional seconds
  incorrectly; the repo has none. Re-import an old JSON/CSV export if you have one.

- Task 17: publishing is a local flag, not an upload and not access control.
  `GET /readings?device_id=X`, `GET /devices`, the dashboard, and `pbr report` still
  show unpublished devices, because they are the owner's local view and the task
  only filtered the public exports. Say if you want per-device filtering there too.
- Task 17: `withdraw` is a permanent local delete. Task 22 added a confirmation prompt;
  `--yes` skips it for scripts. It cannot recall exported copies. Keep a
  `published_only=False` backup first if you may want the data again.
- Task 17: there is no JSON export over HTTP, so "JSON export" means
  `ReadingStore.export_json`, which now defaults to published devices only. The API
  has no publish or delete endpoint, since it has no authentication.

- Task 19: only the CLI default changed. `pbr.model.growth.simulate` still defaults to
  2024-01-01 UTC, so direct library calls, the forecast, and tests stay deterministic;
  pass `start=` for another date.

- Task 21: only numbers are locale-pinned. Date tick labels still use the browser's
  language and timezone, so the screenshot's clock times are local while the stored
  readings are UTC. Say if you want dates pinned to UTC and English too.
### Licence decision (Sofyan, 8 Dec 2026)

- Hardware design: CERN-OHL-S-2.0, chosen over CERN-OHL-P so that distributed modified
  designs stay open. Documentation and shared data: CC-BY-4.0. Code stays MIT.

- Task 23: harvest events are deleted by `withdraw` together with readings, and the
  withdraw line now says `withdrew N readings, M harvests, and its publish setting`. Any
  script that parsed the old wording must be updated.
- Task 23: harvest records do not carry `firmware_version` or `calibration_id`. Add them
  before real deployments if you want parity with sensor readings; that is a schema change.
- Task 23: simulator harvest masses use a fixed 0.2 dry fraction (wet = dry / 0.2). It is
  an illustrative placeholder, not a measured value, and there is no CLI flag yet.

- Task 24: the cooperative tier is stored and excluded from public exports, but this
  version has no aggregate endpoint or data transfer for it; Task 25 is expected to add
  the aggregate view. Say if cooperative should instead mean a specific remote server.
- Task 24: `changed_by` is self-declared text, default `owner`, with no authentication.
  It records who says they changed the tier, not proof of identity.
- Task 24: migration maps the old publish flag to public/private and creates no consent
  records for those historical choices, because the old format kept none. The first
  change after migration is the first consent row.
- Task 24: `area_code` is free text capped at 64 characters; nothing checks it against a
  district list, so users must keep GPS coordinates and precise addresses out. Say if
  you want a stricter format or a preset list.
- Task 24: `withdraw` now also deletes the device row and consent records, and its
  wording changed to `sharing and consent records`. Scripts that parsed the Task 23
  wording must be updated.

- Task 25: aggregates use each device's current `area_code`; changing the area later
  moves that device's older harvests into the new area's totals. Say if area history is
  needed; it would require storing the area on each harvest or an area-change table.
- Task 25: the minimum group size floor is 2. K=1 is refused so the output can never be a
  single device's totals. Say if you want a higher minimum or a stricter floor.
- Task 25: `dry_mass_g` sums only harvests with a recorded dry mass and reports how many
  had one; it never estimates missing dry mass. Wet mass is always summed. Simulated and
  measured harvests are counted separately but their masses are summed together in the
  same group total.
- Task 25: the CLI requires `--area` and `--period`; the HTTP endpoint requires `period`
  but allows all areas. There is no date range, pagination, or per-source mass split.
  Say if the cooperative needs any of those before real data arrives.

- Task 26: `harvest-forecast` defaults to the illustrative simulated scenario so the
  command in TASKS.md runs on a fresh checkout. Pass `--db PATH` to read area history
  instead; `--simulate` forces the scenario back. Say if you want database mode to be
  the default once real harvests exist.
- Task 26: the backtest trains on at most the 12 months before the 12-month test window
  (24 months minimum) and uses an expanding window. With less than 24 months, the
  forecast still prints but the backtest is skipped. Say if you want a different split
  or a rolling-origin report.
- Task 26: the mechanistic baseline fits one level from history; it does not learn
  per-device behavior or use rainfall, humidity, or nutrient inputs. It uses dry mass
  when every harvest has a dry mass, otherwise wet mass for the whole history. The
  output always says which basis is used.

- Task 27: the cooperative agreement template is a starting point only, not legal
  advice. It describes the current software: a tier is a local label, nothing is
  uploaded or synced, and a group must decide how it collects members' databases.
  Say if you want a built-in sync or export/import handoff for cooperatives.
- Task 27: `withdraw` cannot recall copies or group totals already shared or
  exported. The template says so, but a cooperative may want a written notice period
  or a backup rule; that is a group decision, not a software setting.
- Task 27: the Indonesian governance text needs a native-speaker review before it is
  used with members.

- Task 28: section 9 of `MORNING_REPORT.md` covers both Round 3 (tasks 21-22 and
  the licence commit) and Round 4 (tasks 23-27), because Round 3 had no separate
  report. Say if you want them split into two sections.
