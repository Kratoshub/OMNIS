# OMNIS v1.0.0 — Public Release Notes

**Offline-First Personal Intelligence & Autonomous Full-Stack Synthesis OS**

OMNIS v1.0.0 brings local-first AI chat, repository intelligence, domain-aware SQLAlchemy 2.0 full-stack application synthesis, and a managed live app runner into a single packaged Windows desktop application — with zero cloud subscriptions and zero telemetry.

---

## Highlights
- **Official OMNIS Desktop Release (Windows x64):** Self-contained NSIS Installer and Portable EXE with embedded Python/FastAPI/SQLAlchemy runtime (no system Python required).
- **Chief Domain Expertise Engine:** LLM-first Domain Expert Interview, domain-native terminology, live 1-click workflow lifecycle transitions (`PUT /api/<entity>/{id}`), computed SQLAlchemy domain KPIs, and automated Domain Purity + Contamination auditing.
- **Workflow Center V2 Studio:** Separate **Project Name** & **Project Brief** studio with **PRD / PDF / DOCX / CSV / Code / Mockup file attachments** (plus local Ollama vision analysis when a vision model is installed).
- **Real Multi-Entity SQLAlchemy 2.0 Backends:** Generates real relational tables, primary keys, foreign keys with `ON DELETE CASCADE`, indexes, constraints, multi-entity FastAPI CRUD, and FastAPI `TestClient` integration tests.
- **Universal SaaS Design System & Offline Chart.js:** Modular token-based CSS (`8px` scale, WCAG AA+ Dark/Light toggle), Cards / Kanban / Timeline / Table views, accessible modal dialogs, skeleton loaders, toasts, and offline Chart.js analytics.
- **Guided First-Run Onboarding & Per-Page Product Tours:** Automatic hardware detection, resumable Ollama model installer, and dismissible **`? Guide`** walkthroughs on every major page.

## Stability Improvements
- Dynamic free localhost port discovery eliminates port `8000` (`WinError 10048`) collisions.
- Self-healing SQLAlchemy `init_db()` automatically recovers from stale/mismatched workspace databases.
- Notification Center renders all timestamps in your local OS timezone.
- Fresh-laptop empty-profile `OMNIS.exe --smoke-test` verified (`exit 0`), alongside 459+ Pytest, 64 Vitest, and Playwright WCAG 2.2 AA suites.

## Known Limitations
- **Unsigned Windows Binary:** The v1.0.0 Windows EXEs are currently unsigned, so Windows SmartScreen may show a warning on first run. Verify the SHA-256 checksum below and click **More info → Run anyway**.
- **Hardware Requirements for 14B Models:** `qwen2.5-coder:14b` runs best on 16–32 GB RAM / 12–16 GB VRAM; lighter machines automatically default to `7b` or `3b` tiers.

## Download & Verification (SHA-256)
Download from the Assets section below and verify with PowerShell (`Get-FileHash <file> -Algorithm SHA256`):

```text
D949F7D9A545F920236C4864A7E975743FED6B8A74BF8F847AE943337B2A9744  OMNIS-1.0.0-x64.exe
FC82C4917C7C33AD10FC71A28BB62A439AF4004C1E411A37AEC072C44A726595  OMNIS-1.0.0-portable-x64.exe
```

## License
Licensed under the **Apache License 2.0** (`Copyright 2026 sivabalajipilla`).
