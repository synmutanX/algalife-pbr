# Morning report — AlgaLife PBR overnight build

**What this is:** a handover for the overnight AlgaLife PBR build: what exists, how to check it in a few minutes, what is still open, and what to do next.
**Who it is for:** Sofyan, before deciding what to do with this repository.

**Built:** 7 December 2026, overnight and then again during the day, on branch `overnight/pbr-prototype`. Nothing has been pushed and no remote exists. **No physical reactor has been built or tested. Every reading in this repository is simulated.**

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

The package has 314 passing tests and `ruff check .` reports no problems.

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
- The tests report `314 passed, 1 warning`. The warning is a deprecation notice from Starlette's test client, not a failure.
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

The full list is under "Decisions for Sofyan" in [NIGHT_LOG.md](NIGHT_LOG.md). The ones that block the next step:

1. **Licences.** Code is MIT. The hardware documentation and data licences are undecided; CERN-OHL-P and CC-BY-4.0 are suggested, not chosen.
2. **Repository name and remote.** No remote is configured and nothing was pushed. The branch is `overnight/pbr-prototype`, and the final GitHub name is open. The README therefore starts from the repository root instead of showing a clone URL.
3. **API exposure.** There is no authentication, TLS, or rate limiting. `serve` binds `127.0.0.1` by default. Confirm that local or trusted-LAN use is the intent.
4. **Data-format choices.** `firmware_version` is mandatory on every record, including simulated ones. A batch POST is atomic: one invalid record rejects the whole batch. JSON export is a bare array; CSV uses the fixed eight-column header.
5. **Calibration and carbon numbers.** Replace the placeholder slope and intercept only after a real dilution series, and narrow the 45–55 % carbon band only with a measured carbon content. The CO2 estimate uses the first and last OD reading, so it measures net change; say if you want an option that sums positive increases.
6. **Demo growth speed.** The 7-day Spirulina run reaches about 0.77 g/L of a 1.2 g/L carrying capacity; the plateau is at about day 18. This was left illustrative rather than sped up for a prettier chart.
7. **Forecast assumptions.** The low/high band is ±20 % on the maximum growth rate, not a confidence interval. Payback assumes the same batch repeats and ignores labour, consumables, depreciation, taxes, and financing.
8. **Hardware values to confirm.** The design uses a 0 V reference for the photodiode amplifier, a 10 kΩ LED resistor, and a 1 MΩ feedback resistor. The pH divider maps 5 V to 2.25 V, below both the 3.0 V design limit and the 3.3 V pin limit. These values have not been tested on a board. BOM prices are estimates, not quotes.
9. **Old databases.** SQLite timestamps now use fixed-width microseconds so text order matches time order. There is no old database in the repository; if you have one, re-import its JSON or CSV export.

## 5. Known limitations

- **Hardware:** none built or tested. Drivers and firmware are stubs. BOM prices are rough 2026 Indonesia retail guesses. Circuit values must be checked with a multimeter before powering the ESP32.
- **Model:** no photoinhibition, light penetration, nutrient limitation, salinity, evaporation, CO2 mass transfer, mixing, contamination, grazing, biofilm, or environmental controllers. Simulated behaviour is not evidence about a real reactor.
- **Optical density:** the linear range is limited to roughly OD < 1 for a 1 cm path. `pbr.od` flags readings outside the configured limit, but the dashboard and report still plot them; dilute samples above the limit.
- **CO2:** net change between endpoints only, based on an assumed carbon fraction, with no supply-side accounting. Not a carbon credit.
- **Forecast:** a scenario band, not a confidence interval; money excludes everything except electricity and a one-off setup cost. No default prices, no currency conversion.
- **API:** no authentication, TLS, or rate limiting; intended for `127.0.0.1` or a trusted LAN.
- **CI:** the workflow exists but has never run, because there is no remote and pushing was forbidden. Locally, the same two commands pass. Tests have been run locally on Python 3.10, 3.13 and 3.14; the workflow declares 3.10 and 3.13.
- **Dashboard:** Chart.js comes from a CDN, so the charts need internet access. The number tables still work offline. The report's `--days` window counts back from each device's last reading, not from the current time.
- **Demo dates:** `simulate` starts `--days` before the current UTC time by default, so a default run ends today. Pass `--start TIMESTAMP` for reproducible timestamps.

## 6. Suggested next step: the first physical reactor

Build the 5 L bench version first, without the optional CO2 sensor. The required electronics total about Rp 550,000 in the BOM, and that is an estimate, not a quote.

1. **Decide the open items above.** Choose the hardware and data licences, confirm the repository name, and create the remote only when you are ready. Then watch the CI workflow run for the first time.
2. **Order the required electronics** from [hardware/BOM.md](hardware/BOM.md). Borrow the balance and drying oven for calibration instead of buying them.
3. **Build and check the LED driver and photodiode amplifier** on a breadboard, following stage 1 of [hardware/assembly.md](hardware/assembly.md). Stop at the checkpoint: the LED should drop about 1.4–1.7 V across the 10 kΩ resistor, the amplifier reference should be 0 V, and the output should rise when light reaches the photodiode. Tune the LED resistor so the blank count lands roughly in the 1500–3500 ADC range noted in the design.
4. **Build the black 1 cm optical holder** (stage 2) and prove it is light-tight before putting culture in it.
5. **Flash the firmware** (stage 4) after filling in WiFi, the API URL, and a unique device id. Do the pH two-point calibration before expecting a usable pH value. The first records should arrive with `source="measured"`.
6. **Do the blank and the five-point OD750 to dry-weight dilution series** in [docs/calibration-protocol.md](docs/calibration-protocol.md). Replace `PLACEHOLDER_CALIBRATION` with the fitted slope and intercept, set `is_placeholder=False`, and give it a real id.
7. **Only then use the CO2 and forecast numbers for decisions.** Compare measured growth with the presets; if it differs, update the preset parameters and record why.

Read [docs/safety.md](docs/safety.md) before any wet run. Do not power the electronics while they are wet.

## 7. Where to look

- [README.md](README.md) — pitch, quickstart, folder map, roadmap, Bahasa Indonesia summary.
- [TASKS.md](TASKS.md) — the checklist, all 20 tasks marked done.
- [NIGHT_LOG.md](NIGHT_LOG.md) — per-task notes, checks, uncertainty, and the full decisions list.
- [docs/](docs/) — methods: optical density, growth model, data format, sensors, CO2, dashboard, yield calculator, calibration, safety.
- [hardware/](hardware/) — BOM, wiring, assembly.
- [firmware/esp32_micropython/main.py](firmware/esp32_micropython/main.py) — UNTESTED ON HARDWARE logger stub.
- [tests/](tests/) — 314 tests covering the maths, storage, API, CLI, dashboard, report, and forecast.

## 8. Round 2 — second pass, same day

A shorter daytime round followed the overnight build. It checked the overnight work from
a fresh clone, tested other Python versions, and added three things: a safer pH input,
owner-controlled publishing, and a guide in Bahasa Indonesia. All six tasks finished;
none is marked failed. [TASKS.md](TASKS.md) now has 20 tasks ticked, and the suite has
314 tests, up from 293 at the end of Round 1.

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
   already exported. Keep a `published_only=False` export first if you may want the data
   again.
3. **Demo dates are now live** (task 19). A default `simulate` ends at the current time, so
   the committed images go stale; regenerate them before linking from elsewhere. The
   library default stays 2024-01-01 for the forecast and tests. The dashboard screenshot's
   chart labels use this machine's local timezone (UTC+9) while the data and the report
   title are UTC.
4. **Dependencies and CI** (task 15). Dependencies are unpinned, so each interpreter got
   different numpy and matplotlib versions. CI tests 3.10 and 3.13; 3.14 passed locally
   only. Decide whether to add 3.14 to the workflow or pin versions, once the remote
   exists.
5. **Indonesian wording** (task 18). `docs/panduan-id.md` was written by a non-native
   speaker. Have a native speaker review it before sharing it widely.
6. **pH divider** (task 16). 33 kΩ / 27 kΩ and the firmware conversion are design values,
   UNTESTED ON HARDWARE. Measure the divider output before connecting the ESP32, and do
   the two-point pH calibration on the real board.