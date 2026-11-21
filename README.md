# OMNIS Phase 1

Phase 1 is an offline-first, single-user foundation. Phase 2 adds long-term, short-term, conversation, and project memory with SQLite as the system of record, an in-process semantic embedding adapter, provenance, confidence, importance, recency-aware ranking, and CRUD/search APIs. Phase 3 adds only read-only file, folder, project, Git status, and repository structure tools. Voice, indexing, cloud synchronization, smartwatch, Alpha OS, Health Portal, editing, deletion, terminal execution, and browser automation remain excluded.

## Setup

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
Copy-Item .env.example .env
```

Install and start Ollama separately, then pull the configured models:

```powershell
ollama pull llama3:8b
ollama pull qwen2.5-coder:7b
ollama pull mistral:7b
```

Run:

```powershell
uvicorn app.main:app --reload
```

Test:

```powershell
python -m pytest
```

Run the isolated Autonomous Workflow Acceptance Suite:

```powershell
python scripts/run_autonomous_workflow_acceptance.py
```

The suite exercises portfolio, todo, blog, dashboard, REST API, repository analysis,
mission creation, and world-awareness queries using a temporary SQLite database and
temporary project roots. It writes `AUTONOMOUS_WORKFLOW_ACCEPTANCE_REPORT.md`; failed
acceptance stages are added to `OMNIS_FAILURE_LOG.md` with stable IDs. Generated fixture
code is executed only in the isolated test workspace and only after the suite approves
each proposed action. The suite does not claim live Ollama, external feed, desktop-browser,
or native accessibility validation.

## Read-only tools

The tool API exposes contracts and execution through:

- `GET /tools`
- `POST /tools/{tool_name}/execute`
- `GET /tools/audit?user_id=...`

Configure semicolon-separated allowed filesystem roots with `OMNIS_TOOL_ALLOWED_ROOTS`. Every execution is authorized, bounded to those roots, and audited in SQLite. Phase 3 registers only:

- `file.discovery`
- `file.read`
- `folder.discovery`
- `project.discovery`
- `git.status`
- `repository.structure`

## Project Awareness

Phase 4 registers projects, detects repository roots and technology markers, maps files and folders, analyzes supported dependency manifests, tracks the active project, generates summaries, and stores project-scoped architecture notes and decisions through the existing memory system.

Project APIs:

- `POST /projects`
- `GET /projects?user_id=...`
- `DELETE /projects/{project_id}?user_id=...`
- `POST /projects/{project_id}/active?user_id=...`
- `POST /projects/{project_id}/analyze?user_id=...`
- `POST /projects/{project_id}/summary?user_id=...`
- `POST /projects/{project_id}/notes`
- `POST /projects/{project_id}/context`

Supported dependency manifests include `package.json`, `package-lock.json`, `pyproject.toml`, `requirements.txt`, and `poetry.lock`. Project operations are metadata/read analysis only; no file editing, deletion, terminal execution, browser automation, synchronization, or external integrations are included.

## Phase 5 safe writes

Phase 5 adds project-root-restricted file mutations. Every mutation first creates a persisted `PENDING` ChangeSet containing the old content, new content, unified diff, baseline hash, and write risk classification. The file is not changed until the ChangeSet is explicitly approved and executed.

Mutation APIs:

- `POST /mutations/file/create`
- `POST /mutations/folder/create`
- `POST /mutations/file/edit`
- `POST /mutations/file/append`
- `POST /mutations/file/replace-text`
- `POST /mutations/file/update-structured`
- `GET /mutations/{changeset_id}`
- `POST /mutations/{changeset_id}/approve`
- `POST /mutations/{changeset_id}/reject`
- `POST /mutations/{changeset_id}/execute`
- `POST /mutations/{changeset_id}/rollback`
- `GET /mutations/project/{project_id}/versions`

Writes are limited to registered project roots, use atomic replacement for file content, reject stale previews when the baseline hash changes, and record audit events in SQLite. Rollback is only a compensating action for an executed ChangeSet; there is no general-purpose delete operation. Terminal execution, browser automation, registry editing, system configuration changes, voice, cloud synchronization, smartwatch, Alpha OS, and Health Portal integrations remain excluded.

## Phase 6 controlled terminal execution

Phase 6 adds approved development-command execution for registered projects only. Commands are structured argv lists, never shell strings. The service uses `shell=False`, an executable allowlist (`python`, `pip`, `uv`, `npm`, `npx`, `git`, `pytest`, `ruff`, and `mypy`), filtered environment variables, project-root working-directory restrictions, bounded timeouts, captured stdout/stderr, persisted process logs, and SQLite execution history.

Terminal APIs:

- `POST /terminal/preview`
- `GET /terminal/{execution_id}`
- `POST /terminal/{execution_id}/approve`
- `POST /terminal/{execution_id}/reject`
- `POST /terminal/{execution_id}/execute`
- `POST /terminal/{execution_id}/cancel`
- `GET /terminal/{execution_id}/logs`
- `GET /terminal/history?project_id=...&user_id=...`

Execution states are `PENDING`, `APPROVED`, `RUNNING`, `COMPLETED`, `FAILED`, and `CANCELLED`. Inline Python (`python -c`), shell operators, PowerShell, administrator privileges, registry editing, Windows configuration changes, and unrestricted shell access are rejected.

## Phase 7 planning and task orchestration

Phase 7 adds persisted, resumable plans with deterministic goal decomposition, dependency validation, approval checkpoints, checkpoint persistence, failure states, replanning metadata, and execution summaries. Plans do not bypass the safety boundaries of earlier phases: terminal and file mutation steps must reference already-created and approved Phase 5/6 operations. Generic planning steps are checkpoint actions and do not execute arbitrary commands or file writes.

Planning APIs:

- `POST /plans`
- `GET /plans?project_id=...&user_id=...`
- `GET /plans/{plan_id}?user_id=...`
- `GET /plans/{plan_id}/review?user_id=...`
- `POST /plans/{plan_id}/submit`
- `POST /plans/{plan_id}/approve`
- `POST /plans/{plan_id}/execute`
- `POST /plans/{plan_id}/checkpoint`
- `POST /plans/{plan_id}/replan`

Plan states are `DRAFT`, `PLANNED`, `AWAITING_APPROVAL`, `APPROVED`, `RUNNING`, `FAILED`, `REPLANNING`, and `COMPLETED`. Plans, steps, dependencies, execution results, failures, and checkpoints are stored in SQLite and isolated by user and project.

## Phase 8 autonomous execution

Phase 8 adds bounded autonomous execution after a plan reaches `APPROVED`. Execution runs are persisted separately from plans, emit audit events for start, step transitions, recovery, replanning, and completion, and resume from persisted plan step state/checkpoints. A failed step is retried up to the configured attempt limit; exhausted retries enter `REPLANNING` and require the existing human approval gate before resuming.

Autonomous execution APIs:

- `POST /plans/{plan_id}/autonomous-execution`
- `GET /executions/{run_id}?user_id=...`
- `POST /executions/{run_id}/resume`
- `GET /executions/{run_id}/events?user_id=...`

The engine delegates terminal and mutation actions to the existing approved Phase 5/6 services. It does not add shell access, browser automation, cloud synchronization, device integrations, or direct file mutation.

## Phase 9 autonomous coding agent

Phase 9 adds an approval-gated coding workflow that composes project awareness, memory, planning, safe writes, and controlled terminal execution. `CodeAnalyzer` produces project and memory context, while `FeatureBuilder`, `RefactorEngine`, and `BugFixEngine` create existing Phase 5 ChangeSets. `VerificationEngine` creates existing Phase 6 terminal previews for tests, builds, linting, and dependency commands.

Coding workflow APIs:

- `POST /coding/sessions`
- `GET /coding/sessions/{session_id}?user_id=...`
- `POST /coding/sessions/{session_id}/analyze`
- `POST /coding/sessions/{session_id}/plan`
- `POST /coding/sessions/{session_id}/submit`
- `POST /coding/sessions/{session_id}/approve`
- `POST /coding/sessions/{session_id}/file-change`
- `POST /coding/sessions/{session_id}/edit`
- `POST /coding/sessions/{session_id}/refactor`
- `POST /coding/sessions/{session_id}/verification`
- `GET /coding/sessions/{session_id}/actions?user_id=...`
- `POST /coding/actions/{action_id}/approve`
- `POST /coding/sessions/{session_id}/execute`
- `POST /coding/sessions/{session_id}/rollback`

The coding session cannot execute until its plan is approved and every proposed file change and verification command is individually approved. File operations retain ChangeSet previews, baseline hashes, audit records, and rollback support. Terminal operations retain structured argv validation, project-root restrictions, allowlists, timeout protection, approval, and execution history. No browser, voice, cloud, smartwatch, Alpha OS, or Health Portal integrations are included.

## OMNIS integration phase

The integration layer exposes one `OmnisAgent` facade over the completed systems. `RequestPipeline` classifies requests, assembles project memory/context, selects only registered read-only tools for tool requests, and routes plans or coding work into the existing approval-gated planning and runtime services. `AgentCoordinator` persists each request in SQLite, and `ResponseGenerator` provides the stable response contract.

Unified agent APIs:

- `POST /agent/requests`
- `GET /agent/requests/{request_id}?user_id=...`

Supported intents include questions, project analysis, plan creation, coding changes, approved-command workflows, read-only tool requests, and continuing a previous runtime using `runtime_id`. File writes and terminal commands are never executed directly by this layer: they remain behind the existing previews, approvals, project-root restrictions, audit logging, and rollback mechanisms. Voice, browser automation, cloud synchronization, and smartwatch integrations remain excluded.

## Phase 11 agent experience layer

The experience layer provides a usable conversational interface over `OmnisAgent`. `OmnisCLI` supports one-shot and interactive commands, `ConversationManager` persists user/assistant turns and conversation memories, `ContextWindowManager` bounds recent context, and `RuntimeSessionController` plus `InteractiveApprovalConsole` expose explicit runtime and coding approvals.

Experience APIs:

- `POST /experience/requests`
- `POST /experience/stream` (newline-delimited JSON events)
- `POST /experience/runtime/{runtime_id}/approve`
- `POST /experience/coding-actions/{action_id}/approve`

The CLI can be invoked through `app.experience.cli:run_cli` by an application entry point. Experience commands continue to use the integration classifier and existing runtime, planning, tool, safe-write, terminal, authorization, audit, and rollback services. No voice, browser, smartwatch, or cloud features are included.

## Phase 10 OMNIS Runtime

Phase 10 adds the continuously operable runtime supervisor. `OmnisRuntime` persists long-running goal sessions, `AgentLoop` advances one bounded tick at a time, `GoalManager` prepares the Phase 9 coding workflow, `ContextManager` combines project analysis with project memory, and `ExecutionSupervisor` runs and verifies approved work. `AutoRepairEngine` records bounded repair attempts and stops at the configured limit; repair remains approval-gated and never performs hidden writes or commands.

Runtime APIs:

- `POST /runtime`
- `POST /runtime/{runtime_id}/prepare`
- `POST /runtime/{runtime_id}/approve`
- `POST /runtime/{runtime_id}/execute`
- `POST /runtime/{runtime_id}/tick`
- `GET /runtime/{runtime_id}?user_id=...`
- `GET /runtime/{runtime_id}/events?user_id=...`

Runtime states are `CREATED`, `ANALYZING`, `AWAITING_APPROVAL`, `RUNNING`, `VERIFYING`, `REPAIR_REQUIRED`, `COMPLETED`, `FAILED`, and `STOPPED`. Completed goals are stored as project memory. Voice, browser automation, smartwatch support, and cloud synchronization remain excluded.

## Multi-model intelligence

The intelligence layer routes inference by task while keeping Ollama behind the
existing model-provider boundary:

- General conversation, memory classification, and execution summaries use Mistral.
- Coding, repository analysis, tool generation, and refactoring use Qwen2.5-Coder.
- Architecture, planning, and verification use Llama 3.

`InferenceManager` applies context limits, records confidence/latency/estimated
cost/fallback telemetry in SQLite, and can compare a primary response with a
fallback model in debate mode. Model decisions and outcomes are logged.

Intelligence APIs:

- `GET /intelligence/route?intent=...`
- `GET /intelligence/health`
- `GET /intelligence/performance?limit=...`
- `POST /intelligence/infer` with optional `task`, `intent`, and `debate`

## Collaborative multi-agent layer

The collaborative layer adds bounded specialist collaboration without spawning
uncontrolled agents. `AgentOrchestrator` deterministically selects specialists:
`ArchitectAgent`, `CodingAgent`, `ReviewAgent`, `PlannerAgent`, and `MemoryAgent`.
Each specialist uses the existing `InferenceManager`; agents cannot bypass
authorization, safe writes, terminal approval, or project-root restrictions.

The orchestrator records confidence, latency, selected agents, disagreements,
opinions, and consensus responses in SQLite. Multi-agent collaboration is used
for complex questions and runtime summaries, while execution remains delegated
to the existing approved services.

Collaborative APIs:

- `POST /agents/collaborate`
- `GET /agents/telemetry?limit=...`

## Repository intelligence

Project registration now indexes repository files, detected languages and
frameworks, package dependencies, symbols, routes, exports, and resolvable
internal import edges. SQLite remains the source of truth in
`project_files`, `project_dependencies`, `project_symbols`, and
`project_dependency_edges`. Index summaries and architecture relationships are
also stored as project-scoped memory for later context retrieval.

Repository APIs:

- `GET /projects/{id}/summary?user_id=...`
- `GET /projects/{id}/architecture?user_id=...`
- `GET /projects/{id}/symbols?user_id=...`

## Context intelligence

`ContextEngine` assembles a bounded context slice for each model request. It
ranks indexed files, symbols, project memories, terminal executions, pending
tasks, recent file modifications, and conversation data by lexical relevance,
with confidence/importance boosts for memories and failure boosts for failed
executions. Dependency neighbors of selected files are included without
loading the repository.

The resulting context is used by the integration pipeline rather than the
entire repository. For diagnostics, the selected context is available through
`GET /projects/{id}/context?user_id=...&query=...`.

## Evidence-grounded intelligence

Question responses now include an evidence report with selected files, symbols,
memories, executions, `evidence_count`, and `sources_used`. A deterministic
reflection pass records assumptions, missing evidence, and hallucination risk.
Repository questions are classified into authentication, usage, test, and
impact lookups using indexed symbols and dependency edges. Successful and failed
plans and coding/execution workflows are stored as historical project memory
for later retrieval.

Every coordinated answer also contains a persisted explainability graph under
`response.data.explainability`. It links the conclusion to files, symbols,
routes, tests, memories, executions, reflection findings, and verification
results when those sources are available. Retrieve a historical trace with:

- `GET /agent/requests/{request_id}/explainability`

The desktop chat renders this trace behind `Why this conclusion?` rather than
exposing raw response JSON.

## Consciousness awareness

The Consciousness Engine now derives weekly and monthly learnings, success and
failure patterns, personal preferences, knowledge relationships, decision
history, and mission timelines. `GET /consciousness/awareness` returns a
visualization-ready knowledge graph and learning, decision, and mission
timelines for the desktop awareness surface.

## Verified coding workflows

`VerifiedCodingWorkflow` coordinates coding changes through explicit phases:

```text
Request → Context → Plan → Patch → Preview → Approval → Apply
→ Format → Type Check → Build → Tests → Verification
```

Existing changesets provide multi-file-safe previews, baseline hashes,
approval gates, atomic writes, and rollback generation. Quality gates are
created from the detected project language and package manager through
`POST /coding/sessions/{id}/quality-gates`; each generated command remains an
approved terminal action. `POST /coding/sessions/{id}/verified-execute` applies
approved changes and gates, returns structured failure details, and attempts
rollback if a gate fails.

Chat requests such as `Analyze project Portfolio` use the action dispatcher and
return persisted analysis results rather than model-generated claims.

## Self-repair framework

`SelfRepairEngine` classifies failed development executions (dependency, type
check, lint, test, build, timeout, or unknown), ranks bounded repair
suggestions using evidence and prior repair history, and records confidence and
outcome in SQLite. The repair lifecycle is deliberately approval-safe:
`POST /projects/{id}/repairs/analyze` diagnoses a failure and
`POST /projects/{id}/repairs/run` creates an `AWAITING_APPROVAL` proposal; it
does not silently edit files or execute commands. Repair history and success
rates are available through `GET /projects/{id}/repairs` and individual records
through `GET /repairs/{id}`. Verified coding records failed workflows and
successful verified runs for future learning, with retry requests capped at
three attempts.

## OMNIS Desktop Client

The primary user interface is the Electron + React + TypeScript desktop client in
[`desktop/`](./desktop/). It is a thin client over the existing FastAPI APIs and does not
reimplement backend orchestration or safety policy.

Desktop capabilities include chat, project awareness, memory search, plan/task queue,
execution monitoring, human approvals, and an agent status dashboard.

## Mission Engine

The Mission Engine gives OMNIS persisted purpose. A mission contains goals,
milestones, linked projects, linked tasks, decisions, and outcomes. Mission
progress is calculated from persisted goal and task records; bottlenecks and
next actions are stored as mission recommendations rather than invented by the
desktop UI.

Mission APIs include:

- `GET /missions`
- `POST /missions`
- `GET /missions/{id}`
- `PATCH /missions/{id}`
- `GET /missions/{id}/progress`
- `GET /missions/{id}/next-action`
- `POST /missions/{id}/goals`
- `POST /missions/{id}/links`

## Consciousness Engine

The Consciousness Engine turns persisted activity into inspectable awareness.
It derives insights, repeated failure and success patterns, weekly learning
summaries, user preferences, reasoning records, and knowledge relationships
from memories, repairs, projects, and grounded agent responses. The desktop
Consciousness surface reads these records rather than displaying invented
metrics.

Consciousness APIs include:

- `GET /consciousness/summary`
- `GET /consciousness/insights`
- `GET /consciousness/patterns`
- `GET /consciousness/learnings`
- `GET /consciousness/reasoning`

## Intelligence telemetry

The Intelligence Center reads persisted telemetry rather than displaying
assumed health or confidence values. `/intelligence/metrics` aggregates
evidence coverage and counts from agent responses, reflection quality from
reflection records, verification outcomes from terminal executions, routing
and fallback usage from model performance, repair success from repair history,
and observed model latency. Detailed views are available through:

- `GET /intelligence/evidence`
- `GET /intelligence/reflection`
- `GET /intelligence/models`
- `GET /intelligence/verification`

When no observations exist, metric values are returned as `null` and the
desktop renders `No data`; it never substitutes placeholder percentages.

## Visual repository intelligence

The Architecture Map provides an interactive visual surface for persisted
repository intelligence. It supports Architecture, Dependencies, Routes,
Services, Database, and Tests views, with node inspection and focused queries
such as `What uses AuthService?` and `What breaks if UserRepository changes?`.

- `GET /projects/{project_id}/graph?view=architecture`
- `GET /projects/{project_id}/graph?view=dependency`
- `GET /projects/{project_id}/graph?view=route`
- `GET /projects/{project_id}/graph?view=service`
- `GET /projects/{project_id}/graph?view=database`
- `GET /projects/{project_id}/graph?view=test`

The desktop renders this data as an interactive map and inspector rather than
displaying raw JSON.

## Semantic repository intelligence

Repository indexing now persists semantic edges for symbol references, calls,
inheritance, and test or runtime impact candidates in addition to files and
imports. The graph response includes `impact.target_symbols`, `used_by`,
`tests`, and `runtime_paths` for focused questions such as what uses a service
or what may break when a repository changes.

The analyzer caches parsed file results by content hash, so unchanged files
reuse their previous semantic extraction during subsequent indexing. The
parser boundary exposes optional Tree-sitter and Language Server Protocol
capability detection while retaining a deterministic Python AST fallback for
offline operation.

## Reliability and local security hardening

The backend now exposes `/events/stream` as an SSE event feed. The desktop
subscribes to this feed and refreshes state after persisted action events, with
polling retained as a fallback when the runtime or test environment does not
provide `EventSource`.

Background repository indexing uses the SQLite-backed durable job queue in
`app/jobs/`. Jobs support idempotency keys, bounded retries, cancellation,
recovery of interrupted work after restart, and status inspection through
`GET /jobs/{id}` and `POST /jobs/{id}/cancel`.

The application marks interrupted terminal and plan executions as failed during
startup instead of leaving them falsely running. Optional API authentication is
available with `OMNIS_REQUIRE_AUTHENTICATION=true` and
`OMNIS_API_TOKEN=<local-secret>`; authenticated requests send the
`X-OMNIS-Token` header. Terminal commands remain non-shell, allowlisted,
project-root constrained, approval-gated, and output-bounded.

Repository file records include SHA-256 content hashes, allowing future
incremental index and watch implementations to identify changed files without
changing the SQLite system-of-record boundary.

Run the backend first, then from `desktop/`:

```powershell
npm install
$env:OMNIS_API_URL="http://127.0.0.1:8000"
npm run dev
```

Use `npm test` for client tests and `npm run build` for the renderer and Electron
production build. Electron exposes the API through a context-isolated preload bridge;
the renderer has no Node.js access.
