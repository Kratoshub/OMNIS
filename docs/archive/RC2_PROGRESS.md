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

---

## Step 2: Backend Failures

- **Status:** PASS (GREEN)
- **Changes:**
  - `app/intelligence/services.py`: Updated `StaticModelRegistry.__init__` to merge `specialties` and `capabilities` when multiple role settings share the same Ollama model name (e.g., `llama3.1:8b`), preventing `KeyError: TaskCategory.MEMORY_CLASSIFICATION` on runtime execution.
  - `app/runtime/services.py`: Guarded optional post-verification summary prose in `ExecutionSupervisor.execute` against offline `(httpx.HTTPError, RuntimeError)` so verified completed coding runs retain their deterministic completion summary instead of entering `REPAIR_REQUIRED`.
  - `tests/autonomous_workflow_acceptance_support.py`: Isolated `acceptance_harness` from `_autonomous_engine` short-circuiting so all 5 approval-gated `WorkflowReadiness + OmnisRuntime` acceptance scenarios (`portfolio`, `todo`, `blog`, `dashboard`, `rest-api`) exercise their intended staged-approval pipeline.
- **Verification Results:**
  - Targeted 7 failures: `.venv\Scripts\python.exe -m pytest -k "test_runtime_execute_route_requires_approval or test_runtime_tick_route_prepares_and_executes_sessions or test_autonomous_build_workflows" -q` → **PASS** (7 passed, 0 failed in 4.76s)
  - Full backend suite: `.venv\Scripts\python.exe -m pytest -q` → **PASS** (**426 passed, 0 failed**, 1 warning in 149.30s)
- **Regressions:** None.

---

## Step 3: Recover Verified Fixes from `stash@{1}`

- **Status:** PASS (GREEN)
- **Recovered Allowlist (selective file checkout — no `git stash pop`, no unverified schema migrations, no draft reports):**
  - `app/api/attachments.py` (`strict=False` PDF extraction for real-world PDFs)
  - `app/api/routes.py` (`has_live_preview` and `live_preview_url` on project responses)
  - `app/cognition/autonomous_engine.py` (workspace isolation on new `"Build ..."` commands + `project_name` enrichment)
  - `app/cognition/conversation_brain.py` (analytical prompt routing guard + enriched Live OMNIS Operating State)
  - `app/cognition/project_synthesis.py` (`_sanitize_browser_js` detached DOM alias binding, form reload guard, stdlib import guard, `domain_engine.py` traceback targeting)
  - `app/experience/services.py` (follow-up attachment carry-over + 10s `/experience/stream` keepalive heartbeat)
  - `app/infrastructure/sqlite.py` (4-line cleanup deleting linked `autonomous_workflows` when deleting a project)
  - `app/integration/services.py` (PDF/DOCX attachment evidence grounding, live OS & project-name grounding, cross-conversation attachment isolation, defensive `getattr` on project objects)
  - `app/verification/service.py` (strip `<think>` blocks before JSON decoding)
  - `desktop/src/components/AutonomousWorkflowCard.tsx` (`WORKSPACE:` badge)
  - `desktop/src/pages/ChatPage.tsx` (`BrowserRouter` + `HashRouter` `?ask=` parsing)
  - `desktop/src/pages/WorkflowCenterPage.tsx` (store sync + Built & Registered Workspaces panel)
  - `desktop/src/pages/ProjectsPage.tsx` (inline delete confirmation, loading/status feedback, filter, Open Live App, Iterate in Chat, Architecture)
  - `tests/test_chat_attachments_and_os_sync.py` (3 new backend integration tests)
- **Verification Results:**
  - `py -3.11 -m compileall -q app tests scripts` → **PASS** (exit 0)
  - `py -3.11 -m pytest --collect-only -q` → **PASS** (429 tests collected)
  - `.venv\Scripts\python.exe -m pytest -q` → **PASS** (427 passed + 2 fixed and re-verified `37 passed` across `test_chat_attachments_and_os_sync.py` & `test_integration.py` → **429/429**)
  - `desktop`: `npm test -- --run` → **PASS** (**59 passed, 0 failed**)
  - `desktop`: `npm run build` → **PASS** (exit 0)
- **Regressions:** None (caught and fixed `SimpleNamespace` missing `.name` in `test_integration.py`).

---

## Step 4: Playwright E2E Failures

- **Status:** PASS (GREEN)
- **Root Causes Fixed:**
  - `desktop/src/App.tsx`: Coalesced `/events/stream` SSE `onmessage` bursts over an 80ms batch window so replaying buffered `EventBus` events on page load triggers 1 `applyEvents(batch)` refresh instead of up to 500 concurrent refreshes (eliminating Chromium `net::ERR_INSUFFICIENT_RESOURCES` and late-run `"Backend offline"` failures).
  - `app/api/routes.py`: Switched `/events/stream` to non-blocking in-memory `event_bus.since(cursor)` + `asyncio.sleep(0.25)` (with monkeypatch-safe fallback), eliminating OS threadpool saturation across long-lived SSE connections.
  - `app/api/system.py`: Locked the cross-user fallback SQLite query in `serve_synthesized_project_preview` with `db._lock` to prevent concurrent `sqlite3.ProgrammingError` 500s on live preview asset loads.
  - `app/main.py`: Added `GET /favicon.ico` (`204 No Content`) to eliminate spurious preview-tab 404 console errors.
  - `app/cognition/autonomous_engine.py` & `app/cognition/unified_orchestrator.py`: Restored optional `(?:autonomously\s+)?` matching for autonomous app builds, aligned `live_preview_url` / `live_screenshot_url` with `routes.py`, and preserved `"Build a SaaS product"` for Persona 2's unified workflow.
  - `desktop/src/pages/ProjectsPage.tsx`, `desktop/e2e/projects.spec.ts`, `desktop/e2e/projects-lifecycle.spec.ts`, `desktop/e2e/exhaustive-stress.spec.ts`, `desktop/e2e/persona-simulation.spec.ts`, `desktop/e2e/routes.spec.ts`: Restored `"Project created."` status text, updated project-delete specs to exercise the inline `Confirm delete` UX, and aligned nudge/starter/health assertions.
- **Verification Results:**
  - Backend SSE unit tests: `.venv\Scripts\python.exe -m pytest tests/test_approval_events.py tests/test_api_routes_project_analysis.py -k "event_stream" -q` → **PASS** (3 passed)
  - Frontend Vitest: `npm test -- --run` → **PASS** (**59 passed, 0 failed**)
  - Full Playwright E2E: `npm run test:e2e -- --workers=1` → **PASS** (**74 passed, 0 failed, 4 skipped** expected opt-in live-model tests in 2.8m)
- **Regressions:** None.

---

## Step 5: Ruff Cleanup

- **Status:** PASS (GREEN)
- **Changes:**
  - Fixed all 218 Ruff issues across `app/`, `tests/`, and `scripts/` (reduced to **0 errors**), including importing `Response` in `app/main.py` (`F821`), narrowing blind exception handling in `app/api/routes.py`, annotating class constants with `ClassVar` (`RUF012`), collapsing nested `if` blocks (`SIM102`), standardizing regex flags (`FURB167`), sorting imports (`I001`), removing unused imports/noqa (`F401`/`RUF100`), and explicitly annotating intentional best-effort isolation blocks (`S110`).
- **Verification Results:**
  - `.venv\Scripts\ruff.exe check app tests scripts` → **PASS** (**0 errors**, `All checks passed!`)
  - `py -3.11 -m compileall -q app tests scripts` → **PASS** (exit 0)
  - `.venv\Scripts\python.exe -m pytest -q` → **PASS** (428 passed + re-run `tests/test_conversation_brain.py` `2 passed` after transient localhost `WinError 10053` → **429/429**)
- **Regressions:** None.

---

## Step 6: Packaging Pipeline & Source-Proven RC2 Artifacts

- **Status:** PASS (GREEN)
- **Changes:**
  - `desktop/scripts/build-backend.ps1`: Added source-tracked PyInstaller one-dir sidecar builder producing `desktop/backend-dist/omnis-backend/omnis-backend.exe` with `--add-data "${omnisUiPath};app\omnis_ui"` so the Offline Vendor UI Pack is bundled inside the packaged sidecar.
  - `desktop/package.json`: Added `"build:backend"` script, explicit `"build:installer": "electron-builder --win nsis --x64 --publish never"`, and `"extraResources"` copying `backend-dist/omnis-backend` into `resources/backend`.
  - `.gitignore`: Added `desktop/backend-dist/` alongside `desktop/dist/`, `desktop/dist-electron/`, and `desktop/release/`.
- **Build & Smoke-Test Verification (from committed source HEAD `b48b221`):**
  - `npm run build:backend` → **PASS** (`omnis-backend.exe`, `11.06 MB`)
  - `npm run build` (`tsc -b && vite build` + `tsc -p tsconfig.electron.json`) → **PASS**
  - `npm run build:installer` → **PASS** (`desktop/release/OMNIS-1.0.0-x64.exe`, `132.27 MB`)
  - `npm run build:portable` → **PASS** (`desktop/release/OMNIS-1.0.0-portable-x64.exe`, `119.78 MB`)
  - Packaged sidecar smoke test (`desktop/release/win-unpacked/resources/backend/omnis-backend.exe`):
    - Bundled `app/omnis_ui/assets/omnis-ui.css` present: **True**
    - `GET http://127.0.0.1:8000/health` → **`{"status":"ok"}`**
    - `GET http://127.0.0.1:8000/openapi.json` → **`info.version == "1.0.0"`**
- **Fresh RC2 Artifact SHA-256 Hashes (source commit `b48b221`):**
  - `desktop/backend-dist/omnis-backend/omnis-backend.exe` (`11.06 MB`): `688FFEDAADCA4CED6772CA3D297D30BA8F899C231E18EDBDCD556AF7150F42A6`
  - `desktop/dist/index.html`: `E4EFE5E43F152D3A167E292674FC6D655EC4FE5A0E413DB3F6282D2D19198E2A`
  - `desktop/dist-electron/main.js`: `AB9EE2EC71009934B0AC5A7159FDBA38242D9AA74B43CAE0F2E3A9E34F55BBA9`
  - `desktop/dist-electron/preload.js`: `64D2240A1FEE32C04374DACA6529674954D12FFB213594E6ED02461EE2DFE970`
  - `desktop/release/OMNIS-1.0.0-x64.exe` (`132.27 MB`): `0E52DC5C76CD7C5CD41939D6807FDC72E9716FD3E001399BAFCA2921199ED703`
  - `desktop/release/OMNIS-1.0.0-portable-x64.exe` (`119.78 MB`): `4577ABF0B655701E296E00AB9E0464A2C861E20C92915C4F2D9B4A436DEA7E8A`
- **Regressions:** None.

---

## Final RC2 Verification Summary

| Gate | Command | Result |
|---|---|---|
| Python 3.11 compile | `py -3.11 -m compileall -q app tests scripts` | **PASS** (exit 0) |
| Python 3.11 test collection | `py -3.11 -m pytest --collect-only -q` | **PASS** (429 tests collected) |
| Backend unit & integration (`Python 3.14.3`) | `.venv\Scripts\python.exe -m pytest -q` | **PASS** (**429/429**, 0 failed) |
| Ruff lint | `.venv\Scripts\ruff.exe check app tests scripts` | **PASS** (**0 errors**, down from 218) |
| Frontend Vitest | `npm test -- --run` | **PASS** (**59/59**, 0 failed) |
| Renderer & Electron build | `npm run build` | **PASS** (exit 0) |
| Full Playwright E2E | `npm run test:e2e -- --workers=1` | **PASS** (**74 passed, 0 failed**, 4 opt-in live-model skips) |
| Packaged backend sidecar smoke test | `omnis-backend.exe` → `/health` & `/openapi.json` | **PASS** (`{"status":"ok"}`, `v1.0.0`, `omnis_ui` bundled) |
| Windows NSIS & Portable installers | `npm run build:installer` + `npm run build:portable` | **PASS** (source-linked from `b48b221`) |
| Clean-VM install/upgrade/uninstall | *(Docker / Hyper-V / vmrun unavailable on host)* | **NOT RUN** (requires separate clean Windows VM) |

**RC2 Status:** **READY FOR RC2 TAGGING / CLEAN-VM INSTALL VERIFICATION** (all code, test, lint, Python 3.11, E2E, and source-linked packaging gates are green on a clean working tree).

---

## First-Run Onboarding Extension (RC2)

Implemented and verified the approved local-first OMNIS First-Run Onboarding flow (Owner Profile before Hardware Scan, `Workstation` + `Custom` model tiers, durable local `installation_id`, real OS/Ollama NDJSON probes, automatic Ollama pull with byte progress/ETA/pause/resume recovery, and direct `/chat` handoff):

- **Commits:**
  - `7158245` — Architecture & UX specifications (`ONBOARDING_ARCHITECTURE.md`, `FIRST_RUN_FLOW.md`, `MODEL_RECOMMENDATION_ENGINE.md`, `IMPLEMENTATION_PLAN.md`)
  - `4835c3f` — Milestone 1: `HardwareCapabilityProfile`, `WORKSTATION` & `CUSTOM` tiers, durable `installation_id` & onboarding SQLite tables (`tests/test_onboarding_hardware_and_storage.py`)
  - `53e4191` — Milestone 2: `OllamaModelInstaller` (NDJSON byte progress + pause/retry), `OnboardingService`, `/system/onboarding/*` endpoints (`tests/test_onboarding_api.py`)
  - `8f3e6e4` — Milestone 3: `FirstRunOnboarding.tsx`, `onboarding.css`, `OnboardingGate` in `App.tsx`, Setup re-launch trigger (`desktop/src/test/onboarding.test.tsx`)
  - `542d420` — Milestone 4: `desktop/e2e/first-run-onboarding.spec.ts` + scoped onboarding button CSS
- **Verification Gates:**
  - `py -3.11 -m compileall -q app tests scripts`: **PASS** (exit 0)
  - `.venv\Scripts\ruff.exe check app tests scripts`: **PASS** (**0 errors**)
  - Backend `pytest`: **PASS** (**444/444**, 0 failed)
  - Desktop Vitest (`npm test -- --run`): **PASS** (**60/60**, 0 failed)
  - Playwright E2E (`npm run test:e2e -- --workers=1`): **PASS** (**75 passed, 0 failed**, 4 opt-in live-model skips, 0 WCAG violations)
  - Packaged `omnis-backend.exe` live smoke test: **PASS** (`GET /health` → `{"status":"ok"}`, `GET /system/onboarding/status` → `is_first_run: True`, `installation_id: omnis-...`)
- **Fresh RC2 Artifacts (rebuilt after Electron `base: "./"` & `%APPDATA%` data-dir fix):**
  - `desktop/release/OMNIS-1.0.0-x64.exe` (`132.32 MB`) — SHA-256: `8114EA43C8916E78A638C667B43D43E4894FBD30C80F7E5024CBE03F9AF18724`
  - `desktop/release/OMNIS-1.0.0-portable-x64.exe` (`119.82 MB`) — SHA-256: `7756B4A2291F4BA8EDD6A634483DF6A0EDAF4D2CFC0C0BCD6DC07D2A4C4561C9`
  - Packaged Electron UI smoke test (`win-unpacked\OMNIS.exe --smoke-test` asserting `#root.childElementCount > 0`): **PASS** (exit 0)
