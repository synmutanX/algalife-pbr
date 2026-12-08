# Morning report — AlgaLife PBR overnight build

**What this is:** a handover for the overnight AlgaLife PBR build: what exists, how to check it in a few minutes, what is still open, and what to do next.
**Who it is for:** Sofyan, before deciding what to do with this repository.

**Built:** 7–9 December 2026, in four rounds, on branch `overnight/pbr-prototype`. Nothing has been pushed and no remote exists. **No physical reactor has been built or tested. Every reading in this repository is simulated.**

## 1. What was built, by task

| Task | Result | Main files |
| --- | --- | --- |
| 1 | Installable Python package, CLI, test suite, local virtualenv | `pyproject.toml`, `pbr/__init__.py`, `pbr/__main__.py`, `tests/` |
| 2 | Correct Beer–Lambert optical density with validation, blank averaging, and a linear-range flag; note on why the v0 formula was wrong | `pbr/od.py`, `docs/optical-density.md` |
| 3 | Illustrative logistic growth simulator with Spirulina and Chlorella presets, 12 h day/night light, daily temperature swing, pH drift, seeded sensor noise | `pbr/model/growth.py`, `pbr/model/presets.py`, `docs/growth-model.md` |
| 4 | `Sensor` interface, simulated sensors, four hardware driver stubs marked UNTESTED ON HARDWARE, and an ESP32 MicroPython logger stub | `pbr/sensors/`, `pbr/sensors/drivers/`, `firmware/esp32_micropython/main.py`, `docs/sensors.md` |
| 5 | Open reading format: pydantic model, published JSON Schema, SQLite storage with filters and CSV/JSON import and export | `pbr/schema.py`, `pbr/storage.py`, `docs/data-schema.md`, `docs/data-schema.json` |
| 6 | FastAPI ingestion API and the `simulate` and `serve` commands | `pbr/api.py`, `pbr/__main__.py`, `tests/test_api.py` |
| 7 | CO2 estimate from OD through a calibration, with a 1.65 / 1.83 / 2.02 g CO2 per g biomass range and a warning when the placeholder calibration is used | `pbr/co2.py`, `docs/co2-method.md` |
| 8 | Dashboard at `/` with five charts and a red SIMULATED DATA banner; PNG report command; two committed example images | `pbr/dashboard/index.html`, `pbr/report.py`, `pbr/series.py`, `docs/img/` |
| 9 | Yield and economics calculator: biomass, CO2, and money only when all prices are supplied; CLI, `GET /forecast`, and a dashboard form | `pbr/forecast.py`, `docs/yield-calculator.md` |
| 10 | Reference hardware design: BOM, wiring, assembly stages, calibration protocol, safety guide | `hardware/BOM.md`, `hardware/wiring.md`, `hardware/assembly.md`, `docs/calibration-protocol.md`, `docs/safety.md` |
| 11 | Rewritten README, MIT licence for code, GitHub Actions CI workflow | `README.md`, `LICENSE`, `.github/workflows/ci.yml` |
| 12 | Self-review: honesty wording, v0 sign-error correction, SQLite timestamp precision fix, SCD4x command fix, documentation examples corrected | see `NIGHT_LOG.md` |
| 13 | This report | `MORNING_REPORT.md` |

The package has 537 passing tests on Python 3.14 and `ruff check .` reports no problems.

## 2. Check it in five minutes

You need Python 3.10 or newer. The first install needs internet access. Run from the repository root.

Terminal 1:

```bash
python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
python -m pbr simulate --device demo-01 --days 7 --db pbr.db
python -m pbr serve
```

The simulation prints that it stored 676 readings for `demo-01`. Leave the server running and open <http://127.0.0.1:8000/>. You should see a red **SIMULATED DATA** banner, five charts, and the forecast form.

Terminal 2, from the same folder:

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/devices
.venv/bin/python -m pbr forecast --volume-l 20 --days 14
.venv/bin/python -m pbr report --db pbr.db --out /tmp/pbr-report
.venv/bin/python -m pytest -q
.venv/bin/ruff check .
```

Expected results:

- `/health` returns `{"status":"ok","version":"0.1.0"}`.
- `/devices` lists one device, `demo-01`, with 676 readings.
- `forecast` prints simulated biomass and CO2, with the line `Money: not calculated (no prices supplied)`.
- `report` writes `/tmp/pbr-report/demo-01-timeseries.png`.
- The tests report `537 passed, 1 warning`. The warning is a deprecation notice from Starlette's test client, not a failure.
- `ruff` reports `All checks passed!`.

The committed dashboard screenshot is `docs/img/dashboard.png`; the committed report example is `docs/img/demo-01-timeseries.png`. Both show simulated data.

## 3. What is honest about the data

- There is no physical reactor and no measured reading. The four hardware drivers raise `NotImplementedError`, and the ESP32 firmware is marked `UNTESTED ON HARDWARE`.
- Every simulated record carries `source="simulated"`. The schema rejects a record without `source`, and simulated data must never be relabelled as measured.
- The OD to biomass calibration is a placeholder: 0.4 g/L per OD750 unit, marked `is_placeholder: true`. Biomass and CO2 magnitudes are therefore illustrative, not results.
- The growth model is an illustrative starting point. It is not fitted to a real culture or validated against one.
- The CO2 estimate uses an assumed 45–55 % carbon content. It is not a certified carbon credit.
- The forecast money section uses only prices you type. There are no default market prices, and the result is not financial advice.

## 4. Open decisions for you

The full list is under "Decisions for Sofyan" in [NIGHT_LOG.md](NIGHT_LOG.md). Licences were decided on 8 December 2026: code MIT, hardware CERN-OHL-S-2.0, documentation and shared data CC-BY-4.0. Open items that matter for the next step:

1. **Repository name and remote.** No remote is configured and nothing was pushed. The branch is `overnight/pbr-prototype`, and the final GitHub name is open. The README therefore starts from the repository root instead of showing a clone URL.
2. **API exposure.** There is no authentication, TLS, or rate limiting. `serve` binds `127.0.0.1` by default. Confirm that local or trusted-LAN use is the intent.
3. **Data-format choices.** `firmware_version` is mandatory on every record, including simulated ones. A batch POST is atomic: one invalid record rejects the whole batch. JSON export is a bare array; CSV uses the fixed eight-column header.
4. **Calibration and carbon numbers.** Replace the placeholder slope and intercept only after a real dilution series, and narrow the 45–55 % carbon band only with a measured carbon content. The CO2 estimate uses the first and last OD reading, so it measures net change; say if you want an option that sums positive increases.
5. **Demo growth speed.** The 7-day Spirulina run reaches about 0.77 g/L of a 1.2 g/L carrying capacity; the plateau is at about day 18. This was left illustrative rather than sped up for a prettier chart.
6. **Forecast assumptions.** The low/high band is ±20 % on the maximum growth rate, not a confidence interval. Payback assumes the same batch repeats and ignores labour, consumables, depreciation, taxes, and financing.
7. **Hardware values to confirm.** The design uses a 0 V reference for the photodiode amplifier, a 10 kΩ LED resistor, and a 1 MΩ feedback resistor. The pH divider maps 5 V to 2.25 V, below both the 3.0 V design limit and the 3.3 V pin limit. These values have not been tested on a board. BOM prices are estimates, not quotes.
8. **Old databases.** SQLite timestamps now use fixed-width microseconds so text order matches time order. There is no old database in the repository; if you have one, re-import its JSON or CSV export.

## 5. Known limitations

- **Hardware:** none built or tested. Drivers and firmware are stubs. BOM prices are rough 2026 Indonesia retail guesses. Circuit values must be checked with a multimeter before powering the ESP32.
- **Model:** no photoinhibition, light penetration, nutrient limitation, salinity, evaporation, CO2 mass transfer, mixing, contamination, grazing, biofilm, or environmental controllers. Simulated behaviour is not evidence about a real reactor.
- **Optical density:** the linear range is limited to roughly OD < 1 for a 1 cm path. `pbr.od` flags readings outside the configured limit, but the dashboard and report still plot them; dilute samples above the limit.
- **CO2:** net change between endpoints only, based on an assumed carbon fraction, with no supply-side accounting. Not a carbon credit.
- **Forecast:** a scenario band, not a confidence interval; money excludes everything except electricity and a one-off setup cost. No default prices, no currency conversion.
- **Harvests:** the simulator uses a fixed 0.2 dry fraction, a placeholder. `dry_mass_g` is optional and is never estimated in totals. Harvest records carry no `firmware_version` or `calibration_id`.
- **Data cooperative:** sharing tiers and area codes are local labels; there is no upload, sync, or remote server. Aggregates come from one local database, use each device's current area code, and count only devices that harvested in the period. Groups below the minimum size are suppressed.
- **Harvest forecast:** both baselines are illustrative and run on a simulated scenario by default. The backtest is not evidence of real-world accuracy; a trained model needs two to three years of measured harvest data.
- **API:** no authentication, TLS, or rate limiting; intended for `127.0.0.1` or a trusted LAN.
- **CI:** the workflow exists but has never run, because there is no remote and pushing was forbidden. Locally, the same two commands pass. The workflow declares Python 3.10, 3.13 and 3.14. The current 537-test suite has been run locally on 3.14 only; the 3.10 and 3.13 runs date from Round 2, at 314 tests.
- **Dashboard:** Chart.js comes from a CDN, so the charts need internet access. The number tables still work offline. The report's `--days` window counts back from each device's last reading, not from the current time. Date tick labels follow the browser's language and timezone; only numbers are pinned to dot decimals.
- **Demo dates:** `simulate` starts `--days` before the current UTC time by default, so a default run ends today. Pass `--start TIMESTAMP` for reproducible timestamps.

## 6. Suggested next step: the first physical reactor

Build the 5 L bench version first, without the optional CO2 sensor. The required electronics total about Rp 550,000 in the BOM, and that is an estimate, not a quote.

1. **Decide the remaining open items above.** The hardware and data licences are chosen: CERN-OHL-S-2.0 for the design, CC-BY-4.0 for documentation and shared data. Confirm the repository name, and create the remote only when you are ready. Then watch the CI workflow run for the first time.
2. **Order the required electronics** from [hardware/BOM.md](../hardware/BOM.md). Borrow the balance and drying oven for calibration instead of buying them.
3. **Build and check the LED driver and photodiode amplifier** on a breadboard, following stage 1 of [hardware/assembly.md](../hardware/assembly.md). Stop at the checkpoint: the LED should drop about 1.4–1.7 V across the 10 kΩ resistor, the amplifier reference should be 0 V, and the output should rise when light reaches the photodiode. Tune the LED resistor so the blank count lands roughly in the 1500–3500 ADC range noted in the design.
4. **Build the black 1 cm optical holder** (stage 2) and prove it is light-tight before putting culture in it.
5. **Flash the firmware** (stage 4) after filling in WiFi, the API URL, and a unique device id. Do the pH two-point calibration before expecting a usable pH value. The first records should arrive with `source="measured"`.
6. **Do the blank and the five-point OD750 to dry-weight dilution series** in [docs/calibration-protocol.md](../docs/calibration-protocol.md). Replace `PLACEHOLDER_CALIBRATION` with the fitted slope and intercept, set `is_placeholder=False`, and give it a real id.
7. **Only then use the CO2 and forecast numbers for decisions.** Compare measured growth with the presets; if it differs, update the preset parameters and record why.

Read [docs/safety.md](../docs/safety.md) before any wet run. Do not power the electronics while they are wet.

## 7. Where to look

- [README.md](../README.md) — pitch, quickstart, folder map, roadmap, Bahasa Indonesia summary.
- [TASKS.md](TASKS.md) — the checklist, all 28 tasks marked done.
- [NIGHT_LOG.md](NIGHT_LOG.md) — per-task notes, checks, uncertainty, and the full decisions list.
- [docs/](../docs/) — methods: optical density, growth model, data format, sensors, CO2, dashboard, yield calculator, calibration, safety, harvests, harvest forecasting, data governance, and the cooperative agreement template.
- [hardware/](../hardware/) — BOM, wiring, assembly.
- [firmware/esp32_micropython/main.py](../firmware/esp32_micropython/main.py) — UNTESTED ON HARDWARE logger stub.
- [tests/](../tests/) — 537 tests covering the maths, storage, API, CLI, dashboard, report, forecast, harvests, area aggregates, and harvest forecasting.

## 8. Round 2 — second pass, same day

A shorter daytime round followed the overnight build. It checked the overnight work from
a fresh clone, tested other Python versions, and added three things: a safer pH input,
owner-controlled publishing, and a guide in Bahasa Indonesia. All six tasks finished;
none is marked failed. Round 2 ended with 20 tasks ticked and 314 tests, up from 293
at the end of Round 1.

| Task | Result | Main files |
| --- | --- | --- |
| 14 | Fresh-clone check: the README quickstart and section 2 above were run in a new clone with a new venv. Every command worked and the regenerated report PNG was byte-identical. One wording error fixed: the `Money: not calculated ...` line is present, but a `Notes:` block follows it | `MORNING_REPORT.md` |
| 15 | Suite passes on Python 3.10.22, 3.13.18 and 3.14.10, installed with `uv` under `~/.local/share/uv` (no sudo). No code changes were needed | `TASKS.md`, `NIGHT_LOG.md` |
| 16 | pH divider replaced: 33 kΩ in series and 27 kΩ to ground (E12 values), so 5 V maps to 2.25 V and a 5.25 V supply to 2.36 V. That is below the 3.0 V design limit and keeps the signal out of the non-linear top of the ESP32 ADC range. Firmware now converts ADC counts to board voltage and calibrates pH from volts | `hardware/wiring.md`, `hardware/BOM.md`, `hardware/assembly.md`, `docs/calibration-protocol.md`, `docs/safety.md`, `pbr/sensors/drivers/analog_ph.py`, `firmware/esp32_micropython/main.py`, `tests/test_drivers.py`, `tests/test_firmware_constants.py` |
| 17 | Publishing is now per device and private by default. New `publish`, `unpublish` and `withdraw` commands; `simulate --publish`; public CSV and JSON exports, and `GET /readings` without a device filter, include published devices only | `pbr/storage.py`, `pbr/api.py`, `pbr/__main__.py`, `docs/data-governance.md`, `README.md`, tests |
| 18 | Plain-Indonesian guide for non-programmers; every command in it was run in a fresh copy | `docs/panduan-id.md`, `README.md` |
| 19 | `simulate` now ends at the current UTC time by default; `--start` still pins it. Both committed images were regenerated from a run covering 30 Nov – 7 Dec 2026 (UTC) | `pbr/__main__.py`, `docs/img/`, `docs/dashboard.md`, tests |

Checks after the last Round 2 change: `python -m pytest -q` → 314 passed, 1 warning;
`ruff check .` → clean; the same suite passes on Python 3.10, 3.13 and 3.14; a default
7-day `simulate --db` stores 676 readings ending at the current UTC time; `forecast`
still prints the `Money: not calculated (no prices supplied)` line.

### What did not work or needs a decision

Nothing failed. Three corrections came out of this round: one sentence in section 2 was
wrong (task 14, fixed), the pH divider sat at the pin limit (task 16, redesigned), and
the dashboard screenshot and report figure had gone out of date (task 19, regenerated).

New open decisions:

1. **Publishing is a local flag, not access control** (task 17). `GET /readings?device_id=X`,
   `GET /devices`, the dashboard and `pbr report` still show unpublished devices, because
   they are the owner's local view. Say if you want the filter there too. There is no
   publish or delete endpoint over HTTP, because the API has no authentication.
2. **`withdraw` asks before deleting** (task 17; prompt added in task 22). Without
   `--yes` it deletes nothing unless you answer `y` or `yes`, and it cannot recall copies
   already exported. Keep a `public_only=False` export first if you may want the data
   again.
3. **Demo dates are now live** (task 19). A default `simulate` ends at the current time, so
   the committed images go stale; regenerate them before linking from elsewhere. The
   library default stays 2024-01-01 for the forecast and tests. The dashboard screenshot's
   chart labels use this machine's local timezone (UTC+9) while the data and the report
   title are UTC.
4. **Dependencies and CI** (tasks 15 and 22). Dependencies are unpinned, so each
   interpreter got different numpy and matplotlib versions. CI now tests Python 3.10,
   3.13 and 3.14; 3.14 was added to the workflow in task 22. Decide whether to pin
   versions once the remote exists.
5. **Indonesian wording** (task 18). `docs/panduan-id.md` was written by a non-native
   speaker. Have a native speaker review it before sharing it widely.
6. **pH divider** (task 16). 33 kΩ / 27 kΩ and the firmware conversion are design values,
   UNTESTED ON HARDWARE. Measure the divider output before connecting the ESP32, and do
   the two-point pH calibration on the real board.

## 9. Round 4 — polish, licences, harvests, and the data cooperative

This section also covers Round 3, which had no separate report. The work ran on 8–9
December 2026: seven numbered tasks (21–27) finished, none is marked failed, and the
suite grew from 314 to 537 tests. Round 3 was dashboard polish and a safer `withdraw`;
Round 4 added harvest records, three sharing tiers with coarse areas and consent, area
aggregates, a seasonal harvest forecast, and the governance documents. The licences were
chosen by you on 8 December in a separate commit (`fdaf0af`), not a numbered task.

| Task | Result | Main files |
| --- | --- | --- |
| 21 | Dashboard polish: dashed line and red triangles at the OD linear-range limit, exact x-axis range per chart, one dot-decimal number format, inline favicon; both committed images regenerated | `pbr/dashboard/index.html`, `pbr/series.py`, `docs/img/`, `docs/dashboard.md` |
| 22 | `withdraw` asks for confirmation (`y` or `yes`; `--yes` for scripts; closed stdin deletes nothing); CI matrix now includes Python 3.14 | `pbr/__main__.py`, `.github/workflows/ci.yml`, tests |
| — | Licences decided: MIT code, CERN-OHL-S-2.0 hardware, CC-BY-4.0 documentation and data | `LICENSE`, `hardware/LICENSE`, `docs/DATA-LICENSE.txt`, `README.md` |
| 23 | Harvest events: `HarvestRecord`, `docs/harvest-schema.json`, SQLite table, `pbr harvest add` and `pbr harvest list`, `POST` and `GET /harvests`, simulator threshold harvests, withdraw deletes them | `pbr/schema.py`, `pbr/storage.py`, `pbr/harvest.py`, `pbr/api.py`, `pbr/__main__.py`, `docs/harvests.md` |
| 24 | Three sharing tiers (private default, cooperative, public); `publish` and `unpublish` stay as aliases; optional coarse `area_code` (at most 64 characters, never GPS); a consent row on every tier change; old databases migrate | `pbr/storage.py`, `pbr/__main__.py`, `pbr/api.py`, `docs/data-governance.md` |
| 25 | `pbr aggregate` and `GET /aggregates`: totals from cooperative and public devices only, groups below K suppressed (default 5, floor 2), never per-device rows | `pbr/aggregate.py`, `pbr/storage.py`, `pbr/api.py`, `pbr/__main__.py` |
| 26 | Seasonal harvest forecast: 3-year simulated multi-reactor scenario, seasonal-naive and mechanistic-climate baselines, expanding-window backtest, `pbr harvest-forecast` | `pbr/harvest_forecast.py`, `pbr/__main__.py`, `docs/harvest-forecast.md` |
| 27 | Governance docs updated for tiers, areas, K and consent; cooperative agreement template in English and Bahasa Indonesia; Indonesian guide rewritten | `docs/data-governance.md`, `docs/panduan-id.md`, `docs/data-cooperative-agreement-template.md` |

### What the new commands do (checked on 9 December 2026)

- A default 7-day `simulate` still stores 676 readings. Adding
  `--harvest-threshold-g-per-l 0.4 --volume-l 5` recorded one simulated harvest
  (10.234 g wet, 2.04681 g dry); `harvest add` recorded a second.
- `share demo-01 --tier cooperative --area-code ID-JB-01` printed the tier, the area and
  `consent recorded by 'owner'`.
- `aggregate --area ID-JB-01 --period week` refused to show a one-device group:
  `no group met the minimum of 5 devices`.
- `harvest-forecast --area ID-JB-01` used the simulated scenario: 36 months, 1603
  simulated harvests, and a 12-month backtest. In that run the seasonal-naive MAE was
  117.769 g and the mechanistic-climate MAE 115.162 g. These are illustrative simulated
  scores, not a real-world result. The JSON has keys `area_code`, `backtest`, `forecast`,
  `history`, `mass_basis`, `source`, with `source = simulated_scenario`.
- `withdraw demo-01` with an `n` answer printed the prompt, said nothing was deleted, and
  exited 0. `--yes` skips the prompt.

Checks after the last Round 4 change: `.venv/bin/python -m pytest -q` → 537 passed,
1 warning; `.venv/bin/ruff check .` → clean. The suite was run on Python 3.14.4, the
interpreter in `.venv`; 3.10 and 3.13 have not been re-run since Round 2.

### What did not work or needs a decision

Nothing failed. A few corrections came out of the round: the dashboard and report images
were stale (task 21, regenerated); Round 2 decision 2 still said `withdraw` had no prompt
(task 22, fixed); statements that cooperative was only a future label and that no
aggregate endpoint existed became false after task 25 (removed); and the `withdraw`
output changed twice, so scripts that parsed the Task 23 wording must use the Task 24
wording.

New open decisions (full text in NIGHT_LOG.md):

1. **The cooperative has no transport.** A tier is a local label. Nothing is uploaded or
   synced, and area aggregates come from one local database. A group must agree how it
   collects members' databases. Say if you want built-in export/import or a server.
2. **Areas have no history.** Aggregates use each device's current `area_code`, so moving
   a device moves all of its older harvests into the new area. The area code is free text
   capped at 64 characters, not checked against a district list.
3. **Consent is self-declared.** `changed_by` defaults to `owner` and proves nothing.
   Migration from the old publish flag creates no consent rows.
4. **Suppression floor.** K defaults to 5 but may be set as low as 2; K=1 is refused.
   Groups count only devices that harvested in the period, not every registered device.
5. **Harvest records are thinner than readings.** They carry no `firmware_version` or
   `calibration_id`. Simulated harvest masses use a fixed 0.2 dry fraction, a
   placeholder. `dry_mass_g` is optional and is never estimated in totals.
6. **Forecast scope.** `harvest-forecast` uses the simulated scenario by default; database
   mode needs at least five devices. The expanding-window backtest starts from 24 months
   of history and tests 12 months ahead. Both baselines are simple; a trained model needs
   two to three years of measured harvest data.
7. **Dashboard dates.** Numbers are dot decimals everywhere, but date tick labels still
   follow the browser's language and timezone. The committed screenshot's clock times are
   local (UTC+9); stored readings are UTC.
8. **Indonesian wording.** The governance text and template need a native-speaker review.
   The cooperative agreement is a template, not legal advice. `withdraw` cannot recall
   copies already exported or shared.
