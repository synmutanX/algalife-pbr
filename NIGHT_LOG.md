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

## Decisions for Sofyan

- Task 3: the OD750-to-biomass factor (2.5 OD units per g/L) in both presets is a
  placeholder. Task 7's calibration should replace it when it exists.
- Task 3: the 7-day Spirulina demo does not reach the plateau (about day 18). Say if
  you prefer faster illustrative growth for the demo.
- Task 5: `firmware_version` is mandatory for every record, including simulated ones.
  Simulated records should carry a simulator version such as `sim-0.1.0`. If you prefer
  simulated records to omit it, the schema must change before the API is built.
- Task 5: JSON exports are a bare array of reading objects; CSV exports use the fixed
  eight-column header in `pbr.storage.FIELDS`. Extra CSV columns are ignored on import.