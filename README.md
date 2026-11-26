# OMNIS — Personal Intelligence OS

**OMNIS** is an offline-first, approval-gated Personal Intelligence OS designed to run on a laptop with free local models (via Ollama), SQLite as the single source of truth, and an optional consent-gated Hybrid Online mode.

## The Five Pillars of O.M.N.I.S.

The architecture and desktop interface are organized around five pillars:

| Pillar | Sanskrit & Telugu | Meaning | System Layer & Surfaces |
|---|---|---|---|
| **O** | **Om** · ఓం | * సర్వవ్యాప్త చైతన్యం — Omnipresent consciousness* | **Presence** (`/`, `/chat`, `/setup`, Electron tray & global `Ctrl+Shift+Space` / `Ctrl+K` command bar) |
| **M** | **Medhā** · మేధస్సు | *Intelligence* | **Reasoning Cascade** (`/intelligence`, `/growth`, `/architecture`, complexity estimator, model cascade, benchmark harness) |
| **N** | **Niyantraka** · నియంత్రణ | *Control* | **Safety & Action Spine** (`/tasks`, `/monitor`, `/approvals`, `/repairs`, `/tools`, ChangeSets, allowlisted terminal, permissioned MCP bridge) |
| **I** | **Icchāśakti** · సంకల్ప శక్తి | *Will* | **Purpose & Proactive Agency** (`/missions`, `/projects`, mission progress, bottlenecks, rate-limited proactive nudges) |
| **S** | **Sarvajña** · సర్వజ్ఞుడు | *All-knowing* | **Grounded Memory & Awareness** (`/consciousness`, `/memory`, `/world`, semantic + lexical fallback memory, editable personal profile with one-click *Forget*) |

---

## Core Design Principles

1. **Small-model first.** Capability comes from retrieval, decomposition, constrained outputs, and a model cascade (`app/intelligence/cascade.py`) that answers fast on a small model and escalates to a larger model only when confidence is low on complex prompts.
2. **Local by default, online by explicit consent.** Nothing leaves the machine unless Hybrid Online mode (`app/intelligence/hybrid.py`) is enabled with your own API key (BYOK), per-request consent is granted, and `PrivacyRouter` redacts secrets, emails, and local paths.
3. **Never act silently.** Every file write (`app/mutations/`), terminal command (`app/terminal/`), or non-read-only MCP tool (`app/tools/mcp.py`) creates an inspectable preview/proposal (`PENDING` / `AWAITING_APPROVAL`), requires explicit human approval, records an SQLite audit trail, and supports rollback.
4. **Grounded and explainable.** Answers attach evidence reports, reflection passes, and an explainability graph (`GET /agent/requests/{request_id}/explainability`).
5. **Resilient offline operation.** If the embedding model or Ollama is temporarily offline, `EmbeddingVectorStore` trips a circuit breaker and falls back seamlessly to lexical ranking, then backfills vectors when Ollama returns.

---

## Quick Start

### 1. Backend Setup

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
Copy-Item .env.example .env
```

Install and start [Ollama](https://ollama.com), or open the **System Setup** wizard (`/setup`) in the desktop app to auto-detect your RAM/GPU and copy the exact `ollama pull` commands for your hardware tier:

| Tier | Hardware Target | Models |
|---|---|---|
| **Lite** | 8 GB RAM, no dedicated GPU | `llama3.2:3b`, `qwen2.5-coder:1.5b`, `qwen2.5-coder:3b`, `mxbai-embed-large` |
| **Standard** | 16 GB RAM or 6 GB+ VRAM | `llama3:8b`, `llama3.1:8b`, `qwen2.5-coder:7b`, `mistral:7b`, `qwen2.5-coder:14b`, `deepseek-r1:14b`, `mxbai-embed-large` |
| **Plus** | 32 GB RAM or 12 GB+ VRAM | `qwen2.5:14b`, `qwen2.5-coder:14b`, `deepseek-r1:14b`, `mistral:7b`, `mxbai-embed-large` |

Start the FastAPI backend:

```powershell
uvicorn app.main:app --reload
```

### 2. Desktop Client (Electron + React + TypeScript)

```powershell
cd desktop
npm install
$env:OMNIS_API_URL="http://127.0.0.1:8000"
npm run dev
```

- Press **`Ctrl+K`** (or **`Cmd+K`**) inside the app—or **`Ctrl+Shift+Space`** from anywhere in the OS—to open the **OMNIS Command Bar**.
- Closing the window minimizes OMNIS to the system tray so it remains ready in the background.

---

## Verification & Benchmarking

### Run Backend Unit & Integration Tests

The test suite is hermetic by default (it isolates tests from live Ollama instances unless marked `@pytest.mark.live_ollama`):

```powershell
python -m pytest
```

### Run Desktop Unit & Playwright Visual E2E Tests

```powershell
cd desktop
npm test
npm run test:e2e
```

### Run the Deterministic Benchmark Harness

Measure real model quality across `grounded_qa`, `abstention`, `tool_call`, `coding` (with isolated subprocess test execution), and `planning` in both `standard` and `hard` tiers:

```powershell
python scripts/run_benchmark.py --model llama3.1:8b --tiers standard hard
```

Reports are written to `reports/benchmarks/<model>-<timestamp>.{json,md}`.

### Run the Autonomous Workflow Acceptance Suite

```powershell
python scripts/run_autonomous_workflow_acceptance.py
```

---

## Key API Surfaces

- **System, Hardware Tiers, MCP, Nudges & Hybrid Privacy**:
  - `GET /system/profile` — hardware detection, recommended tier, model installation status, and pull commands
  - `GET /system/mcp/servers`, `POST /system/mcp/servers`, `POST /system/mcp/servers/{id}/toggle` — permissioned MCP bridge
  - `GET /system/profile/personal`, `PUT /system/profile/personal`, `DELETE /system/profile/personal/{id}` — inspectable personal profile with one-click *Forget*
  - `GET /system/nudges`, `POST /system/nudges/{id}/dismiss` — rate-limited proactive nudges grounded in approvals and missions
  - `GET /system/hybrid`, `PUT /system/hybrid`, `POST /system/hybrid/preview-redaction` — consent-gated BYOK hybrid online mode & PII redaction preview
- **Unified Agent & Experience**:
  - `POST /experience/requests`, `POST /experience/stream`
  - `POST /agent/requests`, `GET /agent/requests/{id}/explainability`
- **Memory & Knowledge**:
  - `POST /memories`, `GET /memories/search`, `DELETE /memories/{id}`
  - `GET /consciousness/summary`, `GET /consciousness/awareness`
- **Projects & Visual Repository Intelligence**:
  - `POST /projects`, `GET /projects`, `POST /projects/{id}/analyze`
  - `GET /projects/{id}/graph?view=architecture|dependency|route|service|database|test`
- **Safe Mutations, Controlled Terminal & Verified Coding**:
  - `POST /mutations/file/create|edit|append|replace-text|update-structured`, `POST /mutations/{id}/approve|execute|rollback`
  - `POST /terminal/preview`, `POST /terminal/{id}/approve|execute`
  - `POST /coding/sessions`, `POST /coding/sessions/{id}/quality-gates`, `POST /coding/sessions/{id}/verified-execute`
- **Planning, Autonomous Runtime, Missions & Self-Repair**:
  - `POST /plans`, `POST /plans/{id}/approve`, `POST /plans/{id}/autonomous-execution`
  - `POST /runtime`, `POST /runtime/{id}/tick`
  - `GET /missions`, `POST /missions`, `GET /missions/{id}/next-action`
  - `POST /projects/{id}/repairs/analyze`, `POST /projects/{id}/repairs/run`
- **Audited Read-Only Tools**:
  - `GET /tools`, `POST /tools/{tool_name}/execute`, `GET /tools/audit`
  - Built-in tools: `file.discovery`, `file.read`, `file.search`, `folder.discovery`, `project.discovery`, `git.status`, `repository.structure`, `system.diagnostics`, plus any read-only tools bridged from enabled MCP servers.
