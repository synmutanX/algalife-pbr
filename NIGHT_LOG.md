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

## Decisions for Sofyan

- None yet for Task 1.