# OMNIS Current State and Capabilities

**Snapshot:** 2026-12-05 18:59 (+05:30)  
**Repository:** `C:\OMINS`  
**Branch:** `release-candidate/omnis-rc1`  
**Source HEAD at inspection:** `9cdba9a5cbda784e2f47bce98e1f068e616a6552`  
**Product/package version:** `1.0.0`  
**Purpose:** Code-backed description of what OMNIS contains now, what it can do, what depends on external services, and what is not implemented or not verified.

> This is a product and capability inventory, not a release-candidate certification. “Implemented” means relevant code and UI/API paths exist in the inspected source; it does not mean every path is proven reliable in a clean install. Last observed test results and release limitations are called out separately.

## 1. Executive state

OMNIS is currently a Windows-oriented desktop personal-assistant and developer-workspace application. The checked-out branch combines a Python/FastAPI backend, a React/TypeScript/Electron desktop shell, SQLite-backed user/project/workflow state, local Ollama model access, and a collection of approval-gated project and operating-system actions.

The implementation is materially broader than the originally scoped Phase 1 system. It now includes coding and project automation, multi-agent orchestration, Google Workspace integration, proactive notifications, repository watching, world-news ingestion, plugin and MCP bridges, and autonomous workflow/runtime services. These are represented in code and UI, but many require local models, explicit setup, online credentials, or human approval.

The current state is **feature-rich but not release-certified**:

- The repository was clean at inspection. This report is the only new working-tree file created by this report task and is not committed.
- The source test snapshot recorded 419 backend passes and 7 failures, 59 frontend passes, and 66 Playwright passes, 8 failures, and 4 skips.
- Python 3.11 compile and import checks fail.
- The renderer/Electron TypeScript build succeeds, but no backend executable or installer was built from the current source baseline.
- Existing local install/build outputs are not proof that the current source packages a working product.

## 2. Product shape and architecture

### Runtime flow

```text
React / TypeScript desktop renderer
       │ HTTP JSON, streaming events, polling
       ▼
Electron main process ── health probe / managed child process ── FastAPI
                                                                  │
                          ┌───────────────────────────────────────┼──────────┐
                          ▼                                       ▼          ▼
                    SQLite system of record                 Ollama API   External APIs
                 conversations/projects/tasks/              generation,  Google OAuth/
                 plans/memories/audit/workflows              embeddings  Google/RSS
                          │
                          ├── project filesystem/indexer/watcher
                          ├── approval-gated mutations and terminal runner
                          ├── jobs, events, notifications, plugins and MCP
                          └── agent, planning, runtime and repair services
```

### Code organization

- **Backend:** 151 Python source files under `app/`. Domains include `api`, `actions`, `agents`, `coding`, `cognition`, `consciousness`, `execution`, `experience`, `identity`, `infrastructure`, `integration`, `intelligence`, `jobs`, `knowledge_graph`, `memory`, `missions`, `mutations`, `orchestration`, `planning`, `plugins`, `projects`, `repair`, `runtime`, `terminal`, `tools`, `verification`, and `world_awareness`.
- **Desktop:** 45 TypeScript/JavaScript source files under `desktop/src/`, including 19 page components, a state store, API client, reusable UI components, and unit tests.
- **Electron:** main process and preload in `desktop/electron/`; it provides window/tray lifecycle, global shortcuts, notifications, backend startup probing, request forwarding, and streaming IPC.
- **Tests:** 81 backend `test_*.py` files and 21 Playwright `*.spec.ts` files were found, in addition to the desktop Vitest suite.
- **Persistence/adapters:** most product services have SQLite repositories; model access is behind a provider class; memory has repository and vector-store ports. `app/main.py` is the large composition root that constructs and wires these services.

The backend uses FastAPI and Pydantic settings. The desktop uses React 18, React Router, Zustand, Vite, TypeScript, and Electron. Python dependencies include FastAPI, httpx, pypdf, pydantic-settings, and Uvicorn. There is no LangGraph, LangChain, or ChromaDB runtime dependency in the committed package manifests.

## 3. Capabilities in the current source

| Area | Present capability | Conditions / limitations |
|---|---|---|
| Conversation | Persistent conversations, message history, rename/archive/pin/fork/edit, attachments, bounded context, streamed responses, response controls, and memory suggestions. | Requires the backend; useful model-quality behavior depends on Ollama or the configured fallback path. |
| Local AI | Ollama generation, streaming generation, model listing/health checks, embeddings, image payload forwarding, and categorized model routes. | Ollama and required model weights are separate installs. OMNIS does not download the models automatically. |
| Model selection | Role-based model registry, task classifier, availability-aware fallback, deterministic intent routing, and optional escalation cascade. | Classification and answer-confidence evaluation are heuristic; there is no LangGraph model-routing graph. |
| Hardware setup | Reads RAM, CPU thread count, and NVIDIA VRAM when `nvidia-smi` is available; recommends Lite, Standard, or Plus model tier and shows missing model pull commands. | It does not report storage capacity, Windows version, non-NVIDIA VRAM, or a Workstation tier. Setup offers copyable commands, not an automatic download/resume wizard. |
| Personalization | Editable key/value personal profile, explicit forgetting, memory suggestions, and extraction of a few patterns such as name, preferences, goals, and writing style. | There is no distinct first-run `OwnerProfile` registration flow or durable onboarding-completion service visible in this branch. |
| Memory | SQLite-backed memory records with type, scope, project/conversation links, confidence, importance, and provenance; keyword/semantic retrieval, duplicate detection, clustering, and forget/delete. | Embedding vectors are held in process memory and are re-created/hydrated from SQLite records. There is no ChromaDB adapter or durable vector index in this branch. |
| Project awareness | Register/create projects; detect languages, frameworks, package managers, files, dependencies, symbols, entry points, and selected code relationships; produce architecture/dependency/route/service/database/test graph views and project context. | Analysis is static and language support is uneven; it is not equivalent to a full language server or compiler-grade graph. |
| Project monitoring | Background polling watcher hashes eligible project files, detects additions/modifications/deletions, queues durable re-index jobs, and emits events. | Poll-based local watcher; not a cloud sync or multi-device file synchronization service. |
| Planning and tasks | Projects, tasks, missions, goals, milestones, plans, dependent plan steps, approval, checkpoints, replan/resume, durable jobs, execution history, and status events. | Full autonomous plan completion is not uniformly validated; current backend acceptance suite has failures. |
| Coding workflows | Coding sessions can analyze a project, create a plan, propose file changes/refactors and verification commands, require approvals, execute, and expose quality-gate/rollback operations. | File changes and terminal checks still depend on filesystem permissions, configured project roots, available tools, and safe approvals. |
| Autonomous runtime | Runtime sessions can prepare context, optionally generate files, await approval, execute approved actions, verify, and route failures into bounded repair states. There are also durable autonomous workflows with progress/event surfaces. | This is bounded application workflow automation, not an unconstrained general-purpose autonomous agent. The API and test evidence show known reliability failures. |
| Multi-agent | Present in source: specialist architect/coding/review/planner/memory agents, selection, disagreement detection, consensus, verification, telemetry, and a seven-stage deterministic orchestration chain. | This contradicts the earlier Phase 1 instruction to defer multi-agent architecture; it is part of the current code and must be treated as an existing capability, not a future plan. |
| File operations | Read-only file discovery/search/read tools; project-scoped create/edit/append/replace/structured updates; diff preview, approval state, baseline-hash check, atomic write, audit, version history, and rollback. | Project mutations are constrained to registered project roots. |
| Terminal | Preview, approve/reject, run, cancel, logs, history, bounded timeout/output, no shell invocation, and an executable allowlist. | The allowlist is intentionally narrow; this is not an unrestricted terminal. Commands run on the host and require careful review. |
| Tool/plugin system | Tool contracts and registry; built-in read-only tools; first-party filesystem, Git, terminal/build, database, browser-verifier, Docker-runtime, and email/workspace plugins; execution records and approval surfaces. | Plugin features vary by action and external prerequisites. “Browser verifier” is not proof of a generally available browser-control product. |
| MCP | Register/toggle MCP servers; expose declared tools; read-only calls can use the tool bridge; higher-risk tools create approval proposals. | Server configuration/proposal state is held in the service instance; transports and real third-party servers require configuration and were not certified here. |
| Google Workspace | OAuth 2.0 PKCE login, token refresh, account status, Google Calendar, Gmail, Drive/Docs, Tasks, Maps/Places, automations, cross-service actions, and related memory/task integration. | Online-only and requires the user’s Google Cloud OAuth configuration; Maps also needs a key. This is a Google integration, not OMNIS cloud sync. |
| World awareness | Pulls selected public RSS feeds over HTTPS, deduplicates items, verifies source claims through the verification service, stores cited items/insights, and relates them to projects/missions. | Requires internet for fresh content; source coverage is a fixed list, not general web search. |
| Proactive behavior | Project activity/wakeup schedules, briefings, context snapshots, nudges, notifications, and ambient state updates. | The quality of suggestions depends on local state and models; notifications do not imply always-on voice listening. |
| Online model mode | Optional OpenAI-compatible BYOK provider with explicit per-request consent, prompt redaction preview, and outbound-attempt audit records. | Hybrid service is constructed in memory at startup; its settings/audit are not demonstrably persisted across restart. Redaction patterns are finite and cannot guarantee removal of all sensitive content. |
| Desktop presence | Electron window, tray, global shortcut, command bar, notifications, health polling, local backend launch attempt, JSON/stream forwarding. | Current package metadata does not include the backend sidecar resource expected by the Electron launcher. |

### AI behavior and model defaults

The default model role mapping in [app/config.py](./app/config.py) and [app/main.py](./app/main.py) includes:

| Role | Default |
|---|---|
| General conversation | `llama3:8b` |
| Coding | `qwen2.5-coder:7b` |
| Summaries | `mistral:7b` |
| Reasoning/planning | `llama3.1:8b` |
| Large coding/escalation | `qwen2.5-coder:14b` |
| Verification/reflection | `deepseek-r1:14b` |
| Embeddings | `mxbai-embed-large` |

The setup UI describes Lite/Standard/Plus tiers. System profile checks Ollama reachability and installed model names; it prints `ollama pull ...` commands when models are missing. It does not itself download models, display real download progress, resume interrupted downloads, or certify their behavior.

If Ollama/model availability is missing, some paths use explicit deterministic fallbacks or lexical memory retrieval. The generic inference fallback is a placeholder message, not equivalent to live model reasoning. “Offline” therefore means the local application can run and use local state; high-quality inference requires a running Ollama service and installed weights.

## 4. Desktop surfaces

The React router exposes these 19 product pages:

1. Dashboard / Presence
2. Chat
3. Workflow Center
4. Notifications
5. Mission Center
6. Projects
7. Memory
8. Approvals
9. Tasks / Plans
10. Monitor / Executions
11. Consciousness
12. Intelligence
13. Architecture
14. World Awareness
15. Google Suite
16. Growth
17. Repairs
18. Tools & Plugins
19. System Setup

The application organizes navigation under five product pillars (Presence, Intelligence, Control, Will, and Memory/Awareness). A `Ctrl+K` command bar is available in-app; Electron also registers a global `Ctrl+Shift+Space` shortcut by default. These are UI labels and code surfaces; they do not imply a human-like consciousness or unrestricted OS control.

## 5. Data and persistence

SQLite is the primary application store. The schema currently declares 65 tables covering:

- **Conversation and memory:** conversations, messages, attachments, attachment terms, memory suggestions, memories.
- **Identity and awareness:** identity registry, world-awareness items/insights, consciousness insights/patterns/learnings/preferences, reasoning and decision history.
- **Projects and code graph:** projects, project files/dependencies/symbols, dependency/semantic edges, inheritance.
- **Work execution:** tasks, plans/steps, execution runs/events, coding sessions/actions, runtime sessions/events, terminal executions/logs, changesets, durable jobs, repair history, autonomous workflows, workflow-stage velocity.
- **Agents and observability:** agent requests, model performance, agent telemetry, orchestration history, conversation routing log, tool audit.
- **Missions and knowledge graph:** missions, goals, milestones, mission/project/task links and events/recommendations, knowledge entities/edges/relationships.
- **Desktop/integrations:** proactive nudge state, project activity timestamps, wakeup schedules, Google config/items/automations/pending actions.
- **Notifications/plugins:** notifications, plugin definitions/execution logs/pending approvals.

The configured default database path is `data/omnis.db`. Local data files were present during inspection, including the main database, a pre-migration backup, and test databases. Their contents were not read or included in this report. Memory text/metadata is stored in SQLite; semantic vectors are not stored in a persistent vector database. There is no multi-device synchronization, cloud data layer, or data replication mechanism evidenced in the current source.

## 6. Security and control model (as implemented)

- API token authentication is available through the `X-OMNIS-Token` header. It is **disabled by default** (`require_authentication=False`) for development; production/staging settings reject startup unless authentication and a non-empty token are configured.
- The request model commonly accepts `user_id` (often defaulting to `desktop-user`). A supplied user ID is an application data partition key; it should not be mistaken for a verified external account identity.
- Tool reads are rooted to configured allowed paths. Project mutations resolve and constrain paths to the registered project root.
- Mutations capture diffs and file hashes, require an approved state before execution, use atomic writes, audit outcomes, and support rollback.
- Terminal execution uses `shell=False`, a fixed executable allowlist, project-root working-directory validation, filtered environment variables, timeouts, output bounds, approval, cancellation, and audit records.
- MCP tools have risk tiers; non-read-only tools require an approved proposal.
- Hybrid online model calls require online mode, a configured BYOK key, and explicit request consent; configured prompt patterns are redacted before the outbound request.
- CORS origins are configurable and default to local development origins.

These are source-level controls, not a completed security certification. Authentication defaults, local database protection, secret storage, plugin execution boundaries, and packaged process behavior should be assessed against the actual distribution threat model.

## 7. Explicitly absent, partial, or not proven

### Not present in the committed manifests/source reviewed

- Voice capture, speech recognition, or speech synthesis using Whisper/Coqui (or another voice stack).
- ChromaDB, a durable vector database, or an implemented Chroma adapter.
- LangChain or LangGraph-based orchestration.
- Smartwatch integration.
- Alpha OS or Health Portal integration.
- OMNIS account/device synchronization or cloud backup.
- Android client.
- Formal first-run owner registration and persistent onboarding-completion workflow.
- Automatic model downloads with progress, interruption recovery, and resume.
- A Workstation hardware tier.

### Present in limited form, not equivalent to the broad product claim

- “Consciousness” is software that summarizes stored context, insights, preferences, patterns, and reasoning records; it is not sentience.
- “World awareness” reads a fixed set of public feeds and stores verified/source-linked items; it is not unrestricted real-time internet knowledge.
- “Autonomous execution” is a bounded, persisted workflow with configured stages, approval, testing/verification and repair handling; it does not mean safe, reliable unattended operation.
- Hardware detection covers RAM, CPU count and detectable NVIDIA VRAM; not every hardware/OS property named in the original product vision.
- Backend code contains some Linux/macOS detection branches, but the Electron package targets Windows NSIS/portable builds. Cross-platform operation is not established by this repository snapshot.
- Google Calendar supports online calendar CRUD, but that is neither native offline calendar management nor cross-device synchronization.

## 8. Packaging and run/deployment shape

The Python project declares Python `>=3.11`; the desktop package requires Node `>=22.12.0`. Electron Builder is configured for Windows x64 NSIS and portable targets. The Electron main process first probes `http://127.0.0.1:8000/health`, then looks for `resources/backend/omnis-backend.exe`, and can fall back to a repository virtual environment during development.

In the current committed [desktop/package.json](./desktop/package.json), the packaging `files` list includes the renderer, Electron output and package metadata but does not declare `extraResources` for the backend. There is no committed `build:backend` script or `desktop/scripts/build-backend.ps1` on this branch. Thus an installer target is configured, but a self-contained installer containing the current backend has not been demonstrated from this source.

The FastAPI application reports version `0.1.0` in its constructor while the Python and desktop package manifests say `1.0.0`. The app currently runs as one local FastAPI service, one local SQLite database, and optional local Ollama plus optional internet integrations.

## 9. Latest available verification evidence

These are the last recorded results for the clean source baseline (`0ccac8839edbb293c42681d2f81f7c90ef6cea0c`), not a fresh run performed while writing this capabilities report:

| Validation | Recorded result |
|---|---|
| Backend on Python 3.14.3 | 419 passed, 7 failed, 1 warning |
| Python 3.11 backend test collection | Import-time `TypeError` evaluating `list[Goal]` in `app/missions/service.py` |
| Python 3.11 compileall | `SyntaxError` in `app/plugins/core_plugins.py` due to backslash in an f-string expression |
| Frontend Vitest | 59 passed |
| Full Playwright | 66 passed, 8 failed, 4 skipped |
| Ruff | 215 reported issues |
| Renderer/Electron TypeScript build | Passed; Vite built 498 modules and reported a 609.54 kB JS chunk-size warning |
| Backend executable / installer built from this source | No |

The prior clean-source release evidence and failure names are retained in [RELEASE_BASELINE.md](./RELEASE_BASELINE.md). Earlier higher pass counts from a dirty worktree are not merged into these results.

## 10. Present files and generated local outputs

### Tracked documentation and reports at repository root

- [README.md](./README.md) — product overview, setup, capabilities and API examples.
- [AUTONOMOUS_WORKFLOW_ACCEPTANCE_REPORT.md](./AUTONOMOUS_WORKFLOW_ACCEPTANCE_REPORT.md) — autonomous workflow acceptance evidence.
- [ELECTRON_STARTUP_ROOT_CAUSE.md](./ELECTRON_STARTUP_ROOT_CAUSE.md) — earlier Electron/backend startup analysis.
- [PACKAGED_BACKEND_VALIDATION.md](./PACKAGED_BACKEND_VALIDATION.md) — earlier standalone packaged-backend validation.
- [STARTUP_CERTIFICATION.md](./STARTUP_CERTIFICATION.md) — startup certification evidence.
- [OMNIS_FAILURE_LOG.md](./OMNIS_FAILURE_LOG.md) — accumulated failure log.
- [runtime-validation-report.md](./runtime-validation-report.md) — runtime-validation report.
- [RELEASE_BASELINE.md](./RELEASE_BASELINE.md) — release-only baseline, not this capabilities report.

The `reports/benchmarks/` directory contains eight historical model benchmark artifacts (JSON/Markdown pairs): two `llama3.1:8b` runs, one `mistral:7b` run, and one `qwen2.5-coder:7b` run. They are historical results, not current live-model certification.

### Generated build/test/diagnostic data found locally

| Local path | Observed state | Interpretation |
|---|---|---|
| `desktop/dist/` | 3 files: HTML, CSS, renderer JS | Local renderer build output; hashes are in the release baseline |
| `desktop/dist-electron/` | 2 files: `main.js`, `preload.js` | Local Electron TypeScript build output |
| `desktop/test-results/` | 11 files | Ignored Playwright output from a failed full run |
| `desktop/release/` | 504 files | Older installers/unpacked outputs; not proven from this source |
| `desktop/backend-dist/` | 24 files | Older backend bundle; not proven from this source |
| `data/` | SQLite database, backup and test databases | Local application/test state; contents intentionally excluded |
| Root diagnostics | `.coverage`, coverage summaries, Pyright reports/config, backend/world-awareness logs | Local generated diagnostics and logs |
| Root caches/build metadata | `.pytest_cache`, `.ruff_cache`, `build/`, `omnis.egg-info`, `.venv` | Local test/build/environment outputs |
| `projects/` | Project workspace directory | May contain generated or user project files; contents not inventoried |
| `.env` | Present | Local configuration file; secret values intentionally not read or reproduced |

The older v1.0.0 NSIS/portable installers and backend executable documented in [RELEASE_BASELINE.md](./RELEASE_BASELINE.md) are not to be presented as certified current-source artifacts.

## 11. What the current branch has changed recently

The source baseline tested for this snapshot is `0ccac883` (“Certify packaged Electron startup”). The subsequent commits are documentation-only:

- `0452649` — `docs(release): record OMNIS RC1 baseline`
- `9cdba9a` — `docs(release): expand OMNIS RC1 status report`

No application-code changes were made while preparing this current-state report. The codebase nevertheless contains the broader capabilities listed above from earlier commits. The prior source worktree and generated backend bundle remain in two named Git stashes (`pre-RC1 worktree snapshot 2026-12-05` and `pre-RC1 generated backend output snapshot`); they are not applied to the current branch.

## 12. Bottom line

OMNIS currently has a substantial local desktop assistant/developer-automation codebase: persistent project/conversation/workflow state, local-model integration, project indexing, memory, multi-agent reasoning paths, approval-gated coding/terminal actions, integrations, and an Electron UI. It is not yet a complete “Jarvis”-style personal intelligence OS: voice, smartwatch/mobile, cloud sync, ChromaDB/LangGraph, durable semantic vectors, owner onboarding, automated model installation, and source-proven backend packaging are absent or unproven.

The project’s most accurate status is: **broad prototype with many implemented subsystems; not currently stable or certified for general release**. The report separates source capability from verified behavior so planned or partially wired features are not mistaken for proven product behavior.
