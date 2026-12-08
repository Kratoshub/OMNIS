# Phase 3 — Test Suite Rationalization Report

## Inventory
- **Backend Pytest (`tests/`):** 88 test modules + 3 shared helpers (`conftest.py`, `mock_google_cloud.py`, `autonomous_workflow_acceptance_support.py`).
- **Desktop Vitest (`desktop/src/test/`):** 14 unit/component test suites covering API client, streaming, stores, chat quality, onboarding, command setup, tools, and workflow truthfulness.
- **Desktop Playwright (`desktop/e2e/`):** 22 E2E specs covering routes, projects lifecycle, chat streaming/conversations/failure, first-run onboarding, autonomous engine, Google Suite, OMNIS UI pack, plugins, and opt-in live Ollama E2E (`OMNIS_LIVE_MODEL_E2E=1`).

## Audit Findings
1. **Business-Critical & Regression Suites Verified Intact:**
   - Onboarding & Hardware Probe: `tests/test_onboarding_api.py`, `tests/test_onboarding_hardware_and_storage.py`, `desktop/src/test/onboarding.test.tsx`, `desktop/e2e/first-run-onboarding.spec.ts`
   - Dynamic Port & Startup Hardening: `tests/test_dynamic_backend_port.py`, `tests/test_start_backend.py`
   - Workflow Truthfulness & Resume Protection: `tests/test_workflow_truthfulness.py`, `desktop/src/test/workflow-truthfulness.test.tsx`
   - Full-Stack Synthesis & Live App Runner: `tests/test_fullstack_synthesis_and_runner.py`
   - Security, CORS, Approvals & SQLite Concurrency: `tests/test_config_security.py`, `tests/test_security_hardening.py`, `tests/test_local_cors.py`, `tests/test_sqlite_concurrency.py`
2. **Zero Coverage Reduction:** Per Core Rule 3, no active test suites were deleted; all 88 backend suites, 14 Vitest suites, and default Playwright E2E specs are preserved and verified green in Phase 9.
3. **Known Opt-In Live-Model E2E Note:** `desktop/e2e/chat-live-model.spec.ts` is gated by `OMNIS_LIVE_MODEL_E2E=1` so CI/default Playwright runs remain fast and deterministic without requiring live 14B inference.
