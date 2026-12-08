# OMNIS RC2 First-Run Onboarding Implementation Plan (`IMPLEMENTATION_PLAN.md`)

**Strategy:** Incremental, test-gated milestones on top of RC2 (`6274f7f`), maintaining 100% backward compatibility with all `429` backend tests, `59` Vitest tests, `74` Playwright E2E tests, Python 3.11 compatibility, and `0` Ruff lint errors.

---

## Milestone 1: Hardware Profile Extension & SQLite Schema (Backend Core)

- **Files to modify / create:**
  - `app/hardware.py`:
    - Add `ModelTier.WORKSTATION` (`"workstation"`) and `ModelTier.CUSTOM` (`"custom"`), plus `HardwareCapabilityProfile` (extending `HardwareInfo` with `ram_available_gb`, `gpu_name`, `cpu_name`, `disk_free_gb`, `disk_total_gb`, `os_name`, `os_version`, model size catalog, custom-tier model resolver, and disk-headroom-aware `recommend_tier()`).
    - Keep `HardwareInfo`, `detect_hardware()`, `select_tier()`, `tier_overrides()`, and `models_to_pull()` 100% backward-compatible for existing callers and tests.
  - `app/infrastructure/sqlite.py`:
    - Add idempotent `CREATE TABLE IF NOT EXISTS` definitions for `onboarding_state` (including durable `installation_id` and `custom_models_json`), `owner_profiles`, and `model_download_jobs`.
    - Add thread-safe CRUD methods (`get_or_create_installation_id`, `get_onboarding_state`, `upsert_onboarding_state`, `get_owner_profile`, `upsert_owner_profile`, `list_model_download_jobs`, `upsert_model_download_job`) and mark stale `pulling` jobs as `paused` inside `recover_interrupted_work()`.
  - `app/onboarding/__init__.py`, `app/onboarding/models.py`:
    - Typed dataclasses for `OwnerProfile`, `OnboardingState` (with `installation_id` and `custom_models`), `ModelDownloadJob`, and `HardwareScanEvent`.
- **Verification Gate:**
  - New unit tests in `tests/test_onboarding_hardware_and_storage.py` covering all 4 tiers, disk-headroom downgrade, SQLite round-trips, and crash-recovery transition (`pulling` → `paused`).
  - `py -3.11 -m compileall -q app tests scripts` + `.venv\Scripts\ruff.exe check app tests scripts` + existing `tests/test_hardware_cascade.py`.

---

## Milestone 2: Onboarding Service, Ollama Auto-Installer & System Routes

- **Files to create / modify:**
  - `app/onboarding/installer.py`:
    - Implement `OllamaModelInstaller` with model-name regex validation, streaming `POST /api/pull` NDJSON reader, real throughput/ETA calculation, `cancel(user_id, model_name)` via `asyncio.Event` / cancellation token, SQLite checkpointing, and post-pull `GET /api/tags` verification.
  - `app/onboarding/service.py`:
    - Implement `OnboardingService`:
      - `get_status(user_id)` with automatic existing-user detection (never hijacks upgraded installs that already have data).
      - `stream_hardware_scan(user_id)` yielding 5 real probe events (`os_cpu`, `memory`, `gpu`, `storage`, `ollama`) + final `recommendation`.
      - `save_owner_profile(user_id, ...)` persisting `owner_profiles` and syncing traits into `personal_profile`.
      - `initialize_workspace(user_id, selected_tier)` seeding grounded owner memories via `MemoryService`, applying active tier/model role bindings, creating the first `Conversation` in `ConversationManager` with a personalized welcome turn, and marking `onboarding_state.status = 'completed'`.
      - `skip(user_id)` marking `status = 'skipped'`.
  - `app/main.py` & `app/api/system.py`:
    - Wire `app.state.onboarding_service` in `lifespan()`.
    - Register `/system/onboarding/status`, `/system/onboarding/scan`, `/system/onboarding/owner`, `/system/onboarding/models/install`, `/system/onboarding/models/cancel`, `/system/onboarding/models/retry`, `/system/onboarding/initialize`, and `/system/onboarding/skip`.
- **Verification Gate:**
  - New backend integration tests in `tests/test_onboarding_api.py` using mocked local Ollama `/api/pull` NDJSON streams covering:
    1. Fresh DB → `is_first_run == True`; existing DB with projects/chats → auto-migrated (`is_first_run == False`).
    2. Real streamed 5-stage hardware scan NDJSON events.
    3. Owner profile save + memory/personal-profile sync.
    4. Model pull streaming byte progress, simulated mid-stream network drop → `failed` state → retry/resume → `completed`.
    5. `initialize` creating first conversation and marking onboarding complete.
  - Full `pytest` suite (`429+` tests) green.

---

## Milestone 3: Desktop Onboarding UI & Direct First-Conversation Handoff

- **Files to create / modify:**
  - `desktop/src/api/client.ts`:
    - Add typed API methods (`onboardingStatus`, `streamOnboardingScan`, `saveOwnerProfile`, `streamOnboardingModelInstall`, `cancelOnboardingModelInstall`, `retryOnboardingModelInstall`, `initializeOnboarding`, `skipOnboarding`).
  - `desktop/src/components/FirstRunOnboarding.tsx` & `desktop/src/onboarding.css`:
    - Implement the 5-step overlay using existing OMNIS CSS variables (`--bg`, `--panel`, `--line`, `--accent`, `--cyan`, `--amber`), `.orb`, `.panel`, `.tier-card`, `.primary-button`, and `framer-motion` (`prefers-reduced-motion` compliant):
      1. Awakening screen (real `/health` + `/openapi.json` handshake)
      2. Live Hardware Scan telemetry stream (real NDJSON events, zero fake progress)
      3. Owner Profile form
      4. Model Recommendation & Auto-Installer (live byte progress bar, MB/s, ETA, Pause/Resume/Retry, graceful offline Ollama fallback)
      5. Memory/Settings Initialization → direct handoff to `/chat` with the newly created conversation selected in `useAppStore`
  - `desktop/src/App.tsx`:
    - Mount `OnboardingGate` cleanly: checks `/system/onboarding/status` on boot, respects `omnis.onboarding_dismissed` for existing E2E specs and explicit skips, and resumes Step 4 automatically if interrupted downloads exist.
  - `desktop/src/pages/SetupPage.tsx`:
    - Add a **"Run First-Run Setup Wizard"** button so any user can re-launch the wizard from `/setup`, and reflect the saved `OwnerProfile` summary.
- **Verification Gate:**
  - New Vitest unit tests in `desktop/src/test/onboarding.test.tsx` testing all 5 steps, real progress calculation, pause/resume recovery UI, offline Ollama fallback, and direct `/chat` handoff.
  - `npm test -- --run` (all existing `59` + new Vitest tests green) + `npm run build` (`tsc -b && vite build` + `tsc -p tsconfig.electron.json`).

---

## Milestone 4: End-to-End Playwright Verification, Lint, & RC2 Rebuild

- **Files to create:**
  - `desktop/e2e/first-run-onboarding.spec.ts`:
    - Tests a brand-new `user_id` (without `omnis.onboarding_dismissed`) from Awakening → real Hardware Scan → Owner Profile → Model Recommendation (including mocked Ollama pull stream + interrupted download resume) → Initialize → lands directly in `/chat` with personalized welcome message, and verifies reload does NOT re-trigger onboarding.
    - Verifies WCAG 2.2 AA contrast and keyboard operability across onboarding screens.
- **Final Verification Gates:**
  1. `py -3.11 -m compileall -q app tests scripts` & `py -3.11 -m pytest --collect-only -q` → **0 errors**
  2. `.venv\Scripts\ruff.exe check app tests scripts` → **0 errors**
  3. `.venv\Scripts\python.exe -m pytest -q` → **100% pass**
  4. `desktop`: `npm test -- --run` → **100% pass**
  5. `desktop`: `npm run test:e2e -- --workers=1` → **0 failed** (all 74 existing + new onboarding E2E specs green)
  6. Rebuild fresh `omnis-backend.exe`, `OMNIS-1.0.0-x64.exe`, and `OMNIS-1.0.0-portable-x64.exe`, smoke-test `/system/onboarding/status` on the packaged executable, and record updated SHA-256 hashes in `RC2_PROGRESS.md`.
