# OMNIS RC2 Dynamic Port & Auto-Install Certification

**Date:** 2026-12-06  
**Branch:** `release-candidate/omnis-rc1`  
**Product Version:** `1.0.0`

---

## 1. Certification Matrix

| Verification Area | Method / Suite | Result |
|---|---|---|
| Python 3.11 compile compatibility | `py -3.11 -m compileall -q app tests scripts` | **PASS** (exit 0) |
| Static lint (`Ruff`) | `.venv\Scripts\ruff.exe check app tests scripts` | **PASS** (**0 errors**) |
| Full backend test suite (`pytest`) | `.venv\Scripts\python.exe -m pytest -q` | **PASS** (**446/446 passed**, 0 failed) |
| Occupied-port detection & automatic port fallback | `tests/test_dynamic_backend_port.py` | **PASS** (conflict exit `48` / `10048` + live free-port boot + `/openapi.json` identity check) |
| Onboarding flow, Custom tier, interrupted pull & resume | `tests/test_onboarding_api.py` + `tests/test_onboarding_hardware_and_storage.py` | **PASS** (15/15 passed, including restart `pulling` → `paused` recovery) |
| Frontend unit & integration (`Vitest`) | `npm test -- --run` | **PASS** (**62/62 passed**, 0 failed — includes dynamic `getApiBaseUrl()`, already-installed skip, and missing-Ollama guided setup) |
| Full desktop E2E (`Playwright`) | `npm run test:e2e -- --workers=1` | **PASS** (**75 passed, 0 failed**, 4 opt-in live-model skips, 0 WCAG violations) |
| Packaged Electron UI mount smoke test | `win-unpacked\OMNIS.exe --smoke-test` (`#root.childElementCount > 0`) | **PASS** (exit 0) |
| Packaged dynamic-port backend smoke test | `OMNIS_BACKEND_PORT=49876` → `omnis-backend.exe` | **PASS** (`{"status":"ok"}`, `is_first_run: True`, `installation_id: omnis-7bd7995954dc4222`) |

---

## 2. Certified RC2 Distributables

- **Windows NSIS Installer:** `desktop/release/OMNIS-1.0.0-x64.exe` (`132.32 MB`)  
  - **SHA-256:** `F41AC4AACBE9D8C3CA5965C95A2D15D5F4C621766588C33F7E1F0C0E2E7DA8AD`
- **Windows Portable Executable:** `desktop/release/OMNIS-1.0.0-portable-x64.exe` (`119.82 MB`)  
  - **SHA-256:** `8260D88CF440795AF07F5AD3FB516791904CF841D2BD307D34F2884E10AB218E`

---

## 3. Accompanying Technical Reports

- `DYNAMIC_PORT_ARCHITECTURE.md`
- `BACKEND_STARTUP_HARDENING.md`
- `AUTO_MODEL_INSTALL_REPORT.md`

**Certification Verdict:** **CERTIFIED — 0 REGRESSIONS.** Safe for distribution to clean Windows machines regardless of whether port `8000` is occupied or Ollama is pre-installed.
