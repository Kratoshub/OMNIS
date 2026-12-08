# OMNIS Repository Structure

```text
OMINS/
├── app/                              # Python 3.11+ FastAPI backend & synthesis runtime
│   ├── api/                          # REST & SSE routers (routes.py, system.py, attachments.py)
│   ├── cognition/                    # Autonomous workflow engine, domain expertise, relational synthesis, design system
│   ├── infrastructure/               # SQLite store, Ollama client, semantic vector backend
│   ├── integration/                  # Unified chat, action & question orchestration
│   ├── integrations/                 # Optional external connectors (Google Suite)
│   ├── intelligence/                 # Capability-ranked model routing & telemetry
│   ├── onboarding/                   # First-run onboarding state machine & NDJSON model puller
│   ├── omnis_ui/                     # Offline UI assets (bundled Chart.js, Lucide, GSAP, themes)
│   ├── plugins/                      # OS plugins (filesystem, terminal, database, browser, docker, git)
│   ├── projects/                     # Workspace registry, symbol indexing & file watchers
│   └── runtime/                      # Managed Live App Runner & execution supervisors
├── assets/                           # Brand icon & verified live showcase screenshots
│   ├── omnis-logo.png                # Official OMNIS emblem (256x256)
│   └── screenshots/                  # Real screenshots of OMNIS-generated full-stack apps
├── desktop/                          # Electron + React + TypeScript desktop client
│   ├── build/                        # Windows NSIS installer script & multi-res icon.ico
│   ├── electron/                     # Main process, preload bridge & dynamic port sidecar launcher
│   ├── e2e/                          # Playwright E2E & WCAG 2.2 AA accessibility specs
│   ├── public/                       # Static desktop renderer assets (omnis-icon.png)
│   ├── scripts/                      # PyInstaller backend packager (build-backend.ps1)
│   └── src/                          # Pages, components, PageGuide tours, Zustand stores & Vitest tests
├── docs/                             # Guides, release notes, audits & historical phase archive
│   ├── USER_GUIDE.md                 # End-user handbook
│   ├── RELEASE_NOTES_V1.md           # GitHub Releases v1.0.0 announcement & checksums
│   ├── REPOSITORY_STRUCTURE.md       # This file
│   ├── audits/                       # Production hardening & v1.0 release certification reports
│   └── archive/                      # Archived RC1/RC2 milestone reports
├── scripts/                          # Backend entrypoint (start_backend.py), acceptance & benchmark CLIs
├── tests/                            # 90+ Pytest suites covering backend, synthesis, onboarding & security
├── .github/                          # CI workflows, Issue templates, PR template & Discussions guide
├── ARCHITECTURE_OVERVIEW.md          # System architecture & Mermaid topology
├── CHANGELOG.md                      # Version history (RC1, RC2, v1.0.0)
├── CODE_OF_CONDUCT.md                # Contributor Covenant v2.1
├── CONTRIBUTING.md                   # Contributor setup, standards & verification commands
├── LICENSE                           # Apache License 2.0 (Copyright 2026 sivabalajipilla)
├── README.md                         # Project overview, showcase & quickstart
├── SECURITY.md                       # Local-first privacy & vulnerability reporting
├── pyproject.toml                    # Python 3.11+ dependencies, Ruff & Pytest configuration
└── .env.example                      # Documented environment variable template
```
