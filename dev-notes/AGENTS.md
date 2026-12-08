# AGENTS.md — AlgaLife PBR (overnight build)

You are working **unattended overnight**. Nobody can answer questions until morning.
When something is unclear, choose the simplest reasonable option, write the decision
in `NIGHT_LOG.md` under "Decisions for Sofyan", and keep going.

## What this project is

AlgaLife PBR is an **open-source, low-cost, portable IoT photobioreactor** for growing
microalgae (Spirulina / Chlorella) on rooftops and small urban spaces in Indonesia.
The device logs growth conditions (light, temperature, pH, optical density, CO2) and
publishes them in an **open, documented data format**, so that households, schools and
small cooperatives can run their own reactor and **own and verify their own data**
(including an estimate of how much CO2 the culture fixed).

The owner is Sofyan (bioinformatics engineer, PhD student in Tokyo). This repo will be
linked in a Mozilla Foundation Fellowship application as "the thing reviewers can open",
so it must be **honest, runnable in 3 commands, and clearly documented**.

## Starting point

- `legacy/OD/` is the original v0 sketch (Nov 2024). It is a pure simulation with random numbers.
  Known bug: `OD = 2 - (I0 / I)` is wrong and produces negative OD (see `legacy/OD/od_data.csv`).
  **Do not delete or edit `legacy/OD/`, `legacy/nightlight/`, `legacy/nighlight-server/`.** Build the new code
  beside them and mention in the README that `legacy/OD/` is the historical v0.
- New code goes in: `pbr/` (Python package), `tests/`, `docs/`, `hardware/`, `firmware/`.

## Hard rules

1. **Never `git push`, never add remotes, never touch other repos or folders outside this repo.**
2. Local commits only: one commit per finished task, message `task N: <short title>`.
3. Never read, create, or print secrets (.env, tokens, keys). No API keys are needed.
4. **Honesty about data:** everything produced tonight is simulated. Every simulated
   record must carry `source="simulated"`. Never write "measured", "validated", "field-tested",
   "certified" or claim real-world results anywhere. Hardware drivers you cannot test
   must be labelled `UNTESTED ON HARDWARE` at the top of the file.
5. **No invented citations.** The only references you may cite are listed below. If you
   need another, write `(citation needed)` and list it in NIGHT_LOG.md.
6. Do not write any Mozilla application text (LOI answers, essays). Code and docs only.
7. Do not touch the old AlgaLife repo (Android app, ML regression model). Its useful core —
   "how much will a reactor produce" — is rebuilt here as the transparent calculator in Task 9.
8. Keep dependencies small. Python ≥ 3.10. Use a local virtualenv at `.venv`
   (create it if missing: `python -m venv .venv`, then use `.venv`'s python/pip).
9. Run `python -m pytest -q` before every commit. Do not commit with failing tests.
   If a test cannot pass, mark the test `xfail` with a reason and log it.
10. Do only the ONE task you were asked to do in this run, then stop.

## Stack

- Python package `pbr` with `pyproject.toml` (setuptools). Deps: `fastapi`, `uvicorn`,
  `pydantic`, `numpy`, `matplotlib` (for report PNGs). Dev: `pytest`, `httpx`, `ruff`.
- Storage: SQLite via the standard library `sqlite3`.
- Dashboard: one static HTML file served by the API, Chart.js from a CDN, no build step.
- CLI: `python -m pbr simulate ...`, `python -m pbr serve`, `python -m pbr report ...`.

## Science notes (use these; keep parameters as clearly-labelled defaults)

- **Optical density (Beer–Lambert):** `OD = log10(I0 / I)`, where `I0` = detector reading
  through a blank (medium only) and `I` = reading through the culture, same LED, same path.
  Reject `I <= 0` or `I0 <= 0`. OD750 (750 nm) is common because it avoids chlorophyll
  absorption; OD680 is also used. Linear range is limited (roughly OD < 1 for a 1 cm path);
  above that the sample should be diluted — flag readings outside the configured linear range.
- **OD → biomass:** dry weight (g/L) = `slope * OD + intercept`. This is strain- and
  device-specific and MUST be calibrated. Ship a placeholder calibration with
  `is_placeholder: true` and print a warning whenever it is used.
- **CO2 fixed:** ≈ 1.83 g CO2 per g dry biomass produced, from ~50 % carbon content
  (0.5 × 44/12). Reference: Chisti, Y. (2007) Biodiesel from microalgae. *Biotechnology
  Advances* 25:294–306. Report CO2 as an **estimate with a range** (e.g. carbon content
  45–55 % → 1.65–2.02 g/g) and state it is not a certified carbon credit.
- **Growth model for the simulator (illustrative):** logistic growth
  `dX/dt = mu_max * f_I * f_T * f_pH * X * (1 - X / X_max)` with
  `f_I = I / (K_I + I)` (light in µmol photons m⁻² s⁻¹), a bell-shaped `f_T` around an
  optimum temperature, and a bell-shaped `f_pH`. Default presets (label as illustrative):
  Spirulina: T_opt ≈ 32 °C, pH_opt ≈ 9.5; Chlorella: T_opt ≈ 27 °C, pH_opt ≈ 7.5.
  Add day/night light cycles, daily temperature swing, pH drifting up as CO2 is consumed,
  and realistic sensor noise. Seeded randomness so runs are reproducible.
- **Light sensors:** lux sensors (e.g. BH1750) do not measure PAR; any lux→PAR conversion
  depends on the light source. Document this; keep the conversion factor configurable.

## Target hardware (drivers are stubs tonight)

ESP32 or Raspberry Pi; LED + photodiode/light sensor for OD; DS18B20 (temperature);
analog pH probe with ADC; SCD30/SCD4x-class CO2 sensor (optional). Keep a clean
`Sensor` interface so simulated and real drivers are interchangeable.

## Data format (long / tidy)

One record per reading: `timestamp` (ISO 8601, UTC), `device_id`, `quantity`
(e.g. `optical_density`, `temperature`, `ph`, `light`, `co2_ppm`), `value`, `unit`,
`source` (`simulated` | `measured`), `calibration_id` (nullable), `firmware_version`.
Publish a JSON Schema in `docs/data-schema.json` and explain it in `docs/data-schema.md`.

## Writing style for docs

Plain English, short sentences, for a reader who is not a programmer (a teacher, a
farmer cooperative, a reviewer). Each doc starts with a 2-line "What this is / who it is for".
