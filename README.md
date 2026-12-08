# OMNIS

**Offline-First Personal Intelligence & Autonomous Full-Stack Synthesis OS**

OMNIS is a local-first desktop AI engineering platform that combines conversational repository intelligence, persistent semantic memory, autonomous multi-stage software synthesis, and a managed live application runner — powered by local Ollama models with zero cloud lock-in.

---

## 1. What OMNIS Is

OMNIS is a packaged desktop application (Electron + React + TypeScript) backed by an embedded Python 3.11+ FastAPI runtime (`omnis-backend`) and SQLite persistence. It enables engineers and builders to chat with their workspaces, orchestrate missions and approvals, and synthesize complete multi-page web applications and games locally.

## 2. Why OMNIS Exists

Modern AI coding assistants often require cloud subscriptions, send private code off-device, or generate static single-file snippets that cannot run without manual wiring. OMNIS exists to deliver:

- **Full local sovereignty** — your prompts, code, databases, and models stay on your machine.
- **Honesty over simulation** — every workflow transparently reports whether it used a real local AI coding model (`AI Synthesis Mode`) or a deterministic local template (`Offline Scaffold Mode`).
- **End-to-end execution** — from architecture planning and FastAPI + SQLite code generation to automated testing, self-healing repair, and one-click live preview.

## 3. Key Capabilities

- **First-Run Guided Onboarding:** Captures owner profile, probes real OS hardware (CPU, RAM, GPU/VRAM, disk), recommends an optimal model tier, and automatically pulls required Ollama models with byte-level progress, pause/resume, and restart recovery.
- **Workflow Center (6-Stage Autonomous Engine):** Executes `Planning → Architecture → Code Generation → Testing → Repair → Verification` with live SSE updates, a real elapsed stopwatch (`Worked for`), and surgical self-healing repair.
- **Full-Stack Multi-Page Synthesis:** Generates tailored multi-page HTML/CSS frontends, FastAPI + SQLite + Pydantic backends, real `fetch()` API clients (`frontend/api.js`), and FastAPI `TestClient` CRUD integration tests.
- **Managed Live App Runner:** Dynamically allocates a free localhost port, launches generated FastAPI apps (even inside the frozen Windows `.exe` with zero system Python installed), monitors health, and opens the live app in one click.
- **Persistent Cross-Page Sync:** Workspaces, active project state, workflow runs, and notifications stay synchronized across Workflow Center, Projects, Chat, Missions, and Intelligence views.
- **Repository Intelligence & Semantic Memory:** Indexes local repositories, tracks symbols/architecture, and retrieves grounded evidence via local embeddings (`mxbai-embed-large`).

---

## 4. Installation

### Packaged Desktop (Windows x64)
Download or build the self-contained Windows executables:
- **Installer:** `desktop/release/OMNIS-1.0.0-x64.exe`
- **Portable:** `desktop/release/OMNIS-1.0.0-portable-x64.exe`

On startup, Electron dynamically allocates a free localhost port (`OMNIS_BACKEND_PORT`), launches the bundled `omnis-backend.exe`, and opens the first-run onboarding wizard.

### Developer Setup (From Source)

**Prerequisites:** Python `3.11+`, Node.js `20+`, and [Ollama](https://ollama.com) (optional for offline mode, recommended for AI Synthesis).

```powershell
# 1. Clone and create Python virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev,test]"

# 2. Configure environment
Copy-Item .env.example .env

# 3. Install desktop dependencies
cd desktop
npm install
cd ..
```

**Run in Development:**
```powershell
# Terminal 1 — Backend API
python scripts/start_backend.py

# Terminal 2 — Desktop UI
cd desktop
npm run dev
```

**Build Packaged Executables:**
```powershell
cd desktop
npm run build:backend
npm run build
npm run build:installer
npm run build:portable
```

---

## 5. Hardware Requirements

OMNIS automatically probes your hardware and selects an appropriate model tier (`OMNIS_MODEL_TIER=auto`):

| Tier | RAM | GPU / VRAM | Recommended Coding / Reasoning Models |
| :--- | :--- | :--- | :--- |
| **Lite** | 8 GB+ | CPU / 4 GB | `qwen2.5-coder:3b`, `llama3.2:3b` |
| **Standard** | 16 GB+ | 6–8 GB | `qwen2.5-coder:7b`, `llama3.1:8b`, `mxbai-embed-large` |
| **Plus** | 24 GB+ | 12 GB | `qwen2.5-coder:14b`, `llama3.1:8b`, `mxbai-embed-large` |
| **Workstation** | 32 GB+ | 16 GB+ | `qwen2.5-coder:14b`, `deepseek-r1:14b`, `llama3.1:8b`, `mxbai-embed-large` |
| **Custom** | Any | Any | User-selected models via Setup or `.env` |

---

## 6. Local AI Setup

OMNIS connects to local Ollama (`OMNIS_OLLAMA_BASE_URL=http://127.0.0.1:11434`).

- **Automatic Setup:** During first-run onboarding (or in **System Setup**), OMNIS detects Ollama and pulls recommended models automatically with resumable progress.
- **Capability-Ranked Routing:** When multiple coding models are installed, OMNIS automatically ranks and selects the strongest available coding model (`qwen2.5-coder:14b` / `codestral` / `devstral` > `deepseek-r1:14b` > `qwen2.5-coder:7b`) and falls back gracefully to smaller installed models on transient VRAM/500 errors.
- **Honest Offline Mode:** If no coding model is installed, OMNIS clearly displays **Offline Scaffold Mode** and offers one-click model installation rather than silently faking AI output.

---

## 7. Workflow Center

Workflow Center drives autonomous project creation and iterative upgrades through 6 transparent stages:

1. **Planning (10%)** — Objective decomposition and risk/domain analysis.
2. **Architecture (20%)** — Dynamic multi-page layout, database schema, and cross-file contract lock.
3. **Code Generation (45%)** — Bespoke frontend pages, CSS, backend services, API client, and test suite synthesis.
4. **Testing (70%)** — Automated lint, type-check, build, `unittest` / FastAPI `TestClient`, and live headless browser verification.
5. **Repair (85%)** — Up to 3 surgical self-healing repair attempts with snapshot rollback protection.
6. **Verification (100%)** — Final evidence capture, Git commit, repository indexing, and live app readiness.

Every card displays the exact model used, architecture type, synthesis mode, and a live `Worked for:` stopwatch.

---

## 8. Full-Stack Generation

For web application requests (dashboards, portfolios, study planners, CRMs, trackers, stores, etc.), OMNIS synthesizes a complete runnable stack:

```text
<project-workspace>/
├── frontend/
│   ├── api.js              # Live fetch() client bound to /api/<resource>
│   ├── styles.css          # Semantic base layer + bespoke domain CSS theme
│   └── pages/*.html        # Multi-page interactive UI wired to window.AppApi
├── backend/
│   ├── models.py           # Pydantic v2 request/response schemas
│   ├── database.py         # SQLite persistence layer with safe connection cleanup
│   └── server.py           # FastAPI CRUD routes + /health + /api/stats + StaticFiles
├── data/app.db             # Local SQLite database
├── tests/test_api.py       # FastAPI TestClient CRUD & validation suite
└── requirements.txt
```

Clicking **Open Live App ↗** launches the generated FastAPI server on a dynamically allocated localhost port via the Managed Live App Runner and opens the live multi-page UI connected to SQLite.

---

## 9. Privacy Model

- **100% Local Execution by Default:** Inference runs locally via Ollama; databases (`data/omnis.db`), generated workspaces (`projects/`), and logs (`%APPDATA%\OMNIS\logs\`) stay strictly on disk.
- **Zero Telemetry:** OMNIS does not phone home, track usage, or upload source code to external servers.
- **Explicit Approval & Security Boundaries:** Production/staging deployments enforce `OMNIS_REQUIRE_AUTHENTICATION=true` and `OMNIS_API_TOKEN`; filesystem tools are scoped to `OMNIS_TOOL_ALLOWED_ROOTS`; destructive actions respect approval gates.

---

## Repository Structure & Documentation

- [ARCHITECTURE_OVERVIEW.md](ARCHITECTURE_OVERVIEW.md) — System architecture, data flows, and module boundaries
- [docs/audits/OMNIS_PRODUCTION_HARDENING_REPORT.md](docs/audits/OMNIS_PRODUCTION_HARDENING_REPORT.md) — Production hardening audit & release readiness certification
- [docs/archive/](docs/archive/) — Historical phase reports and certification records
- [desktop/README.md](desktop/README.md) — Desktop Electron/Vite development & packaging guide

## Verification

```powershell
py -3.11 -m compileall -q app tests scripts
ruff check app tests scripts
pytest -q
cd desktop && npm test -- --run && npm run test:e2e
```
