# Phase 1 — Full Repository Inventory

**Repository:** `C:\OMINS` (`release-candidate/omnis-rc1`)  
**Audit Date:** 2026-12-08

## Summary Classification

| Category | Scope / Paths | Count | Status | Recommendation |
| :--- | :--- | ---: | :--- | :--- |
| **PRODUCTION** | `app/**/*.py` (34 subpackages), `desktop/src/**/*`, `desktop/electron/*.ts`, `scripts/start_backend.py` | 150+ | Active | Keep; modularize largest modules per `TECHNICAL_DEBT_REPORT.md` |
| **TEST** | `tests/test_*.py` (88 files), `desktop/src/test/*.test.*` (14 files), `desktop/e2e/*.spec.ts` (22 files) | 124 | Active | Keep all regression/domain suites; maintain 0 regressions |
| **CONFIGURATION** | `pyproject.toml`, `.env.example`, `.gitignore`, `desktop/package.json`, `desktop/tsconfig*.json`, `desktop/vite.config.ts`, `desktop/playwright.config.ts`, `.github/` | 10+ | Active | Hardened `.env.example` and `.gitignore` |
| **DOCUMENTATION** | `README.md`, `ARCHITECTURE_OVERVIEW.md`, `desktop/README.md`, `docs/audits/*.md`, `docs/archive/*.md` | 38 | Organized | Root limited to `README.md` & `ARCHITECTURE_OVERVIEW.md`; 27 phase docs archived to `docs/archive/` |
| **ASSETS** | `app/omnis_ui/assets/*`, `desktop/build/*`, `assets/README.md` | 8+ | Active | Keep; indexed via `assets/README.md` |
| **TEMPORARY** | `.coverage`, `coverage.json`, `coverage_*.txt`, `backend-*.log`, `world-awareness-*.log`, `build/`, `reports/` | 11 | **Removed** | Deleted from disk and excluded via `.gitignore` |
| **DUPLICATE / OBSOLETE** | `pyright.json`, `pyright_after.json`, `pyright-report.json`, `pyright-report.txt`, `pyright-summary.txt`, `pyright_summary_short.txt` | 6 | **Removed** | Deleted from disk; excluded via `.gitignore` |
| **EXPERIMENTAL** | `app/cognition/autonomous_engine.py::_auto_check_elapsed_breach` (dead ETA breach hook) | 1 method | **Removed** | Deleted unreachable method; live stopwatch is authoritative |

## Top-Level Directory Map (Post-Hardening)

| Path | Purpose | Status |
| :--- | :--- | :--- |
| `app/` | Python 3.11+ FastAPI backend, synthesis engine, onboarding, plugins, SQLite | PRODUCTION |
| `desktop/` | Electron + React + TypeScript desktop shell, unit tests, Playwright E2E | PRODUCTION |
| `tests/` | Pytest backend, onboarding, synthesis, runner, and security test suites | TEST |
| `scripts/` | Backend launcher (`start_backend.py`), Playwright API helper, acceptance & benchmark CLIs | PRODUCTION / TOOLING |
| `docs/` | `docs/audits/` (hardening reports) and `docs/archive/` (27 historical phase reports) | DOCUMENTATION |
| `assets/` | Asset registry & shared static documentation assets | ASSETS |
