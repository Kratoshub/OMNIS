# OMNIS First-Run Automatic Model Installation Report

**Version:** OMNIS RC2 (`1.0.0`)  
**Files:** `app/hardware.py`, `app/onboarding/installer.py`, `app/onboarding/service.py`, `app/api/system.py`, `desktop/src/components/FirstRunOnboarding.tsx`

---

## 1. End-to-End First-Run Model Experience

1. **Hardware Profiling & Tier Recommendation**
   - Live OS & Ollama probes (`os_cpu`, `memory`, `gpu`, `storage`, `ollama`) stream via `POST /system/onboarding/scan` (`application/x-ndjson`).
   - `recommend_tier()` selects `lite`, `standard`, `plus`, or `workstation` (with 4 GB disk-headroom safety downgrade) and exposes a `custom` tier for user-defined Ollama tags.
2. **One-Click Automatic Installation**
   - Step 4 displays the recommended tier badge and primary CTA **"Install Recommended Models"** (or **"Install Selected Models"** when switching tiers / using `Custom`).
   - Clicking triggers `POST /system/onboarding/models/install`, which validates every Ollama tag (`is_valid_ollama_model_tag()`), persists queued jobs in SQLite (`model_download_jobs`), and streams real Ollama `POST /api/pull` NDJSON progress.
3. **Real Telemetry, Pause, Resume & Restart Recovery**
   - Displays real byte counts (`completed_bytes / total_bytes`), percentage, throughput (`MB/s`), and `ETA` — zero fake progress bars.
   - **Pause:** `POST /system/onboarding/models/cancel` aborts the active stream cleanly and marks the job `paused`, preserving Ollama's partial layer blobs on disk.
   - **Resume / Retry:** `POST /system/onboarding/models/retry` re-issues `POST /api/pull`, leveraging Ollama's native partial blob resume.
   - **Restart Recovery:** On backend startup, `SQLiteDatabase.recover_interrupted_work()` transitions any in-flight `pulling` jobs to `paused`; `OnboardingGate` detects `has_pending_downloads === true` and reopens Step 4 directly with a **Resume Downloads** action.
4. **Already-Installed Fast Path**
   - If Ollama is reachable and `tiers[selectedTier].missing.length === 0`, Step 4 displays **"All models ready locally"**, hides the redundant install button, and advances immediately via **"Continue to Launch →"**.
5. **Guided Local Setup When Ollama Is Missing**
   - If `127.0.0.1:11434` is unreachable, Step 4 displays a guided 3-step local Ollama setup panel (`ollama.com/download`, `ollama serve`, and a live **"Re-check Ollama"** button) while still allowing the owner to initialize OMNIS immediately and configure models later in System Setup (`/setup`).

## 2. Automated Verification Coverage
- `tests/test_onboarding_hardware_and_storage.py`: Tier recommendation, disk-headroom downgrade, Custom tier validation, restart recovery (`pulling` → `paused`).
- `tests/test_onboarding_api.py`: Streamed 5-probe scan, Custom tier pull, mid-stream failure + resume recovery, workspace initialization + first conversation creation.
- `desktop/src/test/onboarding.test.tsx`: Full 5-step flow, already-installed immediate skip, missing-Ollama guided setup, and Electron dynamic port discovery.
- `desktop/e2e/first-run-onboarding.spec.ts`: Full Playwright E2E flow into `/chat` and reload persistence.
