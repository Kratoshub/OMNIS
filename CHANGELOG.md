# Changelog

All notable changes to **OMNIS** are documented in this file.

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
