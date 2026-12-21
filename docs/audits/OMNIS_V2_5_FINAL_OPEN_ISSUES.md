# OMNIS V2.5 — Final Open Issues & Remaining Release Gates

- **Audit Date:** December 21, 2026
- **Active Repository:** `C:\OMNIS-v2` (branch `v2`, base commit `40408e4` + uncommitted remediations)
- **Prior Issues Closed in This Mission:** `REM-01` (RESOLVED), `REM-02` (RESOLVED), `REM-03` (RESOLVED), `REM-04` (RESOLVED), plus 5 newly discovered bugs (`E2E-BUG-08` through `E2E-BUG-12`) all RESOLVED & locked with regression tests.

---

## 1. Open Issues Register (Strict Severity Classification)

| Issue ID | Severity | Area | Description | Status / Evidence | Release-Blocking? |
|---|---|---|---|---|---|
| **OPEN-01** *(formerly REM-05)* | **P1 (High — Release Gate)** | Clean-Machine Windows Packaging & Installer QA | Per absolute mission restriction, no Windows `.exe` installer, PyInstaller backend sidecar (`npm run build:backend`), or clean non-developer Windows 11 VM install/uninstall test was executed. | All E2E & native Electron tests ran inside the developer Python venv (`C:\OMINS\.venv`) + Node environment. | **YES** (for public GA binary release; NOT a dev-env blocker) |
| **OPEN-02** | **P2 (Medium)** | Local Ollama Embedding Endpoint (`POST /api/embed -> 400`) on Large Multi-Source Prompts | **RESOLVED & VERIFIED (2026-12-21):** Clamped `OllamaClient.embed()` & `embed_batch()` inputs to `<= 1,500 chars` with `"truncate": True` (`app/infrastructure/ollama.py`, regression `test_open02_ollama_embed_truncates_oversized_inputs`). | **CLOSED** |
| **OPEN-03** | **P2 (Medium)** | Google Sheets Enrichment `400` on Legacy Non-Native Spreadsheets | **RESOLVED & VERIFIED (2026-12-21):** Scoped Sheets API v4 enrichment in `_enrich_sheet()` strictly to `mime == "application/vnd.google-apps.spreadsheet"` (`app/integrations/google_suite.py`, regression `test_open03_sheets_enrichment_skips_non_native_xlsx_mime`). | **CLOSED** |
| **OPEN-04** | **P2 (Medium)** | Settings Page Factory Reset UI Locator (`EL-091`) | In `native-electron-e2e.spec.ts`, after clicking the `Firewall & Trust` tab, the Factory Reset guard text was not visible above the fold / without expanding the Danger Zone section (`BLOCKED`), though the underlying `/system/profile/factory-reset` API + confirmation phrase enforcement is verified `PASS` in pytest (`test_e2e_bug02`). | `scratch/native_electron_e2e_results.json` (`EL-091`). | **NO** |
| **OPEN-05** *(formerly REM-06)* | **P3 (Low)** | Developer Local `C:\OMNIS-v2\data\web_access_config.json` | Developer's personal `data\web_access_config.json` still contains `{"web_access_enabled": false}` from prior sessions (untouched per safety policy). | Toggle **Web ON** in the live desktop topbar when using live web search; isolated tests can no longer overwrite it (`E2E-BUG-06`). | **NO** |
| **OPEN-06** *(formerly REM-07)* | **P3 (Low)** | Starlette/FastAPI `TestClient` `httpx` Deprecation Warning | `pytest` logs 1 deprecation warning (`Using httpx with starlette.testclient is deprecated`). | Non-functional test-harness warning; defer until post-V2.0 dependency refresh. | **NO** |

---

## 2. Explicit List of Remaining Unverified Controls & Integrations

1. **Clean-Machine Windows 11 Installer / Sidecar Boot / Uninstaller (`OPEN-01`):** Prohibited by mission restriction.
2. **Native OS File Picker Dialogs (`showOpenDialog` / `showSaveDialog`) & Live Microphone STT / Speaker TTS Audio:** OS modal/hardware boundaries cannot be driven headlessly without mocking Electron `dialog` or installing virtual audio hardware.
3. **Live Authenticated Google Workspace Write Operations:** Intentionally blocked (`0` emails sent, `0` drafts created, `0` Calendar/Task/Drive/Docs/Sheets/Contacts records modified). Write-path rejection was verified at the transport boundary (`OMNIS_READONLY_GUARD`).
4. **Live Cloud Frontier Models (OmniRoute Online / Hybrid BYOK):** Isolated Electron and pytest sandboxes intentionally omit user cloud OAuth/API credentials (`401` on `:20128/v1/models`); all live inference executed on local Ollama (`qwen2.5-coder:7b`, `llama3:8b`).
5. **Long-Running Autonomous Multi-Stage Code-Generation Acceptance Tests (`test_autonomous_acceptance_*.py`):** Excluded from the fast deterministic pytest gate to avoid multi-hour live LLM build loops; pause/resume (`WF-10`) and post-completion upgrade (`WF-11`) were verified directly against `autonomous_engine`.
6. **Remaining ~283 Secondary / Conditional / OAuth-Gated UI Controls:** Documented transparently in `OMNIS_V2_5_COMPLETE_UI_CONTROL_COVERAGE.md`.

---

## 3. Summary Counts
- **Open P0 (Critical):** `0`
- **Open P1 (High):** `1` (`OPEN-01`: Clean-machine Windows installer validation)
- **Open P2 (Medium):** `1` (`OPEN-04`: below-the-fold scroll locator on Factory Reset UI card; API verified PASS)
- **Open P3 (Low):** `2` (`OPEN-05`, `OPEN-06`)
