# OMNIS Architecture Overview

This document describes the production architecture of OMNIS across its desktop shell, embedded FastAPI backend, autonomous synthesis engine, managed live app runner, and local persistence layer.

---

## 1. High-Level System Topology

```mermaid
flowchart TB
    subgraph Desktop["Electron Desktop Shell (desktop/)"]
        Main["electron/main.ts<br/>Dynamic Free Port Allocator<br/>Backend Lifecycle & Logs"]
        Preload["electron/preload.ts<br/>Synchronous getBackendUrl()"]
        UI["React + Vite SPA (desktop/src/)<br/>Chat · Workflow Center · Projects · Setup"]
        Main --> Preload --> UI
    end

    subgraph Backend["Embedded Python Backend (app/ + scripts/start_backend.py)"]
        API["FastAPI HTTP + SSE API<br/>app/api/routes.py · system.py · attachments.py"]
        Onboard["Onboarding & Hardware Probe<br/>app/onboarding/ · app/hardware.py"]
        Engine["Autonomous Execution Engine<br/>app/cognition/autonomous_engine.py"]
        Synth["Synthesis Pipeline<br/>project_synthesis.py · fullstack_synthesis.py · offline_scaffolds.py"]
        Runner["Managed Live App Runner<br/>app/runtime/live_app_runner.py"]
        Brain["Conversation Brain & Memory<br/>conversation_brain.py · app/memory/"]
        SQLite["SQLite Store<br/>app/infrastructure/sqlite.py"]
    end

    subgraph LocalRuntime["Local Host Services"]
        Ollama["Ollama Local Inference<br/>http://127.0.0.1:11434"]
        LiveApp["Generated FastAPI + SQLite App<br/>Dynamic localhost:<port>"]
    end

    UI <-->|"HTTP / SSE (dynamic port)"| API
    Main -->|"spawns omnis-backend.exe --port <free>"| API
    API --> Onboard & Engine & Brain & Runner
    Engine --> Synth
    Synth -->|"capability-ranked 14B/7B"| Ollama
    Brain --> Ollama
    Onboard -->|"NDJSON model pull"| Ollama
    Runner -->|"--run-app <workspace> --port <free>"| LiveApp
    API & Engine & Brain & Onboard --> SQLite
```

---

## 2. Repository Layout

```text
C:\OMINS\
├── app/                     # Python 3.11+ FastAPI backend & cognitive services
│   ├── api/                 # HTTP/SSE routers (routes.py, system.py, attachments.py)
│   ├── cognition/           # Autonomous workflow engine, project & full-stack synthesis, brain
│   ├── infrastructure/      # SQLite persistence, Ollama client, vector store
│   ├── integration/         # Unified chat/action/workflow orchestration services
│   ├── integrations/        # Optional external connectors (e.g. Google Suite)
│   ├── intelligence/        # Routing, telemetry, benchmarks, model capability scoring
│   ├── onboarding/          # First-run onboarding state machine & NDJSON model installer
│   ├── omnis_ui/            # Bundled offline UI pack copied into generated workspaces
│   ├── plugins/             # OS plugins (filesystem, terminal, database, browser, docker, git)
│   ├── projects/            # Workspace registry, indexing, watchers, architecture summary
│   └── runtime/             # Managed Live App Runner & execution environment helpers
├── desktop/                 # Electron + React + TypeScript desktop client
│   ├── electron/            # Main process, preload bridge, dynamic port & backend launcher
│   ├── src/                 # Pages, components, Zustand stores, API client, unit tests
│   └── e2e/                 # Playwright end-to-end verification specs
├── scripts/                 # Backend entrypoints, acceptance runner, benchmark CLI
├── tests/                   # Pytest backend, synthesis, onboarding, runner & security suites
├── docs/                    # Audits (docs/audits/) and archived phase reports (docs/archive/)
└── assets/                  # Shared static asset index (UI pack lives in app/omnis_ui/assets/)
```

---

## 3. Startup & Dynamic Port Discovery

1. **Port Allocation:** `desktop/electron/main.ts` binds an ephemeral TCP listener on `127.0.0.1:0` to obtain a guaranteed-free localhost port (`OMNIS_BACKEND_PORT`), preventing `WinError 10048` collisions when port `8000` is occupied.
2. **Packaged Sidecar:** Electron spawns `resources/backend/omnis-backend.exe` (or `python scripts/start_backend.py` in dev) with `OMNIS_BACKEND_PORT`, `OMNIS_DATABASE_PATH`, and `OMNIS_PROJECTS_ROOT` routed to `%APPDATA%\OMNIS\`.
3. **Health & Diagnostics:** Electron polls `/health` with cold-start tolerance (30s) and streams stdout/stderr to `%APPDATA%\OMNIS\logs\backend.log`.
4. **Renderer Discovery:** `desktop/electron/preload.ts` exposes synchronous `window.omnisDesktop.getBackendUrl()`, consumed by `desktop/src/api/client.ts` before the first API call.

---

## 4. Autonomous Synthesis & Self-Healing Pipeline

1. **Capability Detection (`app/cognition/project_synthesis.py`):** Probes Ollama `/api/tags` and classifies installed models into `coding`, `reasoning`, `embedding`, and `vision`. Coding models are ranked by capability (`14B/codestral/devstral > 7B/8B > 3B`).
2. **Routing Decision:**
   - **Full-Stack Web Apps (`fullstack_synthesis.py`):** Dynamically plans the domain resource, multi-page navigation, and seed records via LLM; generates FastAPI (`server.py`, `models.py`, `database.py`), `frontend/api.js`, semantic-backed bespoke `frontend/styles.css`, bespoke `frontend/pages/*.html`, and FastAPI `TestClient` tests (`tests/test_api.py`).
   - **Interactive Canvas Games & Single-Page Tools (`project_synthesis.py`):** Runs the 8-stage blueprint + file-scoped synthesis + `omnis_ui/` offline pack + `domain_engine.py` + `tests/test_domain.py` + live headless browser verification.
   - **Offline Scaffold Mode (`offline_scaffolds.py`):** Used **only** when no local coding model is installed; explicitly badged as `Offline Scaffold Mode` with one-click model installation.
3. **Self-Healing Repair (`autonomous_engine.py`):** Runs up to 3 repair attempts with snapshot rollback protection, ANSI-stripped `unittest` diagnostics, and Ollama `500` retry + smaller-model fallback. Approving/resuming an `AWAITING_APPROVAL` workflow preserves AI-synthesized files and never overwrites them with offline scaffolds.

---

## 5. Managed Live App Runner

`app/runtime/live_app_runner.py` manages live execution of generated full-stack projects:
- Allocates a free localhost port per workspace.
- Launches `backend/server.py` using either the active Python interpreter (dev) or `omnis-backend.exe --run-app <workspace> --port <port>` (packaged Windows EXE, zero system Python required).
- Polls `/health` until ready, tracks process status/logs, supports restart/stop, and serves both `/api/*` and `frontend/` from the same origin (eliminating CORS issues).

---

## 6. Security & Persistence Boundaries

- **Single-File Local SQLite:** All conversations, workflows, projects, missions, onboarding state, and telemetry persist in `OMNIS_DATABASE_PATH` (`data/omnis.db` in dev, `%APPDATA%\OMNIS\data\omnis.db` in packaged builds).
- **Production Auth Guard:** `app/config.py` enforces `OMNIS_REQUIRE_AUTHENTICATION=true` and a non-empty `OMNIS_API_TOKEN` whenever `OMNIS_ENVIRONMENT` is `production`, `prod`, or `staging`.
- **Workspace Scoping:** Tool and file operations are constrained to `OMNIS_TOOL_ALLOWED_ROOTS` and registered project workspaces.
