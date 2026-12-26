# Changelog

All notable changes to **OMNIS** are documented in this file.

## [2.1.0] — 2026-12-26 (OMNIS V2.1.0 — Native macOS Desktop Edition)
### Added — Native macOS Support (Apple Silicon `arm64` & Intel `x64`)
- **Native macOS `.dmg` & `.zip` Packaging (`desktop/package.json`, `desktop/scripts/build-backend.mjs`):** Added a cross-platform Node.js PyInstaller sidecar builder (`npm run build:backend`) and native `electron-builder` macOS `.dmg` + `.zip` targets (`OMNIS-2.1.0-mac-arm64.dmg` for M1/M2/M3/M4 and `OMNIS-2.1.0-mac-x64.dmg` for Intel Macs) with `1024×1024` icon packaging and drag-to-Applications layout.
- **Native macOS Desktop Chrome & Menus (`desktop/electron/main.ts`, `preload.ts`, `WorkspaceShell.tsx`):** Enabled `hiddenInset` frameless titlebar with centered macOS traffic lights (`trafficLightPosition`), topbar left clearance (`84px`) without duplicate Windows control buttons, `⌘ K` shortcut indicator, standard macOS Application & Edit menus (native `⌘C`/`⌘V`/`⌘X`/`⌘A`/`⌘Q`), and Homebrew/local `PATH` augmentation (`/opt/homebrew/bin:/usr/local/bin`) for Finder-launched `.app` bundles.
- **Apple Silicon Metal & macOS Runtime Support (`app/hardware.py`, `installer.py`, `voice_engine.py`, `omniroute_engine.py`, `token_vault.py`):**
  - Detects Apple Silicon chip brand (`sysctl machdep.cpu.brand_string`) and Unified Memory Metal capacity (`~75%` of RAM) for accurate local model tier recommendations.
  - Auto-discovers macOS Ollama binaries (`/opt/homebrew/bin/ollama`, `/usr/local/bin/ollama`, `/Applications/Ollama.app/...`) and provides macOS install guidance (`brew install --cask ollama`).
  - Added offline macOS voice synthesis via built-in `say` + `afconvert` (zero external API keys).
  - Added macOS portable Node.js LTS `.tar.gz` (`darwin-arm64` / `darwin-x64`) auto-bootstrap and POSIX binary discovery for 1-click OmniRoute setup.
  - Reports clear `macOS Authenticated Local Vault (0600 Key)` token protection on macOS.
- **Automated macOS + Windows Release Pipeline (`.github/workflows/release.yml`):** Added matrix builds on `macos-15` (`arm64`) and `macos-15-intel` (`x64`) alongside `windows-latest`, running full `pytest` + `Vitest`, live macOS frozen-sidecar `/health` smoke tests, `hdiutil` DMG mount & sidecar verification, and unified `SHA256SUMS.txt` publishing.
- **Cross-Platform Unit Tests (`tests/test_macos_compatibility.py`):** Added automated unit tests covering Apple Silicon Metal detection, macOS token vault labeling, macOS `say` detection, Ollama macOS guidance, and POSIX OmniRoute `PATH` augmentation.

---

## [2.0.0] — 2026-12-25 (OMNIS V2.0.0 — Local-First Personal Intelligence OS)
### Major Architecture & Experience Overhaul
- **Living Intelligence OS & Dual-Theme Design System:** Rebuilt the Electron + React desktop experience around the **Living Core** (3D WebGL + 2D Lite, 10 reactive states including `STABILIZING`), **Obsidian Black + Brushed Gold + Intelligence Cyan** dark mode and **Alabaster Light** theme, Focus/Builder/Research workspace modes, frameless Home ambient HUDs with morphing topbar clock, `Ctrl+K` Command Palette, and seamless awakening/sleep transitions.
- **8-Domain `BrainIntentRouter` & Evidence-First Intelligence Engine:** Routes every request across OMNIS Identity, Session & Briefing, Document Context, Project Brain, Google Workspace, Second Brain Memory, Workflow Studio, and General Intelligence — applying relevance filtering, cross-domain conflict detection, a multi-factor confidence heuristic, and multi-domain guardrails before synthesis.
- **3-Mode AI Routing (`Local` · `Online OmniRoute` · `Hybrid BYOK`):** Seamlessly runs on 100% offline Ollama models, optional third-party local OmniRoute gateway (`:20128`) with user-supplied provider accounts/API keys, or user BYOK API keys (DPAPI-encrypted) with built-in Ponytail pattern-based PII redaction, token compression, soft token allowance tracking, and canonical shared context handoff.
- **Project Brain & Surgical Code Intelligence:** Multi-language AST and dependency analysis, strict cross-project memory isolation, surgical edit proposals with diff previews, mandatory approval gates, automatic rollback, and 1-click **Live App Runner**.
- **Workflow Studio (`SKILLS` Bar) & Frontier Data Analysis Skill:** Top-level **`Application Builder`** (pause/resume, deletion, live telemetry, bespoke unchained Frontier UI generation, post-completion `Upgrade / Edit`) and **`Data Analysis`** skill (pure-stdlib CSV/TSV/JSON/Excel `.xlsx`/Parquet profiling, verified read-only NL-to-SQL with row slicing, executive AI analysis, and 200-DPI multi-page OMNIS-branded PDF reports).
- **9-Service Google Workspace Intelligence:** 1-click PKCE OAuth with DPAPI encryption covering Gmail (newest-first parallel sync, context-aware AI Smart Reply with bounded cold-load timeout & mandatory approval gate, approval-gated Mail-to-To-Do proposals), Calendar (1-hour pre-meeting OS alerts), Google Tasks unified with local OMNIS tasks, Drive, Docs, Sheets, Forms, Contacts, and Meet.
- **Universal Live Web Search, Video Discovery & 1-Click Air-Gap Mode:** Zero-API-key live web and YouTube tutorial grounding across Local, Online, and Hybrid modes with an animated Web Radar card, clickable citations, authoritative release-version verification (blocks stale training-cutoff fabrication), strict personal-query privacy blocking, and a 1-click topbar **Air-Gap** toggle.
- **Self-Maintaining Second Brain & Long-Chat Auto-Compaction:** Write-gate noise filtering, deduplication, pinned memory protection, `Compact & Clean Memory` + SQLite `VACUUM`, and rolling long-chat compaction (`ContextWindowManager`).
- **Built-In Native Voice & Real-Time OS Notifications:** Local Windows Speech-to-Text (`POST /system/voice/listen`), local SAPI TTS, native Electron Windows notifications (`com.omnis.desktop`), System Tray menu, and Quiet Hours.
- **Security Firewall & Clean Factory Reset:** Pure-ASGI localhost CSRF/origin firewall, hardened prompt-injection detection (DAN/approval-bypass/token-exfiltration), SSRF & path-traversal blocks, IPC main-frame & relative-path guards, SHA-256 tamper-evident audit logs, and phrase-confirmed `DELETE OMNIS DATA` factory reset.

- **First-Run 3-Mode Setup Wizard, 12-Step Spotlight Tutorial & Built-In Support:** New users choose **Hybrid (Recommended)**, **Online Only (0 GB local models)**, or **Local Only** with upfront disk estimates, followed by an arrow-guided 12-step Spotlight Tutorial, in-app `Settings → Guide` (`Ctrl+Shift+R` fast reload), editable Owner Name in `Settings → Profile`, and permanent `Settings → Contact & Support` (`omnisossupport@gmail.com`).
- **Clean-PC Portable Node.js, OmniRoute SQLite Sync & `.pptx` Support:** Zero-prerequisite portable Node.js LTS bootstrap for 1-click OmniRoute setup on fresh Windows PCs, instant (<2 ms) read-only SQLite provider & usage sync, fast direct Gemini routing with dual JSON/SSE parsing, `.pptx`/`.ppt`/`.xlsx` attachment parsing in Chat & Workflow Studio, and an upgraded 200-DPI Obsidian-Gold Analytic Intelligence PDF.
- **Branded Obsidian-Gold Windows Installer:** Custom Valorant-style 760×440 launch splash card (`AdvSplash`) and full dark Obsidian-Gold NSIS setup wizard (`OMNIS-2.0.0-x64.exe` + `OMNIS-2.0.0-portable-x64.exe` + `SHA256SUMS.txt`).

### Hardening, V1 Debt & Verification Baseline (`v2.0.0`)
- **Security & Auth Hardening since V1:** Added `LocalhostOriginFirewallASGIMiddleware`, constant-time `X-OMNIS-Session` token enforcement (`hmac.compare_digest`), Electron `mainFrame` IPC verification, and extracted dedicated `app/api/system.py` and `app/api/attachments.py` routers. *(Remaining V1 structural debt — decomposing legacy `app/api/routes.py` and consolidating legacy `/search/*` endpoints — is tracked for `v2.1`.)*
- **Automated Regression & Clean-VM Verification:** Verified **550/550** backend pytest tests, **36/36** desktop Vitest tests, **90/91** Native Electron desktop E2E checks (`17/17` native OS/IPC checks, `0` failures), **3/3** WCAG 2.2 AA route checks (`0` critical violations), **220/220** internal conversational routing regression prompts, **12/12** internal workflow regression cases, **10/10** multi-format attachments, live read-only Google Workspace validation (`0` unintended writes, `0` public search leaks), and **Clean Windows 10 VM E2E** (zero Python / zero Node.js / zero Ollama — full Workflow Studio app build with `.pptx` reference, Project Brain indexing, 352 KB frozen PDF export, `0` Python tracebacks).

---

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
