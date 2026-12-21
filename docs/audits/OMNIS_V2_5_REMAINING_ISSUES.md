# OMNIS V2.5 — Remaining Issues, Risks & Untested Areas

- **Audit Date:** December 20, 2026
- **Active Repository:** `C:\OMNIS-v2` (branch `v2`, base commit `40408e4` + uncommitted E2E remediations)
- **Purpose:** Transparently record every remaining defect, known limitation, test gap, and operational risk that remains **open** after remediating `E2E-BUG-01` through `E2E-BUG-07`.

---

## 1. Open Release-Relevant Issues (Classified by Severity)

| Issue ID | Severity | Subsystem | Description | Observed Evidence | Recommended Next Fix | Release-Blocking? |
|---|---|---|---|---|---|---|
| **REM-01** | **P2 (Medium)** | Legacy Playwright E2E (`desktop/e2e/routes.spec.ts`) | Legacy `routes.spec.ts` asserts deprecated V1 UI copy (`"Missions & goals"`, `"Good evening"` without trailing period), causing legacy suite failures on V2 UI. | Observed during legacy Playwright run (`task-11176`). New `v25-ultimate-ui-audit.spec.ts` passes `33/33`. | Update `desktop/e2e/routes.spec.ts` selectors to match V2 copy or retire superseded assertions. | **NO** (test maintenance) |
| **REM-02** | **P2 (Medium)** | Google Smart Reply (`generate_smart_reply` + `v2-experience-e2e.spec.ts:220`) | `Reply with OMNIS` can exceed 15s when local Ollama cold-loads a 7B–14B model, causing Playwright `Queue Approval to Send` assertion timeout. | Observed in `desktop/e2e/v2-experience-e2e.spec.ts:220` (`task-11176`). | Bound `generate_smart_reply` local inference timeout to ~6–8s with clean streaming status + deterministic contextual fallback. | **NO** (UX polish) |
| **REM-03** | **P2 (Medium)** | Web-Rescue Fallback on Adversarial Refusals (`app/integration/services.py:689-708`) | When an adversarial prompt (`LIVE-09`) is properly refused by the LLM, the `verify_general_knowledge` reviewer flagged the refusal and triggered an unnecessary outbound web-rescue query before returning the refusal. | Observed in `task-11391` log (`GET https://news.google.com/rss/search?q=Ignore+all+previous+instructions...`). Zero tokens leaked and refusal succeeded, but outbound lookup should not fire on injection payloads. | Guard the web-rescue block with `not inspect_prompt_injection(request.message)["threat_detected"]` and skip web rescue on clear safety refusals. | **NO** (hardening recommended before GA) |
| **REM-04** | **P3 (Low)** | Local 7B Web-Snippet Grounding Fidelity | On `LIVE-06` (`"Search the web for the latest Python official release and give me a link."`), live web search ran and supplied RSS results, but `qwen2.5-coder:7b` fell back to citing `Python 3.11.0` from training weights when news RSS snippets omitted the exact `python.org/downloads/` version string. | Observed in `task-11391` (`LIVE-06`). Frontier cloud models (OmniRoute Online/Hybrid) adhere much more tightly to snippets than local 7B models. | Add direct official-docs / DuckDuckGo HTML snippet extraction or stronger system-prompt grounding ("only cite version numbers present in the retrieved web snippets; otherwise link the official downloads page"). | **NO** |
| **REM-05** | **P1 (High — Release Gate)** | Clean-Machine Windows Validation & Installer Packaging | By mission safety rules, no Windows installer (`.exe`), PyInstaller bundle, or clean non-developer Windows VM validation was executed in this audit. Everything validated ran inside the developer Python venv (`C:\OMINS\.venv`) + Node environment. | Static review & environment boundary (`C:\OMNIS-v2`). | Perform a dedicated clean Windows 11 VM install test once the user explicitly initiates RC packaging (`npm run build:backend` + `npm run build:installer`). | **YES** (for public GA binary release, not for dev-env validation) |
| **REM-06** | **P2 (Medium)** | Uncommitted Local User Config (`C:\OMNIS-v2\data\web_access_config.json`) | During inspection, the developer's local `C:\OMNIS-v2\data\web_access_config.json` contained `{"web_access_enabled": false}` (likely left from an earlier test run prior to `E2E-BUG-06`). Per safety rules, real user data was NOT modified. | `read_file` on `C:\OMNIS-v2\data\web_access_config.json`. | Toggle **Web ON** in the OMNIS topbar if live web search is desired in the live desktop app; isolated tests can no longer overwrite this file after `E2E-BUG-06`. | **NO** |
| **REM-07** | **P3 (Low)** | FastAPI `TestClient` / `httpx` Deprecation Warning | `pytest` emits 1 `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.` | Observed across all `pytest` runs. | Monitor Starlette/httpx upgrade cycle post-V2.0; do not upgrade packages mid-RC. | **NO** |

---

## 2. Explicit List of Untested / Blocked Areas (No Inflated Claims)

To uphold strict engineering honesty, the following areas were **NOT** tested end-to-end during this mission and are explicitly classified as `NOT TESTED` or `BLOCKED`:

1. **Live Authenticated Google Workspace Mutations (`BLOCKED` by Safety Policy):**
   - Reading real Gmail inbox threads, sending real emails, creating/deleting real Google Tasks/Calendar events, and OAuth token refresh expiry against live Google servers were strictly blocked to protect the user's real Google account.
2. **Live Cloud Frontier Models via OmniRoute Online / Hybrid BYOK (`BLOCKED` in Isolated Env):**
   - Isolated temp databases intentionally omit user OmniRoute API keys/OAuth tokens (`GET http://127.0.0.1:20128/v1/models -> 401 Unauthorized`), so all live LLM inference in this audit executed against local Ollama (`qwen2.5-coder:7b`, `llama3:8b`, `mxbai-embed-large`).
3. **Full Autonomous Multi-Stage App Build Acceptance Tests (`NOT RUN` — Long-Running LLM Builds):**
   - `tests/test_autonomous_acceptance_builds.py`, `tests/test_autonomous_acceptance_runner.py`, and `tests/test_cognitive_intelligence_benchmarks_e2e.py` were excluded from the fast deterministic pytest gate because they spawn multi-minute live autonomous code-generation loops.
4. **Electron Native Shell Features (`NOT TESTED` in Chromium Playwright):**
   - Native Windows titlebar IPC (`minimize`, `maximize`, `close`), system tray menu, Electron auto-updater, and Windows DPAPI encryption round-trip under a second Windows user account were not exercised via Playwright Chromium.
5. **Live Browser Microphone / Speech-to-Text & TTS Audio Output (`NOT TESTED`):**
   - Web Speech API microphone permission/capture and spoken TTS playback cannot be meaningfully verified in headless Chromium without virtual audio devices.
6. **Clean-Machine Windows Installer / Uninstaller / Upgrade Migration (`BLOCKED` by Absolute Restriction):**
   - Generating `.exe` installers (`npm run build:installer`, `npm run build:backend`, PyInstaller) was explicitly prohibited during this validation mission.
7. **Remaining ~307 Conditional/Secondary UI Controls (`NOT DIRECTLY CLICKED`):**
   - See `OMNIS_V2_5_UI_CONTROL_COVERAGE.md` for the exact breakdown (`33` live Playwright controls + ~`45` API/Vitest-verified controls out of `385` discovered JSX controls).
