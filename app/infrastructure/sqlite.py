import json
import sqlite3
from datetime import UTC, datetime, timedelta
from functools import wraps
from pathlib import Path
from threading import RLock
from types import FunctionType
from typing import cast
from uuid import uuid4

from app.coding.models import (
    CodingAction,
    CodingActionKind,
    CodingActionState,
    CodingSession,
    CodingSessionState,
)
from app.execution.models import ExecutionAuditEvent, ExecutionRun, RunState
from app.infrastructure.db_migrations import (
    apply_migrations,
    backup_database,
    check_database_integrity,
    configure_sqlite_connection,
    get_schema_version,
    quarantine_corrupt_database,
    restore_database,
)
from app.integration.models import AgentRequest, Intent
from app.jobs.models import DurableJob, JobState
from app.memory.models import Memory
from app.missions.models import Goal, Milestone, Mission
from app.mutations.models import ApprovalState, ChangeSet
from app.planning.models import Plan, PlanState, PlanStep, StepState
from app.projects.models import (
    Project,
    ProjectDependency,
    ProjectDependencyEdge,
    ProjectFile,
    ProjectSymbol,
)
from app.repair.models import ErrorCategory, RepairRecord
from app.runtime.models import RuntimeEvent, RuntimeSession, RuntimeState
from app.security.token_vault import decrypt_secret, encrypt_secret, encryption_backend_label
from app.terminal.models import ExecutionState, TerminalExecution


def _serialize_database_access(database_type):
    for name, method in tuple(vars(database_type).items()):
        if not isinstance(method, FunctionType) or name == "__init__":
            continue

        @wraps(method)
        def serialized(self, *args, __method=method, **kwargs):
            with self._lock:
                return __method(self, *args, **kwargs)

        setattr(database_type, name, serialized)
    return database_type


@_serialize_database_access
class SQLiteDatabase:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.last_recovery_backup: Path | None = None
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._google_config_cache: dict[str, dict] = {}
        self._google_items_cache: dict[tuple[str, str | None], list[dict]] = {}
        self._connection = self._open_verified_connection()

    def _open_verified_connection(self) -> sqlite3.Connection:
        try:
            conn = sqlite3.connect(self.path, check_same_thread=False, timeout=15.0)
            conn.row_factory = sqlite3.Row
            configure_sqlite_connection(conn, self.path)
            ok, _detail = check_database_integrity(conn)
            if ok:
                return conn
            conn.close()
        except sqlite3.DatabaseError:
            pass

        if str(self.path) != ":memory:" and self.path.exists():
            self.last_recovery_backup = quarantine_corrupt_database(self.path)
        conn = sqlite3.connect(self.path, check_same_thread=False, timeout=15.0)
        conn.row_factory = sqlite3.Row
        configure_sqlite_connection(conn, self.path)
        return conn

    def initialize(self) -> None:
        if self._connection is None:
            self._connection = self._open_verified_connection()
        with self._connection:
            self._connection.executescript(
                """
                PRAGMA foreign_keys = ON;
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT NOT NULL DEFAULT 'New chat',
                    archived INTEGER NOT NULL DEFAULT 0, pinned INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS conversation_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL,
                    user_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(conversation_id) REFERENCES conversations(id)
                );
                CREATE TABLE IF NOT EXISTS conversation_attachments (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, project_id TEXT,
                    conversation_id TEXT NOT NULL, message_id INTEGER NOT NULL,
                    name TEXT NOT NULL, kind TEXT NOT NULL, content_type TEXT,
                    extracted_text TEXT NOT NULL DEFAULT '', image_base64 TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_conversation_attachments_user
                    ON conversation_attachments(user_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_conversation_attachments_message
                    ON conversation_attachments(conversation_id, message_id);
                CREATE TABLE IF NOT EXISTS attachment_terms (
                    user_id TEXT NOT NULL, attachment_id TEXT NOT NULL, term TEXT NOT NULL,
                    PRIMARY KEY(user_id, attachment_id, term),
                    FOREIGN KEY(attachment_id) REFERENCES conversation_attachments(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_attachment_terms_lookup
                    ON attachment_terms(user_id, term, attachment_id);
                CREATE TABLE IF NOT EXISTS memory_suggestions (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, conversation_id TEXT NOT NULL,
                    category TEXT NOT NULL, content TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(user_id, content)
                );
                CREATE INDEX IF NOT EXISTS idx_memory_suggestions_review
                    ON memory_suggestions(user_id, status, created_at DESC);
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT NOT NULL,
                    status TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, project_id TEXT,
                    conversation_id TEXT, memory_type TEXT NOT NULL, content TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'unknown', memory_timestamp TEXT NOT NULL,
                    confidence REAL NOT NULL DEFAULT 0.5, importance REAL NOT NULL DEFAULT 0.5,
                    scope TEXT NOT NULL DEFAULT 'user', provenance TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS identity_registry (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    project_name TEXT NOT NULL,
                    creator TEXT NOT NULL,
                    project_origin TEXT NOT NULL,
                    project_meaning TEXT NOT NULL,
                    project_vision TEXT NOT NULL,
                    project_mission TEXT NOT NULL,
                    verified INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS world_awareness_items (
                    id TEXT NOT NULL, user_id TEXT NOT NULL, topic TEXT NOT NULL,
                    source TEXT NOT NULL, link TEXT NOT NULL, timestamp TEXT NOT NULL,
                    title TEXT NOT NULL, summary TEXT NOT NULL, confidence REAL NOT NULL,
                    verification TEXT NOT NULL, relevance REAL NOT NULL DEFAULT 0,
                    verification_status TEXT NOT NULL DEFAULT 'source_reported',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(user_id, id), UNIQUE(user_id, link)
                );
                CREATE INDEX IF NOT EXISTS idx_world_awareness_items
                    ON world_awareness_items(user_id, topic, timestamp);
                CREATE TABLE IF NOT EXISTS world_awareness_insights (
                    id TEXT NOT NULL, user_id TEXT NOT NULL, event_id TEXT NOT NULL,
                    topic TEXT NOT NULL, title TEXT NOT NULL, summary TEXT NOT NULL,
                    source TEXT NOT NULL, link TEXT NOT NULL, timestamp TEXT NOT NULL,
                    confidence REAL NOT NULL, verification_status TEXT NOT NULL,
                    relevance REAL NOT NULL, affected_missions TEXT NOT NULL,
                    affected_projects TEXT NOT NULL, insight TEXT NOT NULL,
                    recommendation TEXT NOT NULL, recommendation_reason TEXT NOT NULL,
                    impact REAL NOT NULL DEFAULT 0, priority REAL NOT NULL DEFAULT 0,
                    risk_assessment TEXT NOT NULL DEFAULT '',
                    opportunity_assessment TEXT NOT NULL DEFAULT '',
                    personal_relevance TEXT NOT NULL DEFAULT '',
                    affected_goals TEXT NOT NULL DEFAULT '[]',
                    affected_repositories TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(user_id, id)
                );
                CREATE INDEX IF NOT EXISTS idx_world_awareness_insights
                    ON world_awareness_insights(user_id, relevance, timestamp);
                CREATE TABLE IF NOT EXISTS tool_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, tool_name TEXT NOT NULL,
                    action TEXT NOT NULL, success INTEGER NOT NULL DEFAULT 1,
                    error TEXT, input_summary TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, name TEXT NOT NULL,
                    root_path TEXT NOT NULL, repository_root TEXT NOT NULL,
                    languages TEXT NOT NULL, frameworks TEXT NOT NULL,
                    package_managers TEXT NOT NULL, is_git_repository INTEGER NOT NULL,
                    summary TEXT, is_active INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_projects_user_root
                    ON projects(user_id, root_path);
                CREATE TABLE IF NOT EXISTS project_files (
                    project_id TEXT NOT NULL, path TEXT NOT NULL, kind TEXT NOT NULL,
                    language TEXT, is_entry_point INTEGER NOT NULL,
                    is_configuration INTEGER NOT NULL, content_hash TEXT,
                    PRIMARY KEY(project_id, path),
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS project_dependencies (
                    project_id TEXT NOT NULL, name TEXT NOT NULL, version TEXT,
                    source_file TEXT NOT NULL, dependency_type TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS project_symbols (
                    project_id TEXT NOT NULL, file_path TEXT NOT NULL, name TEXT NOT NULL,
                    kind TEXT NOT NULL, line INTEGER NOT NULL, signature TEXT,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_project_symbols
                    ON project_symbols(project_id, kind, name);
                CREATE TABLE IF NOT EXISTS project_dependency_edges (
                    project_id TEXT NOT NULL, source_path TEXT NOT NULL,
                    target_path TEXT NOT NULL, import_name TEXT,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_project_dependency_edges
                    ON project_dependency_edges(project_id, source_path, target_path);
                CREATE TABLE IF NOT EXISTS project_semantic_edges (
                    project_id TEXT NOT NULL, source_file TEXT NOT NULL,
                    source_symbol TEXT, target_file TEXT, target_symbol TEXT NOT NULL,
                    kind TEXT NOT NULL, line INTEGER NOT NULL, confidence REAL NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_project_semantic_edges
                    ON project_semantic_edges(project_id, target_symbol, kind);
                CREATE TABLE IF NOT EXISTS project_inheritance (
                    project_id TEXT NOT NULL, child_file TEXT NOT NULL,
                    child_symbol TEXT NOT NULL, parent_symbol TEXT NOT NULL,
                    parent_file TEXT, kind TEXT NOT NULL, line INTEGER NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS changesets (
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL, user_id TEXT NOT NULL,
                    operation TEXT NOT NULL, path TEXT NOT NULL, risk_classification TEXT NOT NULL,
                    old_content TEXT, new_content TEXT, diff TEXT NOT NULL,
                    baseline_hash TEXT, approval_state TEXT NOT NULL,
                    created_at TEXT NOT NULL, approved_at TEXT, executed_at TEXT,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_changesets_path
                    ON changesets(project_id, path, user_id, created_at);
                CREATE TABLE IF NOT EXISTS terminal_executions (
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL, user_id TEXT NOT NULL,
                    command TEXT NOT NULL, working_directory TEXT NOT NULL,
                    risk_score INTEGER NOT NULL, risk_classification TEXT NOT NULL,
                    timeout_seconds INTEGER NOT NULL, approval_required INTEGER NOT NULL,
                    state TEXT NOT NULL, preview TEXT NOT NULL,
                    stdout TEXT NOT NULL DEFAULT '', stderr TEXT NOT NULL DEFAULT '',
                    exit_code INTEGER, created_at TEXT NOT NULL,
                    started_at TEXT, finished_at TEXT,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS terminal_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, execution_id TEXT NOT NULL,
                    stream TEXT NOT NULL, line TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(execution_id) REFERENCES terminal_executions(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_terminal_history
                    ON terminal_executions(project_id, user_id, created_at);
                CREATE TABLE IF NOT EXISTS plans (
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL, user_id TEXT NOT NULL,
                    goal TEXT NOT NULL, state TEXT NOT NULL, summary TEXT,
                    checkpoint_step_id TEXT, failure_reason TEXT,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS plan_steps (
                    id TEXT PRIMARY KEY, plan_id TEXT NOT NULL, sequence INTEGER NOT NULL,
                    title TEXT NOT NULL, description TEXT NOT NULL, action_type TEXT NOT NULL,
                    action_payload TEXT NOT NULL, dependencies TEXT NOT NULL,
                    requires_approval INTEGER NOT NULL, state TEXT NOT NULL,
                    result TEXT, error TEXT,
                    FOREIGN KEY(plan_id) REFERENCES plans(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_plans_project ON plans(project_id, user_id, created_at);
                CREATE TABLE IF NOT EXISTS execution_runs (
                    id TEXT PRIMARY KEY, plan_id TEXT NOT NULL, project_id TEXT NOT NULL,
                    user_id TEXT NOT NULL, state TEXT NOT NULL, attempt INTEGER NOT NULL,
                    max_attempts INTEGER NOT NULL, summary TEXT, failure_reason TEXT,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, completed_at TEXT,
                    FOREIGN KEY(plan_id) REFERENCES plans(id) ON DELETE CASCADE,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_execution_runs_plan
                    ON execution_runs(plan_id, user_id, state, created_at);
                CREATE TABLE IF NOT EXISTS execution_events (
                    id TEXT PRIMARY KEY, run_id TEXT NOT NULL, plan_id TEXT NOT NULL,
                    user_id TEXT NOT NULL, event_type TEXT NOT NULL, step_id TEXT,
                    details TEXT NOT NULL, created_at TEXT NOT NULL,
                    FOREIGN KEY(run_id) REFERENCES execution_runs(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_execution_events_run
                    ON execution_events(run_id, user_id, created_at);
                CREATE TABLE IF NOT EXISTS coding_sessions (
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL, user_id TEXT NOT NULL,
                    goal TEXT NOT NULL, state TEXT NOT NULL, plan_id TEXT,
                    analysis TEXT, summary TEXT, failure_reason TEXT,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
                    FOREIGN KEY(plan_id) REFERENCES plans(id) ON DELETE SET NULL
                );
                CREATE INDEX IF NOT EXISTS idx_coding_sessions_project
                    ON coding_sessions(project_id, user_id, updated_at);
                CREATE TABLE IF NOT EXISTS coding_actions (
                    id TEXT PRIMARY KEY, session_id TEXT NOT NULL, project_id TEXT NOT NULL,
                    user_id TEXT NOT NULL, kind TEXT NOT NULL, state TEXT NOT NULL,
                    description TEXT NOT NULL, changeset_id TEXT, terminal_execution_id TEXT,
                    result TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES coding_sessions(id) ON DELETE CASCADE,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_coding_actions_session
                    ON coding_actions(session_id, user_id, created_at);
                CREATE TABLE IF NOT EXISTS runtime_sessions (
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL, user_id TEXT NOT NULL,
                    goal TEXT NOT NULL, state TEXT NOT NULL, coding_session_id TEXT,
                    context TEXT, summary TEXT, failure_reason TEXT,
                    repair_attempts INTEGER NOT NULL, max_repair_attempts INTEGER NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
                    FOREIGN KEY(coding_session_id) REFERENCES coding_sessions(id) ON DELETE SET NULL
                );
                CREATE INDEX IF NOT EXISTS idx_runtime_sessions_project
                    ON runtime_sessions(project_id, user_id, updated_at);
                CREATE TABLE IF NOT EXISTS runtime_events (
                    id TEXT PRIMARY KEY, runtime_id TEXT NOT NULL, user_id TEXT NOT NULL,
                    event_type TEXT NOT NULL, details TEXT NOT NULL, created_at TEXT NOT NULL,
                    FOREIGN KEY(runtime_id) REFERENCES runtime_sessions(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_runtime_events_runtime
                    ON runtime_events(runtime_id, user_id, created_at);
                CREATE TABLE IF NOT EXISTS agent_requests (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, message TEXT NOT NULL,
                    project_id TEXT, intent TEXT NOT NULL, status TEXT NOT NULL,
                    response TEXT, runtime_id TEXT, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS model_performance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task TEXT NOT NULL, model TEXT NOT NULL, confidence REAL NOT NULL,
                    latency_ms REAL NOT NULL, estimated_cost REAL NOT NULL,
                    fallback_used INTEGER NOT NULL, compared_models TEXT NOT NULL,
                    evaluation TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_model_performance
                    ON model_performance(task, model, created_at);
                CREATE TABLE IF NOT EXISTS agent_telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task TEXT NOT NULL, selected_agents TEXT NOT NULL,
                    disagreement INTEGER NOT NULL, confidence REAL NOT NULL,
                    consensus_model TEXT, duration_ms REAL NOT NULL,
                    opinions TEXT NOT NULL, response TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS orchestration_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    request_id TEXT NOT NULL UNIQUE,
                    user_id TEXT,
                    project_id TEXT,
                    response TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    duration_ms REAL NOT NULL,
                    steps TEXT NOT NULL,
                    evidence TEXT NOT NULL,
                    reflections TEXT NOT NULL,
                    verifications TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_orchestration_history
                    ON orchestration_history(user_id, created_at);
                CREATE TABLE IF NOT EXISTS durable_jobs (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL,
                    state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL, user_id TEXT, error TEXT,
                    idempotency_key TEXT UNIQUE,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_durable_jobs_state
                    ON durable_jobs(state, created_at);
                CREATE TABLE IF NOT EXISTS repair_history (
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL, user_id TEXT NOT NULL,
                    execution_id TEXT, error TEXT NOT NULL, category TEXT NOT NULL,
                    repair TEXT NOT NULL, outcome TEXT NOT NULL, confidence REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_repair_history
                    ON repair_history(project_id, user_id, created_at);
                CREATE TABLE IF NOT EXISTS missions (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT NOT NULL,
                    purpose TEXT NOT NULL, status TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_missions_user ON missions(user_id, status, updated_at);
                CREATE TABLE IF NOT EXISTS goals (
                    id TEXT PRIMARY KEY, mission_id TEXT NOT NULL, user_id TEXT NOT NULL,
                    title TEXT NOT NULL, description TEXT NOT NULL, status TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    FOREIGN KEY(mission_id) REFERENCES missions(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_goals_mission ON goals(mission_id, user_id, status);
                CREATE TABLE IF NOT EXISTS milestones (
                    id TEXT PRIMARY KEY, goal_id TEXT NOT NULL, mission_id TEXT NOT NULL,
                    user_id TEXT NOT NULL, title TEXT NOT NULL, status TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    FOREIGN KEY(goal_id) REFERENCES goals(id) ON DELETE CASCADE,
                    FOREIGN KEY(mission_id) REFERENCES missions(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS mission_projects (
                    mission_id TEXT NOT NULL, goal_id TEXT NOT NULL, project_id TEXT NOT NULL,
                    user_id TEXT NOT NULL, PRIMARY KEY(mission_id, goal_id, project_id),
                    FOREIGN KEY(mission_id) REFERENCES missions(id) ON DELETE CASCADE,
                    FOREIGN KEY(goal_id) REFERENCES goals(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS goal_tasks (
                    mission_id TEXT NOT NULL, goal_id TEXT NOT NULL, task_id TEXT NOT NULL,
                    user_id TEXT NOT NULL, PRIMARY KEY(mission_id, goal_id, task_id),
                    FOREIGN KEY(mission_id) REFERENCES missions(id) ON DELETE CASCADE,
                    FOREIGN KEY(goal_id) REFERENCES goals(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS mission_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, mission_id TEXT NOT NULL,
                    user_id TEXT NOT NULL, event_type TEXT NOT NULL, details TEXT NOT NULL,
                    created_at TEXT NOT NULL, FOREIGN KEY(mission_id) REFERENCES missions(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS mission_recommendations (
                    mission_id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                    next_action TEXT, bottleneck TEXT, updated_at TEXT NOT NULL,
                    FOREIGN KEY(mission_id) REFERENCES missions(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS consciousness_insights (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, kind TEXT NOT NULL,
                    title TEXT NOT NULL, content TEXT NOT NULL, confidence REAL NOT NULL,
                    source TEXT NOT NULL, project_id TEXT, created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_consciousness_insights
                    ON consciousness_insights(user_id, kind, created_at);
                CREATE TABLE IF NOT EXISTS consciousness_patterns (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, pattern_type TEXT NOT NULL,
                    pattern_key TEXT NOT NULL, description TEXT NOT NULL, occurrences INTEGER NOT NULL,
                    confidence REAL NOT NULL, last_seen TEXT NOT NULL,
                    UNIQUE(user_id, pattern_type, pattern_key)
                );
                CREATE TABLE IF NOT EXISTS consciousness_learnings (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, period_start TEXT NOT NULL,
                    period_end TEXT NOT NULL, summary TEXT NOT NULL, evidence_count INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS consciousness_preferences (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, preference_key TEXT NOT NULL,
                    value TEXT NOT NULL, confidence REAL NOT NULL, source TEXT NOT NULL,
                    updated_at TEXT NOT NULL, UNIQUE(user_id, preference_key)
                );
                CREATE TABLE IF NOT EXISTS reasoning_records (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, request_id TEXT,
                    summary TEXT NOT NULL, evidence_count INTEGER NOT NULL,
                    confidence REAL NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS knowledge_relationships (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, source_type TEXT NOT NULL,
                    source_id TEXT NOT NULL, target_type TEXT NOT NULL, target_id TEXT NOT NULL,
                    relation TEXT NOT NULL, confidence REAL NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS knowledge_graph_entities (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL, label TEXT NOT NULL, confidence REAL NOT NULL,
                    source TEXT NOT NULL, timestamp TEXT NOT NULL, metadata TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS knowledge_graph_edges (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                    source_type TEXT NOT NULL, source_id TEXT NOT NULL,
                    target_type TEXT NOT NULL, target_id TEXT NOT NULL,
                    relation TEXT NOT NULL, confidence REAL NOT NULL,
                    source TEXT NOT NULL, timestamp TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS proactive_nudge_states (
                    user_id TEXT NOT NULL,
                    nudge_id TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    state_fingerprint TEXT NOT NULL DEFAULT '',
                    snoozed_until TEXT,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(user_id, nudge_id)
                );
                CREATE TABLE IF NOT EXISTS project_activity_timestamps (
                    user_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    last_worked_at TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'system',
                    PRIMARY KEY(user_id, project_id),
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS desktop_wakeup_schedules (
                    user_id TEXT PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 0,
                    morning_time TEXT NOT NULL DEFAULT '08:30',
                    respect_dnd INTEGER NOT NULL DEFAULT 1,
                    last_triggered_date TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS google_suite_config (
                    user_id TEXT PRIMARY KEY,
                    oauth_client_id TEXT NOT NULL DEFAULT '',
                    oauth_client_secret TEXT NOT NULL DEFAULT '',
                    oauth_access_token TEXT NOT NULL DEFAULT '',
                    oauth_refresh_token TEXT NOT NULL DEFAULT '',
                    token_expires_at TEXT,
                    account_email TEXT NOT NULL DEFAULT '',
                    account_name TEXT NOT NULL DEFAULT '',
                    account_picture TEXT NOT NULL DEFAULT '',
                    maps_api_key TEXT NOT NULL DEFAULT '',
                    home_address TEXT NOT NULL DEFAULT '',
                    work_address TEXT NOT NULL DEFAULT '',
                    auto_sync_enabled INTEGER NOT NULL DEFAULT 1,
                    sync_interval_minutes INTEGER NOT NULL DEFAULT 15,
                    enabled_services TEXT NOT NULL DEFAULT '["calendar","maps","gmail","drive","tasks"]',
                    last_synced_at TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS google_suite_items (
                    id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    service TEXT NOT NULL,
                    title TEXT NOT NULL,
                    subtitle TEXT NOT NULL DEFAULT '',
                    summary TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'active',
                    priority TEXT NOT NULL DEFAULT 'normal',
                    scheduled_at TEXT,
                    location TEXT NOT NULL DEFAULT '',
                    metadata TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(user_id, service, id)
                );
                CREATE INDEX IF NOT EXISTS idx_google_suite_items_lookup
                    ON google_suite_items(user_id, service, updated_at DESC);
                CREATE TABLE IF NOT EXISTS google_automation_rules (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    trigger_kind TEXT NOT NULL,
                    schedule_expr TEXT NOT NULL,
                    action_kind TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    last_run_at TEXT,
                    last_result TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS google_pending_actions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    service TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    state TEXT NOT NULL DEFAULT 'AWAITING_APPROVAL',
                    executed_result TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS conversation_routing_log (
                    id TEXT PRIMARY KEY,
                    request_id TEXT,
                    user_id TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    question_type TEXT NOT NULL,
                    matched_intents TEXT NOT NULL DEFAULT '[]',
                    ranked_sources TEXT NOT NULL DEFAULT '[]',
                    queried_sources TEXT NOT NULL DEFAULT '[]',
                    live_refreshed_sources TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_conversation_routing_user
                    ON conversation_routing_log(user_id, created_at DESC);
                CREATE TABLE IF NOT EXISTS autonomous_workflows (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    project_id TEXT,
                    mission_id TEXT,
                    objective TEXT NOT NULL,
                    risk_tier TEXT NOT NULL DEFAULT 'workspace_safe',
                    state TEXT NOT NULL,
                    current_stage TEXT NOT NULL,
                    current_subtask TEXT NOT NULL,
                    progress_percent INTEGER NOT NULL DEFAULT 0,
                    recommended_model TEXT NOT NULL,
                    active_model TEXT NOT NULL,
                    tasks_complete INTEGER NOT NULL DEFAULT 0,
                    tasks_remaining INTEGER NOT NULL DEFAULT 0,
                    success_rate REAL NOT NULL DEFAULT 100.0,
                    errors_detected INTEGER NOT NULL DEFAULT 0,
                    errors_fixed INTEGER NOT NULL DEFAULT 0,
                    started_at TEXT NOT NULL,
                    eta_at TEXT NOT NULL,
                    initial_eta_seconds REAL NOT NULL DEFAULT 60.0,
                    remaining_seconds REAL NOT NULL DEFAULT 60.0,
                    deadline_breached INTEGER NOT NULL DEFAULT 0,
                    blocker_reason TEXT,
                    stages_json TEXT NOT NULL DEFAULT '[]',
                    subtasks_json TEXT NOT NULL DEFAULT '[]',
                    model_decisions_json TEXT NOT NULL DEFAULT '[]',
                    validation_runs_json TEXT NOT NULL DEFAULT '[]',
                    repair_history_json TEXT NOT NULL DEFAULT '[]',
                    proactive_updates_json TEXT NOT NULL DEFAULT '[]',
                    artifacts_json TEXT NOT NULL DEFAULT '[]',
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_autonomous_workflows_user
                    ON autonomous_workflows(user_id, updated_at DESC);
                CREATE TABLE IF NOT EXISTS workflow_stage_velocity (
                    stage_name TEXT PRIMARY KEY,
                    ema_duration_seconds REAL NOT NULL,
                    sample_count INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS omnis_notifications (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    severity TEXT NOT NULL DEFAULT 'info',
                    title TEXT NOT NULL,
                    message TEXT NOT NULL,
                    related_url TEXT NOT NULL DEFAULT '/',
                    related_label TEXT NOT NULL DEFAULT 'Open',
                    related_id TEXT,
                    dedupe_key TEXT,
                    is_read INTEGER NOT NULL DEFAULT 0,
                    is_dismissed INTEGER NOT NULL DEFAULT 0,
                    snoozed_until TEXT,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_omnis_notifications_user
                    ON omnis_notifications(user_id, category, created_at DESC);
                CREATE TABLE IF NOT EXISTS omnis_plugins (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    version TEXT NOT NULL,
                    organ_role TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    granted_permissions_json TEXT NOT NULL DEFAULT '[]',
                    spec_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS plugin_execution_log (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    workflow_id TEXT,
                    plugin_id TEXT NOT NULL,
                    action_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    risk_tier TEXT NOT NULL,
                    latency_ms REAL NOT NULL DEFAULT 0.0,
                    logs_json TEXT NOT NULL DEFAULT '[]',
                    outputs_json TEXT NOT NULL DEFAULT '{}',
                    evidence_json TEXT NOT NULL DEFAULT '{}',
                    diagnostics_json TEXT NOT NULL DEFAULT '[]',
                    rollback_json TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_plugin_execution_user
                    ON plugin_execution_log(user_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_plugin_execution_workflow
                    ON plugin_execution_log(workflow_id, created_at ASC);
                CREATE TABLE IF NOT EXISTS plugin_pending_approvals (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    plugin_id TEXT NOT NULL,
                    action_name TEXT NOT NULL,
                    title TEXT NOT NULL,
                    arguments_json TEXT NOT NULL DEFAULT '{}',
                    state TEXT NOT NULL DEFAULT 'AWAITING_APPROVAL',
                    result_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_plugin_approvals_user
                    ON plugin_pending_approvals(user_id, state, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_knowledge_graph_entities
                    ON knowledge_graph_entities(user_id, entity_type, entity_id);
                CREATE INDEX IF NOT EXISTS idx_knowledge_graph_edges_source
                    ON knowledge_graph_edges(user_id, source_type, source_id);
                CREATE INDEX IF NOT EXISTS idx_knowledge_graph_edges_target
                    ON knowledge_graph_edges(user_id, target_type, target_id);
                CREATE TABLE IF NOT EXISTS decision_history (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, mission_id TEXT,
                    decision TEXT NOT NULL, rationale TEXT NOT NULL, outcome TEXT,
                    confidence REAL NOT NULL, created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_decision_history_user
                    ON decision_history(user_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_agent_telemetry
                    ON agent_telemetry(task, created_at);
                CREATE INDEX IF NOT EXISTS idx_agent_requests_user
                    ON agent_requests(user_id, created_at);
                """
            )
            identity_columns = {
                row["name"] for row in self._connection.execute(
                    "PRAGMA table_info(identity_registry)"
                ).fetchall()
            }
            if "project_name" not in identity_columns:
                self._connection.execute(
                    "ALTER TABLE identity_registry ADD COLUMN project_name TEXT NOT NULL DEFAULT 'OMNIS'"
                )
            world_item_columns = {
                row["name"] for row in self._connection.execute(
                    "PRAGMA table_info(world_awareness_items)"
                ).fetchall()
            }
            if "verification_status" not in world_item_columns:
                self._connection.execute(
                    """ALTER TABLE world_awareness_items ADD COLUMN verification_status
                       TEXT NOT NULL DEFAULT 'source_reported'"""
                )
            self._connection.execute(
                """UPDATE world_awareness_insights
                   SET verification_status='source_reported'
                   WHERE verification_status='verified'"""
            )
            for column, definition in (
                ("impact", "REAL NOT NULL DEFAULT 0"),
                ("priority", "REAL NOT NULL DEFAULT 0"),
                ("risk_assessment", "TEXT NOT NULL DEFAULT ''"),
                ("opportunity_assessment", "TEXT NOT NULL DEFAULT ''"),
                ("personal_relevance", "TEXT NOT NULL DEFAULT ''"),
                ("affected_goals", "TEXT NOT NULL DEFAULT '[]'"),
                ("affected_repositories", "TEXT NOT NULL DEFAULT '[]'"),
            ):
                try:
                    self._connection.execute(
                        f"ALTER TABLE world_awareness_insights ADD COLUMN {column} {definition}"
                    )
                except sqlite3.OperationalError as exc:
                    if "duplicate column name" not in str(exc).lower():
                        raise
            for column, definition in (
                ("oauth_client_secret", "TEXT NOT NULL DEFAULT ''"),
                ("oauth_refresh_token", "TEXT NOT NULL DEFAULT ''"),
                ("token_expires_at", "TEXT"),
                ("account_email", "TEXT NOT NULL DEFAULT ''"),
                ("account_name", "TEXT NOT NULL DEFAULT ''"),
                ("account_picture", "TEXT NOT NULL DEFAULT ''"),
                ("service_access_modes", "TEXT NOT NULL DEFAULT '{}'"),
                ("granted_scopes", "TEXT NOT NULL DEFAULT '[]'"),
                ("sync_window_days", "INTEGER NOT NULL DEFAULT 30"),
                ("ignore_promotions", "INTEGER NOT NULL DEFAULT 1"),
                ("briefing_enabled", "INTEGER NOT NULL DEFAULT 1"),
                ("sync_paused", "INTEGER NOT NULL DEFAULT 0"),
            ):
                try:
                    self._connection.execute(
                        f"ALTER TABLE google_suite_config ADD COLUMN {column} {definition}"
                    )
                except sqlite3.OperationalError as exc:
                    if "duplicate column name" not in str(exc).lower():
                        raise
            self._connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS google_suite_accounts (
                    user_id TEXT NOT NULL,
                    account_email TEXT NOT NULL,
                    account_name TEXT NOT NULL DEFAULT '',
                    account_picture TEXT NOT NULL DEFAULT '',
                    oauth_access_token TEXT NOT NULL DEFAULT '',
                    oauth_refresh_token TEXT NOT NULL DEFAULT '',
                    token_expires_at TEXT,
                    granted_scopes TEXT NOT NULL DEFAULT '[]',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    connected_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, account_email)
                );
                CREATE TABLE IF NOT EXISTS google_workspace_audit (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    account_email TEXT NOT NULL DEFAULT '',
                    service TEXT NOT NULL,
                    action TEXT NOT NULL,
                    scope_used TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'ok',
                    detail TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_google_audit_user_created
                    ON google_workspace_audit(user_id, created_at DESC);
                """
            )
            self._connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS system_installation (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    installation_id TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS onboarding_state (
                    user_id TEXT PRIMARY KEY,
                    installation_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'not_started',
                    current_step TEXT NOT NULL DEFAULT 'awakening',
                    selected_tier TEXT,
                    custom_models_json TEXT,
                    hardware_snapshot_json TEXT,
                    first_conversation_id TEXT,
                    started_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS owner_profiles (
                    user_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    preferred_title TEXT NOT NULL DEFAULT '',
                    primary_role TEXT NOT NULL,
                    communication_style TEXT NOT NULL,
                    primary_focus TEXT NOT NULL DEFAULT '',
                    timezone TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS model_download_jobs (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    status TEXT NOT NULL,
                    digest TEXT NOT NULL DEFAULT '',
                    total_bytes INTEGER NOT NULL DEFAULT 0,
                    completed_bytes INTEGER NOT NULL DEFAULT 0,
                    status_detail TEXT NOT NULL DEFAULT '',
                    error_message TEXT NOT NULL DEFAULT '',
                    attempt_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_model_download_jobs_user
                    ON model_download_jobs(user_id, model_name);
                """
            )
        apply_migrations(self._connection, self.path)

    def schema_version(self) -> int:
        return get_schema_version(self._db())

    def integrity_check(self) -> tuple[bool, str]:
        return check_database_integrity(self._db())

    def create_backup(self, *, label: str = "manual", backup_dir: Path | None = None) -> Path:
        if str(self.path) == ":memory:":
            raise ValueError("Cannot create file backup of an in-memory SQLite database")
        return backup_database(self.path, backup_dir=backup_dir, label=label)

    def restore_from_backup(self, backup_path: Path) -> None:
        if str(self.path) == ":memory:":
            raise ValueError("Cannot restore file backup into an in-memory SQLite database")
        if self._connection is not None:
            self._connection.close()
            self._connection = None
        restore_database(Path(backup_path), self.path)
        self._connection = self._open_verified_connection()
        apply_migrations(self._connection, self.path)

    def recover_interrupted_work(self) -> None:
        with self._lock, self._db() as connection:
            connection.execute(
                """UPDATE terminal_executions
                   SET state='FAILED', stderr='interrupted by application restart',
                       exit_code=-2, finished_at=CURRENT_TIMESTAMP
                   WHERE state='RUNNING'"""
            )

            connection.execute(
                """UPDATE execution_runs
                   SET state='FAILED', failure_reason='interrupted by application restart',
                       updated_at=CURRENT_TIMESTAMP, completed_at=CURRENT_TIMESTAMP
                   WHERE state='RUNNING'"""
            )
            connection.execute(
                """UPDATE model_download_jobs
                   SET status='paused',
                       status_detail='Interrupted by application restart — ready to resume',
                       updated_at=CURRENT_TIMESTAMP
                   WHERE status='pulling'"""
            )
        self._migrate_memory_columns()
        self._migrate_tool_audit_columns()
        self._migrate_project_file_columns()
        self._migrate_conversation_columns()

    def _migrate_conversation_columns(self) -> None:
        columns = {
            row["name"] for row in
            self._db().execute("PRAGMA table_info(conversations)").fetchall()
        }
        additions = {
            "title": "TEXT NOT NULL DEFAULT 'New chat'",
            "archived": "INTEGER NOT NULL DEFAULT 0",
            "pinned": "INTEGER NOT NULL DEFAULT 0",
            "updated_at": "TEXT NOT NULL DEFAULT ''",
        }
        with self._lock, self._db() as connection:
            for name, definition in additions.items():
                if name not in columns:
                    connection.execute(
                        f"ALTER TABLE conversations ADD COLUMN {name} {definition}",
                    )
            connection.execute(
                """UPDATE conversations SET updated_at=CURRENT_TIMESTAMP
                   WHERE updated_at IS NULL OR updated_at=''""",
            )
            connection.execute(
                """CREATE TRIGGER IF NOT EXISTS trg_conversations_updated_at
                   AFTER INSERT ON conversations
                   WHEN NEW.updated_at IS NULL OR NEW.updated_at=''
                   BEGIN
                       UPDATE conversations SET updated_at=CURRENT_TIMESTAMP
                       WHERE id=NEW.id;
                   END""",
            )
            connection.execute(
                """CREATE INDEX IF NOT EXISTS idx_conversation_messages
                   ON conversation_messages(conversation_id, user_id, id)""",
            )

    def ensure_identity(self, identity: dict) -> None:
        creator = json.dumps(identity["creator"], ensure_ascii=True)
        with self._lock, self._db():
            self._db().execute(
                """INSERT OR IGNORE INTO identity_registry
                   (id,project_name,creator,project_origin,project_meaning,project_vision,project_mission,verified)
                   VALUES (1,?,?,?,?,?,?,1)""",
                (
                    identity["project_name"], creator, identity["project_origin"],
                    identity["project_meaning"], identity["project_vision"],
                    identity["project_mission"],
                ),
            )

    def get_identity(self) -> dict:
        row = self._db().execute(
            "SELECT project_name,creator,project_origin,project_meaning,project_vision,project_mission,verified "
            "FROM identity_registry WHERE id=1"
        ).fetchone()
        if row is None or not row["verified"]:
            raise RuntimeError("verified OMNIS identity is unavailable")
        return {
            "project_name": row["project_name"],
            "creator": json.loads(row["creator"]),
            "project_origin": row["project_origin"],
            "project_meaning": row["project_meaning"],
            "project_vision": row["project_vision"],
            "project_mission": row["project_mission"],
            "verified": bool(row["verified"]),
        }

    def _migrate_project_file_columns(self) -> None:
        columns = {row["name"] for row in self._db().execute("PRAGMA table_info(project_files)").fetchall()}
        if "content_hash" not in columns:
            with self._db():
                self._db().execute("ALTER TABLE project_files ADD COLUMN content_hash TEXT")

    def recover_jobs(self) -> None:
        with self._lock, self._db() as connection:
            connection.execute(
                """UPDATE durable_jobs SET state='QUEUED', updated_at=CURRENT_TIMESTAMP,
                   error='requeued after application restart' WHERE state='RUNNING'"""
            )

    @staticmethod
    def _job_from_row(row) -> DurableJob:
        return DurableJob(
            id=row["id"], kind=row["kind"], payload=json.loads(row["payload"]),
            state=JobState(row["state"]), attempts=row["attempts"],
            max_attempts=row["max_attempts"], user_id=row["user_id"],
            error=row["error"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def insert_job(self, job: DurableJob, idempotency_key: str | None = None) -> None:
        with self._lock, self._db() as connection:
            connection.execute(
                """INSERT INTO durable_jobs
                   (id,kind,payload,state,attempts,max_attempts,user_id,error,idempotency_key,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (job.id, job.kind, json.dumps(job.payload), job.state.value, job.attempts,
                 job.max_attempts, job.user_id, job.error, idempotency_key,
                 job.created_at.isoformat(), job.updated_at.isoformat()),
            )

    def get_job_by_idempotency(self, key: str) -> DurableJob | None:
        with self._lock:
            row = self._db().execute(
                "SELECT * FROM durable_jobs WHERE idempotency_key=?", (key,)
            ).fetchone()
        return self._job_from_row(row) if row else None

    def get_job(self, job_id: str, user_id: str | None = None) -> DurableJob | None:
        with self._lock:
            row = self._db().execute(
                "SELECT * FROM durable_jobs WHERE id=? AND (? IS NULL OR user_id=?)",
                (job_id, user_id, user_id),
            ).fetchone()
        return self._job_from_row(row) if row else None

    def claim_next_job(self) -> DurableJob | None:
        with self._lock, self._db() as connection:
            row = connection.execute(
                "SELECT * FROM durable_jobs WHERE state='QUEUED' ORDER BY created_at LIMIT 1"
            ).fetchone()
            if not row:
                return None
            connection.execute(
                """UPDATE durable_jobs SET state='RUNNING', attempts=attempts+1,
                   updated_at=CURRENT_TIMESTAMP WHERE id=? AND state='QUEUED'""",
                (row["id"],),
            )
            updated = connection.execute(
                "SELECT * FROM durable_jobs WHERE id=?", (row["id"],)
            ).fetchone()
        return self._job_from_row(updated)

    def update_job(self, job_id: str, state: JobState, error: str | None = None) -> DurableJob:
        with self._lock, self._db() as connection:
            connection.execute(
                "UPDATE durable_jobs SET state=?, error=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (state.value, error, job_id),
            )
        result = self.get_job(job_id)
        if result is None:
            raise LookupError(job_id)
        return result

    def now_iso(self) -> str:
        return datetime.now().astimezone().isoformat()

    def insert_repair_record(self, record: RepairRecord) -> None:
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO repair_history
                   (id, project_id, user_id, execution_id, error, category, repair,
                    outcome, confidence, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (record.id, record.project_id, record.user_id, record.execution_id,
                 record.error, record.category.value, record.repair, record.outcome,
                 record.confidence, record.created_at),
            )

    def list_repair_records(self, project_id: str, user_id: str,
                            limit: int = 50) -> list[RepairRecord]:
        rows = self._db().execute(
            """SELECT * FROM repair_history WHERE project_id=? AND user_id=?
               ORDER BY created_at DESC LIMIT ?""",
            (project_id, user_id, limit),
        ).fetchall()
        return [
            RepairRecord(
                id=row["id"], project_id=row["project_id"], user_id=row["user_id"],
                execution_id=row["execution_id"], error=row["error"],
                category=ErrorCategory(row["category"]), repair=row["repair"],
                outcome=row["outcome"], confidence=row["confidence"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def get_repair_record(self, repair_id: str, user_id: str) -> RepairRecord | None:
        row = self._db().execute(
            "SELECT * FROM repair_history WHERE id=? AND user_id=?",
            (repair_id, user_id),
        ).fetchone()
        if row is None:
            return None
        return RepairRecord(
            id=row["id"], project_id=row["project_id"], user_id=row["user_id"],
            execution_id=row["execution_id"], error=row["error"],
            category=ErrorCategory(row["category"]), repair=row["repair"],
            outcome=row["outcome"], confidence=row["confidence"],
            created_at=row["created_at"],
        )
    def _migrate_memory_columns(self) -> None:
        columns = {row["name"] for row in self._db().execute("PRAGMA table_info(memories)").fetchall()}
        additions = {
            "conversation_id": "TEXT",
            "source": "TEXT NOT NULL DEFAULT 'unknown'",
            "memory_timestamp": "TEXT NOT NULL DEFAULT '1970-01-01T00:00:00+00:00'",
            "confidence": "REAL NOT NULL DEFAULT 0.5",
            "scope": "TEXT NOT NULL DEFAULT 'user'",
            "provenance": "TEXT NOT NULL DEFAULT '{}'",
        }
        with self._lock, self._db():
            for name, definition in additions.items():
                if name not in columns:
                    self._db().execute(f"ALTER TABLE memories ADD COLUMN {name} {definition}")

    def _migrate_tool_audit_columns(self) -> None:
        columns = {row["name"] for row in self._db().execute("PRAGMA table_info(tool_audit)").fetchall()}
        additions = {
            "success": "INTEGER NOT NULL DEFAULT 1",
            "error": "TEXT",
            "input_summary": "TEXT",
        }
        with self._lock, self._db():
            for name, definition in additions.items():
                if name not in columns:
                    self._db().execute(f"ALTER TABLE tool_audit ADD COLUMN {name} {definition}")

    def _db(self) -> sqlite3.Connection:
        if self._connection is None:
            raise RuntimeError("database is not initialized")
        return self._connection

    def ensure_conversation(self, conversation_id: str, user_id: str) -> None:
        with self._lock, self._db() as connection:
            row = connection.execute(
                "SELECT user_id FROM conversations WHERE id=?",
                (conversation_id,),
            ).fetchone()
            if row is not None and row["user_id"] != user_id:
                raise ValueError("conversation does not belong to this user")
            if row is None:
                connection.execute(
                    "INSERT INTO conversations(id, user_id) VALUES (?, ?)",
                    (conversation_id, user_id),
                )

    def append_message(self, conversation_id: str, user_id: str, role: str, content: str) -> int:
        self.ensure_conversation(conversation_id, user_id)
        with self._lock, self._db() as connection:
            cursor = connection.execute(
                """INSERT INTO conversation_messages
                   (conversation_id, user_id, role, content) VALUES (?, ?, ?, ?)""",
                (conversation_id, user_id, role, content),
            )
            message_id = int(cursor.lastrowid)
            if role == "user":
                conversation = connection.execute(
                    "SELECT title FROM conversations WHERE id=? AND user_id=?",
                    (conversation_id, user_id),
                ).fetchone()
                message_count = connection.execute(
                    """SELECT COUNT(*) AS count FROM conversation_messages
                       WHERE conversation_id=? AND user_id=? AND role='user'""",
                    (conversation_id, user_id),
                ).fetchone()["count"]
                if conversation["title"] == "New chat" and message_count == 1:
                    title = content.splitlines()[0].strip()[:80] or "New chat"
                    connection.execute(
                        """UPDATE conversations SET title=?, updated_at=CURRENT_TIMESTAMP
                           WHERE id=? AND user_id=?""",
                        (title, conversation_id, user_id),
                    )
                else:
                    connection.execute(
                        """UPDATE conversations SET updated_at=CURRENT_TIMESTAMP
                           WHERE id=? AND user_id=?""",
                        (conversation_id, user_id),
                    )
            else:
                connection.execute(
                    """UPDATE conversations SET updated_at=CURRENT_TIMESTAMP
                       WHERE id=? AND user_id=?""",
                    (conversation_id, user_id),
                )
        return message_id

    def store_conversation_attachment(
        self, attachment_id: str, user_id: str, project_id: str | None,
        conversation_id: str, message_id: int, attachment: dict[str, str],
    ) -> dict[str, object]:
        import re

        with self._lock, self._db() as connection:
            owner = connection.execute(
                "SELECT 1 FROM conversations WHERE id=? AND user_id=?",
                (conversation_id, user_id),
            ).fetchone()
            message = connection.execute(
                """SELECT 1 FROM conversation_messages
                   WHERE id=? AND conversation_id=? AND user_id=? AND role='user'""",
                (message_id, conversation_id, user_id),
            ).fetchone()
            if owner is None or message is None:
                raise ValueError("attachment message does not belong to this user")
            text = attachment.get("text", "")
            connection.execute(
                """INSERT INTO conversation_attachments(
                       id, user_id, project_id, conversation_id, message_id, name,
                       kind, content_type, extracted_text, image_base64
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    attachment_id, user_id, project_id, conversation_id, message_id,
                    attachment["name"], attachment.get("kind", "text"),
                    attachment.get("content_type"), text,
                    attachment.get("image_base64"),
                ),
            )
            terms = {
                term for term in re.findall(r"[a-z0-9_]+", f"{attachment['name']} {text}".lower())
                if len(term) > 2
            }
            connection.executemany(
                """INSERT OR IGNORE INTO attachment_terms(user_id, attachment_id, term)
                   VALUES (?, ?, ?)""",
                ((user_id, attachment_id, term) for term in terms),
            )
        return {
            "id": attachment_id, "name": attachment["name"],
            "kind": attachment.get("kind", "text"),
        }

    def search_conversation_attachments(
        self, user_id: str, query: str, project_id: str | None = None,
        limit: int = 4,
    ) -> list[dict[str, object]]:
        import re

        terms = {
            term for term in re.findall(r"[a-z0-9_]+", query.lower())
            if len(term) > 2
        }
        clauses = ["a.user_id=?"]
        values: list[object] = [user_id]
        if project_id:
            clauses.append("(a.project_id=? OR a.project_id IS NULL)")
            values.append(project_id)
        matches = self._db().execute(
            """SELECT a.id, a.name, a.kind, a.content_type, a.extracted_text,
                      a.image_base64, a.conversation_id, a.created_at, a.rowid AS rid,
                      COUNT(t.term) AS match_count
               FROM conversation_attachments a
               LEFT JOIN attachment_terms t
                 ON t.attachment_id=a.id AND t.user_id=a.user_id
                 AND t.term IN (""" + (",".join("?" for _ in terms) or "NULL") + """)
               WHERE """ + " AND ".join(clauses) + """
               GROUP BY a.id
               ORDER BY match_count DESC, a.created_at DESC, a.rowid DESC
               LIMIT ?""",
            [*terms, *values, max(limit, limit * 3)],
        ).fetchall()
        if not matches:
            return []
        ranked = sorted(
            matches,
            key=lambda row: (
                bool(row["match_count"]),
                row["match_count"],
                row["created_at"],
                row["rid"],  # equal timestamps: the most recently stored attachment wins
            ),
            reverse=True,
        )[:limit]
        return [
            {
                "id": row["id"], "name": row["name"], "kind": row["kind"],
                "content_type": row["content_type"],
                "content": row["extracted_text"][:12000],
                "image_base64": row["image_base64"],
                "conversation_id": row["conversation_id"],
                "created_at": row["created_at"],
                "score": min(1.0, row["match_count"] / max(1, len(terms))),
                "source": "uploaded_attachment",
            }
            for row in ranked
        ]

    def list_attachments_for_message(
        self, conversation_id: str, user_id: str, message_id: int,
    ) -> list[dict[str, str]]:
        rows = self._db().execute(
            """SELECT id, name, kind FROM conversation_attachments
               WHERE conversation_id=? AND user_id=? AND message_id=?
               ORDER BY created_at, id""",
            (conversation_id, user_id, message_id),
        ).fetchall()
        return [
            {"id": row["id"], "name": row["name"], "kind": row["kind"]}
            for row in rows
        ]

    def update_user_message(
        self, conversation_id: str, user_id: str, message_id: int, content: str,
    ) -> bool:
        with self._lock, self._db() as connection:
            target = connection.execute(
                """SELECT 1 FROM conversation_messages
                   WHERE id=? AND conversation_id=? AND user_id=? AND role='user'""",
                (message_id, conversation_id, user_id),
            ).fetchone()
            if target is None:
                return False
            removed_messages = connection.execute(
                """SELECT id FROM conversation_messages
                   WHERE conversation_id=? AND user_id=? AND id>?""",
                (conversation_id, user_id, message_id),
            ).fetchall()
            removed_ids = [int(row["id"]) for row in removed_messages]
            if removed_ids:
                placeholders = ",".join("?" for _ in removed_ids)
                attachment_ids = connection.execute(
                    f"""SELECT id FROM conversation_attachments
                        WHERE user_id=? AND conversation_id=? AND message_id IN ({placeholders})""",
                    (user_id, conversation_id, *removed_ids),
                ).fetchall()
                for row in attachment_ids:
                    connection.execute(
                        "DELETE FROM attachment_terms WHERE user_id=? AND attachment_id=?",
                        (user_id, row["id"]),
                    )
                connection.execute(
                    f"""DELETE FROM conversation_attachments
                        WHERE user_id=? AND conversation_id=? AND message_id IN ({placeholders})""",
                    (user_id, conversation_id, *removed_ids),
                )
                connection.execute(
                    f"""DELETE FROM conversation_messages
                        WHERE conversation_id=? AND user_id=? AND id IN ({placeholders})""",
                    (conversation_id, user_id, *removed_ids),
                )
            connection.execute(
                "DELETE FROM memories WHERE conversation_id=? AND user_id=?",
                (conversation_id, user_id),
            )
            connection.execute(
                """DELETE FROM memory_suggestions
                   WHERE conversation_id=? AND user_id=? AND status='pending'""",
                (conversation_id, user_id),
            )
            connection.execute(
                """UPDATE conversation_messages SET content=?
                   WHERE id=? AND conversation_id=? AND user_id=?""",
                (content, message_id, conversation_id, user_id),
            )
            connection.execute(
                """UPDATE conversations SET updated_at=CURRENT_TIMESTAMP
                   WHERE id=? AND user_id=?""",
                (conversation_id, user_id),
            )
        return True

    def create_memory_suggestion(
        self, suggestion_id: str, user_id: str, conversation_id: str,
        category: str, content: str,
    ) -> None:
        with self._lock, self._db() as connection:
            connection.execute(
                """INSERT OR IGNORE INTO memory_suggestions(
                       id, user_id, conversation_id, category, content
                   ) VALUES (?, ?, ?, ?, ?)""",
                (suggestion_id, user_id, conversation_id, category, content),
            )

    def list_memory_suggestions(self, user_id: str) -> list[dict[str, object]]:
        rows = self._db().execute(
            """SELECT id, conversation_id, category, content, status, created_at
               FROM memory_suggestions WHERE user_id=? AND status='pending'
               ORDER BY created_at DESC""",
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def review_memory_suggestion(
        self, suggestion_id: str, user_id: str, status: str,
    ) -> dict[str, object] | None:
        if status not in {"accepted", "rejected"}:
            raise ValueError("suggestion status must be accepted or rejected")
        with self._lock, self._db() as connection:
            cursor = connection.execute(
                """UPDATE memory_suggestions SET status=?
                   WHERE id=? AND user_id=? AND status='pending'""",
                (status, suggestion_id, user_id),
            )
            if cursor.rowcount != 1:
                return None
            row = connection.execute(
                """SELECT id, user_id, conversation_id, category, content, status
                   FROM memory_suggestions WHERE id=? AND user_id=?""",
                (suggestion_id, user_id),
            ).fetchone()
        return dict(row) if row is not None else None

    def list_messages(self, conversation_id: str, user_id: str) -> list[dict[str, str]]:
        rows = self._db().execute(
            "SELECT role, content FROM conversation_messages WHERE conversation_id=? AND user_id=? ORDER BY id",
            (conversation_id, user_id),
        ).fetchall()
        return [{"role": row["role"], "content": row["content"]} for row in rows]

    def list_conversation_messages(
        self, conversation_id: str, user_id: str,
    ) -> list[dict[str, object]]:
        rows = self._db().execute(
            """SELECT id, role, content, created_at FROM conversation_messages
               WHERE conversation_id=? AND user_id=? ORDER BY id""",
            (conversation_id, user_id),
        ).fetchall()
        return [
            {
                "id": str(row["id"]), "role": row["role"],
                "content": row["content"], "created_at": row["created_at"],
                "attachments": self.list_attachments_for_message(
                    conversation_id, user_id, int(row["id"]),
                ),
            }
            for row in rows
        ]

    def create_conversation(
        self, conversation_id: str, user_id: str, title: str = "New chat",
    ) -> dict[str, object]:
        with self._lock, self._db() as connection:
            connection.execute(
                """INSERT INTO conversations(id, user_id, title)
                   VALUES (?, ?, ?)""",
                (conversation_id, user_id, title.strip() or "New chat"),
            )
        conversation = self.get_conversation(conversation_id, user_id)
        if conversation is None:
            raise RuntimeError("created conversation could not be retrieved")
        return conversation

    def get_conversation(
        self, conversation_id: str, user_id: str,
    ) -> dict[str, object] | None:
        row = self._db().execute(
            """SELECT c.id, c.user_id, c.title, c.archived, c.pinned, c.created_at,
                      c.updated_at,
                      (SELECT m.content FROM conversation_messages m
                       WHERE m.conversation_id=c.id AND m.user_id=c.user_id
                       ORDER BY m.id DESC LIMIT 1) AS preview
               FROM conversations c WHERE c.id=? AND c.user_id=?""",
            (conversation_id, user_id),
        ).fetchone()
        if row is None:
            return None
        return {
            "id": row["id"], "user_id": row["user_id"],
            "title": row["title"], "archived": bool(row["archived"]),
            "pinned": bool(row["pinned"]),
            "created_at": row["created_at"], "updated_at": row["updated_at"],
            "preview": row["preview"] or "",
        }

    def list_conversations(
        self,
        user_id: str,
        query: str = "",
        archived: bool | None = False,
    ) -> list[dict[str, object]]:
        clauses = ["c.user_id=?"]
        values: list[object] = [user_id]
        if archived is not None:
            clauses.append("c.archived=?")
            values.append(int(archived))
        if query.strip():
            like = f"%{query.strip()}%"
            clauses.append(
                """(c.title LIKE ? OR EXISTS (
                    SELECT 1 FROM conversation_messages m
                    WHERE m.conversation_id=c.id AND m.user_id=c.user_id
                      AND m.content LIKE ?
                ))""",
            )
            values.extend((like, like))
        rows = self._db().execute(
            """SELECT c.id, c.user_id, c.title, c.archived, c.pinned, c.created_at,
                      c.updated_at,
                      (SELECT m.content FROM conversation_messages m
                       WHERE m.conversation_id=c.id AND m.user_id=c.user_id
                       ORDER BY m.id DESC LIMIT 1) AS preview
               FROM conversations c WHERE """ + " AND ".join(clauses)
            + " ORDER BY c.pinned DESC, c.updated_at DESC, c.id DESC",
            values,
        ).fetchall()
        return [
            {
                "id": row["id"], "user_id": row["user_id"],
                "title": row["title"], "archived": bool(row["archived"]),
                "pinned": bool(row["pinned"]),
                "created_at": row["created_at"], "updated_at": row["updated_at"],
                "preview": row["preview"] or "",
            }
            for row in rows
        ]

    def update_conversation(
        self,
        conversation_id: str,
        user_id: str,
        *,
        title: str | None = None,
        archived: bool | None = None,
        pinned: bool | None = None,
    ) -> dict[str, object] | None:
        updates: list[str] = []
        values: list[object] = []
        if title is not None:
            updates.append("title=?")
            values.append(title.strip())
        if archived is not None:
            updates.append("archived=?")
            values.append(int(archived))
        if pinned is not None:
            updates.append("pinned=?")
            values.append(int(pinned))
        if updates:
            updates.append("updated_at=CURRENT_TIMESTAMP")
            values.extend((conversation_id, user_id))
            with self._lock, self._db() as connection:
                connection.execute(
                    f"UPDATE conversations SET {', '.join(updates)} "
                    "WHERE id=? AND user_id=?",
                    values,
                )
        return self.get_conversation(conversation_id, user_id)

    def fork_conversation(
        self, conversation_id: str, user_id: str, fork_id: str,
    ) -> dict[str, object] | None:
        with self._lock, self._db() as connection:
            source = connection.execute(
                """SELECT title, archived FROM conversations
                   WHERE id=? AND user_id=?""",
                (conversation_id, user_id),
            ).fetchone()
            if source is None:
                return None
            connection.execute(
                """INSERT INTO conversations(id, user_id, title, archived)
                   VALUES (?, ?, ?, 0)""",
                (fork_id, user_id, f"{source['title']} (fork)"[:120]),
            )
            message_id_map: dict[int, int] = {}
            messages = connection.execute(
                """SELECT id, role, content FROM conversation_messages
                   WHERE conversation_id=? AND user_id=? ORDER BY id""",
                (conversation_id, user_id),
            ).fetchall()
            for message in messages:
                cursor = connection.execute(
                    """INSERT INTO conversation_messages(
                           conversation_id, user_id, role, content
                       ) VALUES (?, ?, ?, ?)""",
                    (fork_id, user_id, message["role"], message["content"]),
                )
                message_id_map[int(message["id"])] = int(cursor.lastrowid)
            for old_message_id, new_message_id in message_id_map.items():
                attachments = connection.execute(
                    """SELECT id, project_id, name, kind, content_type,
                              extracted_text, image_base64
                       FROM conversation_attachments
                       WHERE conversation_id=? AND user_id=? AND message_id=?""",
                    (conversation_id, user_id, old_message_id),
                ).fetchall()
                for attachment in attachments:
                    new_id = str(uuid4())
                    connection.execute(
                        """INSERT INTO conversation_attachments(
                               id, user_id, project_id, conversation_id, message_id,
                               name, kind, content_type, extracted_text, image_base64
                           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            new_id, user_id, attachment["project_id"], fork_id,
                            new_message_id, attachment["name"], attachment["kind"],
                            attachment["content_type"], attachment["extracted_text"],
                            attachment["image_base64"],
                        ),
                    )
                    connection.execute(
                        """INSERT INTO attachment_terms(user_id, attachment_id, term)
                           SELECT user_id, ?, term FROM attachment_terms
                           WHERE user_id=? AND attachment_id=?""",
                        (new_id, user_id, attachment["id"]),
                    )
        return self.get_conversation(fork_id, user_id)

    def delete_conversation(self, conversation_id: str, user_id: str) -> bool:
        with self._lock, self._db() as connection:
            exists = connection.execute(
                "SELECT 1 FROM conversations WHERE id=? AND user_id=?",
                (conversation_id, user_id),
            ).fetchone()
            if exists is None:
                return False
            connection.execute(
                "DELETE FROM conversation_messages WHERE conversation_id=? AND user_id=?",
                (conversation_id, user_id),
            )
            connection.execute(
                "DELETE FROM memories WHERE conversation_id=? AND user_id=?",
                (conversation_id, user_id),
            )
            connection.execute(
                "DELETE FROM conversations WHERE id=? AND user_id=?",
                (conversation_id, user_id),
            )
        return True

    def insert_memory(self, record: Memory) -> None:
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO memories(
                    id, user_id, project_id, conversation_id, memory_type, content, source,
                    memory_timestamp, confidence, importance, scope, provenance
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (record.id, record.user_id, record.project_id, record.conversation_id, record.type,
                 record.content, record.source, record.timestamp.isoformat(), record.confidence,
                 record.importance, record.scope, json.dumps(record.provenance)),
            )

    def get_memory(self, memory_id: str, user_id: str) -> Memory | None:
        row = self._db().execute(
            "SELECT * FROM memories WHERE id=? AND user_id=?", (memory_id, user_id)
        ).fetchone()
        return self._memory_from_row(row) if row else None

    def list_memories(self, user_id: str, scope: str | None = None,
                      project_id: str | None = None,
                      conversation_id: str | None = None) -> list[Memory]:
        clauses = ["user_id=?"]
        values: list[str] = [user_id]
        if scope:
            clauses.append("scope=?")
            values.append(scope)
        if project_id:
            clauses.append("project_id=?")
            values.append(project_id)
        if conversation_id:
            clauses.append("conversation_id=?")
            values.append(conversation_id)
        rows = self._db().execute(
            f"SELECT * FROM memories WHERE {' AND '.join(clauses)} ORDER BY memory_timestamp DESC",
            values,
        ).fetchall()
        return [self._memory_from_row(row) for row in rows]

    def update_memory(self, record: Memory) -> bool:
        with self._lock, self._db():
            cursor = self._db().execute(
                """UPDATE memories SET project_id=?, conversation_id=?, memory_type=?, content=?,
                   source=?, memory_timestamp=?, confidence=?, importance=?, scope=?, provenance=?
                   WHERE id=? AND user_id=?""",
                (record.project_id, record.conversation_id, record.type, record.content, record.source,
                 record.timestamp.isoformat(), record.confidence, record.importance, record.scope,
                 json.dumps(record.provenance), record.id, record.user_id),
            )
        return cursor.rowcount == 1

    def delete_memory(self, memory_id: str, user_id: str) -> bool:
        with self._lock, self._db():
            cursor = self._db().execute(
                "DELETE FROM memories WHERE id=? AND user_id=?", (memory_id, user_id)
            )
        return cursor.rowcount == 1

    @staticmethod
    def _memory_from_row(row: sqlite3.Row) -> Memory:
        return Memory(
            id=row["id"], content=row["content"], type=row["memory_type"], source=row["source"],
            timestamp=datetime.fromisoformat(row["memory_timestamp"]), confidence=row["confidence"],
            importance=row["importance"], scope=row["scope"], provenance=json.loads(row["provenance"]),
            user_id=row["user_id"], project_id=row["project_id"], conversation_id=row["conversation_id"],
        )

    def create_task(self, task_id: str, user_id: str, title: str, status: str) -> None:
        with self._lock, self._db():
            self._db().execute("INSERT INTO tasks(id, user_id, title, status) VALUES (?, ?, ?, ?)",
                               (task_id, user_id, title, status))

    def audit_tool_execution(self, user_id: str, tool_name: str, action: str,
                             success: bool, error: str | None, input_summary: str) -> None:
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO tool_audit(user_id, tool_name, action, success, error, input_summary)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (user_id, tool_name, action, int(success), error, input_summary),
            )

    def list_tool_audit(self, user_id: str) -> list[dict[str, object]]:
        rows = self._db().execute(
            "SELECT user_id, tool_name, action, success, error, input_summary, created_at "
            "FROM tool_audit WHERE user_id=? ORDER BY id", (user_id,)
        ).fetchall()
        return [dict(row) for row in rows]

    def insert_terminal_execution(self, execution: TerminalExecution) -> None:
        now_iso = execution.created_at.isoformat() if execution.created_at else datetime.now(UTC).isoformat()
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO terminal_executions(
                   id, project_id, user_id, command, working_directory, risk_score,
                   risk_classification, timeout_seconds, approval_required, state, preview,
                   stdout, stderr, exit_code, created_at, started_at, finished_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (execution.id, execution.project_id, execution.user_id, json.dumps(execution.command),
                 execution.working_directory, execution.risk_score, execution.risk_classification,
                 execution.timeout_seconds, int(execution.approval_required), execution.state.value,
                 execution.preview, execution.stdout, execution.stderr, execution.exit_code,
                 now_iso,
                 execution.started_at.isoformat() if execution.started_at else None,
                 execution.finished_at.isoformat() if execution.finished_at else None),
            )
            self._db().execute(
                """INSERT INTO project_activity_timestamps(user_id, project_id, last_worked_at, source)
                   VALUES (?, ?, ?, 'terminal_preview')
                   ON CONFLICT(user_id, project_id) DO UPDATE SET
                   last_worked_at=excluded.last_worked_at, source=excluded.source""",
                (execution.user_id, execution.project_id, now_iso),
            )

    def get_terminal_execution(self, execution_id: str, user_id: str) -> TerminalExecution | None:
        row = self._db().execute(
            "SELECT * FROM terminal_executions WHERE id=? AND user_id=?",
            (execution_id, user_id),
        ).fetchone()
        return self._terminal_from_row(row) if row else None

    def set_terminal_execution_state(self, execution_id: str, user_id: str, state: str,
                                     stdout: str | None = None, stderr: str | None = None,
                                     exit_code: int | None = None, started_at: str | None = None,
                                     finished_at: str | None = None) -> TerminalExecution:
        with self._lock, self._db():
            cursor = self._db().execute(
                """UPDATE terminal_executions SET state=?,
                   stdout=COALESCE(?, stdout), stderr=COALESCE(?, stderr),
                   exit_code=COALESCE(?, exit_code), started_at=COALESCE(?, started_at),
                   finished_at=COALESCE(?, finished_at)
                   WHERE id=? AND user_id=?""",
                (state, stdout, stderr, exit_code, started_at, finished_at, execution_id, user_id),
            )
        if cursor.rowcount != 1:
            raise LookupError(execution_id)
        updated = self.get_terminal_execution(execution_id, user_id)  # type: ignore[return-value]
        if updated is not None:
            self.touch_project_activity(
                user_id, updated.project_id, source=f"terminal_{state.lower()}",
            )
        return updated

    def append_terminal_log(self, execution_id: str, stream: str, line: str) -> None:
        with self._lock, self._db():
            self._db().execute(
                "INSERT INTO terminal_logs(execution_id, stream, line) VALUES (?, ?, ?)",
                (execution_id, stream, line),
            )

    def list_terminal_logs(self, execution_id: str, user_id: str) -> list[dict[str, str]]:
        rows = self._db().execute(
            """SELECT stream, line, created_at FROM terminal_logs
               WHERE execution_id=? AND EXISTS(
                 SELECT 1 FROM terminal_executions WHERE id=? AND user_id=?
               ) ORDER BY id""",
            (execution_id, execution_id, user_id),
        ).fetchall()
        return [dict(row) for row in rows]

    def list_terminal_history(self, project_id: str, user_id: str) -> list[TerminalExecution]:
        rows = self._db().execute(
            "SELECT * FROM terminal_executions WHERE project_id=? AND user_id=? ORDER BY created_at DESC",
            (project_id, user_id),
        ).fetchall()
        return [self._terminal_from_row(row) for row in rows]

    def list_terminal_history_for_user(self, user_id: str) -> list[TerminalExecution]:
        rows = self._db().execute(
            "SELECT * FROM terminal_executions WHERE user_id=? ORDER BY created_at DESC LIMIT 200",
            (user_id,),
        ).fetchall()
        return [self._terminal_from_row(row) for row in rows]

    def list_pending_approvals(self, user_id: str) -> list[dict[str, object]]:
        rows = self._db().execute(
            """SELECT 'plan' AS kind, p.id, p.project_id, p.goal AS title, p.state,
                      p.updated_at AS created_at, r.id AS runtime_id, NULL AS coding_action_id
               FROM plans p
               LEFT JOIN coding_sessions c ON c.plan_id=p.id AND c.user_id=p.user_id
               LEFT JOIN runtime_sessions r ON r.coding_session_id=c.id AND r.user_id=p.user_id
               WHERE p.user_id=? AND p.state='AWAITING_APPROVAL'
               UNION ALL
               SELECT 'terminal', t.id, t.project_id, t.command, t.state, t.created_at,
                      r.id AS runtime_id, ca.id AS coding_action_id
               FROM terminal_executions t
               LEFT JOIN coding_actions ca ON ca.terminal_execution_id=t.id AND ca.user_id=t.user_id
               LEFT JOIN coding_sessions c ON c.id=ca.session_id AND c.user_id=ca.user_id
               LEFT JOIN runtime_sessions r ON r.coding_session_id=c.id AND r.user_id=c.user_id
               WHERE t.user_id=? AND t.state='PENDING'
               UNION ALL
               SELECT 'changeset', ch.id, ch.project_id, ch.path, ch.approval_state,
                      ch.created_at, r.id AS runtime_id, ca.id AS coding_action_id
               FROM changesets ch
               LEFT JOIN coding_actions ca ON ca.changeset_id=ch.id AND ca.user_id=ch.user_id
               LEFT JOIN coding_sessions c ON c.id=ca.session_id AND c.user_id=ca.user_id
               LEFT JOIN runtime_sessions r ON r.coding_session_id=c.id AND r.user_id=c.user_id
               WHERE ch.user_id=? AND ch.approval_state='PENDING'
               UNION ALL
               SELECT 'runtime_execution', r.id, r.project_id, r.goal, r.state,
                      r.updated_at, r.id AS runtime_id, NULL AS coding_action_id
               FROM runtime_sessions r
               JOIN coding_sessions c ON c.id=r.coding_session_id AND c.user_id=r.user_id
               WHERE r.user_id=? AND r.state='RUNNING'
                 AND EXISTS (
                     SELECT 1 FROM coding_actions a
                     WHERE a.session_id=c.id AND a.user_id=c.user_id
                       AND a.kind IN ('FILE_CHANGE','VERIFICATION')
                 )
                 AND NOT EXISTS (
                     SELECT 1 FROM coding_actions a
                     WHERE a.session_id=c.id AND a.user_id=c.user_id
                       AND a.kind IN ('FILE_CHANGE','VERIFICATION')
                       AND a.state!='APPROVED'
                 )
               ORDER BY 6 DESC""",
            (user_id, user_id, user_id, user_id),
        ).fetchall()
        return [dict(row) for row in rows]

    def expire_pending_approvals(
        self, timeout_seconds: int, now: datetime | None = None,
    ) -> list[dict[str, object]]:
        current_time = now or datetime.now(UTC)
        cutoff = (current_time - timedelta(seconds=timeout_seconds)).isoformat()
        expired_at = current_time.isoformat()
        with self._lock, self._db() as connection:
            rows = connection.execute(
                """SELECT 'plan' AS kind, id, user_id, created_at
                   FROM plans WHERE state='AWAITING_APPROVAL'
                     AND julianday(updated_at) <= julianday(?)
                   UNION ALL
                   SELECT 'terminal', id, user_id, created_at
                   FROM terminal_executions WHERE state='PENDING'
                     AND julianday(created_at) <= julianday(?)
                   UNION ALL
                   SELECT 'changeset', id, user_id, created_at
                   FROM changesets WHERE approval_state='PENDING'
                     AND julianday(created_at) <= julianday(?)
                   UNION ALL
                   SELECT 'runtime_execution', r.id, r.user_id, r.updated_at
                   FROM runtime_sessions r
                   JOIN coding_sessions c
                     ON c.id=r.coding_session_id AND c.user_id=r.user_id
                   WHERE r.state='RUNNING' AND julianday(r.updated_at) <= julianday(?)
                     AND EXISTS (
                       SELECT 1 FROM coding_actions a
                       WHERE a.session_id=c.id AND a.user_id=c.user_id
                         AND a.kind IN ('FILE_CHANGE','VERIFICATION')
                     )
                     AND NOT EXISTS (
                       SELECT 1 FROM coding_actions a
                       WHERE a.session_id=c.id AND a.user_id=c.user_id
                         AND a.kind IN ('FILE_CHANGE','VERIFICATION')
                         AND a.state!='APPROVED'
                     )""",
                (cutoff, cutoff, cutoff, cutoff),
            ).fetchall()
            updates = {
                "plan": (
                    "UPDATE plans SET state='EXPIRED', updated_at=? "
                    "WHERE id=? AND user_id=? AND state='AWAITING_APPROVAL'"
                ),
                "terminal": (
                    "UPDATE terminal_executions SET state='EXPIRED', finished_at=? "
                    "WHERE id=? AND user_id=? AND state='PENDING'"
                ),
                "changeset": (
                    "UPDATE changesets SET approval_state='EXPIRED' "
                    "WHERE id=? AND user_id=? AND approval_state='PENDING'"
                ),
                "runtime_execution": (
                    "UPDATE runtime_sessions SET state='EXPIRED', "
                    "failure_reason='Approval expired; request fresh approval before execution.', "
                    "updated_at=? WHERE id=? AND user_id=? AND state='RUNNING'"
                ),
            }
            expired: list[dict[str, object]] = []
            for row in rows:
                kind = str(row["kind"])
                if kind == "changeset":
                    cursor = connection.execute(
                        updates[kind], (row["id"], row["user_id"]),
                    )
                else:
                    cursor = connection.execute(
                        updates[kind], (expired_at, row["id"], row["user_id"]),
                    )
                if cursor.rowcount:
                    expired.append({
                        "kind": kind,
                        "id": row["id"],
                        "user_id": row["user_id"],
                        "expired_at": expired_at,
                    })
            return expired

    def list_project_modifications(self, project_id: str, user_id: str) -> list[dict[str, object]]:
        rows = self._db().execute(
            """SELECT id, operation, path, risk_classification, approval_state,
                      created_at, executed_at
               FROM changesets WHERE project_id=? AND user_id=?
               ORDER BY created_at DESC LIMIT 50""",
            (project_id, user_id),
        ).fetchall()
        return [dict(row) for row in rows]

    def insert_plan(self, plan: Plan) -> None:
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO plans(
                   id, project_id, user_id, goal, state, summary, checkpoint_step_id,
                   failure_reason, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (plan.id, plan.project_id, plan.user_id, plan.goal, plan.state.value, plan.summary,
                 plan.checkpoint_step_id, plan.failure_reason, plan.created_at.isoformat(),
                 plan.updated_at.isoformat()),
            )
            self._db().executemany(
                """INSERT INTO plan_steps(
                   id, plan_id, sequence, title, description, action_type, action_payload,
                   dependencies, requires_approval, state, result, error
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (step.id, step.plan_id, step.sequence, step.title, step.description,
                     step.action_type, json.dumps(step.action_payload), json.dumps(step.dependencies),
                     int(step.requires_approval), step.state.value,
                     json.dumps(step.result) if step.result is not None else None, step.error)
                    for step in plan.steps
                ],
            )

    def get_plan(self, plan_id: str, user_id: str) -> Plan | None:
        row = self._db().execute(
            "SELECT * FROM plans WHERE id=? AND user_id=?", (plan_id, user_id)
        ).fetchone()
        return self._plan_from_row(row) if row else None

    def list_plans(self, project_id: str, user_id: str) -> list[Plan]:
        rows = self._db().execute(
            "SELECT * FROM plans WHERE project_id=? AND user_id=? ORDER BY created_at DESC",
            (project_id, user_id),
        ).fetchall()
        return [self._plan_from_row(row) for row in rows]

    def set_plan_state(self, plan_id: str, user_id: str, state: str,
                       failure_reason: str | None = None,
                       summary: str | None = None) -> Plan:
        with self._lock, self._db():
            cursor = self._db().execute(
                """UPDATE plans SET state=?, failure_reason=?,
                   summary=COALESCE(?, summary), updated_at=?
                   WHERE id=? AND user_id=?""",
                (state, failure_reason, summary, datetime.now().astimezone().isoformat(),
                 plan_id, user_id),
            )
        if cursor.rowcount != 1:
            raise LookupError(plan_id)
        return self.get_plan(plan_id, user_id)  # type: ignore[return-value]

    def update_plan_step(self, plan_id: str, user_id: str, step_id: str, state: str,
                         result: dict | None = None, error: str | None = None) -> Plan:
        with self._lock, self._db():
            cursor = self._db().execute(
                """UPDATE plan_steps SET state=?, result=?, error=?
                   WHERE id=? AND plan_id=? AND EXISTS(
                     SELECT 1 FROM plans WHERE id=? AND user_id=?
                   )""",
                (state, json.dumps(result) if result is not None else None, error,
                 step_id, plan_id, plan_id, user_id),
            )
        if cursor.rowcount != 1:
            raise LookupError(step_id)
        return self.get_plan(plan_id, user_id)  # type: ignore[return-value]

    def set_plan_checkpoint(self, plan_id: str, user_id: str, step_id: str) -> Plan:
        with self._lock, self._db():
            cursor = self._db().execute(
                "UPDATE plans SET checkpoint_step_id=?, updated_at=? WHERE id=? AND user_id=?",
                (step_id, datetime.now().astimezone().isoformat(), plan_id, user_id),
            )
        if cursor.rowcount != 1:
            raise LookupError(plan_id)
        return self.get_plan(plan_id, user_id)  # type: ignore[return-value]

    def _plan_from_row(self, row: sqlite3.Row) -> Plan:
        steps = self._db().execute(
            "SELECT * FROM plan_steps WHERE plan_id=? ORDER BY sequence", (row["id"],)
        ).fetchall()
        return Plan(
            id=row["id"], project_id=row["project_id"], user_id=row["user_id"],
            goal=row["goal"], state=PlanState(row["state"]), summary=row["summary"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            checkpoint_step_id=row["checkpoint_step_id"], failure_reason=row["failure_reason"],
            steps=[
                PlanStep(
                    id=item["id"], plan_id=item["plan_id"], sequence=item["sequence"],
                    title=item["title"], description=item["description"],
                    action_type=item["action_type"], action_payload=json.loads(item["action_payload"]),
                    dependencies=json.loads(item["dependencies"]),
                    requires_approval=bool(item["requires_approval"]),
                    state=StepState(item["state"]),
                    result=json.loads(item["result"]) if item["result"] else None,
                    error=item["error"],
                )
                for item in steps
            ],
        )

    def insert_execution_run(self, run: ExecutionRun) -> None:
                with self._lock, self._db():
                    self._db().execute(
                        """INSERT INTO execution_runs(
                           id, plan_id, project_id, user_id, state, attempt, max_attempts,
                           summary, failure_reason, created_at, updated_at, completed_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (run.id, run.plan_id, run.project_id, run.user_id, run.state.value,
                         run.attempt, run.max_attempts, run.summary, run.failure_reason,
                         run.created_at.isoformat(), run.updated_at.isoformat(),
                         run.completed_at.isoformat() if run.completed_at else None),
                    )

    def get_execution_run(self, run_id: str, user_id: str) -> ExecutionRun | None:
                row = self._db().execute(
                    "SELECT * FROM execution_runs WHERE id=? AND user_id=?", (run_id, user_id),
                ).fetchone()
                return self._execution_run_from_row(row) if row else None

    def get_active_execution_run(self, plan_id: str, user_id: str) -> ExecutionRun | None:
                row = self._db().execute(
                    """SELECT * FROM execution_runs
                       WHERE plan_id=? AND user_id=? AND state IN (?, ?, ?, ?)
                       ORDER BY created_at DESC LIMIT 1""",
                    (plan_id, user_id, RunState.PENDING.value, RunState.RUNNING.value,
                     RunState.PAUSED.value, RunState.REPLANNING.value),
                ).fetchone()
                return self._execution_run_from_row(row) if row else None

    def set_execution_run_state(self, run_id: str, user_id: str, state: str,
                                        summary: str | None = None,
                                        failure_reason: str | None = None) -> ExecutionRun:
                completed_at = datetime.now().astimezone().isoformat() if state in {
                    RunState.COMPLETED.value, RunState.CANCELLED.value,
                } else None
                with self._lock, self._db():
                    cursor = self._db().execute(
                        """UPDATE execution_runs SET state=?, summary=COALESCE(?, summary),
                           failure_reason=?, updated_at=?, completed_at=?
                           WHERE id=? AND user_id=?""",
                        (state, summary, failure_reason, datetime.now().astimezone().isoformat(),
                         completed_at, run_id, user_id),
                    )
                if cursor.rowcount != 1:
                    raise LookupError(run_id)
                return self.get_execution_run(run_id, user_id)  # type: ignore[return-value]

    def increment_execution_attempt(self, run_id: str, user_id: str) -> ExecutionRun:
                with self._lock, self._db():
                    cursor = self._db().execute(
                        """UPDATE execution_runs SET attempt=attempt+1, updated_at=?
                           WHERE id=? AND user_id=?""",
                        (datetime.now().astimezone().isoformat(), run_id, user_id),
                    )
                if cursor.rowcount != 1:
                    raise LookupError(run_id)
                return self.get_execution_run(run_id, user_id)  # type: ignore[return-value]

    def insert_execution_event(self, event: ExecutionAuditEvent) -> None:
                with self._lock, self._db():
                    self._db().execute(
                        """INSERT INTO execution_events(
                           id, run_id, plan_id, user_id, event_type, step_id, details, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                        (event.id, event.run_id, event.plan_id, event.user_id, event.event_type,
                         event.step_id, json.dumps(event.details), event.created_at.isoformat()),
                    )

    def list_execution_events(self, run_id: str, user_id: str) -> list[ExecutionAuditEvent]:
                rows = self._db().execute(
                    "SELECT * FROM execution_events WHERE run_id=? AND user_id=? ORDER BY created_at",
                    (run_id, user_id),
                ).fetchall()
                return [
                    ExecutionAuditEvent(
                        id=row["id"], run_id=row["run_id"], plan_id=row["plan_id"],
                        user_id=row["user_id"], event_type=row["event_type"], step_id=row["step_id"],
                        details=json.loads(row["details"]),
                        created_at=datetime.fromisoformat(row["created_at"]),
                    )
                    for row in rows
                ]

    @staticmethod
    def _execution_run_from_row(row: sqlite3.Row) -> ExecutionRun:
                return ExecutionRun(
                    id=row["id"], plan_id=row["plan_id"], project_id=row["project_id"],
                    user_id=row["user_id"], state=RunState(row["state"]), attempt=row["attempt"],
                    max_attempts=row["max_attempts"], summary=row["summary"],
                    failure_reason=row["failure_reason"],
                    created_at=datetime.fromisoformat(row["created_at"]),
                    updated_at=datetime.fromisoformat(row["updated_at"]),
                    completed_at=datetime.fromisoformat(row["completed_at"])
                    if row["completed_at"] else None,
                )

    def insert_coding_session(self, session: CodingSession) -> None:
                with self._lock, self._db():
                    self._db().execute(
                        """INSERT INTO coding_sessions(
                           id, project_id, user_id, goal, state, plan_id, analysis, summary,
                           failure_reason, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (session.id, session.project_id, session.user_id, session.goal,
                         session.state.value, session.plan_id,
                         json.dumps(session.analysis) if session.analysis is not None else None,
                         session.summary, session.failure_reason, session.created_at.isoformat(),
                         session.updated_at.isoformat()),
                    )

    def get_coding_session(self, session_id: str, user_id: str) -> CodingSession | None:
                row = self._db().execute(
                    "SELECT * FROM coding_sessions WHERE id=? AND user_id=?",
                    (session_id, user_id),
                ).fetchone()
                return self._coding_session_from_row(row) if row else None

    def update_coding_session(self, session_id: str, user_id: str, state: str,
                                      plan_id: str | None = None, analysis: dict | None = None,
                                      summary: str | None = None,
                                      failure_reason: str | None = None) -> CodingSession:
                with self._lock, self._db():
                    cursor = self._db().execute(
                        """UPDATE coding_sessions SET state=?, plan_id=COALESCE(?, plan_id),
                           analysis=COALESCE(?, analysis), summary=COALESCE(?, summary),
                           failure_reason=?, updated_at=? WHERE id=? AND user_id=?""",
                        (state, plan_id, json.dumps(analysis) if analysis is not None else None,
                         summary, failure_reason, datetime.now().astimezone().isoformat(),
                         session_id, user_id),
                    )
                if cursor.rowcount != 1:
                    raise LookupError(session_id)
                return self.get_coding_session(session_id, user_id)  # type: ignore[return-value]

    def insert_coding_action(self, action: CodingAction) -> None:
                with self._lock, self._db():
                    self._db().execute(
                        """INSERT INTO coding_actions(
                           id, session_id, project_id, user_id, kind, state, description,
                           changeset_id, terminal_execution_id, result, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (action.id, action.session_id, action.project_id, action.user_id,
                         action.kind.value, action.state.value, action.description,
                         action.changeset_id, action.terminal_execution_id,
                         json.dumps(action.result) if action.result is not None else None,
                         action.created_at.isoformat(), action.updated_at.isoformat()),
                    )

    def get_coding_action(self, action_id: str, user_id: str) -> CodingAction | None:
                row = self._db().execute(
                    "SELECT * FROM coding_actions WHERE id=? AND user_id=?", (action_id, user_id),
                ).fetchone()
                return self._coding_action_from_row(row) if row else None

    def list_coding_actions(self, session_id: str, user_id: str) -> list[CodingAction]:
                rows = self._db().execute(
                    """SELECT * FROM coding_actions WHERE session_id=? AND user_id=?
                       ORDER BY created_at""",
                    (session_id, user_id),
                ).fetchall()
                return [self._coding_action_from_row(row) for row in rows]

    def set_coding_action_state(self, action_id: str, user_id: str, state: str,
                                        result: dict | None = None) -> CodingAction:
                with self._lock, self._db():
                    cursor = self._db().execute(
                        """UPDATE coding_actions SET state=?, result=COALESCE(?, result),
                           updated_at=? WHERE id=? AND user_id=?""",
                        (state, json.dumps(result) if result is not None else None,
                         datetime.now().astimezone().isoformat(), action_id, user_id),
                    )
                if cursor.rowcount != 1:
                    raise LookupError(action_id)
                return self.get_coding_action(action_id, user_id)  # type: ignore[return-value]

    @staticmethod
    def _coding_session_from_row(row: sqlite3.Row) -> CodingSession:
                return CodingSession(
                    id=row["id"], project_id=row["project_id"], user_id=row["user_id"],
                    goal=row["goal"], state=CodingSessionState(row["state"]),
                    plan_id=row["plan_id"], analysis=json.loads(row["analysis"])
                    if row["analysis"] else None, summary=row["summary"],
                    failure_reason=row["failure_reason"],
                    created_at=datetime.fromisoformat(row["created_at"]),
                    updated_at=datetime.fromisoformat(row["updated_at"]),
                )

    @staticmethod
    def _coding_action_from_row(row: sqlite3.Row) -> CodingAction:
                return CodingAction(
                    id=row["id"], session_id=row["session_id"], project_id=row["project_id"],
                    user_id=row["user_id"], kind=CodingActionKind(row["kind"]),
                    state=CodingActionState(row["state"]), description=row["description"],
                    changeset_id=row["changeset_id"],
                    terminal_execution_id=row["terminal_execution_id"],
                    result=json.loads(row["result"]) if row["result"] else None,
                    created_at=datetime.fromisoformat(row["created_at"]),
                    updated_at=datetime.fromisoformat(row["updated_at"]),
                )

    def insert_runtime_session(self, session: RuntimeSession) -> None:
                with self._lock, self._db():
                    self._db().execute(
                        """INSERT INTO runtime_sessions(
                           id, project_id, user_id, goal, state, coding_session_id, context,
                           summary, failure_reason, repair_attempts, max_repair_attempts,
                           created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (session.id, session.project_id, session.user_id, session.goal,
                         session.state.value, session.coding_session_id,
                         json.dumps(session.context) if session.context is not None else None,
                         session.summary, session.failure_reason, session.repair_attempts,
                         session.max_repair_attempts, session.created_at.isoformat(),
                         session.updated_at.isoformat()),
                    )

    def get_runtime_session(self, runtime_id: str, user_id: str) -> RuntimeSession | None:
                row = self._db().execute(
                    "SELECT * FROM runtime_sessions WHERE id=? AND user_id=?",
                    (runtime_id, user_id),
                ).fetchone()
                return self._runtime_session_from_row(row) if row else None

    def list_runtime_sessions_for_user(self, user_id: str) -> list[RuntimeSession]:
                rows = self._db().execute(
                    """SELECT * FROM runtime_sessions WHERE user_id=?
                       ORDER BY updated_at DESC LIMIT 200""",
                    (user_id,),
                ).fetchall()
                return [self._runtime_session_from_row(row) for row in rows]

    def update_runtime_session(self, runtime_id: str, user_id: str, state: str,
                                       coding_session_id: str | None = None,
                                       context: dict | None = None, summary: str | None = None,
                                       failure_reason: str | None = None,
                                       repair_attempts: int | None = None) -> RuntimeSession:
                with self._lock, self._db():
                    cursor = self._db().execute(
                        """UPDATE runtime_sessions SET state=?,
                           coding_session_id=COALESCE(?, coding_session_id),
                           context=COALESCE(?, context), summary=COALESCE(?, summary),
                           failure_reason=?, repair_attempts=COALESCE(?, repair_attempts),
                           updated_at=? WHERE id=? AND user_id=?""",
                        (state, coding_session_id,
                         json.dumps(context) if context is not None else None, summary,
                         failure_reason, repair_attempts, datetime.now().astimezone().isoformat(),
                         runtime_id, user_id),
                    )
                if cursor.rowcount != 1:
                    raise LookupError(runtime_id)
                return self.get_runtime_session(runtime_id, user_id)  # type: ignore[return-value]

    def insert_runtime_event(self, event: RuntimeEvent) -> None:
                with self._lock, self._db():
                    self._db().execute(
                        """INSERT INTO runtime_events(
                           id, runtime_id, user_id, event_type, details, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?)""",
                        (event.id, event.runtime_id, event.user_id, event.event_type,
                         json.dumps(event.details), event.created_at.isoformat()),
                    )

    def list_runtime_events(self, runtime_id: str, user_id: str) -> list[RuntimeEvent]:
                rows = self._db().execute(
                    """SELECT * FROM runtime_events WHERE runtime_id=? AND user_id=?
                       ORDER BY created_at""",
                    (runtime_id, user_id),
                ).fetchall()
                return [
                    RuntimeEvent(
                        id=row["id"], runtime_id=row["runtime_id"], user_id=row["user_id"],
                        event_type=row["event_type"], details=json.loads(row["details"]),
                        created_at=datetime.fromisoformat(row["created_at"]),
                    )
                    for row in rows
                ]

    @staticmethod
    def _runtime_session_from_row(row: sqlite3.Row) -> RuntimeSession:
                return RuntimeSession(
                    id=row["id"], project_id=row["project_id"], user_id=row["user_id"],
                    goal=row["goal"], state=RuntimeState(row["state"]),
                    coding_session_id=row["coding_session_id"],
                    context=json.loads(row["context"]) if row["context"] else None,
                    summary=row["summary"], failure_reason=row["failure_reason"],
                    repair_attempts=row["repair_attempts"],
                    max_repair_attempts=row["max_repair_attempts"],
                    created_at=datetime.fromisoformat(row["created_at"]),
                    updated_at=datetime.fromisoformat(row["updated_at"]),
                )

    def insert_agent_request(self, request: AgentRequest) -> None:
                with self._lock, self._db():
                    self._db().execute(
                        """INSERT INTO agent_requests(
                           id, user_id, message, project_id, intent, status, response,
                           runtime_id, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (request.id, request.user_id, request.message, request.project_id,
                         request.intent.value, request.status,
                         json.dumps(request.response) if request.response is not None else None,
                         request.runtime_id, request.created_at.isoformat()),
                    )

    def get_agent_request(self, request_id: str, user_id: str) -> AgentRequest | None:
                row = self._db().execute(
                    "SELECT * FROM agent_requests WHERE id=? AND user_id=?",
                    (request_id, user_id),
                ).fetchone()
                return self._agent_request_from_row(row) if row else None

    def update_agent_request(self, request_id: str, user_id: str, status: str,
                                     response: dict | None = None,
                                     runtime_id: str | None = None) -> AgentRequest:
                with self._lock, self._db():
                    cursor = self._db().execute(
                        """UPDATE agent_requests SET status=?, response=COALESCE(?, response),
                           runtime_id=COALESCE(?, runtime_id)
                           WHERE id=? AND user_id=?""",
                        (status, json.dumps(response) if response is not None else None,
                         runtime_id, request_id, user_id),
                    )
                if cursor.rowcount != 1:
                    raise LookupError(request_id)
                return self.get_agent_request(request_id, user_id)  # type: ignore[return-value]

    @staticmethod
    def _agent_request_from_row(row: sqlite3.Row) -> AgentRequest:
                return AgentRequest(
                    id=row["id"], user_id=row["user_id"], message=row["message"],
                    project_id=row["project_id"], intent=Intent(row["intent"]),
                    status=row["status"], response=json.loads(row["response"])
                    if row["response"] else None, runtime_id=row["runtime_id"],
                    created_at=datetime.fromisoformat(row["created_at"]),
                )
    @staticmethod
    def _terminal_from_row(row: sqlite3.Row) -> TerminalExecution:
        return TerminalExecution(
            id=row["id"], project_id=row["project_id"], user_id=row["user_id"],
            command=json.loads(row["command"]), working_directory=row["working_directory"],
            risk_score=row["risk_score"], risk_classification=row["risk_classification"],
            timeout_seconds=row["timeout_seconds"], approval_required=bool(row["approval_required"]),
            state=ExecutionState(row["state"]), preview=row["preview"], stdout=row["stdout"],
            stderr=row["stderr"], exit_code=row["exit_code"],
            created_at=datetime.fromisoformat(row["created_at"]),
            started_at=datetime.fromisoformat(row["started_at"]) if row["started_at"] else None,
            finished_at=datetime.fromisoformat(row["finished_at"]) if row["finished_at"] else None,
        )

    def insert_project(self, project: Project) -> None:
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO projects(
                   id, user_id, name, root_path, repository_root, languages, frameworks,
                   package_managers, is_git_repository, summary, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (project.id, project.user_id, project.name, project.root_path, project.repository_root,
                 json.dumps(project.languages), json.dumps(project.frameworks),
                 json.dumps(project.package_managers), int(project.is_git_repository), project.summary,
                 int(project.is_active), project.created_at.isoformat(), project.updated_at.isoformat()),
            )
            self._db().execute(
                """INSERT INTO project_activity_timestamps(user_id, project_id, last_worked_at, source)
                   VALUES (?, ?, ?, 'project_registered')
                   ON CONFLICT(user_id, project_id) DO UPDATE SET
                   last_worked_at=excluded.last_worked_at, source=excluded.source""",
                (project.user_id, project.id, project.updated_at.isoformat()),
            )

    def get_project(self, project_id: str, user_id: str) -> Project | None:
        row = self._db().execute(
            "SELECT * FROM projects WHERE id=? AND user_id=?", (project_id, user_id)
        ).fetchone()
        return self._project_from_row(row) if row else None

    def list_projects(self, user_id: str) -> list[Project]:
        rows = self._db().execute(
            "SELECT * FROM projects WHERE user_id=? ORDER BY name", (user_id,)
        ).fetchall()
        return [self._project_from_row(row) for row in rows]

    def list_all_projects(self) -> list[Project]:
        rows = self._db().execute("SELECT * FROM projects ORDER BY name").fetchall()
        return [self._project_from_row(row) for row in rows]

    def list_project_file_hashes(self, project_id: str) -> dict[str, str]:
        rows = self._db().execute(
            "SELECT path, content_hash FROM project_files WHERE project_id=?",
            (project_id,),
        ).fetchall()
        return {str(row["path"]): str(row["content_hash"] or "") for row in rows}

    def delete_project(self, project_id: str, user_id: str) -> bool:
        with self._lock, self._db():
            project = self._db().execute(
                "SELECT is_active FROM projects WHERE id=? AND user_id=?",
                (project_id, user_id),
            ).fetchone()
            cursor = self._db().execute(
                "DELETE FROM projects WHERE id=? AND user_id=?", (project_id, user_id)
            )
            if cursor.rowcount == 1:
                self._db().execute(
                    "DELETE FROM autonomous_workflows WHERE project_id=? AND user_id=?",
                    (project_id, user_id),
                )
            if cursor.rowcount == 1 and project and project["is_active"]:
                replacement = self._db().execute(
                    "SELECT id FROM projects WHERE user_id=? ORDER BY name, id LIMIT 1",
                    (user_id,),
                ).fetchone()
                if replacement:
                    self._db().execute(
                        "UPDATE projects SET is_active=1, updated_at=? WHERE id=?",
                        (datetime.now().astimezone().isoformat(), replacement["id"]),
                    )
        return cursor.rowcount == 1

    def set_active_project(self, project_id: str, user_id: str) -> Project:
        if self.get_project(project_id, user_id) is None:
            raise LookupError(project_id)
        with self._lock, self._db():
            self._db().execute("UPDATE projects SET is_active=0 WHERE user_id=?", (user_id,))
            self._db().execute(
                "UPDATE projects SET is_active=1, updated_at=? WHERE id=? AND user_id=?",
                (datetime.now().astimezone().isoformat(), project_id, user_id),
            )
        return self.get_project(project_id, user_id)  # type: ignore[return-value]

    def update_project_summary(self, project_id: str, user_id: str, summary: str) -> Project:
        with self._lock, self._db():
            cursor = self._db().execute(
                "UPDATE projects SET summary=?, updated_at=? WHERE id=? AND user_id=?",
                (summary, datetime.now().astimezone().isoformat(), project_id, user_id),
            )
        if cursor.rowcount != 1:
            raise LookupError(project_id)
        return self.get_project(project_id, user_id)  # type: ignore[return-value]

    def update_project_profile(self, project_id: str, user_id: str,
                               languages: list[str], frameworks: list[str],
                               package_managers: list[str], is_git_repository: bool,
                               summary: str) -> Project:
        with self._lock, self._db():
            cursor = self._db().execute(
                """UPDATE projects SET languages=?, frameworks=?, package_managers=?,
                   is_git_repository=?, summary=?, updated_at=?
                   WHERE id=? AND user_id=?""",
                (json.dumps(languages), json.dumps(frameworks), json.dumps(package_managers),
                 int(is_git_repository), summary, datetime.now().astimezone().isoformat(),
                 project_id, user_id),
            )
        if cursor.rowcount != 1:
            raise LookupError(project_id)
        return self.get_project(project_id, user_id)  # type: ignore[return-value]

    def replace_project_analysis(self, project_id: str, files: list[ProjectFile],
                                 dependencies: list[ProjectDependency],
                                 symbols: list[ProjectSymbol] | None = None,
                                 dependency_edges: list[ProjectDependencyEdge] | None = None,
                                 semantic_edges=None, inheritances=None) -> None:
        with self._lock, self._db():
            self._db().execute("DELETE FROM project_files WHERE project_id=?", (project_id,))
            self._db().execute("DELETE FROM project_dependencies WHERE project_id=?", (project_id,))
            self._db().execute("DELETE FROM project_symbols WHERE project_id=?", (project_id,))
            self._db().execute("DELETE FROM project_dependency_edges WHERE project_id=?", (project_id,))
            self._db().execute("DELETE FROM project_semantic_edges WHERE project_id=?", (project_id,))
            self._db().execute("DELETE FROM project_inheritance WHERE project_id=?", (project_id,))
            self._db().executemany(
                """INSERT INTO project_files
                   (project_id, path, kind, language, is_entry_point, is_configuration, content_hash)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [(f.project_id, f.path, f.kind, f.language, int(f.is_entry_point),
                  int(f.is_configuration), f.content_hash) for f in files],
            )
            self._db().executemany(
                "INSERT INTO project_dependencies(project_id, name, version, source_file, dependency_type) VALUES (?, ?, ?, ?, ?)",
                [(d.project_id, d.name, d.version, d.source_file, d.dependency_type) for d in dependencies],
            )
            self._db().executemany(
                """INSERT INTO project_symbols
                   (project_id, file_path, name, kind, line, signature)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                [(project_id, s.file_path, s.name, s.kind, s.line, s.signature)
                 for s in symbols or []],
            )
            self._db().executemany(
                """INSERT INTO project_dependency_edges
                   (project_id, source_path, target_path, import_name)
                   VALUES (?, ?, ?, ?)""",
                [(project_id, e.source_path, e.target_path, e.import_name)
                 for e in dependency_edges or []],
            )
            self._db().executemany(
                """INSERT INTO project_semantic_edges
                   (project_id, source_file, source_symbol, target_file, target_symbol, kind, line, confidence)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                [(project_id, e.source_file, e.source_symbol, e.target_file, e.target_symbol,
                  e.kind, e.line, e.confidence) for e in semantic_edges or []],
            )
            self._db().executemany(
                """INSERT INTO project_inheritance
                   (project_id, child_file, child_symbol, parent_symbol, parent_file, kind, line)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [(project_id, e.child_file, e.child_symbol, e.parent_symbol,
                  e.parent_file, e.kind, e.line) for e in inheritances or []],
            )

    def project_symbols(self, project_id: str) -> list[dict[str, object]]:
        rows = self._db().execute(
            """SELECT file_path, name, kind, line, signature
               FROM project_symbols WHERE project_id=? ORDER BY file_path, line""",
            (project_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def project_files(self, project_id: str) -> list[dict[str, object]]:
        rows = self._db().execute(
            """SELECT path, kind, language, is_entry_point, is_configuration, content_hash
               FROM project_files WHERE project_id=? ORDER BY path""",
            (project_id,),
        ).fetchall()
        return [
            {
                "path": row["path"], "kind": row["kind"], "language": row["language"],
                "is_entry_point": bool(row["is_entry_point"]),
                "is_configuration": bool(row["is_configuration"]),
            }
            for row in rows
        ]

    def project_architecture(self, project_id: str) -> dict[str, object]:
        files = self._db().execute(
            """SELECT source_path, target_path, import_name
               FROM project_dependency_edges WHERE project_id=?
               ORDER BY source_path, target_path""",
            (project_id,),
        ).fetchall()
        dependencies = self._db().execute(
            """SELECT name, version, source_file, dependency_type
               FROM project_dependencies WHERE project_id=?
               ORDER BY name""",
            (project_id,),
        ).fetchall()
        semantic = self._db().execute(
            """SELECT source_file, source_symbol, target_file, target_symbol, kind, line, confidence
               FROM project_semantic_edges WHERE project_id=? ORDER BY source_file, line""",
            (project_id,),
        ).fetchall()
        inheritance = self._db().execute(
            """SELECT child_file, child_symbol, parent_file, parent_symbol, kind, line
               FROM project_inheritance WHERE project_id=? ORDER BY child_file, line""",
            (project_id,),
        ).fetchall()
        return {
            "edges": [dict(row) for row in files],
            "dependencies": [dict(row) for row in dependencies],
            "semantic_edges": [dict(row) for row in semantic],
            "inheritance": [dict(row) for row in inheritance],
        }

    def project_graph(self, project_id: str, view: str = "architecture",
                      query: str | None = None, limit: int = 240) -> dict[str, object]:
        files = self.project_files(project_id)
        symbols = self.project_symbols(project_id)
        architecture = cast(dict[str, object], self.project_architecture(project_id))
        selected_files = files
        selected_symbols = symbols
        normalized_query = (query or "").strip().lower()
        query_terms = {
            term for term in normalized_query.replace("?", " ").replace(",", " ").split()
            if len(term) > 2 and term not in {"what", "uses", "use", "breaks", "depends", "change", "changes", "does", "the", "if"}
        }
        if view == "dependency":
            selected_symbols = []
        elif view == "route":
            selected_symbols = [item for item in symbols if item["kind"] == "route"]
        elif view == "service":
            selected_symbols = [
                item for item in symbols
                if item["kind"] in {"class", "function"}
                and ("service" in str(item["name"]).lower()
                     or "service" in str(item["file_path"]).lower())
            ]
        elif view == "database":
            selected_files = [
                item for item in files
                if str(item["language"]).lower() == "sql"
                or any(token in str(item["path"]).lower() for token in ("model", "repository", "database", "schema"))
            ]
            selected_symbols = [
                item for item in symbols
                if any(token in f"{item['name']} {item['file_path']}".lower()
                       for token in ("model", "repository", "database", "schema", "query"))
            ]
        elif view == "test":
            selected_files = [
                item for item in files
                if any(token in str(item["path"]).lower() for token in ("test", "spec"))
            ]
            selected_symbols = [
                item for item in symbols
                if any(token in str(item["file_path"]).lower() for token in ("test", "spec"))
            ]
        if normalized_query:
            matched_symbol_paths = {
                str(item["file_path"]) for item in selected_symbols
            }
            related_paths = set(matched_symbol_paths)
            architecture_edges = cast(list[dict[str, object]], architecture.get("edges", []))
            for item in architecture_edges:
                source, target = str(item["source_path"]), str(item["target_path"])
                if source in matched_symbol_paths or target in matched_symbol_paths:
                    related_paths.update((source, target))
            selected_files = [
                item for item in selected_files
                if str(item["path"]) in related_paths
                or any(term in str(item["path"]).lower() for term in query_terms)
            ]
            selected_symbols = [
                item for item in selected_symbols
                if any(term in f"{item['name']} {item['file_path']} {item['kind']}".lower()
                       for term in query_terms)
            ]

        nodes: list[dict[str, object]] = []
        node_ids: set[str] = set()
        def add_node(node_id: str, node_type: str, label: str, detail: str, **extra: object) -> None:
            if node_id in node_ids or len(nodes) >= limit:
                return
            node_ids.add(node_id)
            nodes.append({"id": node_id, "type": node_type, "label": label, "detail": detail, **extra})

        file_paths = {str(item["path"]) for item in selected_files}
        for item in selected_files:
            path = str(item["path"])
            add_node(f"file:{path}", "file", path.rsplit("/", 1)[-1], path,
                     language=item["language"], entry_point=item["is_entry_point"])
        for item in selected_symbols:
            path = str(item["file_path"])
            if path not in file_paths:
                add_node(f"file:{path}", "file", path.rsplit("/", 1)[-1], path)
            add_node(
                f"symbol:{path}:{item['name']}:{item['line']}", "symbol",
                str(item["name"]), f"{path}:{item['line']}", kind=item["kind"],
            )
        architecture_dependencies = cast(
            list[dict[str, object]], architecture.get("dependencies", []),
        )
        if view in {"architecture", "dependency"}:
            for item in architecture_dependencies:
                name = str(item["name"])
                add_node(f"dependency:{name}", "dependency", name,
                         f"{item['dependency_type']} {item['version'] or ''}".strip())

        edges: list[dict[str, object]] = []
        def add_edge(source: str, target: str, edge_type: str, label: str) -> None:
            if source in node_ids and target in node_ids:
                edges.append({"source": source, "target": target, "type": edge_type, "label": label})
        for item in selected_symbols:
            path = str(item["file_path"])
            add_edge(f"file:{path}", f"symbol:{path}:{item['name']}:{item['line']}", "contains", "defines")
        architecture_edges = cast(list[dict[str, object]], architecture.get("edges", []))
        for item in architecture_edges:
            source, target = str(item["source_path"]), str(item["target_path"])
            add_edge(f"file:{source}", f"file:{target}", "imports", "imports")
        semantic_edges = cast(list[dict[str, object]], architecture.get("semantic_edges", []))
        for item in semantic_edges:
            source = str(item["source_file"])
            target_symbol = str(item["target_symbol"])
            target = next(
                (node["id"] for node in nodes
                 if node["type"] == "symbol" and node["label"] == target_symbol),
                None,
            )
            if target:
                add_edge(
                    f"file:{source}", str(target), str(item["kind"]), str(item["kind"]),
                )
        inheritance_edges = cast(list[dict[str, object]], architecture.get("inheritance", []))
        for item in inheritance_edges:
            source = next(
                (node["id"] for node in nodes
                 if node["type"] == "symbol" and node["label"] == str(item["child_symbol"])),
                None,
            )
            target = next(
                (node["id"] for node in nodes
                 if node["type"] == "symbol" and node["label"] == str(item["parent_symbol"])),
                None,
            )
            if isinstance(source, str) and isinstance(target, str):
                add_edge(source, target, "inheritance", str(item["kind"]))
        if view in {"architecture", "dependency"}:
            for item in architecture_dependencies:
                source = str(item["source_file"])
                add_edge(f"file:{source}", f"dependency:{item['name']}", "uses", "uses")
        matches = [
            node for node in nodes
            if query_terms and any(term in f"{node['label']} {node['detail']}".lower()
                                   for term in query_terms)
        ]
        matched_names = {str(node["label"]) for node in matches}
        impact_edges = [
            item for item in semantic_edges
            if str(item["target_symbol"]) in matched_names
        ]
        test_paths = {
            str(item["source_file"]) for item in impact_edges
            if "test" in str(item["source_file"]).lower()
            or "spec" in str(item["source_file"]).lower()
        }
        return {
            "view": view,
            "query": query or "",
            "nodes": nodes,
            "edges": edges,
            "matches": matches,
            "summary": {
                "files": sum(1 for node in nodes if node["type"] == "file"),
                "symbols": sum(1 for node in nodes if node["type"] == "symbol"),
                "dependencies": sum(1 for node in nodes if node["type"] == "dependency"),
                "relationships": len(edges),
            },
            "impact": {
                "target_symbols": sorted(matched_names),
                "used_by": sorted({str(item["source_file"]) for item in impact_edges}),
                "tests": sorted(test_paths),
                "runtime_paths": sorted({
                    str(item["source_file"]) for item in impact_edges
                    if "test" not in str(item["source_file"]).lower()
                    and "spec" not in str(item["source_file"]).lower()
                }),
            },
        }

    def insert_changeset(self, changeset: ChangeSet) -> None:
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO changesets(
                   id, project_id, user_id, operation, path, risk_classification,
                   old_content, new_content, diff, baseline_hash, approval_state,
                   created_at, approved_at, executed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (changeset.id, changeset.project_id, changeset.user_id, changeset.operation,
                 changeset.path, changeset.risk_classification, changeset.old_content,
                 changeset.new_content, changeset.diff, changeset.baseline_hash,
                 changeset.approval_state.value, changeset.created_at.isoformat(),
                 changeset.approved_at.isoformat() if changeset.approved_at else None,
                 changeset.executed_at.isoformat() if changeset.executed_at else None),
            )

    def get_changeset(self, changeset_id: str, user_id: str) -> ChangeSet | None:
        row = self._db().execute(
            "SELECT * FROM changesets WHERE id=? AND user_id=?", (changeset_id, user_id)
        ).fetchone()
        return self._changeset_from_row(row) if row else None

    def set_changeset_state(self, changeset_id: str, user_id: str, state: str,
                            approved_at: str | None = None,
                            executed_at: str | None = None) -> ChangeSet:
        with self._lock, self._db():
            cursor = self._db().execute(
                """UPDATE changesets SET approval_state=?,
                   approved_at=COALESCE(?, approved_at), executed_at=COALESCE(?, executed_at)
                   WHERE id=? AND user_id=?""",
                (state, approved_at, executed_at, changeset_id, user_id),
            )
        if cursor.rowcount != 1:
            raise LookupError(changeset_id)
        return self.get_changeset(changeset_id, user_id)  # type: ignore[return-value]

    def list_changeset_versions(self, project_id: str, path: str,
                                user_id: str) -> list[ChangeSet]:
        rows = self._db().execute(
            "SELECT * FROM changesets WHERE project_id=? AND path=? AND user_id=? ORDER BY created_at",
            (project_id, path, user_id),
        ).fetchall()
        return [self._changeset_from_row(row) for row in rows]

    @staticmethod
    def _changeset_from_row(row: sqlite3.Row) -> ChangeSet:
        return ChangeSet(
            id=row["id"], project_id=row["project_id"], user_id=row["user_id"],
            operation=row["operation"], path=row["path"],
            risk_classification=row["risk_classification"], old_content=row["old_content"],
            new_content=row["new_content"], diff=row["diff"], baseline_hash=row["baseline_hash"],
            approval_state=ApprovalState(row["approval_state"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            approved_at=datetime.fromisoformat(row["approved_at"]) if row["approved_at"] else None,
            executed_at=datetime.fromisoformat(row["executed_at"]) if row["executed_at"] else None,
        )

    @staticmethod
    def _project_from_row(row: sqlite3.Row) -> Project:
        return Project(
            id=row["id"], user_id=row["user_id"], name=row["name"], root_path=row["root_path"],
            repository_root=row["repository_root"], languages=json.loads(row["languages"]),
            frameworks=json.loads(row["frameworks"]), package_managers=json.loads(row["package_managers"]),
            is_git_repository=bool(row["is_git_repository"]), summary=row["summary"],
            is_active=bool(row["is_active"]), created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def get_task(self, task_id: str, user_id: str) -> dict[str, str] | None:
        row = self._db().execute(
            "SELECT id, user_id, title, status FROM tasks WHERE id=? AND user_id=?",
            (task_id, user_id),
        ).fetchone()
        return dict(row) if row is not None else None

    def list_tasks(self, user_id: str) -> list[dict[str, str]]:
        rows = self._db().execute(
            "SELECT id, user_id, title, status FROM tasks WHERE user_id=? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def insert_mission(self, mission: Mission) -> None:
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO missions(id,user_id,title,purpose,status,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (mission.id, mission.user_id, mission.title, mission.purpose, mission.status,
                 mission.created_at.isoformat(), mission.updated_at.isoformat()),
            )

    @staticmethod
    def _mission_from_row(row: sqlite3.Row) -> Mission:
        return Mission(row["id"], row["user_id"], row["title"], row["purpose"], row["status"],
                       datetime.fromisoformat(row["created_at"]),
                       datetime.fromisoformat(row["updated_at"]))

    def get_mission(self, mission_id: str, user_id: str) -> Mission | None:
        row = self._db().execute(
            "SELECT * FROM missions WHERE id=? AND user_id=?", (mission_id, user_id),
        ).fetchone()
        return self._mission_from_row(row) if row else None

    def list_missions(self, user_id: str) -> list[Mission]:
        rows = self._db().execute(
            "SELECT * FROM missions WHERE user_id=? ORDER BY updated_at DESC", (user_id,),
        ).fetchall()
        return [self._mission_from_row(row) for row in rows]

    def update_mission(self, mission_id: str, user_id: str, title: str | None,
                       purpose: str | None, status: str | None) -> Mission:
        values = (title, purpose, status, datetime.now().astimezone().isoformat(),
                  mission_id, user_id)
        with self._lock, self._db():
            cursor = self._db().execute(
                """UPDATE missions SET title=COALESCE(?,title), purpose=COALESCE(?,purpose),
                   status=COALESCE(?,status), updated_at=? WHERE id=? AND user_id=?""", values,
            )
        if cursor.rowcount != 1:
            raise LookupError(mission_id)
        return self.get_mission(mission_id, user_id)  # type: ignore[return-value]

    def insert_goal(self, goal: Goal) -> None:
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO goals(id,mission_id,user_id,title,description,status,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (goal.id, goal.mission_id, goal.user_id, goal.title, goal.description, goal.status,
                 goal.created_at.isoformat(), goal.updated_at.isoformat()),
            )

    @staticmethod
    def _goal_from_row(row: sqlite3.Row) -> Goal:
        return Goal(row["id"], row["mission_id"], row["user_id"], row["title"],
                    row["description"], row["status"],
                    datetime.fromisoformat(row["created_at"]),
                    datetime.fromisoformat(row["updated_at"]))

    def list_goals(self, mission_id: str, user_id: str) -> list[Goal]:
        rows = self._db().execute(
            "SELECT * FROM goals WHERE mission_id=? AND user_id=? ORDER BY created_at",
            (mission_id, user_id),
        ).fetchall()
        return [self._goal_from_row(row) for row in rows]

    @staticmethod
    def _milestone_from_row(row: sqlite3.Row) -> Milestone:
        return Milestone(
            row["id"], row["goal_id"], row["mission_id"], row["user_id"],
            row["title"], row["status"],
            datetime.fromisoformat(row["created_at"]),
            datetime.fromisoformat(row["updated_at"]),
        )

    def get_goal(self, goal_id: str, mission_id: str, user_id: str) -> Goal | None:
        row = self._db().execute(
            "SELECT * FROM goals WHERE id=? AND mission_id=? AND user_id=?",
            (goal_id, mission_id, user_id),
        ).fetchone()
        return self._goal_from_row(row) if row else None

    def insert_milestone(self, milestone: Milestone) -> None:
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO milestones
                   (id,goal_id,mission_id,user_id,title,status,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    milestone.id, milestone.goal_id, milestone.mission_id,
                    milestone.user_id, milestone.title, milestone.status,
                    milestone.created_at.isoformat(), milestone.updated_at.isoformat(),
                ),
            )

    def list_milestones(self, mission_id: str, user_id: str) -> list[Milestone]:
        rows = self._db().execute(
            """SELECT * FROM milestones WHERE mission_id=? AND user_id=?
               ORDER BY created_at""",
            (mission_id, user_id),
        ).fetchall()
        return [self._milestone_from_row(row) for row in rows]

    def update_milestone(
        self, milestone_id: str, mission_id: str, user_id: str,
        title: str | None, status: str | None,
    ) -> Milestone | None:
        with self._lock, self._db():
            cursor = self._db().execute(
                """UPDATE milestones SET title=COALESCE(?,title),
                   status=COALESCE(?,status), updated_at=?
                   WHERE id=? AND mission_id=? AND user_id=?""",
                (
                    title, status, datetime.now().astimezone().isoformat(),
                    milestone_id, mission_id, user_id,
                ),
            )
        if cursor.rowcount != 1:
            return None
        row = self._db().execute(
            """SELECT * FROM milestones
               WHERE id=? AND mission_id=? AND user_id=?""",
            (milestone_id, mission_id, user_id),
        ).fetchone()
        return self._milestone_from_row(row) if row else None

    def link_goal_project(self, mission_id: str, goal_id: str, project_id: str, user_id: str) -> None:
        with self._lock, self._db():
            valid = self._db().execute(
                """SELECT 1 FROM goals g JOIN projects p ON p.user_id=g.user_id
                   WHERE g.id=? AND g.mission_id=? AND p.id=? AND g.user_id=?""",
                (goal_id, mission_id, project_id, user_id),
            ).fetchone()
            if not valid:
                raise LookupError("goal or project not found")
            self._db().execute(
                "INSERT OR IGNORE INTO mission_projects VALUES (?,?,?,?)",
                (mission_id, goal_id, project_id, user_id),
            )

    def link_goal_task(self, mission_id: str, goal_id: str, task_id: str, user_id: str) -> None:
        with self._lock, self._db():
            valid = self._db().execute(
                "SELECT 1 FROM goals g JOIN tasks t ON t.user_id=g.user_id "
                "WHERE g.id=? AND g.mission_id=? AND t.id=? AND g.user_id=?",
                (goal_id, mission_id, task_id, user_id),
            ).fetchone()
            if not valid:
                raise LookupError("goal or task not found")
            self._db().execute(
                "INSERT OR IGNORE INTO goal_tasks VALUES (?,?,?,?)",
                (mission_id, goal_id, task_id, user_id),
            )

    def mission_progress(self, mission_id: str, user_id: str) -> dict[str, object]:
        rows = self._db().execute(
            """SELECT g.id,g.title,g.status,
              COUNT(t.id) total_tasks,
              COALESCE(SUM(CASE WHEN t.status='completed' THEN 1 ELSE 0 END),0) completed_tasks
              FROM goals g LEFT JOIN goal_tasks gt ON gt.goal_id=g.id
              LEFT JOIN tasks t ON t.id=gt.task_id AND t.user_id=?
              WHERE g.mission_id=? AND g.user_id=? GROUP BY g.id ORDER BY g.created_at""",
            (user_id, mission_id, user_id),
        ).fetchall()
        goals = []
        for row in rows:
            total = int(row["total_tasks"])
            completed = int(row["completed_tasks"])
            percent = 100 if row["status"] == "completed" or (total > 0 and completed == total) else (
                round(completed / total * 100) if total else 0
            )
            goals.append({"id": row["id"], "title": row["title"], "status": row["status"],
                          "progress": percent, "total_tasks": total, "completed_tasks": completed})
        goal_progress = round(sum(item["progress"] for item in goals) / len(goals)) if goals else 0
        milestone_rows = self._db().execute(
            """SELECT id,title,status FROM milestones
               WHERE mission_id=? AND user_id=? ORDER BY created_at""",
            (mission_id, user_id),
        ).fetchall()
        milestones = [dict(row) for row in milestone_rows]
        completed_milestones = sum(
            milestone["status"] == "completed" for milestone in milestones
        )
        milestone_progress = (
            round(completed_milestones / len(milestones) * 100) if milestones else None
        )
        progress = (
            round((goal_progress + milestone_progress) / 2)
            if milestone_progress is not None else goal_progress
        )
        return {
            "percent": progress,
            "goal_percent": goal_progress,
            "goals": goals,
            "milestones": milestones,
            "milestone_percent": milestone_progress,
            "completed_milestones": completed_milestones,
            "total_milestones": len(milestones),
        }

    def mission_bottleneck(self, mission_id: str, user_id: str) -> dict[str, object] | None:
        progress = cast(
            list[dict[str, object]], self.mission_progress(mission_id, user_id)["goals"],
        )
        incomplete = [item for item in progress if item["status"] != "completed"]
        return min(incomplete, key=lambda item: (item["progress"], item["title"])) if incomplete else None

    def mission_next_action(self, mission_id: str, user_id: str) -> dict[str, object] | None:
        row = self._db().execute(
            """SELECT t.id,t.title,t.status,g.id goal_id,g.title goal_title
               FROM goal_tasks gt JOIN tasks t ON t.id=gt.task_id
               JOIN goals g ON g.id=gt.goal_id
               WHERE gt.mission_id=? AND gt.user_id=? AND t.status IN ('pending','in_progress')
               ORDER BY CASE t.status WHEN 'in_progress' THEN 0 ELSE 1 END, t.created_at LIMIT 1""",
            (mission_id, user_id),
        ).fetchone()
        return dict(row) if row else None

    def upsert_mission_recommendation(self, mission_id: str, user_id: str,
                                      next_action: str | None, bottleneck: str | None) -> None:
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO mission_recommendations
                   (mission_id,user_id,next_action,bottleneck,updated_at) VALUES (?,?,?,?,?)
                   ON CONFLICT(mission_id) DO UPDATE SET next_action=excluded.next_action,
                   bottleneck=excluded.bottleneck,updated_at=excluded.updated_at""",
                (mission_id, user_id, next_action, bottleneck, datetime.now().astimezone().isoformat()),
            )

    def insert_mission_event(self, mission_id: str, user_id: str,
                             event_type: str, details: dict) -> None:
        with self._lock, self._db():
            self._db().execute(
                "INSERT INTO mission_events(mission_id,user_id,event_type,details,created_at) VALUES (?,?,?,?,?)",
                (mission_id, user_id, event_type, json.dumps(details),
                 datetime.now().astimezone().isoformat()),
            )

    def consciousness_sources(self, user_id: str) -> dict[str, list[dict]]:
        memories = self._db().execute(
            """SELECT id,content,source,confidence,scope,project_id FROM memories
               WHERE user_id=? ORDER BY created_at DESC LIMIT 200""", (user_id,),
        ).fetchall()
        repairs = self._db().execute(
            """SELECT category,outcome,confidence,error,repair,created_at
               FROM repair_history WHERE user_id=? ORDER BY created_at DESC LIMIT 200""",
            (user_id,),
        ).fetchall()
        projects = self._db().execute(
            "SELECT id,name,frameworks FROM projects WHERE user_id=? ORDER BY updated_at DESC",
            (user_id,),
        ).fetchall()
        return {
            "memories": [dict(row) for row in memories],
            "preferences": [dict(row) for row in memories if row["scope"] == "user"],
            "repairs": [dict(row) for row in repairs],
            "projects": [
                {**dict(row), "frameworks": json.loads(row["frameworks"] or "[]")}
                for row in projects
            ],
        }

    def evolution_sources(self, user_id: str, period_start: str,
                          period_end: str) -> dict[str, list[dict]]:
        def query(sql: str, params: tuple):
            return [dict(row) for row in self._db().execute(sql, params).fetchall()]
        return {
            "plans": query(
                """SELECT id,project_id,goal,state,failure_reason,created_at,updated_at
                   FROM plans WHERE user_id=? AND created_at>=? AND created_at<=?
                   ORDER BY created_at DESC""",
                (user_id, period_start, period_end),
            ),
            "repairs": query(
                """SELECT id,project_id,category,outcome,confidence,error,repair,created_at
                   FROM repair_history WHERE user_id=? AND created_at>=? AND created_at<=?
                   ORDER BY created_at DESC""",
                (user_id, period_start, period_end),
            ),
            "workflows": query(
                """SELECT id,project_id,state AS outcome,goal,created_at,updated_at
                   FROM coding_sessions WHERE user_id=? AND created_at>=? AND created_at<=?
                   ORDER BY created_at DESC""",
                (user_id, period_start, period_end),
            ),
            "repository": query(
                """SELECT p.id AS project_id,p.name,p.frameworks,p.languages,
                          pf.kind,COUNT(*) AS occurrences
                   FROM projects p LEFT JOIN project_files pf ON pf.project_id=p.id
                   WHERE p.user_id=? GROUP BY p.id,p.name,p.frameworks,p.languages,pf.kind
                   ORDER BY occurrences DESC""",
                (user_id,),
            ),
            "missions": query(
                """SELECT id,title,purpose,status,created_at,updated_at
                   FROM missions WHERE user_id=? AND created_at>=? AND created_at<=?
                   ORDER BY created_at DESC""",
                (user_id, period_start, period_end),
            ),
            "evidence": query(
                """SELECT id,confidence,created_at FROM reasoning_records
                   WHERE user_id=? AND created_at>=? AND created_at<=?""",
                (user_id, period_start, period_end),
            ),
        }

    def growth_sources(self, user_id: str, period_start: str,
                       period_end: str) -> dict:
        db = self._db()

        def count(sql: str, params: tuple = (user_id,)) -> int:
            row = db.execute(sql, params).fetchone()
            return int(row["total"] or 0)

        def rows(sql: str, params: tuple) -> list[dict]:
            return [dict(row) for row in db.execute(sql, params).fetchall()]

        return {
            "knowledge": {
                "memories": count("SELECT COUNT(*) AS total FROM memories WHERE user_id=?"),
                "insights": count(
                    "SELECT COUNT(*) AS total FROM consciousness_insights WHERE user_id=?",
                ),
                "graph_entities": count(
                    "SELECT COUNT(*) AS total FROM knowledge_graph_entities WHERE user_id=?",
                ),
            },
            "missions": {
                "total": count("SELECT COUNT(*) AS total FROM missions WHERE user_id=?"),
                "active": count(
                    "SELECT COUNT(*) AS total FROM missions WHERE user_id=? AND status='active'",
                ),
                "goals": count("SELECT COUNT(*) AS total FROM goals WHERE user_id=?"),
                "completed_goals": count(
                    "SELECT COUNT(*) AS total FROM goals WHERE user_id=? AND status='completed'",
                ),
                "activity_events": count(
                    "SELECT COUNT(*) AS total FROM mission_events WHERE user_id=?",
                ),
            },
            "repository": {
                "projects": count("SELECT COUNT(*) AS total FROM projects WHERE user_id=?"),
                "files": count(
                    """SELECT COUNT(*) AS total FROM project_files pf
                       JOIN projects p ON p.id=pf.project_id WHERE p.user_id=?""",
                ),
                "symbols": count(
                    """SELECT COUNT(*) AS total FROM project_symbols ps
                       JOIN projects p ON p.id=ps.project_id WHERE p.user_id=?""",
                ),
                "dependencies": count(
                    """SELECT COUNT(*) AS total FROM project_dependencies pd
                       JOIN projects p ON p.id=pd.project_id WHERE p.user_id=?""",
                ),
            },
            "world": {
                "events": count(
                    "SELECT COUNT(*) AS total FROM world_awareness_items WHERE user_id=?",
                ),
                "verified_events": count(
                    """SELECT COUNT(*) AS total FROM world_awareness_items
                       WHERE user_id=? AND lower(verification)='verified'""",
                ),
                "insights": count(
                    "SELECT COUNT(*) AS total FROM world_awareness_insights WHERE user_id=?",
                ),
            },
            "repairs": rows(
                """SELECT outcome,created_at FROM repair_history
                   WHERE user_id=? AND substr(created_at,1,10)>=?
                     AND substr(created_at,1,10)<=? ORDER BY created_at""",
                (user_id, period_start, period_end),
            ),
            "responses": rows(
                """SELECT response,created_at FROM agent_requests
                   WHERE user_id=? AND response IS NOT NULL AND substr(created_at,1,10)>=?
                     AND substr(created_at,1,10)<=? ORDER BY created_at""",
                (user_id, period_start, period_end),
            ),
            "confidence": rows(
                """SELECT confidence,created_at,'reasoning' AS source FROM reasoning_records
                   WHERE user_id=? AND substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?
                   UNION ALL
                   SELECT confidence,created_at,'repair' AS source FROM repair_history
                   WHERE user_id=? AND substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?
                   UNION ALL
                   SELECT confidence,created_at,'insight' AS source FROM consciousness_insights
                   WHERE user_id=? AND substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?
                   ORDER BY created_at""",
                (user_id, period_start, period_end,
                 user_id, period_start, period_end,
                 user_id, period_start, period_end),
            ),
            "timeline": rows(
                """SELECT kind,title,summary,created_at FROM (
                     SELECT 'memory' AS kind,memory_type AS title,
                            substr(content,1,180) AS summary,created_at
                     FROM memories WHERE user_id=?
                       AND substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?
                     UNION ALL
                     SELECT 'insight' AS kind,title,substr(content,1,180) AS summary,created_at
                     FROM consciousness_insights WHERE user_id=?
                       AND substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?
                     UNION ALL
                     SELECT 'world_event' AS kind,title,substr(summary,1,180) AS summary,created_at
                     FROM world_awareness_items WHERE user_id=?
                       AND substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?
                     UNION ALL
                     SELECT 'mission' AS kind,event_type AS title,
                            substr(details,1,180) AS summary,created_at
                     FROM mission_events WHERE user_id=?
                       AND substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?
                   ) ORDER BY created_at DESC LIMIT 100""",
                (user_id, period_start, period_end,
                 user_id, period_start, period_end,
                 user_id, period_start, period_end,
                 user_id, period_start, period_end),
            ),
            "daily": rows(
                """SELECT kind,day,COUNT(*) AS count FROM (
                     SELECT 'knowledge' AS kind,substr(created_at,1,10) AS day
                     FROM memories WHERE user_id=?
                       AND substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?
                     UNION ALL
                     SELECT 'knowledge',substr(created_at,1,10) FROM consciousness_insights
                     WHERE user_id=? AND substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?
                     UNION ALL
                     SELECT 'knowledge',substr(timestamp,1,10) FROM knowledge_graph_entities
                     WHERE user_id=? AND substr(timestamp,1,10)>=? AND substr(timestamp,1,10)<=?
                     UNION ALL
                     SELECT 'mission',substr(created_at,1,10) FROM mission_events
                     WHERE user_id=? AND substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?
                     UNION ALL
                     SELECT 'world',substr(created_at,1,10) FROM world_awareness_items
                     WHERE user_id=? AND substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?
                   ) GROUP BY kind,day ORDER BY day""",
                (user_id, period_start, period_end,
                 user_id, period_start, period_end,
                 user_id, period_start, period_end,
                 user_id, period_start, period_end,
                 user_id, period_start, period_end),
            ),
        }

    def project_intelligence_sources(self, user_id: str,
                                     project_id: str | None = None) -> dict[str, list[dict]]:
        project_filter = " AND p.id=?" if project_id else ""
        project_params = (user_id, project_id) if project_id else (user_id,)
        projects = [
            dict(row) for row in self._db().execute(
                f"SELECT id,name,root_path,languages,frameworks,package_managers "
                f"FROM projects p WHERE p.user_id=?{project_filter}",
                project_params,
            ).fetchall()
        ]
        ids = [item["id"] for item in projects]
        if not ids:
            return {"projects": [], "repository": [], "plans": [], "repairs": []}
        placeholders = ",".join("?" for _ in ids)
        return {
            "projects": projects,
            "repository": [
                dict(row) for row in self._db().execute(
                    f"""SELECT project_id,path,kind,language FROM project_files
                        WHERE project_id IN ({placeholders})""", ids,
                ).fetchall()
            ],
            "plans": [
                dict(row) for row in self._db().execute(
                    f"SELECT * FROM plans WHERE project_id IN ({placeholders})",
                    ids,
                ).fetchall()
            ],
            "repairs": [
                dict(row) for row in self._db().execute(
                    f"SELECT * FROM repair_history WHERE project_id IN ({placeholders})",
                    ids,
                ).fetchall()
            ],
        }

    def confidence_sources(self, user_id: str) -> list[dict]:
        rows = self._db().execute(
            """SELECT confidence,created_at,'reasoning' AS source FROM reasoning_records
               WHERE user_id=?
               UNION ALL
               SELECT confidence,created_at,'repair' AS source FROM repair_history
               WHERE user_id=?
               UNION ALL
               SELECT confidence,created_at,'insight' AS source FROM consciousness_insights
               WHERE user_id=?
               ORDER BY created_at DESC LIMIT 300""",
            (user_id, user_id, user_id),
        ).fetchall()
        return [dict(row) for row in rows]

    def upsert_consciousness_insight(self, insight_id: str, user_id: str, kind: str,
                                     title: str, content: str, confidence: float,
                                     source: str, project_id: str | None = None) -> dict:
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO consciousness_insights
                   (id,user_id,kind,title,content,confidence,source,project_id,created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET content=excluded.content,
                   confidence=excluded.confidence,created_at=excluded.created_at""",
                (insight_id, user_id, kind, title, content, confidence, source, project_id,
                 datetime.now().astimezone().isoformat()),
            )
        return {"id": insight_id, "kind": kind, "title": title, "content": content,
                "confidence": confidence, "source": source, "project_id": project_id}

    def upsert_learning(self, user_id: str, period_start: datetime,
                        period_end: datetime, summary: str, evidence_count: int) -> dict:
        learning_id = f"{user_id}:{period_start.date().isoformat()}"
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO consciousness_learnings
                   (id,user_id,period_start,period_end,summary,evidence_count,created_at)
                   VALUES (?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET summary=excluded.summary,
                   evidence_count=excluded.evidence_count,created_at=excluded.created_at""",
                (learning_id, user_id, period_start.isoformat(), period_end.isoformat(),
                 summary, evidence_count, datetime.now().astimezone().isoformat()),
            )
        return {"id": learning_id, "period_start": period_start.isoformat(),
                "period_end": period_end.isoformat(), "summary": summary,
                "evidence_count": evidence_count}

    def list_learnings(self, user_id: str, limit: int = 100) -> list[dict]:
        rows = self._db().execute(
            "SELECT * FROM consciousness_learnings WHERE user_id=? ORDER BY period_start DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        return [dict(row) for row in rows]

    def insert_decision(self, decision_id: str, user_id: str, mission_id: str | None,
                        decision: str, rationale: str, outcome: str | None,
                        confidence: float) -> None:
        with self._lock, self._db():
            self._db().execute(
                """INSERT OR REPLACE INTO decision_history
                   (id,user_id,mission_id,decision,rationale,outcome,confidence,created_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (decision_id, user_id, mission_id, decision, rationale, outcome,
                 confidence, datetime.now().astimezone().isoformat()),
            )

    def list_decisions(self, user_id: str, limit: int = 100) -> list[dict]:
        rows = self._db().execute(
            "SELECT * FROM decision_history WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        return [dict(row) for row in rows]

    def list_mission_timeline(self, user_id: str, limit: int = 100) -> list[dict]:
        rows = self._db().execute(
            """SELECT mission_events.*, missions.title AS mission_title
               FROM mission_events JOIN missions ON missions.id=mission_events.mission_id
               WHERE mission_events.user_id=? ORDER BY mission_events.created_at DESC LIMIT ?""",
            (user_id, limit),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item["details"] or "{}")
            result.append(item)
        return result

    def upsert_preference(self, user_id: str, key: str, value: str,
                          confidence: float, source: str) -> dict:
        preference_id = f"{user_id}:{key}"
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO consciousness_preferences
                   (id,user_id,preference_key,value,confidence,source,updated_at)
                   VALUES (?,?,?,?,?,?,?)
                   ON CONFLICT(user_id,preference_key) DO UPDATE SET value=excluded.value,
                   confidence=excluded.confidence,source=excluded.source,updated_at=excluded.updated_at""",
                (preference_id, user_id, key, value, confidence, source,
                 datetime.now().astimezone().isoformat()),
            )
        return {"id": preference_id, "key": key, "value": value,
                "confidence": confidence, "source": source}

    def list_consciousness_patterns(self, user_id: str) -> list[dict]:
        rows = self._db().execute(
            "SELECT * FROM consciousness_patterns WHERE user_id=? ORDER BY occurrences DESC",
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def upsert_consciousness_pattern(self, user_id: str, pattern_type: str,
                                     pattern_key: str, description: str,
                                     occurrences: int, confidence: float) -> None:
        pattern_id = f"{user_id}:{pattern_type}:{pattern_key}"
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO consciousness_patterns
                   (id,user_id,pattern_type,pattern_key,description,occurrences,confidence,last_seen)
                   VALUES (?,?,?,?,?,?,?,?)
                   ON CONFLICT(user_id,pattern_type,pattern_key) DO UPDATE SET
                   description=excluded.description,occurrences=excluded.occurrences,
                   confidence=excluded.confidence,last_seen=excluded.last_seen""",
                (pattern_id, user_id, pattern_type, pattern_key, description,
                 occurrences, confidence, datetime.now().astimezone().isoformat()),
            )

    def list_reasoning_records(self, user_id: str) -> list[dict]:
        rows = self._db().execute(
            "SELECT * FROM reasoning_records WHERE user_id=? ORDER BY created_at DESC LIMIT 50",
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def insert_reasoning_record(self, request_id: str, user_id: str, summary: str,
                                evidence_count: int, confidence: float) -> None:
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO reasoning_records
                   (id,user_id,request_id,summary,evidence_count,confidence,created_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (request_id, user_id, request_id, summary[:4000], evidence_count,
                 confidence, datetime.now().astimezone().isoformat()),
            )

    def world_item_exists(self, user_id: str, link: str) -> bool:
        row = self._db().execute(
            "SELECT 1 FROM world_awareness_items WHERE user_id=? AND link=?",
            (user_id, link),
        ).fetchone()
        return row is not None

    def world_context_terms(self, user_id: str) -> list[str]:
        rows = self._db().execute(
            """SELECT name AS value FROM projects WHERE user_id=?
               UNION ALL SELECT title AS value FROM missions WHERE user_id=?
               UNION ALL SELECT title AS value FROM goals WHERE user_id=?""",
            (user_id, user_id, user_id),
        ).fetchall()
        return [str(row["value"]).lower() for row in rows if row["value"]]

    def save_world_item(self, user_id: str, item: dict) -> None:
        with self._lock, self._db():
            self._db().execute(
                """INSERT OR IGNORE INTO world_awareness_items
                   (id,user_id,topic,source,link,timestamp,title,summary,confidence,
                    verification,relevance,verification_status)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    item["id"], user_id, item["topic"], item["source"], item["link"],
                    item["timestamp"], item["title"], item["summary"], item["confidence"],
                    json.dumps(item["verification"]), float(item.get("relevance", 0)),
                    item.get("verification_status", "source_reported"),
                ),
            )

    def save_world_insight(self, user_id: str, item: dict) -> None:
        with self._lock, self._db():
            self._db().execute(
                """INSERT OR REPLACE INTO world_awareness_insights
                   (id,user_id,event_id,topic,title,summary,source,link,timestamp,
                    confidence,verification_status,relevance,affected_missions,
                    affected_projects,insight,recommendation,recommendation_reason,
                    impact,priority,risk_assessment,opportunity_assessment,
                    personal_relevance,affected_goals,affected_repositories)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    item["id"], user_id, item["id"], item["topic"], item["title"],
                    item["summary"], item["source"], item["link"], item["timestamp"],
                    item["confidence"], item["verification_status"], item["relevance"],
                    json.dumps(list(item["affected_missions"])),
                    json.dumps(list(item["affected_projects"])),
                    item["insight"], item["recommendation"],
                    item["recommendation_reason"],
                    item["impact"], item["priority"], item["risk_assessment"],
                    item["opportunity_assessment"], item["personal_relevance"],
                    json.dumps(list(item["affected_goals"])),
                    json.dumps(list(item["affected_repositories"])),
                ),
            )

    def list_world_items(self, user_id: str, limit: int = 100) -> list[dict]:
        rows = self._db().execute(
            """SELECT id,topic,source,link,timestamp,title,summary,confidence,
                      verification,relevance,verification_status,created_at
               FROM world_awareness_items WHERE user_id=?
               ORDER BY timestamp DESC LIMIT ?""",
            (user_id, max(1, min(limit, 500))),
        ).fetchall()
        return [
            {**dict(row), "url": row["link"], "verification": json.loads(row["verification"])}
            for row in rows
        ]

    def list_world_insights(self, user_id: str, limit: int = 100) -> list[dict]:
        rows = self._db().execute(
            """SELECT * FROM world_awareness_insights WHERE user_id=?
               ORDER BY relevance DESC, timestamp DESC LIMIT ?""",
            (user_id, max(1, min(limit, 500))),
        ).fetchall()
        return [
            {
                **dict(row),
                "url": row["link"],
                "affected_missions": json.loads(row["affected_missions"]),
                "affected_projects": json.loads(row["affected_projects"]),
                "affected_goals": json.loads(row["affected_goals"] or "[]"),
                "affected_repositories": json.loads(row["affected_repositories"] or "[]"),
            }
            for row in rows
        ]

    def world_context(self, user_id: str) -> dict[str, list[dict]]:
        return {
            "missions": [
                dict(row) for row in self._db().execute(
                    "SELECT id,title,purpose,status FROM missions WHERE user_id=?", (user_id,)
                ).fetchall()
            ],
            "projects": [
                {
                    **dict(row),
                    "languages": json.loads(row["languages"] or "[]"),
                    "frameworks": json.loads(row["frameworks"] or "[]"),
                    "package_managers": json.loads(row["package_managers"] or "[]"),
                }
                for row in self._db().execute(
                    """SELECT id,name,root_path,languages,frameworks,package_managers
                       FROM projects WHERE user_id=?""", (user_id,)
                ).fetchall()
            ],
            "goals": [
                dict(row) for row in self._db().execute(
                    "SELECT id,mission_id,title,description,status FROM goals WHERE user_id=?", (user_id,)
                ).fetchall()
            ],
        }

    def world_last_sync(self, user_id: str) -> str | None:
        row = self._db().execute(
            "SELECT MAX(created_at) AS last_sync FROM world_awareness_items WHERE user_id=?",
            (user_id,),
        ).fetchone()
        return row["last_sync"] if row and row["last_sync"] else None

    def intelligence_metrics(self, user_id: str) -> dict:
        responses = self._db().execute(
            "SELECT intent, response FROM agent_requests WHERE user_id=? AND response IS NOT NULL",
            (user_id,),
        ).fetchall()
        evidence_count = 0
        evidence_requests = 0
        verified_responses = 0
        unverified_responses = 0
        repository_requests = 0
        repository_grounded = 0
        mission_requests = 0
        mission_grounded = 0
        repository_confidences: list[float] = []
        mission_confidences: list[float] = []
        memory_confidences: list[float] = []
        reflection_count = 0
        low_risk_reflections = 0
        retrieval_requests = 0
        retrieval_coverages: list[float] = []
        retrieval_recalls: list[float] = []
        retrieval_precisions: list[float] = []
        failed_retrievals = 0
        retrieval_errors = 0
        retrieval_sources: dict[str, dict[str, int]] = {}
        confidence_total = 0.0
        confidence_count = 0
        for row in responses:
            try:
                 response = json.loads(row["response"])
                 nested_data = response.get("data")
                 data = nested_data if isinstance(nested_data, dict) else response
                 evidence = data.get("evidence") or {}
                 count = int(evidence.get("evidence_count") or 0)
                 evidence_count += count
                 evidence_requests += count > 0
                 confidence = data.get("confidence")
                 verification_data = data.get("verification")
                 if isinstance(verification_data, dict) and verification_data.get("verification_passed") is True:
                     verified_responses += 1
                 else:
                     unverified_responses += 1
                 repository_evidence = sum(
                     len(evidence.get(field) or [])
                     for field in ("files", "symbols", "routes", "tests", "executions")
                 )
                 intent = str(row["intent"] or "")
                 if intent in {"ANALYZE_PROJECT", "TOOL_REQUEST", "PROJECT_ACTION", "CODE_CHANGE", "EXECUTE_COMMAND"}:
                     repository_requests += 1
                     if repository_evidence > 0:
                         repository_grounded += 1
                     if confidence is not None:
                         repository_confidences.append(float(confidence))
                 if intent in {"CREATE_PLAN", "CONTINUE_WORK", "TASK_ACTION"}:
                     mission_requests += 1
                     mission_evidence = data.get("mission") or data.get("mission_context") or data.get("goals")
                     if mission_evidence:
                         mission_grounded += 1
                     if confidence is not None:
                         mission_confidences.append(float(confidence))
                 for memory in evidence.get("memories") or []:
                     if memory.get("score") is not None:
                         memory_confidences.append(float(memory["score"]))
                 reflection = data.get("reflection")
                 if reflection is not None:
                     reflection_count += 1
                     low_risk_reflections += reflection.get("hallucination_risk") == "low"
                 retrieval = data.get("retrieval")
                 if isinstance(retrieval, dict):
                     retrieval_requests += 1
                     for field, values in (
                         ("evidence_coverage", retrieval_coverages),
                         ("evidence_recall", retrieval_recalls),
                         ("evidence_precision", retrieval_precisions),
                     ):
                         value = retrieval.get(field)
                         if isinstance(value, (int, float)):
                             values.append(float(value))
                     failed_retrievals += len(retrieval.get("failed_retrievals") or [])
                     retrieval_errors += int(retrieval.get("retrieval_errors") or 0)
                     for source, source_data in (retrieval.get("source_metrics") or {}).items():
                         metrics = retrieval_sources.setdefault(
                             str(source), {"matched": 0, "no_match": 0, "failed": 0},
                         )
                         status = str(source_data.get("status", "failed"))
                         if status in metrics:
                             metrics[status] += 1
                 if confidence is not None:
                     confidence_total += float(confidence)
                     confidence_count += 1
            except (TypeError, ValueError, json.JSONDecodeError):
                 continue
        model_rows = self._db().execute(
            """SELECT model, COUNT(*) decisions, AVG(latency_ms) latency_ms,
                       AVG(confidence) confidence, SUM(fallback_used) fallbacks
               FROM model_performance GROUP BY model ORDER BY decisions DESC"""
        ).fetchall()
        model_decisions = [dict(row) for row in model_rows]
        model_total = sum(int(row["decisions"]) for row in model_decisions)
        repair = self._db().execute(
            """SELECT COUNT(*) total,
                       SUM(CASE WHEN outcome='SUCCESS' THEN 1 ELSE 0 END) successes
               FROM repair_history WHERE user_id=?""", (user_id,),
        ).fetchone()
        verification_term = self._db().execute(
            """SELECT COUNT(*) total,
                      COALESCE(SUM(CASE WHEN state='COMPLETED' AND exit_code=0 THEN 1 ELSE 0 END), 0) successes
               FROM terminal_executions WHERE user_id=? AND state IN ('COMPLETED','FAILED')""",
            (user_id,),
        ).fetchone()
        verification_awf = self._db().execute(
            """SELECT COUNT(*) total,
                      COALESCE(SUM(CASE WHEN state='COMPLETED' THEN 1 ELSE 0 END), 0) successes
               FROM autonomous_workflows WHERE user_id=? AND state IN ('COMPLETED','FAILED')""",
            (user_id,),
        ).fetchone()
        verification = {
            "total": int(verification_term["total"] or 0) + int(verification_awf["total"] or 0),
            "successes": int(verification_term["successes"] or 0) + int(verification_awf["successes"] or 0),
        }
        repair_success_rate = (
            round(repair["successes"] / repair["total"], 3)
            if repair["total"] else None
        )
        available_trust_metrics = [
            value for value in (
                verified_responses / len(responses) if responses else None,
                repository_grounded / repository_requests if repository_requests else None,
                mission_grounded / mission_requests if mission_requests else None,
                repair_success_rate,
                low_risk_reflections / reflection_count if reflection_count else None,
            ) if value is not None
        ]
        return {
            "trust": {
                "verified_responses": verified_responses,
                "unverified_responses": unverified_responses,
                "average_evidence_count": round(evidence_count / len(responses), 3)
                if responses else None,
                "repository_grounding_rate": round(repository_grounded / repository_requests, 3)
                if repository_requests else None,
                "mission_grounding_rate": round(mission_grounded / mission_requests, 3)
                if mission_requests else None,
                "repair_success_rate": repair_success_rate,
                "historical_accuracy": None,
                "trust_score": round(sum(available_trust_metrics) / len(available_trust_metrics), 3)
                if available_trust_metrics else None,
                "repository_confidence": round(
                    sum(repository_confidences) / len(repository_confidences), 3,
                ) if repository_confidences else None,
                "mission_confidence": round(
                    sum(mission_confidences) / len(mission_confidences), 3,
                ) if mission_confidences else None,
                "memory_confidence": round(
                    sum(memory_confidences) / len(memory_confidences), 3,
                ) if memory_confidences else None,
                "reflection_confidence": round(low_risk_reflections / reflection_count, 3)
                if reflection_count else None,
                "historical_accuracy_sample_count": 0,
            },
            "evidence": {
                 "response_count": len(responses),
                 "evidence_count": evidence_count,
                 "covered_responses": evidence_requests,
                 "coverage": round(evidence_requests / len(responses), 3) if responses else None,
                 "average_confidence": round(confidence_total / confidence_count, 3)
                 if confidence_count else None,
            },
            "retrieval": {
                "requests": retrieval_requests,
                "evidence_coverage": round(
                    sum(retrieval_coverages) / len(retrieval_coverages), 3,
                ) if retrieval_coverages else None,
                "evidence_recall": round(
                    sum(retrieval_recalls) / len(retrieval_recalls), 3,
                ) if retrieval_recalls else None,
                "evidence_precision": round(
                    sum(retrieval_precisions) / len(retrieval_precisions), 3,
                ) if retrieval_precisions else None,
                "failed_retrievals": failed_retrievals,
                "retrieval_errors": retrieval_errors,
                "sources": retrieval_sources,
            },
            "reflection": {
                 "evaluated_responses": reflection_count,
                 "low_hallucination_risk": low_risk_reflections,
                 "quality": round(low_risk_reflections / reflection_count, 3)
                 if reflection_count else None,
            },
            "verification": {
                 "runs": int(verification["total"] or 0),
                 "successful_runs": int(verification["successes"] or 0),
                 "success_rate": round(verification["successes"] / verification["total"], 3)
                 if verification["total"] else None,
            },
            "routing": {
                 "decisions": model_total,
                 "fallbacks": sum(int(row["fallbacks"] or 0) for row in model_decisions),
                 "fallback_rate": round(
                     sum(int(row["fallbacks"] or 0) for row in model_decisions) / model_total, 3,
                 ) if model_total else None,
            },
            "repair": {
                 "attempts": int(repair["total"] or 0),
                 "successes": int(repair["successes"] or 0),
                 "success_rate": repair_success_rate,
            },
            "models": {
                 "decisions": model_decisions,
                 "average_latency_ms": round(
                     sum(float(row["latency_ms"] or 0) * int(row["decisions"])
                         for row in model_decisions) / model_total, 2,
                 ) if model_total else None,
            },
        }

    def list_knowledge_relationships(self, user_id: str) -> list[dict]:
        rows = self._db().execute(
            "SELECT * FROM knowledge_relationships WHERE user_id=? ORDER BY created_at DESC LIMIT 100",
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def upsert_knowledge_relationship(self, user_id: str, source_type: str,
                                      source_id: str, target_type: str, target_id: str,
                                      relation: str, confidence: float) -> None:
        relationship_id = f"{user_id}:{source_type}:{source_id}:{target_type}:{target_id}:{relation}"
        with self._lock, self._db():
            self._db().execute(
                """INSERT OR REPLACE INTO knowledge_relationships
                   (id,user_id,source_type,source_id,target_type,target_id,relation,confidence,created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (relationship_id, user_id, source_type, source_id, target_type, target_id,
                 relation, confidence, datetime.now().astimezone().isoformat()),
            )

    def knowledge_graph_sources(self, user_id: str) -> dict[str, list[dict]]:
        def rows(query: str, params: tuple = ()):
            return [dict(row) for row in self._db().execute(query, params).fetchall()]
        return {
            "missions": rows("SELECT * FROM missions WHERE user_id=?", (user_id,)),
            "goals": rows("SELECT * FROM goals WHERE user_id=?", (user_id,)),
            "milestones": rows("SELECT * FROM milestones WHERE user_id=?", (user_id,)),
            "projects": rows("SELECT * FROM projects WHERE user_id=?", (user_id,)),
            "tasks": rows("SELECT * FROM tasks WHERE user_id=?", (user_id,)),
            "memories": rows("SELECT * FROM memories WHERE user_id=?", (user_id,)),
            "insights": rows("SELECT * FROM consciousness_insights WHERE user_id=?", (user_id,)),
            "patterns": rows("SELECT * FROM consciousness_patterns WHERE user_id=?", (user_id,)),
            "preferences": rows("SELECT * FROM consciousness_preferences WHERE user_id=?", (user_id,)),
            "world_items": rows("SELECT * FROM world_awareness_items WHERE user_id=?", (user_id,)),
            "world_insights": rows("SELECT * FROM world_awareness_insights WHERE user_id=?", (user_id,)),
            "files": rows(
                """SELECT pf.project_id, pf.path, pf.kind,
                   CASE WHEN lower(pf.path) LIKE '%test%' THEN 1 ELSE 0 END AS is_test
                   FROM project_files pf JOIN projects p ON p.id=pf.project_id
                   WHERE p.user_id=?""", (user_id,),
            ),
            "symbols": rows(
                """SELECT ps.project_id, ps.file_path, ps.name, ps.kind
                   FROM project_symbols ps JOIN projects p ON p.id=ps.project_id
                   WHERE p.user_id=?""", (user_id,),
            ),
            "semantic_edges": rows(
                """SELECT pse.project_id, pse.source_file, pse.target_file,
                   pse.target_symbol, pse.kind, pse.confidence
                   FROM project_semantic_edges pse
                   JOIN projects p ON p.id=pse.project_id WHERE p.user_id=?""",
                (user_id,),
            ),
            "dependencies": rows(
                """SELECT pd.project_id, pd.name, pd.version
                   FROM project_dependencies pd JOIN projects p ON p.id=pd.project_id
                   WHERE p.user_id=?""", (user_id,),
            ),
            "mission_projects": rows(
                "SELECT * FROM mission_projects WHERE user_id=?", (user_id,),
            ),
            "goal_tasks": rows("SELECT * FROM goal_tasks WHERE user_id=?", (user_id,)),
            "relationships": rows(
                "SELECT * FROM knowledge_relationships WHERE user_id=?", (user_id,),
            ),
        }

    def replace_knowledge_graph(self, user_id: str, entities: list[dict],
                                edges: list[dict]) -> None:
        with self._lock, self._db():
            self._db().execute(
                "DELETE FROM knowledge_graph_entities WHERE user_id=?", (user_id,),
            )
            self._db().execute(
                "DELETE FROM knowledge_graph_edges WHERE user_id=?", (user_id,),
            )
            self._db().executemany(
                """INSERT OR REPLACE INTO knowledge_graph_entities
                   (id,user_id,entity_type,entity_id,label,confidence,source,timestamp,metadata)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                [
                    (
                        item["id"], user_id, item["entity_type"], item["entity_id"],
                        item["label"], item["confidence"], item["source"],
                        item["timestamp"], json.dumps(item["metadata"]),
                    )
                    for item in entities
                ],
            )
            self._db().executemany(
                """INSERT OR REPLACE INTO knowledge_graph_edges
                   (id,user_id,source_type,source_id,target_type,target_id,relation,
                    confidence,source,timestamp)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                [
                    (
                        item["id"], user_id, item["source_type"], item["source_id"],
                        item["target_type"], item["target_id"], item["relation"],
                        item["confidence"], item["source"], item["timestamp"],
                    )
                    for item in edges
                ],
            )

    def knowledge_graph(self, user_id: str) -> dict[str, list[dict]]:
        entities = self._db().execute(
            "SELECT * FROM knowledge_graph_entities WHERE user_id=? ORDER BY entity_type,label",
            (user_id,),
        ).fetchall()
        edges = self._db().execute(
            "SELECT * FROM knowledge_graph_edges WHERE user_id=? ORDER BY timestamp DESC",
            (user_id,),
        ).fetchall()
        return {
            "entities": [
                {**dict(row), "metadata": json.loads(row["metadata"])}
                for row in entities
            ],
            "relationships": [dict(row) for row in edges],
        }

    def knowledge_graph_related(self, user_id: str, entity_type: str,
                                entity_id: str) -> dict[str, object]:
        entity = self._db().execute(
            """SELECT * FROM knowledge_graph_entities
               WHERE user_id=? AND entity_type=? AND entity_id=?""",
            (user_id, entity_type, entity_id),
        ).fetchone()
        edges = self._db().execute(
            """SELECT * FROM knowledge_graph_edges WHERE user_id=?
               AND ((source_type=? AND source_id=?) OR (target_type=? AND target_id=?))
               ORDER BY confidence DESC""",
            (user_id, entity_type, entity_id, entity_type, entity_id),
        ).fetchall()
        return {
            "entity": (
                {**dict(entity), "metadata": json.loads(entity["metadata"])}
                if entity else None
            ),
            "relationships": [dict(row) for row in edges],
        }

    def knowledge_graph_search(self, user_id: str, topic: str) -> dict[str, list[dict]]:
        pattern = f"%{topic}%"
        entities = self._db().execute(
            """SELECT * FROM knowledge_graph_entities
               WHERE user_id=? AND (label LIKE ? OR metadata LIKE ?)
               ORDER BY confidence DESC LIMIT 100""",
            (user_id, pattern, pattern),
        ).fetchall()
        return {
            "entities": [
                {**dict(row), "metadata": json.loads(row["metadata"])}
                for row in entities
            ],
            "relationships": [
                dict(row) for row in self._db().execute(
                    """SELECT * FROM knowledge_graph_edges WHERE user_id=?
                       AND (source_id IN (SELECT entity_id FROM knowledge_graph_entities
                           WHERE user_id=? AND (label LIKE ? OR metadata LIKE ?))
                        OR target_id IN (SELECT entity_id FROM knowledge_graph_entities
                           WHERE user_id=? AND (label LIKE ? OR metadata LIKE ?)))
                       LIMIT 200""",
                    (user_id, user_id, pattern, pattern, user_id, pattern, pattern),
                ).fetchall()
            ],
        }

    def update_task_status(self, task_id: str, user_id: str, status: str) -> bool:
        with self._lock, self._db():
            cursor = self._db().execute(
                """UPDATE tasks SET status=?, updated_at=CURRENT_TIMESTAMP
                   WHERE id=? AND user_id=?""",
                (status, task_id, user_id),
            )
        return cursor.rowcount == 1

    def record_model_performance(self, result) -> None:
        with self._lock, self._db():
            self._db().execute(
                """
                INSERT INTO model_performance
                (task, model, confidence, latency_ms, estimated_cost, fallback_used,
                 compared_models, evaluation)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.task.value, result.model, result.confidence, result.latency_ms,
                    result.estimated_cost, int(result.fallback_used),
                    json.dumps(result.compared_models), json.dumps(result.evaluation),
                ),
            )

    def list_model_performance(self, limit: int = 100) -> list[dict]:
        rows = self._db().execute(
            """
            SELECT task, model, confidence, latency_ms, estimated_cost, fallback_used,
                   compared_models, evaluation, created_at
            FROM model_performance ORDER BY id DESC LIMIT ?
            """,
            (max(1, min(limit, 1000)),),
        ).fetchall()
        return [
            {
                "task": row["task"], "model": row["model"],
                "confidence": row["confidence"], "latency_ms": row["latency_ms"],
                "estimated_cost": row["estimated_cost"],
                "fallback_used": bool(row["fallback_used"]),
                "compared_models": json.loads(row["compared_models"]),
                "evaluation": json.loads(row["evaluation"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def record_agent_telemetry(self, result, duration_ms: float) -> int:
        opinions = [
            {
                "agent": opinion.agent,
                "task": opinion.task.value,
                "model": opinion.response.model,
                "confidence": opinion.response.confidence,
                "text": opinion.response.text,
            }
            for opinion in result.opinions
        ]
        with self._lock, self._db():
            cursor = self._db().execute(
                """
                INSERT INTO agent_telemetry
                (task, selected_agents, disagreement, confidence, consensus_model,
                 duration_ms, opinions, response)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.task.value, json.dumps(result.selected_agents),
                    int(result.disagreement), result.confidence, result.consensus_model,
                    duration_ms, json.dumps(opinions), result.response,
                ),
            )
            if cursor.lastrowid is None:
                raise RuntimeError("agent telemetry insert did not return an id")
            return cursor.lastrowid

    def list_agent_telemetry(self, limit: int = 100) -> list[dict]:
        rows = self._db().execute(
            """
            SELECT id, task, selected_agents, disagreement, confidence,
                   consensus_model, duration_ms, opinions, response, created_at
            FROM agent_telemetry ORDER BY id DESC LIMIT ?
            """,
            (max(1, min(limit, 1000)),),
        ).fetchall()
        return [
            {
                "id": row["id"], "task": row["task"],
                "selected_agents": json.loads(row["selected_agents"]),
                "disagreement": bool(row["disagreement"]),
                "confidence": row["confidence"], "consensus_model": row["consensus_model"],
                "duration_ms": row["duration_ms"],
                "opinions": json.loads(row["opinions"]),
                "response": row["response"], "created_at": row["created_at"],
            }
            for row in rows
        ]

    def record_orchestration(self, result, user_id: str | None,
                             project_id: str | None) -> int:
        steps = [
            {
                "agent": step.agent, "task": step.task, "model": step.model,
                "output": step.output, "confidence": step.confidence,
                "latency_ms": step.latency_ms, "evidence": list(step.evidence),
            }
            for step in result.steps
        ]
        with self._lock, self._db():
            cursor = self._db().execute(
                """
                INSERT INTO orchestration_history
                (request_id, user_id, project_id, response, confidence, duration_ms,
                 steps, evidence, reflections, verifications)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.request_id, user_id, project_id, result.response,
                    result.confidence, result.duration_ms, json.dumps(steps),
                    json.dumps(result.evidence), json.dumps(result.reflections),
                    json.dumps(result.verifications),
                ),
            )
            if cursor.lastrowid is None:
                raise RuntimeError("orchestration history insert did not return an id")
            return cursor.lastrowid

    def list_orchestration_history(self, limit: int = 100,
                                   user_id: str | None = None) -> list[dict]:
        query = """
            SELECT id, request_id, user_id, project_id, response, confidence,
                   duration_ms, steps, evidence, reflections, verifications, created_at
            FROM orchestration_history
        """
        params: tuple[object, ...] = ()
        if user_id is not None:
            query += " WHERE user_id = ?"
            params = (user_id,)
        query += " ORDER BY id DESC LIMIT ?"
        params += (max(1, min(limit, 1000)),)
        rows = self._db().execute(query, params).fetchall()
        return [
            {
                "id": row["id"], "request_id": row["request_id"],
                "user_id": row["user_id"], "project_id": row["project_id"],
                "response": row["response"], "confidence": row["confidence"],
                "duration_ms": row["duration_ms"],
                "steps": json.loads(row["steps"]),
                "evidence": json.loads(row["evidence"]),
                "reflections": json.loads(row["reflections"]),
                "verifications": json.loads(row["verifications"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def upsert_nudge_state(
        self,
        user_id: str,
        nudge_id: str,
        mode: str,
        state_fingerprint: str = "",
        snoozed_until: str | None = None,
    ) -> dict:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO proactive_nudge_states(
                   user_id, nudge_id, mode, state_fingerprint, snoozed_until, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, nudge_id) DO UPDATE SET
                    mode=excluded.mode,
                    state_fingerprint=excluded.state_fingerprint,
                    snoozed_until=excluded.snoozed_until,
                    updated_at=excluded.updated_at""",
                (user_id, nudge_id, mode, state_fingerprint, snoozed_until, now_iso),
            )
        return {
            "user_id": user_id,
            "nudge_id": nudge_id,
            "mode": mode,
            "state_fingerprint": state_fingerprint,
            "snoozed_until": snoozed_until,
            "updated_at": now_iso,
        }

    def list_nudge_states(self, user_id: str) -> dict[str, dict]:
        rows = self._db().execute(
            """SELECT nudge_id, mode, state_fingerprint, snoozed_until, updated_at
               FROM proactive_nudge_states WHERE user_id=?""",
            (user_id,),
        ).fetchall()
        return {str(row["nudge_id"]): dict(row) for row in rows}

    def touch_project_activity(
        self,
        user_id: str,
        project_id: str,
        *,
        last_worked_at: str | None = None,
        source: str = "system",
    ) -> dict:
        ts = last_worked_at or datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO project_activity_timestamps(user_id, project_id, last_worked_at, source)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(user_id, project_id) DO UPDATE SET
                   last_worked_at=excluded.last_worked_at, source=excluded.source""",
                (user_id, project_id, ts, source),
            )
        return {"user_id": user_id, "project_id": project_id, "last_worked_at": ts, "source": source}

    def get_project_activity_map(self, user_id: str) -> dict[str, dict]:
        rows = self._db().execute(
            """SELECT project_id, last_worked_at, source
               FROM project_activity_timestamps WHERE user_id=?""",
            (user_id,),
        ).fetchall()
        return {str(row["project_id"]): dict(row) for row in rows}

    def get_wakeup_schedule(self, user_id: str) -> dict:
        row = self._db().execute(
            """SELECT user_id, enabled, morning_time, respect_dnd, last_triggered_date, updated_at
               FROM desktop_wakeup_schedules WHERE user_id=?""",
            (user_id,),
        ).fetchone()
        if row is None:
            return {
                "user_id": user_id,
                "enabled": False,
                "morning_time": "08:30",
                "respect_dnd": True,
                "last_triggered_date": None,
                "updated_at": None,
            }
        return {
            "user_id": str(row["user_id"]),
            "enabled": bool(row["enabled"]),
            "morning_time": str(row["morning_time"]),
            "respect_dnd": bool(row["respect_dnd"]),
            "last_triggered_date": row["last_triggered_date"],
            "updated_at": row["updated_at"],
        }

    def upsert_wakeup_schedule(
        self,
        user_id: str,
        *,
        enabled: bool | None = None,
        morning_time: str | None = None,
        respect_dnd: bool | None = None,
        last_triggered_date: str | None = None,
    ) -> dict:
        current = self.get_wakeup_schedule(user_id)
        next_enabled = current["enabled"] if enabled is None else bool(enabled)
        next_time = current["morning_time"] if morning_time is None else str(morning_time).strip()
        next_dnd = current["respect_dnd"] if respect_dnd is None else bool(respect_dnd)
        next_triggered = (
            current["last_triggered_date"]
            if last_triggered_date is None else str(last_triggered_date)
        )
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO desktop_wakeup_schedules(
                   user_id, enabled, morning_time, respect_dnd, last_triggered_date, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    enabled=excluded.enabled,
                    morning_time=excluded.morning_time,
                    respect_dnd=excluded.respect_dnd,
                    last_triggered_date=excluded.last_triggered_date,
                    updated_at=excluded.updated_at""",
                (user_id, int(next_enabled), next_time, int(next_dnd), next_triggered, now_iso),
            )
        return {
            "user_id": user_id,
            "enabled": next_enabled,
            "morning_time": next_time,
            "respect_dnd": next_dnd,
            "last_triggered_date": next_triggered,
            "updated_at": now_iso,
        }

    def get_google_config(self, user_id: str) -> dict:
        cached = self._google_config_cache.get(user_id)
        if cached is not None:
            return dict(cached)
        row = self._db().execute(
            """SELECT user_id, oauth_client_id, oauth_client_secret, oauth_access_token,
                      oauth_refresh_token, token_expires_at, account_email, account_name,
                      account_picture, maps_api_key, home_address, work_address,
                      auto_sync_enabled, sync_interval_minutes, enabled_services,
                      service_access_modes, granted_scopes, sync_window_days,
                      ignore_promotions, briefing_enabled, sync_paused,
                      last_synced_at, updated_at
               FROM google_suite_config WHERE user_id=?""",
            (user_id,),
        ).fetchone()
        if row is None:
            result = {
                "user_id": user_id,
                "oauth_client_id": "",
                "oauth_client_secret": "",
                "oauth_access_token": "",
                "oauth_refresh_token": "",
                "token_expires_at": None,
                "account_email": "",
                "account_name": "",
                "account_picture": "",
                "maps_api_key": "",
                "home_address": "",
                "work_address": "",
                "auto_sync_enabled": True,
                "sync_interval_minutes": 15,
                "enabled_services": [
                    "gmail",
                    "calendar",
                    "drive",
                    "docs",
                    "sheets",
                    "forms",
                    "tasks",
                    "contacts",
                    "meet",
                ],
                "service_access_modes": {},
                "granted_scopes": [],
                "sync_window_days": 30,
                "ignore_promotions": True,
                "briefing_enabled": True,
                "sync_paused": False,
                "encryption_backend": encryption_backend_label(),
                "last_synced_at": None,
                "updated_at": None,
            }
            self._google_config_cache[user_id] = dict(result)
            return result
        result = {
            "user_id": str(row["user_id"]),
            "oauth_client_id": str(row["oauth_client_id"] or ""),
            "oauth_client_secret": decrypt_secret(row["oauth_client_secret"]),
            "oauth_access_token": decrypt_secret(row["oauth_access_token"]),
            "oauth_refresh_token": decrypt_secret(row["oauth_refresh_token"]),
            "token_expires_at": row["token_expires_at"],
            "account_email": decrypt_secret(row["account_email"]),
            "account_name": decrypt_secret(row["account_name"]),
            "account_picture": decrypt_secret(row["account_picture"]),
            "maps_api_key": decrypt_secret(row["maps_api_key"]),
            "home_address": str(row["home_address"] or ""),
            "work_address": str(row["work_address"] or ""),
            "auto_sync_enabled": bool(row["auto_sync_enabled"]),
            "sync_interval_minutes": int(row["sync_interval_minutes"] or 15),
            "enabled_services": json.loads(row["enabled_services"] or "[]"),
            "service_access_modes": json.loads(row["service_access_modes"] or "{}"),
            "granted_scopes": json.loads(row["granted_scopes"] or "[]"),
            "sync_window_days": max(1, int(row["sync_window_days"] or 30)),
            "ignore_promotions": bool(row["ignore_promotions"]),
            "briefing_enabled": bool(row["briefing_enabled"]),
            "sync_paused": bool(row["sync_paused"]),
            "encryption_backend": encryption_backend_label(),
            "last_synced_at": row["last_synced_at"],
            "updated_at": row["updated_at"],
        }
        self._google_config_cache[user_id] = dict(result)
        return result

    def upsert_google_config(self, user_id: str, **patch: object) -> dict:
        current = self.get_google_config(user_id)
        for key in (
            "oauth_client_id",
            "oauth_client_secret",
            "oauth_access_token",
            "oauth_refresh_token",
            "token_expires_at",
            "account_email",
            "account_name",
            "account_picture",
            "maps_api_key",
            "home_address",
            "work_address",
            "auto_sync_enabled",
            "sync_interval_minutes",
            "enabled_services",
            "service_access_modes",
            "granted_scopes",
            "sync_window_days",
            "ignore_promotions",
            "briefing_enabled",
            "sync_paused",
            "last_synced_at",
        ):
            if key in patch:
                current[key] = patch[key]
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO google_suite_config(
                   user_id, oauth_client_id, oauth_client_secret, oauth_access_token,
                   oauth_refresh_token, token_expires_at, account_email, account_name,
                   account_picture, maps_api_key, home_address, work_address,
                   auto_sync_enabled, sync_interval_minutes, enabled_services,
                   service_access_modes, granted_scopes, sync_window_days,
                   ignore_promotions, briefing_enabled, sync_paused,
                   last_synced_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    oauth_client_id=excluded.oauth_client_id,
                    oauth_client_secret=excluded.oauth_client_secret,
                    oauth_access_token=excluded.oauth_access_token,
                    oauth_refresh_token=excluded.oauth_refresh_token,
                    token_expires_at=excluded.token_expires_at,
                    account_email=excluded.account_email,
                    account_name=excluded.account_name,
                    account_picture=excluded.account_picture,
                    maps_api_key=excluded.maps_api_key,
                    home_address=excluded.home_address,
                    work_address=excluded.work_address,
                    auto_sync_enabled=excluded.auto_sync_enabled,
                    sync_interval_minutes=excluded.sync_interval_minutes,
                    enabled_services=excluded.enabled_services,
                    service_access_modes=excluded.service_access_modes,
                    granted_scopes=excluded.granted_scopes,
                    sync_window_days=excluded.sync_window_days,
                    ignore_promotions=excluded.ignore_promotions,
                    briefing_enabled=excluded.briefing_enabled,
                    sync_paused=excluded.sync_paused,
                    last_synced_at=excluded.last_synced_at,
                    updated_at=excluded.updated_at""",
                (
                    user_id,
                    str(current["oauth_client_id"] or ""),
                    encrypt_secret(str(current["oauth_client_secret"] or "")),
                    encrypt_secret(str(current["oauth_access_token"] or "")),
                    encrypt_secret(str(current["oauth_refresh_token"] or "")),
                    current["token_expires_at"],
                    encrypt_secret(str(current["account_email"] or "")),
                    encrypt_secret(str(current["account_name"] or "")),
                    encrypt_secret(str(current["account_picture"] or "")),
                    encrypt_secret(str(current["maps_api_key"] or "")),
                    str(current["home_address"] or ""),
                    str(current["work_address"] or ""),
                    int(bool(current["auto_sync_enabled"])),
                    max(1, int(current["sync_interval_minutes"] or 15)),
                    json.dumps(list(current["enabled_services"] or [])),
                    json.dumps(dict(current["service_access_modes"] or {})),
                    json.dumps(list(current["granted_scopes"] or [])),
                    max(1, min(365, int(current["sync_window_days"] or 30))),
                    int(bool(current["ignore_promotions"])),
                    int(bool(current["briefing_enabled"])),
                    int(bool(current["sync_paused"])),
                    current["last_synced_at"],
                    now_iso,
                ),
            )
        self._google_config_cache.pop(user_id, None)
        return self.get_google_config(user_id)

    def upsert_google_account(
        self,
        user_id: str,
        *,
        account_email: str,
        account_name: str = "",
        account_picture: str = "",
        oauth_access_token: str = "",
        oauth_refresh_token: str = "",
        token_expires_at: str | None = None,
        granted_scopes: list[str] | None = None,
        is_active: bool = True,
    ) -> dict:
        email_clean = account_email.strip().lower()
        if not email_clean:
            return {}
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            if is_active:
                self._db().execute(
                    "UPDATE google_suite_accounts SET is_active=0 WHERE user_id=?",
                    (user_id,),
                )
            existing = self._db().execute(
                "SELECT connected_at, oauth_refresh_token FROM google_suite_accounts WHERE user_id=? AND account_email=?",
                (user_id, email_clean),
            ).fetchone()
            connected_at = str(existing["connected_at"]) if existing else now_iso
            effective_refresh = oauth_refresh_token or (
                decrypt_secret(existing["oauth_refresh_token"]) if existing else ""
            )
            self._db().execute(
                """INSERT INTO google_suite_accounts(
                    user_id, account_email, account_name, account_picture,
                    oauth_access_token, oauth_refresh_token, token_expires_at,
                    granted_scopes, is_active, connected_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, account_email) DO UPDATE SET
                    account_name=excluded.account_name,
                    account_picture=excluded.account_picture,
                    oauth_access_token=excluded.oauth_access_token,
                    oauth_refresh_token=excluded.oauth_refresh_token,
                    token_expires_at=excluded.token_expires_at,
                    granted_scopes=excluded.granted_scopes,
                    is_active=excluded.is_active,
                    updated_at=excluded.updated_at""",
                (
                    user_id,
                    email_clean,
                    account_name.strip() or email_clean,
                    account_picture.strip(),
                    encrypt_secret(oauth_access_token),
                    encrypt_secret(effective_refresh),
                    token_expires_at,
                    json.dumps(list(granted_scopes or [])),
                    1 if is_active else 0,
                    connected_at,
                    now_iso,
                ),
            )
        return self.get_google_account(user_id, email_clean) or {}

    def get_google_account(self, user_id: str, account_email: str) -> dict | None:
        row = self._db().execute(
            """SELECT user_id, account_email, account_name, account_picture,
                      oauth_access_token, oauth_refresh_token, token_expires_at,
                      granted_scopes, is_active, connected_at, updated_at
               FROM google_suite_accounts WHERE user_id=? AND account_email=?""",
            (user_id, account_email.strip().lower()),
        ).fetchone()
        if row is None:
            return None
        return {
            "user_id": str(row["user_id"]),
            "account_email": str(row["account_email"]),
            "account_name": str(row["account_name"] or ""),
            "account_picture": str(row["account_picture"] or ""),
            "oauth_access_token": decrypt_secret(row["oauth_access_token"]),
            "oauth_refresh_token": decrypt_secret(row["oauth_refresh_token"]),
            "token_expires_at": row["token_expires_at"],
            "granted_scopes": json.loads(row["granted_scopes"] or "[]"),
            "is_active": bool(row["is_active"]),
            "connected_at": row["connected_at"],
            "updated_at": row["updated_at"],
        }

    def list_google_accounts(self, user_id: str) -> list[dict]:
        rows = self._db().execute(
            """SELECT account_email, account_name, account_picture, token_expires_at,
                      granted_scopes, is_active, connected_at, updated_at
               FROM google_suite_accounts
               WHERE user_id=?
               ORDER BY is_active DESC, updated_at DESC""",
            (user_id,),
        ).fetchall()
        return [
            {
                "account_email": str(r["account_email"]),
                "account_name": str(r["account_name"] or r["account_email"]),
                "account_picture": str(r["account_picture"] or ""),
                "token_expires_at": r["token_expires_at"],
                "granted_scopes": json.loads(r["granted_scopes"] or "[]"),
                "is_active": bool(r["is_active"]),
                "connected_at": r["connected_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    def delete_google_account(self, user_id: str, account_email: str) -> bool:
        with self._lock, self._db():
            cur = self._db().execute(
                "DELETE FROM google_suite_accounts WHERE user_id=? AND account_email=?",
                (user_id, account_email.strip().lower()),
            )
        return cur.rowcount == 1

    def record_google_audit(
        self,
        user_id: str,
        *,
        service: str,
        action: str,
        account_email: str = "",
        scope_used: str = "",
        status: str = "ok",
        detail: str = "",
    ) -> dict:
        entry_id = f"gaud-{uuid4().hex[:12]}"
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        clean_detail = detail[:320]
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO google_workspace_audit(
                    id, user_id, account_email, service, action, scope_used, status, detail, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (entry_id, user_id, account_email, service, action, scope_used, status, clean_detail, now_iso),
            )
            # Keep last 250 audit records per user cleanly bounded
            self._db().execute(
                """DELETE FROM google_workspace_audit
                   WHERE user_id=? AND id NOT IN (
                       SELECT id FROM google_workspace_audit
                       WHERE user_id=? ORDER BY created_at DESC LIMIT 250
                   )""",
                (user_id, user_id),
            )
        return {
            "id": entry_id,
            "user_id": user_id,
            "account_email": account_email,
            "service": service,
            "action": action,
            "scope_used": scope_used,
            "status": status,
            "detail": clean_detail,
            "created_at": now_iso,
        }

    def list_google_audit(self, user_id: str, limit: int = 50) -> list[dict]:
        rows = self._db().execute(
            """SELECT id, account_email, service, action, scope_used, status, detail, created_at
               FROM google_workspace_audit
               WHERE user_id=?
               ORDER BY created_at DESC
               LIMIT ?""",
            (user_id, max(1, min(250, int(limit)))),
        ).fetchall()
        return [
            {
                "id": str(r["id"]),
                "account_email": str(r["account_email"] or ""),
                "service": str(r["service"]),
                "action": str(r["action"]),
                "scope_used": str(r["scope_used"] or ""),
                "status": str(r["status"]),
                "detail": str(r["detail"] or ""),
                "created_at": str(r["created_at"]),
            }
            for r in rows
        ]

    def _invalidate_google_items_cache(self, user_id: str) -> None:
        for key in list(self._google_items_cache.keys()):
            if key[0] == user_id:
                self._google_items_cache.pop(key, None)

    def purge_google_items(self, user_id: str) -> int:
        with self._lock, self._db():
            cur = self._db().execute("DELETE FROM google_suite_items WHERE user_id=?", (user_id,))
        self._invalidate_google_items_cache(user_id)
        return int(cur.rowcount or 0)

    def delete_google_item(self, user_id: str, service: str, item_id: str) -> bool:
        with self._lock, self._db():
            cur = self._db().execute(
                "DELETE FROM google_suite_items WHERE user_id=? AND service=? AND id=?",
                (user_id, service, item_id),
            )
        self._invalidate_google_items_cache(user_id)
        return cur.rowcount == 1

    def clear_google_service_items(self, user_id: str, service: str) -> None:
        with self._lock, self._db():
            self._db().execute(
                "DELETE FROM google_suite_items WHERE user_id=? AND service=?",
                (user_id, service),
            )
        self._invalidate_google_items_cache(user_id)

    def clear_google_session(self, user_id: str) -> dict:
        with self._lock, self._db():
            self._db().execute("DELETE FROM google_suite_items WHERE user_id=?", (user_id,))
            self._db().execute("DELETE FROM google_pending_actions WHERE user_id=?", (user_id,))
        self._invalidate_google_items_cache(user_id)
        self._google_config_cache.pop(user_id, None)
        return self.upsert_google_config(
            user_id,
            oauth_access_token="",
            oauth_refresh_token="",
            token_expires_at=None,
            account_email="",
            account_name="",
            account_picture="",
            last_synced_at=None,
        )

    def insert_conversation_routing_log(
        self,
        *,
        routing_id: str,
        request_id: str | None,
        user_id: str,
        prompt: str,
        question_type: str,
        matched_intents: list[str],
        ranked_sources: list[dict],
        queried_sources: list[str],
        live_refreshed_sources: list[str],
    ) -> dict:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO conversation_routing_log(
                   id, request_id, user_id, prompt, question_type,
                   matched_intents, ranked_sources, queried_sources,
                   live_refreshed_sources, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    routing_id,
                    request_id,
                    user_id,
                    prompt[:2000],
                    question_type,
                    json.dumps(matched_intents),
                    json.dumps(ranked_sources),
                    json.dumps(queried_sources),
                    json.dumps(live_refreshed_sources),
                    now_iso,
                ),
            )
        return {
            "id": routing_id,
            "request_id": request_id,
            "user_id": user_id,
            "prompt": prompt,
            "question_type": question_type,
            "matched_intents": matched_intents,
            "ranked_sources": ranked_sources,
            "queried_sources": queried_sources,
            "live_refreshed_sources": live_refreshed_sources,
            "created_at": now_iso,
        }

    def list_conversation_routing_logs(self, user_id: str, limit: int = 30) -> list[dict]:
        rows = self._db().execute(
            """SELECT * FROM conversation_routing_log
               WHERE user_id=? ORDER BY created_at DESC, rowid DESC LIMIT ?""",
            (user_id, max(1, min(limit, 200))),
        ).fetchall()
        return [
            {
                **dict(r),
                "matched_intents": json.loads(r["matched_intents"] or "[]"),
                "ranked_sources": json.loads(r["ranked_sources"] or "[]"),
                "queried_sources": json.loads(r["queried_sources"] or "[]"),
                "live_refreshed_sources": json.loads(r["live_refreshed_sources"] or "[]"),
            }
            for r in rows
        ]

    def upsert_google_item(
        self,
        *,
        user_id: str,
        service: str,
        item_id: str,
        title: str,
        subtitle: str = "",
        summary: str = "",
        status: str = "active",
        priority: str = "normal",
        scheduled_at: str | None = None,
        location: str = "",
        metadata: dict | None = None,
    ) -> dict:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        meta_json = json.dumps(metadata or {})
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO google_suite_items(
                   id, user_id, service, title, subtitle, summary, status,
                   priority, scheduled_at, location, metadata, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, service, id) DO UPDATE SET
                    title=excluded.title,
                    subtitle=excluded.subtitle,
                    summary=excluded.summary,
                    status=excluded.status,
                    priority=excluded.priority,
                    scheduled_at=excluded.scheduled_at,
                    location=excluded.location,
                    metadata=excluded.metadata,
                    updated_at=excluded.updated_at""",
                (
                    item_id,
                    user_id,
                    service,
                    encrypt_secret(title),
                    encrypt_secret(subtitle),
                    encrypt_secret(summary),
                    status,
                    priority,
                    scheduled_at,
                    encrypt_secret(location),
                    encrypt_secret(meta_json),
                    now_iso,
                ),
            )
        self._invalidate_google_items_cache(user_id)
        return {
            "id": item_id,
            "user_id": user_id,
            "service": service,
            "title": title,
            "subtitle": subtitle,
            "summary": summary,
            "status": status,
            "priority": priority,
            "scheduled_at": scheduled_at,
            "location": location,
            "metadata": metadata or {},
            "updated_at": now_iso,
        }

    def list_google_items(self, user_id: str, service: str | None = None) -> list[dict]:
        cache_key = (user_id, service)
        cached = self._google_items_cache.get(cache_key)
        if cached is not None:
            return [dict(item) for item in cached]
        if service:
            order_dir = "ASC" if service == "calendar" else "DESC"
            rows = self._db().execute(
                f"""SELECT * FROM google_suite_items
                    WHERE user_id=? AND service=?
                    ORDER BY COALESCE(scheduled_at, updated_at) {order_dir}, rowid DESC""",
                (user_id, service),
            ).fetchall()
        else:
            rows = self._db().execute(
                """SELECT * FROM google_suite_items
                   WHERE user_id=?
                   ORDER BY updated_at DESC, rowid DESC""",
                (user_id,),
            ).fetchall()
        out: list[dict] = []
        for row in rows:
            raw_meta = decrypt_secret(row["metadata"]) or "{}"
            try:
                parsed_meta = json.loads(raw_meta)
            except json.JSONDecodeError:
                parsed_meta = {}
            out.append({
                "id": str(row["id"]),
                "user_id": str(row["user_id"]),
                "service": str(row["service"]),
                "title": decrypt_secret(row["title"]),
                "subtitle": decrypt_secret(row["subtitle"]),
                "summary": decrypt_secret(row["summary"]),
                "status": str(row["status"] or ""),
                "priority": str(row["priority"] or "normal"),
                "scheduled_at": row["scheduled_at"],
                "location": decrypt_secret(row["location"]),
                "metadata": parsed_meta,
                "updated_at": row["updated_at"],
            })
        self._google_items_cache[cache_key] = out
        return [dict(item) for item in out]

    def upsert_google_automation_rule(
        self,
        *,
        rule_id: str,
        user_id: str,
        name: str,
        trigger_kind: str,
        schedule_expr: str,
        action_kind: str,
        enabled: bool = True,
        last_run_at: str | None = None,
        last_result: str | None = None,
    ) -> dict:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO google_automation_rules(
                   id, user_id, name, trigger_kind, schedule_expr, action_kind,
                   enabled, last_run_at, last_result, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    trigger_kind=excluded.trigger_kind,
                    schedule_expr=excluded.schedule_expr,
                    action_kind=excluded.action_kind,
                    enabled=excluded.enabled,
                    last_run_at=COALESCE(excluded.last_run_at, google_automation_rules.last_run_at),
                    last_result=COALESCE(excluded.last_result, google_automation_rules.last_result),
                    updated_at=excluded.updated_at""",
                (
                    rule_id, user_id, name, trigger_kind, schedule_expr, action_kind,
                    int(bool(enabled)), last_run_at, last_result, now_iso,
                ),
            )
        return next(
            item for item in self.list_google_automation_rules(user_id)
            if item["id"] == rule_id
        )

    def list_google_automation_rules(self, user_id: str) -> list[dict]:
        rows = self._db().execute(
            """SELECT * FROM google_automation_rules
               WHERE user_id=? ORDER BY updated_at DESC""",
            (user_id,),
        ).fetchall()
        return [{**dict(r), "enabled": bool(r["enabled"])} for r in rows]

    def delete_google_automation_rule(self, rule_id: str, user_id: str) -> bool:
        with self._lock, self._db():
            cur = self._db().execute(
                "DELETE FROM google_automation_rules WHERE id=? AND user_id=?",
                (rule_id, user_id),
            )
        return cur.rowcount == 1

    def create_google_pending_action(
        self,
        *,
        action_id: str,
        user_id: str,
        service: str,
        action_type: str,
        title: str,
        payload: dict,
    ) -> dict:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO google_pending_actions(
                   id, user_id, service, action_type, title, payload, state, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'AWAITING_APPROVAL', ?, ?)""",
                (action_id, user_id, service, action_type, title, json.dumps(payload), now_iso, now_iso),
            )
        return {
            "id": action_id,
            "user_id": user_id,
            "service": service,
            "action_type": action_type,
            "title": title,
            "payload": payload,
            "state": "AWAITING_APPROVAL",
            "executed_result": None,
            "created_at": now_iso,
            "updated_at": now_iso,
        }

    def list_google_pending_actions(self, user_id: str, state: str | None = None) -> list[dict]:
        if state:
            rows = self._db().execute(
                "SELECT * FROM google_pending_actions WHERE user_id=? AND state=? ORDER BY created_at DESC",
                (user_id, state),
            ).fetchall()
        else:
            rows = self._db().execute(
                "SELECT * FROM google_pending_actions WHERE user_id=? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
        return [
            {
                **dict(r),
                "payload": json.loads(r["payload"] or "{}"),
                "executed_result": json.loads(r["executed_result"]) if r["executed_result"] else None,
            }
            for r in rows
        ]

    def update_google_pending_action(
        self, action_id: str, user_id: str, state: str, executed_result: dict | None = None,
    ) -> dict:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            cur = self._db().execute(
                """UPDATE google_pending_actions
                   SET state=?, executed_result=?, updated_at=?
                   WHERE id=? AND user_id=?""",
                (
                    state,
                    json.dumps(executed_result) if executed_result is not None else None,
                    now_iso,
                    action_id,
                    user_id,
                ),
            )
        if cur.rowcount != 1:
            raise LookupError(action_id)
        rows = self.list_google_pending_actions(user_id)
        return next(item for item in rows if item["id"] == action_id)

    # -------------------------------------------------------------------------
    # AUTONOMOUS WORKFLOWS, STAGE VELOCITY ETA & UNIFIED NOTIFICATIONS
    # -------------------------------------------------------------------------
    def upsert_autonomous_workflow(self, record: dict) -> dict:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        updated = str(record.get("updated_at") or now_iso)
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO autonomous_workflows(
                       id, user_id, project_id, mission_id, objective, risk_tier, state,
                       current_stage, current_subtask, progress_percent, recommended_model,
                       active_model, tasks_complete, tasks_remaining, success_rate,
                       errors_detected, errors_fixed, started_at, eta_at,
                       initial_eta_seconds, remaining_seconds, deadline_breached,
                       blocker_reason, stages_json, subtasks_json, model_decisions_json,
                       validation_runs_json, repair_history_json, proactive_updates_json,
                       artifacts_json, updated_at
                   ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET
                       project_id=excluded.project_id,
                       mission_id=excluded.mission_id,
                       risk_tier=excluded.risk_tier,
                       state=excluded.state,
                       current_stage=excluded.current_stage,
                       current_subtask=excluded.current_subtask,
                       progress_percent=excluded.progress_percent,
                       recommended_model=excluded.recommended_model,
                       active_model=excluded.active_model,
                       tasks_complete=excluded.tasks_complete,
                       tasks_remaining=excluded.tasks_remaining,
                       success_rate=excluded.success_rate,
                       errors_detected=excluded.errors_detected,
                       errors_fixed=excluded.errors_fixed,
                       eta_at=excluded.eta_at,
                       initial_eta_seconds=excluded.initial_eta_seconds,
                       remaining_seconds=excluded.remaining_seconds,
                       deadline_breached=excluded.deadline_breached,
                       blocker_reason=excluded.blocker_reason,
                       stages_json=excluded.stages_json,
                       subtasks_json=excluded.subtasks_json,
                       model_decisions_json=excluded.model_decisions_json,
                       validation_runs_json=excluded.validation_runs_json,
                       repair_history_json=excluded.repair_history_json,
                       proactive_updates_json=excluded.proactive_updates_json,
                       artifacts_json=excluded.artifacts_json,
                       updated_at=excluded.updated_at""",
                (
                    str(record["id"]),
                    str(record["user_id"]),
                    record.get("project_id"),
                    record.get("mission_id"),
                    str(record["objective"]),
                    str(record.get("risk_tier") or "workspace_safe"),
                    str(record["state"]),
                    str(record["current_stage"]),
                    str(record["current_subtask"]),
                    int(record.get("progress_percent", 0)),
                    str(record.get("recommended_model") or "qwen2.5-coder:14b"),
                    str(record.get("active_model") or "qwen2.5-coder:14b"),
                    int(record.get("tasks_complete", 0)),
                    int(record.get("tasks_remaining", 0)),
                    float(record.get("success_rate", 100.0)),
                    int(record.get("errors_detected", 0)),
                    int(record.get("errors_fixed", 0)),
                    str(record.get("started_at") or now_iso),
                    str(record.get("eta_at") or now_iso),
                    float(record.get("initial_eta_seconds", 60.0)),
                    float(record.get("remaining_seconds", 0.0)),
                    1 if record.get("deadline_breached") else 0,
                    record.get("blocker_reason"),
                    json.dumps(record.get("stages", [])),
                    json.dumps(record.get("subtasks", [])),
                    json.dumps(record.get("model_decisions", [])),
                    json.dumps(record.get("validation_runs", [])),
                    json.dumps(record.get("repair_history", [])),
                    json.dumps(record.get("proactive_updates", [])),
                    json.dumps(record.get("artifacts", [])),
                    updated,
                ),
            )
        return self.get_autonomous_workflow(str(record["id"]), str(record["user_id"])) or record

    @staticmethod
    def _hydrate_workflow_row(r: sqlite3.Row) -> dict:
        d = dict(r)
        return {
            "id": d["id"],
            "user_id": d["user_id"],
            "project_id": d["project_id"],
            "mission_id": d["mission_id"],
            "objective": d["objective"],
            "risk_tier": d["risk_tier"],
            "state": d["state"],
            "current_stage": d["current_stage"],
            "current_subtask": d["current_subtask"],
            "progress_percent": int(d["progress_percent"]),
            "recommended_model": d["recommended_model"],
            "active_model": d["active_model"],
            "tasks_complete": int(d["tasks_complete"]),
            "tasks_remaining": int(d["tasks_remaining"]),
            "success_rate": float(d["success_rate"]),
            "errors_detected": int(d["errors_detected"]),
            "errors_fixed": int(d["errors_fixed"]),
            "started_at": d["started_at"],
            "eta_at": d["eta_at"],
            "initial_eta_seconds": float(d["initial_eta_seconds"]),
            "remaining_seconds": float(d["remaining_seconds"]),
            "deadline_breached": bool(d["deadline_breached"]),
            "blocker_reason": d["blocker_reason"],
            "stages": json.loads(d["stages_json"] or "[]"),
            "subtasks": json.loads(d["subtasks_json"] or "[]"),
            "model_decisions": json.loads(d["model_decisions_json"] or "[]"),
            "validation_runs": json.loads(d["validation_runs_json"] or "[]"),
            "repair_history": json.loads(d["repair_history_json"] or "[]"),
            "proactive_updates": json.loads(d["proactive_updates_json"] or "[]"),
            "artifacts": json.loads(d["artifacts_json"] or "[]"),
            "updated_at": d["updated_at"],
        }

    def get_autonomous_workflow(self, workflow_id: str, user_id: str | None = None) -> dict | None:
        if user_id:
            row = self._db().execute(
                "SELECT * FROM autonomous_workflows WHERE id=? AND user_id=?",
                (workflow_id, user_id),
            ).fetchone()
        else:
            row = self._db().execute(
                "SELECT * FROM autonomous_workflows WHERE id=?",
                (workflow_id,),
            ).fetchone()
        return self._hydrate_workflow_row(row) if row else None

    def list_autonomous_workflows(self, user_id: str, limit: int = 25) -> list[dict]:
        rows = self._db().execute(
            "SELECT * FROM autonomous_workflows WHERE user_id=? ORDER BY updated_at DESC LIMIT ?",
            (user_id, max(1, int(limit))),
        ).fetchall()
        return [self._hydrate_workflow_row(r) for r in rows]

    def delete_autonomous_workflow(self, workflow_id: str, user_id: str) -> bool:
        with self._lock, self._db():
            cur = self._db().execute(
                "DELETE FROM autonomous_workflows WHERE id=? AND user_id=?",
                (workflow_id, user_id),
            )
            return cur.rowcount > 0

    def record_stage_velocity(self, stage_name: str, duration_seconds: float) -> None:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        dur = max(0.05, float(duration_seconds))
        with self._lock, self._db():
            existing = self._db().execute(
                "SELECT ema_duration_seconds, sample_count FROM workflow_stage_velocity WHERE stage_name=?",
                (stage_name,),
            ).fetchone()
            if existing:
                ema = 0.7 * float(existing["ema_duration_seconds"]) + 0.3 * dur
                cnt = int(existing["sample_count"]) + 1
                self._db().execute(
                    "UPDATE workflow_stage_velocity SET ema_duration_seconds=?, sample_count=?, updated_at=? WHERE stage_name=?",
                    (ema, cnt, now_iso, stage_name),
                )
            else:
                self._db().execute(
                    "INSERT INTO workflow_stage_velocity(stage_name, ema_duration_seconds, sample_count, updated_at) VALUES (?,?,?,?)",
                    (stage_name, dur, 1, now_iso),
                )

    def get_stage_velocities(self) -> dict[str, float]:
        rows = self._db().execute("SELECT stage_name, ema_duration_seconds FROM workflow_stage_velocity").fetchall()
        return {str(r["stage_name"]): float(r["ema_duration_seconds"]) for r in rows}

    def create_notification(
        self,
        *,
        notif_id: str,
        user_id: str,
        category: str,
        title: str,
        message: str,
        severity: str = "info",
        related_url: str = "/",
        related_label: str = "Open",
        related_id: str | None = None,
        dedupe_key: str | None = None,
        metadata: dict | None = None,
    ) -> dict:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            if dedupe_key:
                existing = self._db().execute(
                    "SELECT * FROM omnis_notifications WHERE user_id=? AND dedupe_key=? AND is_dismissed=0",
                    (user_id, dedupe_key),
                ).fetchone()
                if existing:
                    return self._hydrate_notification_row(existing)
            self._db().execute(
                """INSERT OR REPLACE INTO omnis_notifications(
                       id, user_id, category, severity, title, message,
                       related_url, related_label, related_id, dedupe_key,
                       is_read, is_dismissed, snoozed_until, metadata_json,
                       created_at, updated_at
                   ) VALUES (?,?,?,?,?,?,?,?,?,?,0,0,NULL,?,?,?)""",
                (
                    notif_id,
                    user_id,
                    category,
                    severity,
                    title,
                    message,
                    related_url,
                    related_label,
                    related_id,
                    dedupe_key,
                    json.dumps(metadata or {}),
                    now_iso,
                    now_iso,
                ),
            )
            row = self._db().execute(
                "SELECT * FROM omnis_notifications WHERE id=?", (notif_id,)
            ).fetchone()
        return self._hydrate_notification_row(row) if row else {"id": notif_id}

    @staticmethod
    def _hydrate_notification_row(r: sqlite3.Row) -> dict:
        d = dict(r)
        return {
            "id": d["id"],
            "user_id": d["user_id"],
            "category": d["category"],
            "severity": d["severity"],
            "title": d["title"],
            "message": d["message"],
            "related_url": d["related_url"],
            "related_label": d["related_label"],
            "related_id": d["related_id"],
            "dedupe_key": d["dedupe_key"],
            "is_read": bool(d["is_read"]),
            "is_dismissed": bool(d["is_dismissed"]),
            "snoozed_until": d["snoozed_until"],
            "metadata": json.loads(d["metadata_json"] or "{}"),
            "created_at": d["created_at"],
            "updated_at": d["updated_at"],
        }

    def list_notifications(
        self,
        user_id: str,
        *,
        category: str | None = None,
        include_dismissed: bool = False,
        now_iso: str | None = None,
        limit: int = 80,
    ) -> list[dict]:
        clauses = ["user_id=?"]
        params: list[object] = [user_id]
        if not include_dismissed:
            clauses.append("is_dismissed=0")
        if category and category != "all":
            clauses.append("category=?")
            params.append(category)
        if now_iso:
            clauses.append("(snoozed_until IS NULL OR snoozed_until <= ?)")
            params.append(now_iso)
        params.append(max(1, int(limit)))
        sql = f"SELECT * FROM omnis_notifications WHERE {' AND '.join(clauses)} ORDER BY created_at DESC LIMIT ?"
        rows = self._db().execute(sql, tuple(params)).fetchall()
        return [self._hydrate_notification_row(r) for r in rows]

    def update_notification_state(
        self,
        notif_id: str,
        user_id: str,
        *,
        is_read: bool | None = None,
        is_dismissed: bool | None = None,
        snoozed_until: str | None = None,
        clear_snooze: bool = False,
    ) -> dict | None:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            existing = self._db().execute(
                "SELECT * FROM omnis_notifications WHERE id=? AND user_id=?",
                (notif_id, user_id),
            ).fetchone()
            if not existing:
                return None
            new_read = int(existing["is_read"]) if is_read is None else (1 if is_read else 0)
            new_dismissed = int(existing["is_dismissed"]) if is_dismissed is None else (1 if is_dismissed else 0)
            new_snooze = None if clear_snooze else (snoozed_until if snoozed_until is not None else existing["snoozed_until"])
            self._db().execute(
                """UPDATE omnis_notifications
                   SET is_read=?, is_dismissed=?, snoozed_until=?, updated_at=?
                   WHERE id=? AND user_id=?""",
                (new_read, new_dismissed, new_snooze, now_iso, notif_id, user_id),
            )
            row = self._db().execute(
                "SELECT * FROM omnis_notifications WHERE id=? AND user_id=?",
                (notif_id, user_id),
            ).fetchone()
        return self._hydrate_notification_row(row) if row else None

    def mark_all_notifications_read(self, user_id: str) -> int:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            cur = self._db().execute(
                "UPDATE omnis_notifications SET is_read=1, updated_at=? WHERE user_id=? AND is_read=0",
                (now_iso, user_id),
            )
        return int(cur.rowcount)

    # -------------------------------------------------------------------------
    # OMNIS PLUGIN REGISTRY, EXECUTION EVIDENCE LOG & APPROVAL GATES
    # -------------------------------------------------------------------------
    def upsert_plugin_record(
        self,
        *,
        plugin_id: str,
        name: str,
        version: str,
        organ_role: str,
        enabled: bool,
        granted_permissions: list[str],
        spec: dict,
    ) -> dict:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            existing = self._db().execute(
                "SELECT enabled, granted_permissions_json FROM omnis_plugins WHERE id=?",
                (plugin_id,),
            ).fetchone()
            eff_enabled = int(existing["enabled"]) if existing is not None else (1 if enabled else 0)
            eff_perms = (
                json.loads(existing["granted_permissions_json"])
                if existing is not None
                else list(granted_permissions)
            )
            self._db().execute(
                """INSERT INTO omnis_plugins(
                       id, name, version, organ_role, enabled,
                       granted_permissions_json, spec_json, updated_at
                   ) VALUES (?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET
                       name=excluded.name,
                       version=excluded.version,
                       organ_role=excluded.organ_role,
                       spec_json=excluded.spec_json,
                       updated_at=excluded.updated_at""",
                (
                    plugin_id,
                    name,
                    version,
                    organ_role,
                    eff_enabled,
                    json.dumps(eff_perms),
                    json.dumps(spec),
                    now_iso,
                ),
            )
        return self.get_plugin_record(plugin_id) or {}

    def set_plugin_enabled_and_permissions(
        self,
        plugin_id: str,
        *,
        enabled: bool | None = None,
        granted_permissions: list[str] | None = None,
    ) -> dict | None:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            existing = self._db().execute(
                "SELECT * FROM omnis_plugins WHERE id=?", (plugin_id,)
            ).fetchone()
            if not existing:
                return None
            new_enabled = int(existing["enabled"]) if enabled is None else (1 if enabled else 0)
            new_perms = (
                existing["granted_permissions_json"]
                if granted_permissions is None
                else json.dumps(list(granted_permissions))
            )
            self._db().execute(
                "UPDATE omnis_plugins SET enabled=?, granted_permissions_json=?, updated_at=? WHERE id=?",
                (new_enabled, new_perms, now_iso, plugin_id),
            )
        return self.get_plugin_record(plugin_id)

    def get_plugin_record(self, plugin_id: str) -> dict | None:
        row = self._db().execute(
            "SELECT * FROM omnis_plugins WHERE id=?", (plugin_id,)
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        return {
            "id": d["id"],
            "name": d["name"],
            "version": d["version"],
            "organ_role": d["organ_role"],
            "enabled": bool(d["enabled"]),
            "granted_permissions": json.loads(d["granted_permissions_json"] or "[]"),
            "spec": json.loads(d["spec_json"] or "{}"),
            "updated_at": d["updated_at"],
        }

    def list_plugin_records(self) -> list[dict]:
        rows = self._db().execute("SELECT * FROM omnis_plugins ORDER BY id ASC").fetchall()
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "version": r["version"],
                "organ_role": r["organ_role"],
                "enabled": bool(r["enabled"]),
                "granted_permissions": json.loads(r["granted_permissions_json"] or "[]"),
                "spec": json.loads(r["spec_json"] or "{}"),
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    def insert_plugin_execution_log(self, entry: dict) -> dict:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        created = str(entry.get("created_at") or now_iso)
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO plugin_execution_log(
                       id, user_id, workflow_id, plugin_id, action_name, status,
                       risk_tier, latency_ms, logs_json, outputs_json,
                       evidence_json, diagnostics_json, rollback_json, created_at
                   ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    str(entry["id"]),
                    str(entry["user_id"]),
                    entry.get("workflow_id"),
                    str(entry["plugin_id"]),
                    str(entry["action_name"]),
                    str(entry["status"]),
                    str(entry.get("risk_tier") or "workspace_safe"),
                    float(entry.get("latency_ms", 0.0)),
                    json.dumps(entry.get("logs", [])),
                    json.dumps(entry.get("outputs", {})),
                    json.dumps(entry.get("evidence", {})),
                    json.dumps(entry.get("diagnostics", [])),
                    json.dumps(entry["rollback"]) if entry.get("rollback") is not None else None,
                    created,
                ),
            )
        return {**entry, "created_at": created}

    def list_plugin_execution_logs(
        self,
        user_id: str,
        *,
        workflow_id: str | None = None,
        plugin_id: str | None = None,
        limit: int = 40,
    ) -> list[dict]:
        clauses = ["user_id=?"]
        params: list[object] = [user_id]
        if workflow_id:
            clauses.append("workflow_id=?")
            params.append(workflow_id)
        if plugin_id:
            clauses.append("plugin_id=?")
            params.append(plugin_id)
        params.append(max(1, int(limit)))
        order = "ASC" if workflow_id else "DESC"
        rows = self._db().execute(
            f"SELECT * FROM plugin_execution_log WHERE {' AND '.join(clauses)} ORDER BY created_at {order} LIMIT ?",
            tuple(params),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "user_id": r["user_id"],
                "workflow_id": r["workflow_id"],
                "plugin_id": r["plugin_id"],
                "action_name": r["action_name"],
                "status": r["status"],
                "risk_tier": r["risk_tier"],
                "latency_ms": float(r["latency_ms"]),
                "logs": json.loads(r["logs_json"] or "[]"),
                "outputs": json.loads(r["outputs_json"] or "{}"),
                "evidence": json.loads(r["evidence_json"] or "{}"),
                "diagnostics": json.loads(r["diagnostics_json"] or "[]"),
                "rollback": json.loads(r["rollback_json"]) if r["rollback_json"] else None,
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def create_plugin_pending_approval(
        self,
        *,
        proposal_id: str,
        user_id: str,
        plugin_id: str,
        action_name: str,
        title: str,
        arguments: dict,
    ) -> dict:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO plugin_pending_approvals(
                       id, user_id, plugin_id, action_name, title,
                       arguments_json, state, result_json, created_at, updated_at
                   ) VALUES (?,?,?,?,?,?,'AWAITING_APPROVAL',NULL,?,?)""",
                (
                    proposal_id,
                    user_id,
                    plugin_id,
                    action_name,
                    title,
                    json.dumps(arguments),
                    now_iso,
                    now_iso,
                ),
            )
        return self.get_plugin_pending_approval(proposal_id, user_id) or {}

    def get_plugin_pending_approval(self, proposal_id: str, user_id: str | None = None) -> dict | None:
        if user_id:
            row = self._db().execute(
                "SELECT * FROM plugin_pending_approvals WHERE id=? AND user_id=?",
                (proposal_id, user_id),
            ).fetchone()
        else:
            row = self._db().execute(
                "SELECT * FROM plugin_pending_approvals WHERE id=?", (proposal_id,)
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        return {
            "id": d["id"],
            "user_id": d["user_id"],
            "plugin_id": d["plugin_id"],
            "action_name": d["action_name"],
            "title": d["title"],
            "arguments": json.loads(d["arguments_json"] or "{}"),
            "state": d["state"],
            "result": json.loads(d["result_json"]) if d["result_json"] else None,
            "created_at": d["created_at"],
            "updated_at": d["updated_at"],
        }

    def list_plugin_pending_approvals(self, user_id: str, state: str | None = None) -> list[dict]:
        if state:
            rows = self._db().execute(
                "SELECT * FROM plugin_pending_approvals WHERE user_id=? AND state=? ORDER BY created_at DESC",
                (user_id, state),
            ).fetchall()
        else:
            rows = self._db().execute(
                "SELECT * FROM plugin_pending_approvals WHERE user_id=? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "user_id": r["user_id"],
                "plugin_id": r["plugin_id"],
                "action_name": r["action_name"],
                "title": r["title"],
                "arguments": json.loads(r["arguments_json"] or "{}"),
                "state": r["state"],
                "result": json.loads(r["result_json"]) if r["result_json"] else None,
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    def update_plugin_pending_approval(
        self, proposal_id: str, user_id: str, state: str, result: dict | None = None,
    ) -> dict | None:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            self._db().execute(
                """UPDATE plugin_pending_approvals
                   SET state=?, result_json=?, updated_at=?
                   WHERE id=? AND user_id=?""",
                (
                    state,
                    json.dumps(result) if result is not None else None,
                    now_iso,
                    proposal_id,
                    user_id,
                ),
            )
        return self.get_plugin_pending_approval(proposal_id, user_id)

    # ---- RC2 First-Run Onboarding, Installation ID, Owner Profile & Model Pull Jobs ----

    def get_or_create_installation_id(self) -> str:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db() as connection:
            row = connection.execute(
                "SELECT installation_id FROM system_installation WHERE id=1",
            ).fetchone()
            if row and row["installation_id"]:
                return str(row["installation_id"])
            install_id = f"omnis-{uuid4().hex[:16]}"
            connection.execute(
                """INSERT OR IGNORE INTO system_installation (id, installation_id, created_at)
                   VALUES (1, ?, ?)""",
                (install_id, now_iso),
            )
            row2 = connection.execute(
                "SELECT installation_id FROM system_installation WHERE id=1",
            ).fetchone()
            return str(row2["installation_id"]) if row2 else install_id

    def user_has_existing_activity(self, user_id: str) -> bool:
        with self._lock:
            db = self._db()
            for table in ("conversations", "projects", "memories"):
                row = db.execute(
                    f"SELECT 1 FROM {table} WHERE user_id=? LIMIT 1",
                    (user_id,),
                ).fetchone()
                if row is not None:
                    return True
        return False

    def get_onboarding_state(self, user_id: str) -> dict | None:
        with self._lock:
            row = self._db().execute(
                "SELECT * FROM onboarding_state WHERE user_id=?",
                (user_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "user_id": row["user_id"],
            "installation_id": row["installation_id"],
            "status": row["status"],
            "current_step": row["current_step"],
            "selected_tier": row["selected_tier"],
            "custom_models": json.loads(row["custom_models_json"]) if row["custom_models_json"] else {},
            "hardware_snapshot": json.loads(row["hardware_snapshot_json"]) if row["hardware_snapshot_json"] else None,
            "first_conversation_id": row["first_conversation_id"],
            "started_at": row["started_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
        }

    def upsert_onboarding_state(
        self,
        user_id: str,
        *,
        status: str | None = None,
        current_step: str | None = None,
        selected_tier: str | None = None,
        custom_models: dict[str, str] | None = None,
        hardware_snapshot: dict[str, object] | None = None,
        first_conversation_id: str | None = None,
        completed_at: str | None = None,
    ) -> dict:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        install_id = self.get_or_create_installation_id()
        existing = self.get_onboarding_state(user_id)
        next_status = status if status is not None else (existing["status"] if existing else "not_started")
        next_step = current_step if current_step is not None else (existing["current_step"] if existing else "awakening")
        next_tier = selected_tier if selected_tier is not None else (existing["selected_tier"] if existing else None)
        next_custom = custom_models if custom_models is not None else (existing["custom_models"] if existing else {})
        next_hw = hardware_snapshot if hardware_snapshot is not None else (existing["hardware_snapshot"] if existing else None)
        next_conv = (
            first_conversation_id
            if first_conversation_id is not None
            else (existing["first_conversation_id"] if existing else None)
        )
        next_started = existing["started_at"] if existing else now_iso
        next_completed = completed_at if completed_at is not None else (existing["completed_at"] if existing else None)

        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO onboarding_state (
                       user_id, installation_id, status, current_step, selected_tier,
                       custom_models_json, hardware_snapshot_json, first_conversation_id,
                       started_at, updated_at, completed_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(user_id) DO UPDATE SET
                       status=excluded.status,
                       current_step=excluded.current_step,
                       selected_tier=excluded.selected_tier,
                       custom_models_json=excluded.custom_models_json,
                       hardware_snapshot_json=excluded.hardware_snapshot_json,
                       first_conversation_id=excluded.first_conversation_id,
                       updated_at=excluded.updated_at,
                       completed_at=excluded.completed_at""",
                (
                    user_id,
                    install_id,
                    next_status,
                    next_step,
                    next_tier,
                    json.dumps(next_custom) if next_custom else None,
                    json.dumps(next_hw) if next_hw is not None else None,
                    next_conv,
                    next_started,
                    now_iso,
                    next_completed,
                ),
            )
        result = self.get_onboarding_state(user_id)
        assert result is not None
        return result

    def get_owner_profile(self, user_id: str) -> dict | None:
        with self._lock:
            row = self._db().execute(
                "SELECT * FROM owner_profiles WHERE user_id=?",
                (user_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "user_id": row["user_id"],
            "display_name": row["display_name"],
            "preferred_title": row["preferred_title"],
            "primary_role": row["primary_role"],
            "communication_style": row["communication_style"],
            "primary_focus": row["primary_focus"],
            "timezone": row["timezone"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def upsert_owner_profile(
        self,
        user_id: str,
        *,
        display_name: str,
        primary_role: str,
        communication_style: str,
        preferred_title: str = "",
        primary_focus: str = "",
        timezone: str = "",
    ) -> dict:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        existing = self.get_owner_profile(user_id)
        created_at = existing["created_at"] if existing else now_iso
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO owner_profiles (
                       user_id, display_name, preferred_title, primary_role,
                       communication_style, primary_focus, timezone, created_at, updated_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(user_id) DO UPDATE SET
                       display_name=excluded.display_name,
                       preferred_title=excluded.preferred_title,
                       primary_role=excluded.primary_role,
                       communication_style=excluded.communication_style,
                       primary_focus=excluded.primary_focus,
                       timezone=excluded.timezone,
                       updated_at=excluded.updated_at""",
                (
                    user_id,
                    display_name.strip(),
                    preferred_title.strip(),
                    primary_role.strip(),
                    communication_style.strip(),
                    primary_focus.strip(),
                    timezone.strip(),
                    created_at,
                    now_iso,
                ),
            )
        result = self.get_owner_profile(user_id)
        assert result is not None
        return result

    def list_model_download_jobs(self, user_id: str) -> list[dict]:
        with self._lock:
            rows = self._db().execute(
                """SELECT * FROM model_download_jobs
                   WHERE user_id=?
                   ORDER BY created_at ASC, id ASC""",
                (user_id,),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "user_id": r["user_id"],
                "model_name": r["model_name"],
                "role": r["role"],
                "status": r["status"],
                "digest": r["digest"],
                "total_bytes": int(r["total_bytes"] or 0),
                "completed_bytes": int(r["completed_bytes"] or 0),
                "status_detail": r["status_detail"],
                "error_message": r["error_message"],
                "attempt_count": int(r["attempt_count"] or 0),
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
                "completed_at": r["completed_at"],
            }
            for r in rows
        ]

    def upsert_model_download_job(
        self,
        *,
        job_id: str,
        user_id: str,
        model_name: str,
        role: str,
        status: str,
        digest: str = "",
        total_bytes: int = 0,
        completed_bytes: int = 0,
        status_detail: str = "",
        error_message: str = "",
        attempt_count: int = 0,
        completed_at: str | None = None,
    ) -> dict:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db():
            self._db().execute(
                """INSERT INTO model_download_jobs (
                       id, user_id, model_name, role, status, digest,
                       total_bytes, completed_bytes, status_detail, error_message,
                       attempt_count, created_at, updated_at, completed_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                       status=excluded.status,
                       digest=excluded.digest,
                       total_bytes=excluded.total_bytes,
                       completed_bytes=excluded.completed_bytes,
                       status_detail=excluded.status_detail,
                       error_message=excluded.error_message,
                       attempt_count=excluded.attempt_count,
                       updated_at=excluded.updated_at,
                       completed_at=excluded.completed_at""",
                (
                    job_id,
                    user_id,
                    model_name,
                    role,
                    status,
                    digest,
                    int(total_bytes),
                    int(completed_bytes),
                    status_detail,
                    error_message,
                    int(attempt_count),
                    now_iso,
                    now_iso,
                    completed_at,
                ),
            )
            row = self._db().execute(
                "SELECT * FROM model_download_jobs WHERE id=?",
                (job_id,),
            ).fetchone()
        assert row is not None
        return {
            "id": row["id"],
            "user_id": row["user_id"],
            "model_name": row["model_name"],
            "role": row["role"],
            "status": row["status"],
            "digest": row["digest"],
            "total_bytes": int(row["total_bytes"] or 0),
            "completed_bytes": int(row["completed_bytes"] or 0),
            "status_detail": row["status_detail"],
            "error_message": row["error_message"],
            "attempt_count": int(row["attempt_count"] or 0),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
        }

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None
