# Phase 8 — Code Quality & Technical Debt Audit

## Automated AST & Static Analysis Findings

### 1. Oversized Modules (> 1,400 lines)
| File | Lines | Primary Responsibility | Recommended Modularization |
| :--- | ---: | :--- | :--- |
| `app/infrastructure/sqlite.py` | 5,455 | Schema DDL + all domain repositories | Split into `sqlite_schema.py`, `sqlite_workflows.py`, `sqlite_memory.py`, `sqlite_missions.py`, `sqlite_projects.py` |
| `app/api/routes.py` | 3,065 | Monolithic FastAPI route definitions | Split into domain `APIRouter` modules (`workflows.py`, `projects.py`, `chat.py`, `missions.py`, `intelligence.py`) |
| `app/integrations/google_suite.py` | 1,985 | OAuth + Gmail/Drive/Docs/Calendar/Maps | Split per Google service under `app/integrations/google/` |
| `app/cognition/conversation_brain.py` | 1,908 | Context ranking, state model & response synthesis | Extract `context_ranker.py` and `state_model.py` |
| `app/cognition/autonomous_engine.py` | 1,712 | 6-stage loop, validation runner & OS ledger sync | Extract `validation_runner.py` and `ledger_sync.py` |
| `app/integration/services.py` | 1,722 | Unified chat/action/question pipeline | Extract `question_answering.py` and `action_pipeline.py` |
| `app/cognition/project_synthesis.py` | 1,485 | Model capability probe, 8-stage synthesis & repair | Extract `model_capabilities.py` and `surgical_repair.py` |
| `app/plugins/core_plugins.py` | 1,416 | Built-in OS plugins (FS, DB, Browser, Docker, Git) | Split into one module per plugin under `app/plugins/builtin/` |

### 2. Longest Functions (>= 250 lines)
- `app/infrastructure/sqlite.py:60` — `initialize()` (730 lines: schema migrations)
- `app/integration/services.py:884` — `process()` (626 lines)
- `app/cognition/offline_scaffolds.py:143` — `_render_domain_html_and_js()` (612 lines)
- `app/cognition/autonomous_engine.py:831` — `_run_loop()` (548 lines)
- `app/main.py:188` — `lifespan()` (388 lines: dependency wiring)
- `app/plugins/core_plugins.py:774` — `_build_browser_plugin()` (385 lines)
- `app/integration/services.py:325` — `_answer_question()` (385 lines)
- `app/cognition/conversation_brain.py:1317` — `synthesize_os_response()` (382 lines)
- `app/integrations/google_suite.py:1543` — `execute_natural_command()` (290 lines)
- `app/cognition/conversation_brain.py:1005` — `gather_ranked_context()` (258 lines)

### 3. Prioritized Post-RC2 Refactoring Roadmap
1. **P1 (Highest ROI):** Split `app/api/routes.py` into focused FastAPI `APIRouter` files (zero behavior change, huge readability win).
2. **P2:** Split `app/infrastructure/sqlite.py` into schema migrations + repository mixins sharing one connection/lock manager.
3. **P3:** Split `app/cognition/offline_scaffolds.py` per-domain renderers into `app/cognition/scaffolds/<domain>.py`.
4. **P4:** Extract `app/cognition/model_capabilities.py` from `project_synthesis.py` so onboarding, routing, and synthesis share one tiny capability module.
