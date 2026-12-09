# OMNIS v1.2 — Defect Register

Tracks every confirmed defect identified across the v1.0/v1.1 external code-level audits and internal reliability sweeps.

| ID | Severity | Area | File(s) | Status | Verification Proof | Release Blocker? |
| :--- | :---: | :--- | :--- | :---: | :--- | :---: |
| **DEF-001** | Critical | Repair weakened/deleted failing acceptance tests & fell back to smoke test | `app/cognition/project_synthesis.py`, `app/cognition/autonomous_engine.py` | **Fixed (v1.1)** | `tests/test_security_and_trust_hardening.py` + `tests/test_workflow_truthfulness.py` | Resolved |
| **DEF-002** | Critical | Generated apps inherited full host env (`os.environ.copy()`) | `app/runtime/live_app_runner.py` | **Fixed (v1.1)** | `test_sandboxed_env_blocks_secrets_and_scopes_pythonpath` | Resolved |
| **DEF-003** | High | Workspace rollback restored modified files but left newly created files behind | `app/cognition/autonomous_engine.py` | **Fixed (v1.1)** | `test_transactional_rollback_restores_modified_deleted_and_removes_new_files` | Resolved |
| **DEF-004** | High | Unbounded Ollama `read=None` timeout could hang workflows indefinitely | `app/cognition/project_synthesis.py` | **Fixed (v1.1)** | `test_ollama_deadline_and_cancellation_prevent_infinite_hang` | Resolved |
| **DEF-005** | High | Process stop killed parent only, risking orphaned child processes | `app/runtime/live_app_runner.py`, `desktop/electron/main.ts` | **Fixed (v1.1)** | `test_terminate_process_tree_kills_parent_and_child` | Resolved |
| **DEF-006** | High | Raw user objectives/attachments injected directly into prompts | `app/cognition/project_synthesis.py` | **Fixed (v1.1)** | `test_prompt_injection_delimiters_neutralize_tag_escape` | Resolved |
| **DEF-007** | Medium | Electron lacked `sandbox: true` and IPC sender/channel allowlist | `desktop/electron/main.ts` | **Fixed (v1.1)** | `test_electron_main_enforces_sandbox_and_ipc_allowlist` | Resolved |
| **DEF-008** | High | SQLite lacked versioned `schema_migrations`, WAL, busy timeout, and corrupt-DB recovery | `app/infrastructure/db_migrations.py`, `app/infrastructure/sqlite.py` | **Fixed (v1.2)** | `tests/test_v1_2_reliability_and_recovery.py` (4 DB tests) | Resolved |
| **DEF-009** | Medium | Logs had no automatic secret/token redaction filter | `app/infrastructure/log_redaction.py`, `app/main.py` | **Fixed (v1.2)** | `test_log_redaction_scrubs_tokens_and_keys` | Resolved |
| **DEF-010** | Medium | Electron main lacked global `uncaughtException` / `unhandledRejection` guards | `desktop/electron/main.ts` | **Fixed (v1.2)** | `test_desktop_crash_guards_and_uninstaller_preserve_user_data` | Resolved |
| **DEF-011** | Medium | NSIS config did not explicitly lock `deleteAppDataOnUninstall: false` | `desktop/package.json` | **Fixed (v1.2)** | `test_desktop_crash_guards_and_uninstaller_preserve_user_data` | Resolved |
| **DEF-012** | Medium | No repeatable local model & performance benchmark script | `scripts/benchmark_models.py` | **Fixed (v1.2)** | Executed & recorded in `OMNIS_V1_2_RELEASE_CERTIFICATION.md` | Resolved |
| **DEF-013** | Low | README still referenced `OMNIS-1.0.0-x64.exe` installer filenames | `README.md` | **Fixed (v1.2)** | Updated to `OMNIS-1.2.0-x64.exe` | Resolved |
| **DEF-014** | Known Limit | Generated apps run as local user OS processes (not Docker/VM containers) | `app/runtime/live_app_runner.py` | **Documented** | Disclosed honestly in `SECURITY.md` & Certification | Non-blocking (v2) |
| **DEF-015** | Known Limit | Windows installer is unsigned (requires commercial/SignPath cert) | `desktop/package.json` | **Documented** | SHA-256 checksums published; SmartScreen noted | Non-blocking |
| **DEF-016** | Tech Debt | `app/infrastructure/sqlite.py` (~5,400 lines) remains monolithic outside `db_migrations.py` | `app/infrastructure/sqlite.py` | **Deferred (v2)** | Migration & recovery extracted; full repo split in v2 | Non-blocking |
