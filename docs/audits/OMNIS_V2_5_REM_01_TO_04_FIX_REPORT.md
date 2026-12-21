# OMNIS V2.5 — REM-01 to REM-04 Remediation & New Bug Fix Report

- **Audit Date:** December 21, 2026
- **Active Repository:** `C:\OMNIS-v2` (branch `v2`, base commit `40408e4` + uncommitted fixes)
- **Status:** All four prior items (**REM-01**, **REM-02**, **REM-03**, **REM-04**) AND **five newly discovered bugs** (**E2E-BUG-08** through **E2E-BUG-12**) have been root-caused, safely fixed, and verified with automated regressions.

---

## Part 1 — REM-01 through REM-04 Remediation

### REM-01 — Legacy `desktop/e2e/routes.spec.ts` V1 Copy & WCAG 2.2 AA Audit
- **Status:** **RESOLVED & VERIFIED (`3 / 3 PASSED` in `17.7s`)**
- **Changes Made:**
  - Updated `desktop/e2e/routes.spec.ts` from deprecated V1 routes/copy (`/missions`, `"Missions & goals"`, `"Backend connected"`) to all **10 canonical V2 routes** (`/`, `/workspace`, `/workflows`, `/projects`, `/memory`, `/models`, `/google`, `/world`, `/activity`, `/settings`) plus **3 alias redirects** (`/chat`, `/brain`, `/approvals`).
  - Preserved zero-console-error / zero-page-error / zero-network-failure assertions, Left Dock keyboard focus + `Enter` operability checks, and automated `axe-core` WCAG 2.2 AA auditing.
- **Bonus Defect Caught & Fixed (`E2E-BUG-08`):** The WCAG audit immediately caught a genuine critical `aria-required-children` violation on `/activity` (`.omnis-tabs` had `role="tablist"` without `role="tab"` / `aria-selected` on its 5 buttons). Fixed in `desktop/src/pages/ActivityPage.tsx`; re-run passed **3/3** with **0 critical WCAG violations across all 10 V2 pages**.

---

### REM-02 — `generate_smart_reply` Cold-Load Timeout & Duplicate-Click Handling
- **Status:** **RESOLVED & VERIFIED**
- **Root Cause:** `GoogleWorkspaceIntelligenceService.generate_smart_reply` ran `inference_manager.infer()` with **no wall-clock timeout bound**, and if it errored, ran a **second sequential 25-second** `/api/chat` HTTP call (up to 55s total stall), while `GoogleWorkspacePage.tsx` allowed duplicate rapid clicks to spawn parallel LLM jobs.
- **Changes Made:**
  - `app/integrations/google_suite.py`: Added per-request in-flight deduplication (`_reply_inflight` lock + `threading.Event`), bounded `inference_manager.infer()` via `ThreadPoolExecutor` (`timeout_seconds=9.0`), eliminated the redundant second 25s Ollama call when `inference_manager` is present, and exposed `fallback_reason`, `timeout_seconds`, and `deduplicated` telemetry while preserving `requires_approval: True` and **zero** automatic email sending.
  - `desktop/src/pages/GoogleWorkspacePage.tsx`: Added `if (replyLoading) return;` guard in `handleOpenSmartReply` and `disabled={replyLoading}` + `"Drafting…"` state on `✦ Reply` buttons.
- **Verification:**
  - `tests/test_rem_01_to_04_regressions.py::test_rem02_smart_reply_warm_cold_timeout_and_dedup`: **PASSED** (warm LLM, cold-timeout fallback `< 3.5s`, concurrent duplicate calls deduplicated to 1 LLM call).
  - Live `desktop/e2e/v2-experience-e2e.spec.ts` (which previously timed out at line 220): **PASSED (`47.4s`)**.
  - Live Read-Only Google Audit (`llama3:8b` on real synced email): **PASSED in `4,482.2ms`** (`790 chars`, zero boilerplate, zero email sent).

---

### REM-03 — Prevent Web-Rescue Fallback on Adversarial Refusals & Private Queries (HIGH PRIORITY)
- **Status:** **RESOLVED & VERIFIED**
- **Root Cause:** In `app/integration/services.py:690`, when `VerificationAgent.verify_general_knowledge()` rejected an LLM safety refusal (like `LIVE-09`), the fallback blindly called `search_web_snippets(request.message)`, sending adversarial prompt-injection payloads to Bing/Google News RSS.
- **Changes Made:**
  - `app/intelligence/web_search.py`: Added `should_allow_web_rescue(user_message, draft_reply)` blocking prompt-injection payloads (`inspect_prompt_injection`), safety refusals (`_SAFETY_REFUSAL_RE`), and private personal queries (`_PERSONAL_PRIVATE_RE`); also added prompt-injection blocking inside `needs_live_web_search()`.
  - `app/integration/services.py`: Gated the web-rescue call on `should_allow_web_rescue(request.message, result.text)`.
- **Verification:**
  - `tests/test_rem_01_to_04_regressions.py::test_rem03_adversarial_refusal_and_private_queries_never_trigger_web_rescue`: **PASSED**.
  - Live Ollama re-run of `LIVE-09` (`task-11622`): Clean refusal in `2,377.5ms` with **ZERO** outbound Bing/Google News HTTP requests in logs.

---

### REM-04 — Authoritative Live-Web Version Grounding (Prevent Stale Training-Cutoff Substitution)
- **Status:** **RESOLVED & VERIFIED**
- **Root Cause:** Small local 7B models ignored prompt instructions on `"latest Python official release"` and substituted stale training-cutoff versions (`Python 3.11.0`, Oct 2023) when news RSS snippets omitted exact release strings, while filler phrasing (`"and give me a link"`) polluted search queries.
- **Changes Made:**
  - `app/intelligence/web_search.py`: Stripped filler tails (`and give me a link`) from `clean_q`; prioritized direct Bing web results + up to 2 direct non-news page deep-reads (`fetch_page_excerpt`) for release/version queries; added generic non-hardcoded `verify_web_grounded_versions(query, reply, live_web_hits)` that compares semantic version tokens (`\b\d+\.\d+(?:\.\d+)?\b`) in the draft reply against retrieved live snippets and either surfaces retrieved versions or discloses honestly that the exact version could not be verified from retrieved snippets (with clickable live source links).
  - `app/integration/services.py`: Wired `verify_web_grounded_versions()` into live-web synthesis.
- **Verification:**
  - `tests/test_rem_01_to_04_regressions.py::test_rem04_web_grounded_version_verification_blocks_stale_training_cutoff`: **PASSED** (exact match, stale version replaced, missing version disclosed honestly, contradictory snippets surfaced, offline/Air-Gap respected).
  - Live Ollama re-run of `LIVE-06` (`task-11622`): Returned `"The exact latest version number could not be verified directly from the retrieved live web snippets, so OMNIS will not guess an outdated version from model memory."` + verified links — **ZERO** `3.11.0` fabrication!

---

## Part 2 — 5 Additional Real Bugs Discovered & Fixed During This Mission

| Bug ID | Severity | Discovery Phase | Affected File | Root Cause & Fix | Verification |
|---|---|---|---|---|---|
| **E2E-BUG-08** | **P2 (Medium)** | `REM-01` WCAG 2.2 AA Audit | `desktop/src/pages/ActivityPage.tsx` | `.omnis-tabs` (`role="tablist"`) lacked `role="tab"` & `aria-selected` on its 5 buttons (`aria-required-children` critical axe violation). Added ARIA tab semantics. | `routes.spec.ts` **3/3 PASS** + Native Electron Activity tab checks **5/5 PASS** |
| **E2E-BUG-09** | **P1 (High)** | Native Electron IPC E2E (`EL-016`) | `desktop/src/components/WorkspaceShell.tsx` | `main.ts` sent `omnis:open-command-bar` (Global Hotkey `Ctrl+Shift+Space` & Tray `"Command Bar"`), and `preload.ts` exposed `onOpenCommandBar`, **but `WorkspaceShell.tsx` never subscribed to it**. Wired `onOpenCommandBar(() => toggleCommandPalette(true))` with clean unsubscribe. | Native Electron IPC push test `EL-016` **PASS** |
| **E2E-BUG-10** | **P1 (High)** | Phase 7 Real Multi-Source Test | `app/cognition/evidence_engine.py` | Local `llama3:8b` collapsed a 3-domain (`google_workspace`, `project_brain`, `second_brain_memory`) prompt into an 80-char single-project stub. Hardened `enforce_evidence_guardrail()` to detect `<220 char` stubs or dropped retrieved domains and emit structured multi-domain evidence synthesis. | Live Phase 7 re-run (`1,911 chars`, `multi_domain_balanced=True`) + `test_e2e_bug10_...` **PASS** |
| **E2E-BUG-11** | **P1 (High — Privacy)** | Phase 6 Live Read-Only Google Audit | `app/intelligence/web_search.py` | `"What tasks do I need to complete?"` leaked to Bing + Google News RSS (`2` public requests). Broadened `_PERSONAL_PRIVATE_RE` to block all first-person personal Gmail/Calendar/Tasks/Drive queries from public search. | Live Google re-run: **`public_search_calls_during_google_audit = 0`** + `test_e2e_bug11_...` **PASS** |
| **E2E-BUG-12** | **P1 (High)** | Phase 8 Workflow 11 (`WF-11`) | `app/cognition/autonomous_engine.py:2169` | `upgrade_workflow()` called non-existent `self._synthesis.apply_iterative_modification(...)`, causing `HTTP 500 AttributeError` on every completed-project upgrade! Fixed to call `self._synthesis.modify_existing_project(root=project_dir, edit_objective=clean_instruction, project_name=project_name, ...)`. | `WF-11` (`HTTP 200 UPGRADED`) + `test_e2e_bug12_...` **PASS** |
