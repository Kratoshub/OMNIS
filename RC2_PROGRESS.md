# OMNIS RC2 Stabilization Progress

**Branch:** `release-candidate/omnis-rc1`  
**Starting Baseline Commit:** `9cdba9a` (+ `42ccb18` adding `OMNIS_CURRENT_STATE_AND_CAPABILITIES.md`)  
**Policy:** Strict feature freeze — no new features, no onboarding/owner-profile/hardware-detection/model-installer additions. Each step must pass its verification gates before advancing to the next step.

---

## Step 1: Python 3.11 Compatibility Fixes & Version Alignment

- **Status:** PASS (GREEN)
- **Changes:**
  - `app/plugins/core_plugins.py`: Extracted `safe_title` outside the SVG f-string expression to eliminate Python 3.11 `SyntaxError: f-string expression part cannot include a backslash`.
  - `app/missions/service.py`: Added `from __future__ import annotations` so `MissionService.list` no longer shadows builtin `list` when evaluating `list[Goal]` / `list[Milestone]` on Python 3.11.
  - `app/main.py`: Aligned FastAPI constructor version from `0.1.0` to `1.0.0` matching `pyproject.toml` and `desktop/package.json`.
- **Verification Results:**
  - `py -3.11 -m compileall -q app tests scripts` → **PASS** (exit 0, 0 errors)
  - `py -3.11 -m pytest --collect-only -q` → **PASS** (426 tests collected in 0.90s)
  - `py -3.11 -m pytest tests/test_phase4_projects.py tests/test_omnis_ui_pack.py -q` → **PASS** (8 passed, 0 failed)
  - `.venv\Scripts\python.exe -m pytest tests/test_phase4_projects.py tests/test_omnis_ui_pack.py -q` → **PASS** (8 passed, 0 failed)
- **Regressions:** None.
