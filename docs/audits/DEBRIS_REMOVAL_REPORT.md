# Phase 5 — Development Debris Removal Report

## Removed Artifacts (17 items, ~2.8 MB of root noise)

| Path | Category | Justification |
| :--- | :--- | :--- |
| `.coverage` | Coverage binary | Ephemeral local pytest-cov output (`1.08 MB`) |
| `coverage.json` | Coverage dump | Ephemeral local coverage JSON (`1.15 MB`) |
| `coverage_backend.txt` | Empty scratch | 0-byte leftover file |
| `coverage_missing.txt` | Coverage scratch | Stale local coverage text dump |
| `coverage_targeted.txt` | Coverage scratch | Stale local coverage text dump |
| `backend-err.log`, `backend-out.log` | Runtime logs | Local dev process stderr/stdout logs |
| `world-awareness-err.log`, `world-awareness-out.log` | Runtime logs | Local dev process stderr/stdout logs |
| `pyright.json`, `pyright_after.json` | Duplicate analysis | Duplicate Pyright JSON dumps (`307 KB`) |
| `pyright-report.json`, `pyright-report.txt` | Duplicate analysis | Stale Pyright report dumps (`230 KB`) |
| `pyright-summary.txt`, `pyright_summary_short.txt` | Duplicate analysis | Stale Pyright summary dumps (`61 KB`) |
| `build/` | Build scratch | Empty PyInstaller scratch folder |
| `reports/` | Benchmark scratch | Old Nov-2026 local benchmark JSON/MD runs (already gitignored) |

## `.gitignore` Hardening
Added `build/` and `dist/` to `.gitignore` alongside existing `.coverage`, `coverage*.txt`, `coverage.json`, `pyright*.json`, `pyright*.txt`, `*.log`, `data/`, `projects/`, and `reports/` rules so development debris cannot re-enter version control.
