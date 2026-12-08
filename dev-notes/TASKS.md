# TASKS.md — overnight checklist

Rules: do the FIRST unchecked task only. When finished, put an x inside its empty box.
If it truly cannot be done, put a ~ inside the box instead and explain in NIGHT_LOG.md.
Each task lists "Done when" — all of it must be true before you tick it.

- [x] **Task 1 — Project skeleton.**
  Create `pyproject.toml`, package `pbr/` (with `__init__.py`, `__main__.py`), `tests/`,
  `docs/`, `hardware/`, `firmware/`, `.gitignore` (add `.venv/`, `*.db`, `logs/`, `__pycache__/`),
  `NIGHT_LOG.md` (with headings "Log" and "Decisions for Sofyan"). Create `.venv` and install.
  Done when: `python -m pytest -q` runs (a trivial test passes) and `python -m pbr --help` works.

- [x] **Task 2 — Correct optical density.**
  `pbr/od.py`: Beer–Lambert OD from blank and sample intensity, input validation,
  linear-range flag, and blank-averaging helper. Add a short note in `docs/` explaining
  why the v0 formula in `legacy/OD/` was wrong.
  Done when: tests cover known values (I = I0 → 0; I = I0/10 → 1.0), invalid input raises,
  and OD is never negative for I ≤ I0.

- [x] **Task 3 — Growth simulator.**
  `pbr/model/growth.py` + presets for Spirulina and Chlorella (see AGENTS.md science notes),
  day/night light, temperature swing, pH drift, seeded noise.
  Done when: tests show biomass rises then plateaus near X_max, same seed → same output,
  and growth is slower at temperatures far from optimum.

- [x] **Task 4 — Sensor interface + simulated sensors + hardware stubs.**
  `pbr/sensors/base.py` (abstract `Sensor` returning value + unit), `pbr/sensors/simulated.py`
  (reads from the growth simulator), and `pbr/sensors/drivers/` stubs for photodiode/LED OD,
  DS18B20, analog pH, SCD4x — each stub starts with `UNTESTED ON HARDWARE`.
  Add `firmware/esp32_micropython/main.py` stub that posts readings to the API (also UNTESTED).
  Done when: simulated sensors pass tests and stubs import without hardware present.

- [x] **Task 5 — Open data schema + storage.**
  `pbr/schema.py` (pydantic model of one reading), `docs/data-schema.json` (JSON Schema),
  `docs/data-schema.md`, `pbr/storage.py` (SQLite: insert, query by device/quantity/time,
  export CSV and JSON).
  Done when: round-trip tests pass (insert → export → re-import gives equal records) and
  records without `source` are rejected.

- [x] **Task 6 — Ingestion API.**
  `pbr/api.py` (FastAPI): `POST /readings` (single or batch), `GET /readings`,
  `GET /devices`, `GET /export.csv`, `GET /health`. `python -m pbr serve` starts it.
  `python -m pbr simulate --device demo-01 --days 7 --post` feeds it (or writes directly to DB
  with `--db`).
  Done when: API tests with FastAPI TestClient pass, including a rejected invalid reading.

- [x] **Task 7 — CO2 estimate module.**
  `pbr/co2.py`: OD series → biomass (via calibration, warn if placeholder) → CO2 fixed
  estimate with low/central/high range. `docs/co2-method.md` explains the method,
  assumptions, the Chisti (2007) reference, and that this is not a certified carbon credit.
  Done when: tests check the 1.83 factor, the range, and that the placeholder warning fires.

- [x] **Task 8 — Dashboard + report.**
  `pbr/dashboard/index.html` served at `/`: per-device charts of OD, temperature, pH, light,
  cumulative CO2 estimate, with a visible "SIMULATED DATA" badge when source is simulated.
  `python -m pbr report --db pbr.db --out docs/img/` writes PNG charts; generate one from a
  7-day Spirulina simulation and commit the PNG for the README.
  Done when: GET `/` returns the page in a test, and the PNG exists.

- [x] **Task 9 — Yield & economics calculator (successor of the old AlgaLife "Alga Invest").**
  `pbr/forecast.py`: a `Forecaster` interface plus a `MechanisticForecaster` that uses the growth
  model to answer "if I run a reactor of V litres with strain S for D days, what do I get?".
  Output low / central / high for: dry biomass (g), CO2 fixed estimate (g), and — only when the
  user supplies prices — revenue, running cost (power W × hours × price per kWh), setup cost and
  simple payback time. **No default market prices**: every price is an input; if missing, skip
  the money part and say so. No ML and no model trained on simulated data (the interface lets a
  trained model replace it later when real measured data exist — say this in the docs).
  Expose it as `python -m pbr forecast ...`, `GET /forecast` in the API, and a small form +
  result panel on the dashboard. `docs/yield-calculator.md` explains inputs, assumptions,
  uncertainty, and that results are estimates, not financial advice or investment returns.
  Done when: tests check that longer runs and bigger volumes give more biomass, that the range is
  ordered low ≤ central ≤ high, that the money section is absent without prices, and the API
  endpoint returns valid JSON.

- [x] **Task 10 — Open hardware + calibration docs.**
  `hardware/BOM.md` (parts, quantity, approximate price in IDR marked "estimate, check locally"),
  `hardware/wiring.md` (Mermaid diagram), `hardware/assembly.md`,
  `docs/calibration-protocol.md` (blank, OD→dry-weight curve with 5+ dilutions,
  pH 2-point calibration, temperature check), `docs/safety.md` (electricity + water,
  food-grade use only after proper testing).
  Done when: all files exist, each starts with "What this is / who it is for", and nothing
  claims the device has been built or tested.

- [x] **Task 11 — README, licences, CI.**
  Rewrite the top-level `README.md`: one-paragraph pitch (community-owned reactor + open,
  verifiable CO2 data), screenshot PNG, 3-command quickstart with the simulator, project
  status ("simulation + hardware design; hardware build next"), roadmap, folder map,
  "Original v0 sketch lives in `legacy/OD/`", contributing, and a short "Ringkasan (Bahasa Indonesia)"
  section. Add `LICENSE` (MIT for code) and note in README that hardware docs and data
  licences are **to be decided by Sofyan** (suggest CERN-OHL-P and CC-BY-4.0, do not decide).
  Add `.github/workflows/ci.yml` running ruff + pytest on push.
  Done when: following the README quickstart from a fresh shell actually works (test it),
  and `ruff check .` passes on `pbr/` and `tests/`.

- [x] **Task 12 — Self-review.**
  Re-read every new file. Remove any claim of real-world testing, any invented number
  presented as measured, any citation not allowed by AGENTS.md. Run the full test suite and
  the quickstart again. Fix what you find.
  Done when: tests pass and NIGHT_LOG.md lists what you changed in the review.

- [x] **Task 13 — Morning report.**
  Write `MORNING_REPORT.md` for Sofyan: what was built (by task), how to run and verify it in
  5 minutes, open decisions (licences, repo name, anything in "Decisions for Sofyan"),
  known limitations, and a suggested next step for building the first physical reactor.
  Done when: the file exists and every claim in it matches what is in the repo.

## Round 2 (added 7 Dec, daytime run)

- [x] **Task 14 — Fresh-clone verification.**
  `git clone ~/project/algalife /tmp/pbr-verify`, then follow the README quickstart and
  MORNING_REPORT.md section 2 exactly, in that clone, with a new venv. Fix (in the real repo,
  not the clone) any step, command, number or file name that does not match what actually
  happens. Delete `/tmp/pbr-verify` afterwards.
  Done when: every expected result in MORNING_REPORT.md section 2 matches reality.

- [x] **Task 15 — Test on Python 3.10 and 3.13 without sudo.**
  `.venv/bin/pip install uv`, then `uv python install 3.10 3.13`, create throwaway venvs in
  `/tmp`, install the package with dev extras and run pytest on each. Fix incompatibilities.
  If Python downloads are impossible (no network), mark this task with ~ and say why.
  Done when: the suite passes on 3.10, 3.13 and 3.14, and NIGHT_LOG.md records the results.

- [x] **Task 16 — Safer pH input voltage.**
  The pH divider maps 5 V to 3.33 V, at the ESP32 pin limit, and the ESP32 ADC is non-linear
  near the top of its range. Redesign the divider with standard E12/E24 resistors so the
  maximum at the ADC pin is at most 3.0 V. Update hardware/wiring.md, hardware/BOM.md,
  hardware/assembly.md, the pH driver stub and firmware conversion constants, and their tests.
  Keep everything marked UNTESTED ON HARDWARE.
  Done when: docs, constants and tests agree on the new values and tests pass.

- [x] **Task 17 — Data ownership: publishing is the owner's choice.**
  Add a per-device publish setting (default: not published). Public exports (`/export.csv`,
  JSON export, `GET /readings` without a device filter) include only published devices.
  Add CLI commands to publish, unpublish, and withdraw (delete) one device's data from the
  local database, and a `--publish` flag on `simulate` for the demo. Write
  `docs/data-governance.md`: data belongs to whoever runs the reactor, publishing is opt-in,
  withdrawal is possible at any time, and the data licence is chosen by the owner. No
  deletion over the HTTP API, because the API has no authentication.
  Done when: tests cover default-private, publish, unpublish, withdraw and filtered exports,
  and the README quickstart still works (update it for `--publish` if needed).

- [x] **Task 18 — Panduan Bahasa Indonesia untuk warga non-programmer.**
  Write `docs/panduan-id.md` in plain Bahasa Indonesia: apa ini, untuk siapa, mencoba simulator
  langkah demi langkah, membaca dashboard, arti label SIMULATED, ringkasan kalibrasi,
  kepemilikan data (Task 17), dan keselamatan. Short sentences, no jargon without explanation.
  Link it from the README's Ringkasan section.
  Done when: the guide exists, every command in it was run and works, and nothing claims the
  reactor has been built or tested.

- [x] **Task 19 — Demo dated today.**
  Make `simulate` default to starting `--days` before the current UTC time (keep a `--start`
  option for reproducible runs; tests must use a fixed start). Regenerate the committed
  images in `docs/img/` the same way they were made before.
  Done when: a default demo run ends at roughly the current time, tests pass, images updated.

- [x] **Task 20 — Round 2 report.**
  Append a "Round 2" section to MORNING_REPORT.md: what changed in tasks 14–19, new open
  decisions, and anything that failed.
  Done when: the section exists and every claim matches the repo.

## Round 3 (polish before publishing)

- [x] **Task 21 — Dashboard polish.** On the OD chart, draw a dashed line at the configured linear-range limit and mark points above it; make every chart's x-axis span exactly the data range; use one number format everywhere (dot decimal, independent of browser locale); add a small favicon. Regenerate `docs/img/` images. Done when: tests pass and the regenerated screenshot shows all four fixes.

- [x] **Task 22 — Safer withdraw + CI.** `withdraw` asks for confirmation unless `--yes` is given (tests use `--yes`); add Python 3.14 to the CI matrix. Update docs and NIGHT_LOG.md. Done when: tests and ruff pass.

## Round 4 (data cooperative + harvest forecasting)

- [x] **Task 23 — Harvest events.** Add a harvest record (timestamp, device_id, wet_mass_g, dry_mass_g optional, method, source simulated|measured) to the schema, JSON Schema, SQLite storage, CLI (`pbr harvest add/list`) and API (`POST/GET /harvests`). Simulator can emit harvests when biomass reaches a configurable threshold. Done when: round-trip and API tests pass.

- [x] **Task 24 — Sharing tiers and coarse area.** Replace the publish flag with a per-device sharing tier: private (default), cooperative, public; keep `publish`/`unpublish` working as aliases. Add an optional coarse `area_code` per device (free text such as a district code; never GPS) and a consent record (tier, timestamp, who changed it). Migrate existing databases. Done when: tests cover each tier, migration and the aliases.

- [x] **Task 25 — Area aggregates with a minimum group size.** `pbr aggregate --area X --period week|month` and `GET /aggregates` return total harvest per area and period from cooperative and public devices only, and refuse to return an area-period with fewer than K devices (default 5, configurable). Never return per-device rows from this path. Done when: tests prove small groups are suppressed and private devices are never counted.

- [x] **Task 26 — Seasonal harvest forecast baseline.** Simulate a multi-reactor area over 3 years with a seasonal light/temperature pattern (illustrative, labelled simulated). Implement two baselines using numpy only: seasonal-naive and a mechanistic forecast driven by monthly climate inputs. Add `pbr harvest-forecast --area X` and a backtest that reports error per baseline. Document in `docs/harvest-forecast.md` that real ML needs 2-3 years of measured data, and that these baselines are the benchmark it must beat. Done when: tests and backtest run; no claim of real-world accuracy.

- [x] **Task 27 — Governance docs.** Update `docs/data-governance.md` and `docs/panduan-id.md` with the three tiers, coarse area, minimum group size and consent record. Add `docs/data-cooperative-agreement-template.md`: a plain-language template (English + Bahasa Indonesia) of what members share, what they get back, how to leave and withdraw, marked "template, not legal advice". Done when: every command in the docs works.

- [x] **Task 28 — Round 4 report.** Append a "Round 4" section to MORNING_REPORT.md with changes, open decisions and failures. Done when: every claim matches the repo.
