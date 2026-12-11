# Changelog

All notable changes to **OMNIS** are documented in this file.

## [1.3.0] — 2026-12-11 (Final Pre-v2 Security, Correctness & UX Hardening)
### Security & Data Integrity
- **Terminal Allowlist & Process-Tree Cleanup (`app/terminal/service.py`):** Validates resolved executable paths against trusted directories (rejecting arbitrary paths even with allowlisted filenames) and terminates full parent+child process trees on cancel/timeout.
- **Electron Log Redaction & Main-Frame IPC Guard (`desktop/electron/main.ts`):** Added `redactSecrets()` inside `appendBackendLog()` (covering stdout/stderr, diagnostics, and crash stacks), `mainFrame` sender verification, and per-session `X-OMNIS-Session` tokens.
- **Mandatory Verified Pre-Migration Backups & Rollback-Protected Restore (`app/infrastructure/db_migrations.py`):** Existing legacy v0 databases with user data now trigger mandatory verified pre-migration backups (aborting migration if backup fails), and `restore_database()` preserves a rollback copy until post-replace `PRAGMA quick_check` passes.
- **PDF Safety Limit & CI Permissions:** Enforced `MAX_PDF_PAGES = 50` in `app/api/attachments.py` and explicit `permissions: contents: read` in GitHub Actions workflows.

### Fixed (Real-User Bugs & Reliability)
- **Eliminated Fake Stage Models (`autonomous_engine.py`, `AutonomousWorkflowCard.tsx`):** Stage cards and `Model Being Used` now display ONLY actually installed local Ollama models (or `Offline Scaffold` when absent) — never uninstalled models like `deepseek-r1:14b`.
- **Fixed Mission & Goals Horizontal Overflow (`MissionCenterPage.tsx`):** Refactored goals into clean vertical cards with wrapped milestone bars and aligned status dropdowns.
- **Fixed Workflow Center 85% Repair Timeouts:** Preferred fast coding models for Planning/Architecture and increased default global workflow deadline to `900s` (15 min).
- **Faster Basic Chat & Live World-Awareness News (`app/integration/services.py`):** Added a lightweight fast-path for short general chat questions and automatic bounded live RSS sync (4s) when users ask for the latest news with an empty local cache.
- **LiveAppRunner Explicit Health States & Port Retry (`app/runtime/live_app_runner.py`):** Added `STARTING`/`HEALTHY`/`UNHEALTHY`/`STOPPED` states (never reporting unhealthy processes as `running`) and 3x bind-race retry.
- **New OMNIS Brand Emblem & Unified `1.3.0` Metadata:** Updated `assets/omnis-logo.png`, `desktop/public/omnis-icon.png`, and 6-resolution `desktop/build/icon.ico`, and unified all manifests (`pyproject.toml`, `app/main.py`, `desktop/package.json`, `desktop/package-lock.json`) to `1.3.0`.

---

## [1.2.0] — 2026-12-09 (Reliability, Database Recovery & Benchmark Milestone)
### Added
- **Versioned SQLite Migrations & Recovery (`app/infrastructure/db_migrations.py`):** Added `schema_migrations` table (`v2`), `PRAGMA journal_mode=WAL` + `busy_timeout=10000`, atomic online backups (`sqlite3.Connection.backup`), pre-restore integrity verification, and non-destructive corrupt-database quarantine (`.corrupt-*.bak`).
- **Automatic Log Secret Redaction (`app/infrastructure/log_redaction.py`):** Scrubs Bearer tokens, OpenAI/Anthropic keys, OAuth access/refresh tokens, and `OMNIS_API_TOKEN` from startup and runtime logs.
- **Electron Crash Guards & Uninstaller Data Safety:** Added global `uncaughtException` and `unhandledRejection` logging in `desktop/electron/main.ts` and locked `nsis.deleteAppDataOnUninstall: false` in `desktop/package.json` so uninstalling OMNIS never deletes user projects.
- **Real Performance & Local Model Benchmark Suite (`scripts/benchmark_models.py`):** Measures real backend cold/warm startup, SQLite write/read/backup speed, LiveAppRunner boot/teardown, and live local Ollama JSON + Python syntax benchmarks.
- **Reliability & Restart Persistence Tests (`tests/test_v1_2_reliability_and_recovery.py`):** Proves corrupt-DB recovery, concurrent WAL writes, log redaction, and full-stack generated-app SQLite data persistence across stop/restart.
- **Release Documentation:** Added [docs/RECOVERY_GUIDE.md](docs/RECOVERY_GUIDE.md), [docs/audits/OMNIS_V1_2_DEFECT_REGISTER.md](docs/audits/OMNIS_V1_2_DEFECT_REGISTER.md), and [docs/audits/OMNIS_V1_2_RELEASE_CERTIFICATION.md](docs/audits/OMNIS_V1_2_RELEASE_CERTIFICATION.md).

---

## [1.1.0] — 2026-12-09 (Trust, Security & Reliability Hardening)
### Added
- **Immutable Acceptance Tests & Requirements Traceability:** Repair workflows are strictly forbidden from deleting, weakening, or replacing acceptance tests (`ACCEPTANCE_TEST_PATHS`) with smoke tests; SHA-256 tamper detection enforces immutability and every synthesized project emits `requirements_manifest.json` mapping requirements, entities, and workflows to acceptance tests.
- **Transactional Workspace Rollback (`workspace_manifest.json`):** Pre-repair snapshots capture all file hashes and directory trees; rollback restores modified & deleted files AND removes newly created files and empty directories.
- **Generated App Sandbox & Process Tree Cleanup:** `LiveAppRunner` isolates generated apps with a minimal environment allowlist (blocking host secrets, tokens, and OMNIS internals), enforces symlink-safe workspace boundaries, and terminates complete process trees (`taskkill /T /F` on Windows, `os.killpg` on POSIX) including on Electron quit.
- **Bounded Ollama Deadlines & Cancellation:** Replaced unbounded `read=None` inference timeouts with configurable per-stage timeouts (`STAGE_TIMEOUT_SECONDS`), global workflow deadlines, and user cancellation returning honest `TIMED_OUT` / `CANCELLED` states.
- **Prompt Injection Defense:** Untrusted user documents, PRDs, and attachments are isolated inside `<untrusted_data>` delimiters with tag-escape sanitization.
- **Electron Hardening:** Enabled `sandbox: true`, strict IPC channel allowlist (`ALLOWED_IPC_CHANNELS`), sender-origin validation (`assertTrustedIpcSender`), and relative API path enforcement (`assertRelativeApiPath`).
- **Automatic Local Ollama & Partial-Model Setup:** Fresh Windows laptops can automatically download, install, and start Ollama, and OMNIS automatically downloads missing or partially installed recommended models.
- **Security Regression Test Suite & Trust Certification:** Added [tests/test_security_and_trust_hardening.py](tests/test_security_and_trust_hardening.py) and [docs/audits/OMNIS_TRUST_CERTIFICATION.md](docs/audits/OMNIS_TRUST_CERTIFICATION.md).

---

## [1.0.0] — 2026-12-09 (V1 Public Release)
### Added
- **Official OMNIS Branding & Windows Icon:** Multi-resolution (`256px`–`16px`) Windows `.ico` across NSIS installer, uninstaller, Portable EXE, favicon, and sidebar.
- **Chief Domain Expertise Engine:** LLM-first Domain Expert Interview (`domain_expert_profile.json`), Domain Component Registry (`domain_components.json`), live 1-click lifecycle stage transitions (`PUT /api/<entity>/{id}`), computed SQLAlchemy KPIs (`sums`, `averages`, `completion_pct`), Domain Purity Check, and Contamination Detector.
- **Workflow Center V2 Studio:** Dedicated `Project Name` and `Project Brief` inputs, PRD/PDF/DOCX/CSV/code/mockup file attachments (with local Ollama vision analysis when installed), and Chat → Workflow Center build-intent handoff.
- **Domain-Aware SQLAlchemy 2.0 Relational Synthesis:** Generates real multi-table SQLAlchemy 2.0 ORM models with primary keys, foreign keys, `ON DELETE CASCADE`, indexes, constraints, multi-entity FastAPI CRUD, and FastAPI `TestClient` cascade tests.
- **Universal SaaS Design System & Offline Chart.js:** Modular `design-tokens.css`, `layout.css`, `components.css` (8px spacing scale, WCAG AA+ Dark/Light toggle), Cards / Kanban / Timeline / Table views, modal dialogs, skeleton loaders, toasts, and automated 0–100 Aesthetic Critic.
- **Per-Page Interactive Product Tours (`? Guide`):** Dismissible, re-openable walkthroughs across Chat, Workflow Center, Projects, Memory, Google Suite, Setup, and Notifications.
- **Release Integrity:** `SHA256SUMS.txt` checksums and Apache-2.0 open-source license.

### Fixed
- Notification Hub timestamps now render in the user's local OS timezone instead of raw UTC.
- Self-healing `init_db()` automatically recovers from stale SQLite schemas on full-stack app launch.
- LLM-first domain & schema discovery no longer short-circuits on domain keywords (supports up to 10 explicit modules from user briefs).

---

## [1.0.0-rc.2] — 2026-12-07
### Added
- **First-Run Guided Onboarding:** Owner Profile → Real OS Hardware Probe → Recommended Tier (`Lite` / `Standard` / `Plus` / `Workstation` / `Custom`) → Automatic resumable Ollama NDJSON model download → Direct `/chat` handoff.
- **Dynamic Free Localhost Port Discovery:** Eliminates `WinError 10048` port `8000` collisions across packaged Windows installs.
- **Workflow Truthfulness & Offline Scaffolds:** Strict `has_coding_model()` detection, explicit Offline Scaffold Mode banner with 1-click model install, and 7 interactive offline domain scaffolds.
- **Managed Live App Runner:** Launches generated FastAPI apps on dynamic localhost ports directly from frozen `omnis-backend.exe --run-app`.

### Fixed
- Packaged Electron blank screen (`base: "./"` in `vite.config.ts`).
- `resume_workflow()` now preserves AI-synthesized workspaces instead of overwriting with offline scaffolds.
- ANSI-safe Python 3.13+ `unittest` self-healing repair and `read=None` Ollama synthesis timeout with live `Worked for:` stopwatch.

---

## [1.0.0-rc.1] — 2026-11-29
- Initial release candidate: Electron + React desktop client, FastAPI backend, SQLite persistence, semantic memory, conversational repository intelligence, 6-stage autonomous execution engine, and OS plugin runtime.
