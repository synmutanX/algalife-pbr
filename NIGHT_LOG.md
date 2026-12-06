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

## Decisions for Sofyan

- None yet for Task 1.