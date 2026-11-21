import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.infrastructure.sqlite import SQLiteDatabase
from app.integration.models import AgentRequest, Intent
from app.intelligence.models import TaskCategory
from app.memory.models import Memory
from app.missions.models import Goal, Milestone, Mission
from app.orchestration.models import AgentStep, OrchestrationResult
from app.projects.models import (
    Project,
    ProjectDependency,
    ProjectDependencyEdge,
    ProjectFile,
    ProjectInheritance,
    ProjectSemanticEdge,
    ProjectSymbol,
)
from app.runtime.models import RuntimeSession, RuntimeState
from app.terminal.models import ExecutionState, TerminalExecution


@pytest.fixture
def database(tmp_path: Path):
    instance = SQLiteDatabase(tmp_path / "sqlite-coverage.db")
    instance.initialize()
    try:
        yield instance
    finally:
        instance.close()


def _insert_project(database: SQLiteDatabase, root: Path, project_id: str = "project-1") -> None:
    database.insert_project(Project(
        id=project_id,
        user_id="user-1",
        name="Coverage project",
        root_path=str(root),
        repository_root=str(root),
        languages=["Python"],
        frameworks=[],
        package_managers=["pip"],
        is_git_repository=True,
    ))


def test_project_graph_views_query_limit_and_replace_rollback(database, tmp_path: Path):
    _insert_project(database, tmp_path)
    files = [
        ProjectFile("project-1", "app/calculator.py", "source", "Python", True, False),
        ProjectFile("project-1", "app/routes.py", "source", "Python", False, False),
        ProjectFile("project-1", "app/schema.sql", "configuration", "SQL", False, True),
        ProjectFile("project-1", "tests/test_calculator.py", "test", "Python", False, False),
        ProjectFile("project-1", "app/base.py", "source", "Python", False, False),
    ]
    symbols = [
        ProjectSymbol("project-1", "app/calculator.py", "CalculatorService", "class", 1),
        ProjectSymbol("project-1", "app/calculator.py", "calculate", "function", 4),
        ProjectSymbol("project-1", "app/routes.py", "calculate_route", "route", 8),
        ProjectSymbol("project-1", "app/schema.sql", "CalculatorRecord", "table", 1),
        ProjectSymbol("project-1", "tests/test_calculator.py", "test_calculate", "function", 2),
        ProjectSymbol("project-1", "app/base.py", "BaseService", "class", 1),
    ]
    database.replace_project_analysis(
        "project-1",
        files,
        [ProjectDependency("project-1", "fastapi", "1.0", "app/routes.py", "runtime")],
        symbols,
        [ProjectDependencyEdge("project-1", "app/routes.py", "app/calculator.py", "calculator")],
        [ProjectSemanticEdge(
            "project-1", "tests/test_calculator.py", "test_calculate",
            "app/calculator.py", "calculate", "tests", 2,
        )],
        [ProjectInheritance(
            "project-1", "app/calculator.py", "CalculatorService", "BaseService",
            "app/base.py", "extends", 1,
        )],
    )

    architecture = database.project_graph("project-1")
    query_graph = database.project_graph("project-1", query="calculate")
    assert architecture["summary"]["symbols"] >= 1
    assert any(edge["type"] == "inheritance" for edge in architecture["edges"])
    assert any(edge["type"] == "imports" for edge in architecture["edges"])
    assert query_graph["matches"]
    assert any(edge["type"] == "tests" for edge in query_graph["edges"])

    assert any(
        item.get("kind") == "route"
        for item in database.project_graph("project-1", "route")["nodes"]
    )
    assert any(
        item["label"] == "CalculatorService"
        for item in database.project_graph("project-1", "service")["nodes"]
    )
    assert any(
        item["label"] == "schema.sql"
        for item in database.project_graph("project-1", "database")["nodes"]
    )
    assert any(
        item["label"] == "test_calculator.py"
        for item in database.project_graph("project-1", "test")["nodes"]
    )
    dependency_view = database.project_graph("project-1", "dependency")
    assert any(item["type"] == "dependency" for item in dependency_view["nodes"])
    assert not any(item["type"] == "symbol" for item in dependency_view["nodes"])
    assert len(database.project_graph("project-1", limit=1)["nodes"]) == 1
    assert database.project_graph("absent-project")["nodes"] == []

    with pytest.raises(sqlite3.IntegrityError):
        database.replace_project_analysis(
            "project-1",
            [files[0], files[0]],
            [],
        )
    assert [item["path"] for item in database.project_files("project-1")] == sorted(
        item.path for item in files
    )


def test_intelligence_metrics_aggregates_evidence_and_skips_malformed_responses(
    database: SQLiteDatabase,
):
    now = datetime.now(UTC).isoformat()
    responses = [
        (
            "repository",
            "ANALYZE_PROJECT",
            {
                "data": {
                    "confidence": 0.8,
                    "evidence": {
                        "evidence_count": 2,
                        "files": ["a.py"],
                        "symbols": [],
                        "routes": [],
                        "tests": [],
                        "executions": [],
                        "memories": [{"score": 0.7}, {"score": None}],
                    },
                    "verification": {"verification_passed": True},
                    "reflection": {"hallucination_risk": "low"},
                    "retrieval": {
                        "evidence_coverage": 0.8,
                        "evidence_recall": 0.7,
                        "evidence_precision": 0.9,
                        "failed_retrievals": ["vector"],
                        "retrieval_errors": 1,
                        "source_metrics": {
                            "memory": {"status": "matched"},
                            "projects": {"status": "no_match"},
                            "graph": {"status": "failed"},
                            "other": {"status": "unknown"},
                        },
                    },
                },
            },
        ),
        (
            "mission",
            "CREATE_PLAN",
            {
                "data": {
                    "confidence": 0.6,
                    "evidence": {"evidence_count": 0, "memories": [{"score": 0.5}]},
                    "verification": {"verification_passed": False},
                    "mission_context": {"id": "mission-1"},
                    "reflection": {"hallucination_risk": "high"},
                    "retrieval": {
                        "evidence_coverage": 0.4,
                        "evidence_recall": 0.3,
                        "evidence_precision": 0.5,
                        "failed_retrievals": [],
                        "retrieval_errors": 0,
                        "source_metrics": {"memory": {"status": "matched"}},
                    },
                },
            },
        ),
        ("bad-json", "GENERAL", "{not-json"),
        ("empty", "GENERAL", {"confidence": None, "evidence": {}}),
    ]
    with database._lock, database._db() as connection:
        for request_id, intent, response in responses:
            connection.execute(
                """INSERT INTO agent_requests
                   (id,user_id,message,project_id,intent,status,response,runtime_id,created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    request_id, "user-1", "test", None, intent, "COMPLETED",
                    response if isinstance(response, str) else json.dumps(response), None, now,
                ),
            )
        connection.execute(
            """INSERT INTO model_performance
               (task,model,confidence,latency_ms,estimated_cost,fallback_used,
                compared_models,evaluation)
               VALUES ('chat','local-model',0.9,12.0,0.0,1,'[]','{}')"""
        )

    metrics = database.intelligence_metrics("user-1")
    assert metrics["trust"]["verified_responses"] == 1
    assert metrics["trust"]["unverified_responses"] == 2
    assert metrics["trust"]["repository_grounding_rate"] == 1
    assert metrics["trust"]["mission_grounding_rate"] == 1
    assert metrics["trust"]["memory_confidence"] == 0.6
    assert metrics["trust"]["reflection_confidence"] == 0.5
    assert metrics["evidence"]["response_count"] == 4
    assert metrics["evidence"]["covered_responses"] == 1
    assert metrics["retrieval"]["requests"] == 2
    assert metrics["retrieval"]["failed_retrievals"] == 1
    assert metrics["retrieval"]["retrieval_errors"] == 1
    assert metrics["retrieval"]["sources"]["memory"]["matched"] == 2
    assert metrics["retrieval"]["sources"]["projects"]["no_match"] == 1
    assert metrics["retrieval"]["sources"]["graph"]["failed"] == 1
    assert metrics["routing"]["fallbacks"] == 1
    assert database.intelligence_metrics("no-responses")["trust"]["trust_score"] is None


def test_approval_expiry_handles_due_future_and_transaction_failure(
    database: SQLiteDatabase, tmp_path: Path,
):
    _insert_project(database, tmp_path)
    now = datetime.now(UTC)
    old = (now - timedelta(hours=2)).isoformat()
    recent = (now - timedelta(seconds=10)).isoformat()
    with database._lock, database._db() as connection:
        connection.execute(
            """INSERT INTO plans
               (id,project_id,user_id,goal,state,created_at,updated_at)
               VALUES ('plan-due','project-1','user-1','Due plan','AWAITING_APPROVAL',?,?)""",
            (old, old),
        )
        connection.execute(
            """INSERT INTO plans
               (id,project_id,user_id,goal,state,created_at,updated_at)
               VALUES ('plan-fresh','project-1','user-1','Fresh plan','AWAITING_APPROVAL',?,?)""",
            (recent, recent),
        )
        connection.execute(
            """INSERT INTO terminal_executions
               (id,project_id,user_id,command,working_directory,risk_score,
                risk_classification,timeout_seconds,approval_required,state,preview,created_at)
               VALUES ('terminal-due','project-1','user-1','[]',?,0,'low',10,1,'PENDING','',?)""",
            (str(tmp_path), old),
        )
        connection.execute(
            """INSERT INTO changesets
               (id,project_id,user_id,operation,path,risk_classification,diff,
                approval_state,created_at)
               VALUES ('change-due','project-1','user-1','edit','a.py','low','diff','PENDING',?)""",
            (old,),
        )
        connection.execute(
            """CREATE TRIGGER reject_terminal_expiry
               BEFORE UPDATE OF state ON terminal_executions
               WHEN NEW.state='EXPIRED'
               BEGIN SELECT RAISE(ABORT, 'simulated storage failure'); END"""
        )

    with pytest.raises(sqlite3.IntegrityError, match="simulated storage failure"):
        database.expire_pending_approvals(60, now)
    with database._lock:
        state = database._db().execute(
            "SELECT state FROM plans WHERE id='plan-due'",
        ).fetchone()["state"]
    assert state == "AWAITING_APPROVAL"

    with database._lock, database._db() as connection:
        connection.execute("DROP TRIGGER reject_terminal_expiry")
    expired = database.expire_pending_approvals(60, now)
    assert {(item["kind"], item["id"]) for item in expired} == {
        ("plan", "plan-due"),
        ("terminal", "terminal-due"),
        ("changeset", "change-due"),
    }
    assert database.expire_pending_approvals(60, now) == []
    with database._lock:
        plan_states = {
            row["id"]: row["state"]
            for row in database._db().execute(
                "SELECT id,state FROM plans WHERE id LIKE 'plan-%'",
            ).fetchall()
        }
        terminal_state = database._db().execute(
            "SELECT state FROM terminal_executions WHERE id='terminal-due'",
        ).fetchone()["state"]
        changeset_state = database._db().execute(
            "SELECT approval_state FROM changesets WHERE id='change-due'",
        ).fetchone()["approval_state"]
    assert plan_states == {"plan-due": "EXPIRED", "plan-fresh": "AWAITING_APPROVAL"}
    assert terminal_state == "EXPIRED"
    assert changeset_state == "EXPIRED"


def test_mission_progress_computes_goal_and_milestone_edge_cases(
    database: SQLiteDatabase,
):
    now = datetime.now(UTC)
    mission = Mission("mission-1", "user-1", "Ship", "Ship safely", "active", now, now)
    database.insert_mission(mission)
    completed = Goal("goal-complete", "mission-1", "user-1", "Done", "", "completed", now, now)
    active = Goal("goal-active", "mission-1", "user-1", "In progress", "", "active", now, now)
    empty = Goal("goal-empty", "mission-1", "user-1", "Not started", "", "active", now, now)
    for goal in (completed, active, empty):
        database.insert_goal(goal)
    database.create_task("task-done", "user-1", "Finished", "completed")
    database.create_task("task-open", "user-1", "Open", "pending")
    database.link_goal_task("mission-1", "goal-active", "task-done", "user-1")
    database.link_goal_task("mission-1", "goal-active", "task-open", "user-1")
    database.insert_milestone(Milestone(
        "milestone-done", "goal-complete", "mission-1", "user-1", "Done",
        "completed", now, now,
    ))
    database.insert_milestone(Milestone(
        "milestone-open", "goal-active", "mission-1", "user-1", "Next",
        "pending", now, now,
    ))

    progress = database.mission_progress("mission-1", "user-1")
    by_id = {goal["id"]: goal for goal in progress["goals"]}
    assert by_id["goal-complete"]["progress"] == 100
    assert by_id["goal-active"]["progress"] == 50
    assert by_id["goal-empty"]["progress"] == 0
    assert progress["goal_percent"] == 50
    assert progress["milestone_percent"] == 50
    assert progress["percent"] == 50
    assert progress["completed_milestones"] == 1
    assert database.mission_progress("missing", "user-1")["percent"] == 0


def test_recover_interrupted_work_persists_terminal_and_run_failures(
    database: SQLiteDatabase, tmp_path: Path,
):
    _insert_project(database, tmp_path)
    now = datetime.now(UTC).isoformat()
    with database._lock, database._db() as connection:
        connection.execute(
            """INSERT INTO plans
               (id,project_id,user_id,goal,state,created_at,updated_at)
               VALUES ('plan-1','project-1','user-1','Recover','RUNNING',?,?)""",
            (now, now),
        )
        connection.execute(
            """INSERT INTO terminal_executions
               (id,project_id,user_id,command,working_directory,risk_score,
                risk_classification,timeout_seconds,approval_required,state,preview,created_at)
               VALUES ('terminal-1','project-1','user-1','[]',?,0,'low',10,0,'RUNNING','',?)""",
            (str(tmp_path), now),
        )
        connection.execute(
            """INSERT INTO execution_runs
               (id,plan_id,project_id,user_id,state,attempt,max_attempts,created_at,updated_at)
               VALUES ('run-1','plan-1','project-1','user-1','RUNNING',1,2,?,?)""",
            (now, now),
        )

    database.recover_interrupted_work()
    database.close()
    reopened = SQLiteDatabase(tmp_path / "sqlite-coverage.db")
    try:
        assert reopened.get_terminal_execution("terminal-1", "user-1").state.value == "FAILED"
        run = reopened.get_execution_run("run-1", "user-1")
        assert run.state.value == "FAILED"
        assert run.failure_reason == "interrupted by application restart"
        terminal = reopened.get_terminal_execution("terminal-1", "user-1")
        assert terminal.stderr == "interrupted by application restart"
        assert terminal.exit_code == -2
        reopened.recover_interrupted_work()
        assert reopened.get_execution_run("run-1", "user-1").state.value == "FAILED"
    finally:
        reopened.close()


def test_conversation_migration_supports_legacy_schema_and_runtime_inserts(
    tmp_path: Path,
):
    database = SQLiteDatabase(tmp_path / "legacy-conversations.db")
    try:
        with database._db() as connection:
            connection.execute(
                """CREATE TABLE conversations (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )""",
            )
            connection.execute(
                "INSERT INTO conversations(id, user_id) VALUES ('legacy-chat', 'user-1')",
            )

        database.initialize()
        database.recover_interrupted_work()
        existing = database.get_conversation("legacy-chat", "user-1")

        assert existing is not None
        assert existing["title"] == "New chat"
        assert existing["archived"] is False
        assert existing["updated_at"]

        created = database.create_conversation("new-chat", "user-1")
        assert created["updated_at"]

        database.recover_interrupted_work()
        assert database.get_conversation("legacy-chat", "user-1")["updated_at"]
    finally:
        database.close()


def test_initialize_reconnects_idempotently_and_keeps_database_records(
    tmp_path: Path,
):
    path = tmp_path / "reinitialize.db"
    database = SQLiteDatabase(path)
    database.initialize()
    _insert_project(database, tmp_path)
    database.ensure_identity({
        "project_name": "OMNIS",
        "creator": {"name": "test"},
        "project_origin": "local",
        "project_meaning": "assistant",
        "project_vision": "helpful",
        "project_mission": "assist",
    })
    database.close()

    database.initialize()
    database.initialize()
    assert database.get_project("project-1", "user-1").name == "Coverage project"
    assert database.get_identity()["project_name"] == "OMNIS"
    assert database._db().execute("PRAGMA foreign_keys").fetchone()[0] == 1
    database.close()


def test_delete_project_cascades_and_serializes_competing_deletes(
    database: SQLiteDatabase, tmp_path: Path,
):
    _insert_project(database, tmp_path, "active")
    database.insert_project(Project(
        id="replacement",
        user_id="user-1",
        name="Replacement",
        root_path=str(tmp_path / "replacement"),
        repository_root=str(tmp_path / "replacement"),
        languages=[],
        frameworks=[],
        package_managers=[],
        is_git_repository=False,
    ))
    database.set_active_project("active", "user-1")

    with database._lock, database._db() as connection:
        connection.execute(
            """INSERT INTO project_files
               (project_id,path,kind,language,is_entry_point,is_configuration)
               VALUES ('active','main.py','source','Python',1,0)"""
        )
        connection.execute(
            """CREATE TRIGGER stop_project_delete
               BEFORE DELETE ON projects
               WHEN OLD.id='replacement'
               BEGIN SELECT RAISE(ABORT, 'delete blocked'); END"""
        )

    def delete_active(_):
        return database.delete_project("active", "user-1")

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(delete_active, range(16)))
    assert results.count(True) == 1
    assert results.count(False) == 15
    assert database.project_files("active") == []
    assert database.list_projects("user-1")[0].id == "replacement"
    assert database.list_projects("user-1")[0].is_active
    assert database.delete_project("active", "another-user") is False

    with pytest.raises(sqlite3.IntegrityError, match="delete blocked"):
        database.delete_project("replacement", "user-1")
    assert database.get_project("replacement", "user-1") is not None
    with database._lock, database._db() as connection:
        connection.execute("DROP TRIGGER stop_project_delete")
    assert database.delete_project("replacement", "user-1") is True
    assert database.delete_project("replacement", "user-1") is False


def test_project_intelligence_sources_filters_projects_and_related_records(
    database: SQLiteDatabase, tmp_path: Path,
):
    _insert_project(database, tmp_path, "first")
    _insert_project(database, tmp_path / "second", "second")
    database.replace_project_analysis(
        "first",
        [ProjectFile("first", "src/main.py", "source", "Python", True, False)],
        [],
    )
    database.replace_project_analysis("second", [], [], [])
    now = datetime.now(UTC).isoformat()
    with database._lock, database._db() as connection:
        connection.execute(
            """INSERT INTO plans
               (id,project_id,user_id,goal,state,created_at,updated_at)
               VALUES ('plan-first','first','user-1','First plan','DRAFT',?,?)""",
            (now, now),
        )
        connection.execute(
            """INSERT INTO repair_history
               (id,project_id,user_id,error,category,repair,outcome,confidence,created_at)
               VALUES ('repair-first','first','user-1','error','TEST','repair','SUCCESS',0.9,?)""",
            (now,),
        )

    all_projects = database.project_intelligence_sources("user-1")
    assert {item["id"] for item in all_projects["projects"]} == {"first", "second"}
    assert [item["path"] for item in all_projects["repository"]] == ["src/main.py"]
    assert [item["id"] for item in all_projects["plans"]] == ["plan-first"]
    assert [item["id"] for item in all_projects["repairs"]] == ["repair-first"]

    selected = database.project_intelligence_sources("user-1", "first")
    assert [item["id"] for item in selected["projects"]] == ["first"]
    assert [item["id"] for item in selected["plans"]] == ["plan-first"]
    assert database.project_intelligence_sources("another-user") == {
        "projects": [], "repository": [], "plans": [], "repairs": [],
    }


def test_update_runtime_session_persists_context_and_rejects_missing_or_invalid_links(
    database: SQLiteDatabase, tmp_path: Path,
):
    _insert_project(database, tmp_path)
    now = datetime.now(UTC)
    memories = [
        Memory(
            id="memory-project",
            content="Project memory",
            type="project",
            source="test",
            timestamp=now,
            confidence=0.9,
            importance=0.8,
            scope="project",
            provenance={},
            user_id="user-1",
            project_id="project-1",
        ),
        Memory(
            id="memory-conversation",
            content="Conversation memory",
            type="conversation",
            source="test",
            timestamp=now - timedelta(seconds=1),
            confidence=0.7,
            importance=0.5,
            scope="conversation",
            provenance={},
            user_id="user-1",
            conversation_id="conversation-1",
        ),
    ]
    for memory in memories:
        database.insert_memory(memory)
    assert [item.id for item in database.list_memories("user-1")] == [
        "memory-project", "memory-conversation",
    ]
    assert [item.id for item in database.list_memories(
        "user-1", scope="project", project_id="project-1",
    )] == ["memory-project"]
    assert [item.id for item in database.list_memories(
        "user-1", conversation_id="conversation-1",
    )] == ["memory-conversation"]
    assert database.list_memories("another-user") == []

    database.insert_runtime_session(RuntimeSession(
        id="runtime-1",
        project_id="project-1",
        user_id="user-1",
        goal="Recover runtime",
        state=RuntimeState.CREATED,
        coding_session_id=None,
        context={"phase": "initial"},
        summary=None,
        failure_reason="old failure",
        repair_attempts=0,
        max_repair_attempts=2,
        created_at=now,
        updated_at=now,
    ))

    updated = database.update_runtime_session(
        "runtime-1",
        "user-1",
        RuntimeState.RUNNING.value,
        context={"phase": "executing", "checks": ["tests"]},
        summary="Execution started",
        repair_attempts=1,
    )
    assert updated.state is RuntimeState.RUNNING
    assert updated.context == {"phase": "executing", "checks": ["tests"]}
    assert updated.summary == "Execution started"
    assert updated.failure_reason is None
    assert updated.repair_attempts == 1

    with pytest.raises(LookupError):
        database.update_runtime_session("runtime-1", "different-user", "FAILED")
    with pytest.raises(LookupError):
        database.update_runtime_session("missing-runtime", "user-1", "FAILED")
    with pytest.raises(sqlite3.IntegrityError):
        database.update_runtime_session(
            "runtime-1", "user-1", "FAILED", coding_session_id="missing-coding-session",
        )
    assert database.get_runtime_session("runtime-1", "user-1").state is RuntimeState.RUNNING


def test_update_mission_supports_recovery_and_rolls_back_rejected_update(
    database: SQLiteDatabase,
):
    now = datetime.now(UTC)
    database.insert_mission(Mission(
        "mission-1", "user-1", "Draft", "Initial purpose", "active", now, now,
    ))

    recovered = database.update_mission(
        "mission-1", "user-1", title="Recovered", purpose=None, status="paused",
    )
    assert recovered.title == "Recovered"
    assert recovered.purpose == "Initial purpose"
    assert recovered.status == "paused"

    with database._lock, database._db() as connection:
        connection.execute(
            """CREATE TRIGGER reject_mission_update
               BEFORE UPDATE ON missions
               BEGIN SELECT RAISE(ABORT, 'mission update rejected'); END"""
        )
    with pytest.raises(sqlite3.IntegrityError, match="mission update rejected"):
        database.update_mission(
            "mission-1", "user-1", title="Must roll back", purpose=None, status=None,
        )
    assert database.get_mission("mission-1", "user-1").title == "Recovered"
    with database._lock, database._db() as connection:
        connection.execute("DROP TRIGGER reject_mission_update")
    with pytest.raises(LookupError):
        database.update_mission(
            "mission-1", "different-user", title="No access", purpose=None, status=None,
        )
    with pytest.raises(LookupError):
        database.update_mission(
            "missing-mission", "user-1", title="Missing", purpose=None, status=None,
        )


def test_milestone_update_scopes_user_and_rolls_back_constraint_failures(
    database: SQLiteDatabase,
):
    now = datetime.now(UTC)
    database.insert_mission(Mission(
        "mission-1", "user-1", "Ship", "Ship reliably", "active", now, now,
    ))
    database.insert_goal(Goal(
        "goal-1", "mission-1", "user-1", "Release", "", "active", now, now,
    ))
    database.insert_milestone(Milestone(
        "milestone-1", "goal-1", "mission-1", "user-1", "Draft", "pending", now, now,
    ))

    updated = database.update_milestone(
        "milestone-1", "mission-1", "user-1", title="Validated", status="completed",
    )
    assert updated.title == "Validated"
    assert updated.status == "completed"
    assert database.update_milestone(
        "milestone-1", "mission-1", "another-user", title="Wrong owner", status=None,
    ) is None
    assert database.update_milestone(
        "missing-milestone", "mission-1", "user-1", title="Missing", status=None,
    ) is None

    with database._lock, database._db() as connection:
        connection.execute(
            """CREATE TRIGGER reject_milestone_update
               BEFORE UPDATE ON milestones
               BEGIN SELECT RAISE(ABORT, 'milestone update rejected'); END"""
        )
    with pytest.raises(sqlite3.IntegrityError, match="milestone update rejected"):
        database.update_milestone(
            "milestone-1", "mission-1", "user-1", title="Must roll back", status=None,
        )
    persisted = database.list_milestones("mission-1", "user-1")[0]
    assert persisted.title == "Validated"
    assert persisted.status == "completed"
    with database._lock, database._db() as connection:
        connection.execute("DROP TRIGGER reject_milestone_update")


def test_mission_timeline_orders_events_and_decodes_empty_and_json_details(
    database: SQLiteDatabase,
):
    now = datetime.now(UTC)
    database.insert_mission(Mission(
        "mission-1", "user-1", "Release", "Ship release", "active", now, now,
    ))
    with database._lock, database._db() as connection:
        connection.executemany(
            """INSERT INTO mission_events
               (mission_id,user_id,event_type,details,created_at)
               VALUES (?,?,?,?,?)""",
            [
                ("mission-1", "user-1", "older", "{}", "2026-01-01T00:00:00+00:00"),
                ("mission-1", "user-1", "empty", "", "2026-01-02T00:00:00+00:00"),
                ("mission-1", "user-1", "newer", '{"step":2}', "2026-01-03T00:00:00+00:00"),
            ],
        )

    timeline = database.list_mission_timeline("user-1")
    assert [item["event_type"] for item in timeline] == ["newer", "empty", "older"]
    assert timeline[0]["details"] == {"step": 2}
    assert timeline[1]["details"] == {}
    assert all(item["mission_title"] == "Release" for item in timeline)
    assert [item["event_type"] for item in database.list_mission_timeline(
        "user-1", limit=1,
    )] == ["newer"]
    assert database.list_mission_timeline("another-user") == []


def test_orchestration_history_persists_nested_data_filters_and_deduplicates(
    database: SQLiteDatabase,
):
    result = OrchestrationResult(
        request_id="request-1",
        response="Verified response",
        confidence=0.91,
        steps=(
            AgentStep(
                agent="planner", task="plan", model="local",
                output="Step result", confidence=0.9, latency_ms=12.5,
                evidence=({"source": "project", "id": "p1"},),
            ),
        ),
        evidence=({"source": "memory", "id": "m1"},),
        reflections=({"status": "reviewed"},),
        verifications=({"passed": True},),
        duration_ms=25.0,
    )
    record_id = database.record_orchestration(result, "user-1", "project-1")
    assert record_id > 0
    row = database.list_orchestration_history(user_id="user-1")[0]
    assert row["request_id"] == "request-1"
    assert row["project_id"] == "project-1"
    assert row["steps"] == [{
        "agent": "planner",
        "task": "plan",
        "model": "local",
        "output": "Step result",
        "confidence": 0.9,
        "latency_ms": 12.5,
        "evidence": [{"source": "project", "id": "p1"}],
    }]
    assert row["evidence"] == [{"source": "memory", "id": "m1"}]
    assert row["reflections"] == [{"status": "reviewed"}]
    assert row["verifications"] == [{"passed": True}]

    other_user = OrchestrationResult(
        request_id="request-2", response="Other", confidence=0.5,
        steps=(), evidence=(), reflections=(), verifications=(), duration_ms=1.0,
    )
    database.record_orchestration(other_user, "user-2", None)
    assert len(database.list_orchestration_history(user_id="user-1")) == 1
    assert len(database.list_orchestration_history(user_id=None)) == 2
    assert len(database.list_orchestration_history(limit=0)) == 1
    assert len(database.list_orchestration_history(limit=5000)) == 2

    with pytest.raises(sqlite3.IntegrityError):
        database.record_orchestration(result, "user-1", "project-1")
    assert len(database.list_orchestration_history()) == 2


def test_agent_telemetry_records_and_reads_opinions_with_bounded_limit(
    database: SQLiteDatabase,
):
    result = type("CombinedResult", (), {
        "task": TaskCategory.CODING,
        "selected_agents": ("planner", "reviewer"),
        "disagreement": True,
        "confidence": 0.84,
        "consensus_model": "local-model",
        "opinions": (
            type("Opinion", (), {
                "agent": "planner",
                "task": TaskCategory.PLANNING,
                "response": type("Response", (), {
                    "model": "planner-model", "confidence": 0.8, "text": "Implement safely",
                })(),
            })(),
        ),
        "response": "Proceed with approval",
    })()
    telemetry_id = database.record_agent_telemetry(result, 31.5)
    assert telemetry_id > 0
    row = database.list_agent_telemetry()[0]
    assert row["task"] == TaskCategory.CODING.value
    assert row["selected_agents"] == ["planner", "reviewer"]
    assert row["disagreement"] is True
    assert row["confidence"] == 0.84
    assert row["duration_ms"] == 31.5
    assert row["opinions"] == [{
        "agent": "planner",
        "task": TaskCategory.PLANNING.value,
        "model": "planner-model",
        "confidence": 0.8,
        "text": "Implement safely",
    }]
    assert row["response"] == "Proceed with approval"
    assert database.list_agent_telemetry(limit=0)[0]["id"] == telemetry_id
    assert database.list_agent_telemetry(limit=5000)[0]["id"] == telemetry_id


def test_agent_request_update_preserves_optional_fields_and_rolls_back(
    database: SQLiteDatabase,
):
    request = AgentRequest(
        id="request-1",
        user_id="user-1",
        message="Summarize the project",
        project_id="project-1",
        intent=Intent.ANALYZE_PROJECT,
        status="PENDING",
        response=None,
        runtime_id=None,
        created_at=datetime.now(UTC),
    )
    database.insert_agent_request(request)

    updated = database.update_agent_request(
        "request-1", "user-1", "COMPLETED", {"summary": "Ready"}, "runtime-1",
    )
    assert updated.status == "COMPLETED"
    assert updated.response == {"summary": "Ready"}
    assert updated.runtime_id == "runtime-1"
    preserved = database.update_agent_request(
        "request-1", "user-1", "REVIEWED",
    )
    assert preserved.response == {"summary": "Ready"}
    assert preserved.runtime_id == "runtime-1"
    assert database.get_agent_request("request-1", "another-user") is None
    with pytest.raises(LookupError):
        database.update_agent_request("missing-request", "user-1", "FAILED")

    with database._lock, database._db() as connection:
        connection.execute(
            """CREATE TRIGGER reject_agent_request_update
               BEFORE UPDATE ON agent_requests
               BEGIN SELECT RAISE(ABORT, 'request update rejected'); END"""
        )
    with pytest.raises(sqlite3.IntegrityError, match="request update rejected"):
        database.update_agent_request(
            "request-1", "user-1", "FAILED", {"error": "must roll back"},
        )
    restored = database.get_agent_request("request-1", "user-1")
    assert restored.status == "REVIEWED"
    assert restored.response == {"summary": "Ready"}
    with database._lock, database._db() as connection:
        connection.execute("DROP TRIGGER reject_agent_request_update")


def test_project_updates_are_atomic_and_serialize_concurrent_writes(
    database: SQLiteDatabase, tmp_path: Path,
):
    _insert_project(database, tmp_path)
    with database._lock, database._db() as connection:
        connection.execute(
            """CREATE TRIGGER reject_profile_update
               BEFORE UPDATE OF frameworks ON projects
               BEGIN SELECT RAISE(ABORT, 'profile update rejected'); END"""
        )
    with pytest.raises(sqlite3.IntegrityError, match="profile update rejected"):
        database.update_project_profile(
            "project-1", "user-1", ["Rust"], ["framework"], ["cargo"], False, "failed",
        )
    unchanged = database.get_project("project-1", "user-1")
    assert unchanged.languages == ["Python"]
    assert unchanged.frameworks == []
    with database._lock, database._db() as connection:
        connection.execute("DROP TRIGGER reject_profile_update")

    with ThreadPoolExecutor(max_workers=8) as pool:
        updates = list(pool.map(
            lambda number: database.update_project_summary(
                "project-1", "user-1", f"summary-{number}",
            ),
            range(24),
        ))
    assert {project.summary for project in updates} == {
        f"summary-{number}" for number in range(24)
    }
    assert database.get_project("project-1", "user-1").summary in {
        f"summary-{number}" for number in range(24)
    }

    profiled = database.update_project_profile(
        "project-1", "user-1", ["Rust"], ["Axum"], ["cargo"], True, "Rust service",
    )
    assert profiled.languages == ["Rust"]
    assert profiled.frameworks == ["Axum"]
    assert profiled.package_managers == ["cargo"]
    assert profiled.is_git_repository
    assert profiled.summary == "Rust service"
    with pytest.raises(LookupError):
        database.update_project_summary("missing-project", "user-1", "missing")
    with pytest.raises(LookupError):
        database.update_project_profile(
            "project-1", "another-user", [], [], [], False, "not owned",
        )


def test_goal_project_links_are_validated_idempotent_and_user_scoped(
    database: SQLiteDatabase, tmp_path: Path,
):
    now = datetime.now(UTC)
    _insert_project(database, tmp_path)
    database.insert_mission(Mission(
        "mission-1", "user-1", "Launch", "Ship product", "active", now, now,
    ))
    database.insert_goal(Goal(
        "goal-1", "mission-1", "user-1", "Prepare launch", "", "active", now, now,
    ))
    database.link_goal_project("mission-1", "goal-1", "project-1", "user-1")
    database.link_goal_project("mission-1", "goal-1", "project-1", "user-1")
    with database._lock:
        rows = database._db().execute(
            "SELECT mission_id,goal_id,project_id,user_id FROM mission_projects",
        ).fetchall()
    assert len(rows) == 1
    assert tuple(rows[0]) == ("mission-1", "goal-1", "project-1", "user-1")

    for args in (
        ("missing-mission", "goal-1", "project-1", "user-1"),
        ("mission-1", "missing-goal", "project-1", "user-1"),
        ("mission-1", "goal-1", "missing-project", "user-1"),
        ("mission-1", "goal-1", "project-1", "another-user"),
    ):
        with pytest.raises(LookupError, match="goal or project not found"):
            database.link_goal_project(*args)


def test_growth_sources_filters_window_and_reports_empty_tables(
    database: SQLiteDatabase, tmp_path: Path,
):
    _insert_project(database, tmp_path)
    database.replace_project_analysis(
        "project-1",
        [ProjectFile("project-1", "src/main.py", "source", "Python", True, False)],
        [ProjectDependency("project-1", "fastapi", "1.0", "requirements.txt", "runtime")],
        [ProjectSymbol("project-1", "src/main.py", "main", "function", 1)],
    )
    database.insert_mission(Mission(
        "mission-1", "user-1", "Launch", "Release", "active",
        datetime.now(UTC), datetime.now(UTC),
    ))
    with database._lock, database._db() as connection:
        connection.execute(
            """INSERT INTO goals
               (id,mission_id,user_id,title,description,status,created_at,updated_at)
               VALUES ('goal-1','mission-1','user-1','Done','','completed',?,?)""",
            ("2026-03-10T12:00:00+00:00", "2026-03-10T12:00:00+00:00"),
        )
        connection.execute(
            """INSERT INTO memories
               (id,user_id,memory_type,content,source,memory_timestamp,confidence,
                importance,scope,provenance,created_at)
               VALUES ('memory-1','user-1','long_term','In range','test',?,0.8,0.5,
                       'user','{}',?)""",
            ("2026-03-10T12:00:00+00:00", "2026-03-10T12:00:00+00:00"),
        )
        connection.execute(
            """INSERT INTO mission_events
               (mission_id,user_id,event_type,details,created_at)
               VALUES ('mission-1','user-1','goal.completed','{}',?)""",
            ("2026-03-10T12:00:00+00:00",),
        )

    report = database.growth_sources("user-1", "2026-03-10", "2026-03-10")
    assert report["knowledge"]["memories"] == 1
    assert report["missions"] == {
        "total": 1,
        "active": 1,
        "goals": 1,
        "completed_goals": 1,
        "activity_events": 1,
    }
    assert report["repository"] == {
        "projects": 1,
        "files": 1,
        "symbols": 1,
        "dependencies": 1,
    }
    assert len(report["timeline"]) == 2
    assert report["daily"]
    empty = database.growth_sources("another-user", "2026-03-10", "2026-03-10")
    assert empty["knowledge"] == {"memories": 0, "insights": 0, "graph_entities": 0}
    assert empty["missions"]["total"] == 0
    assert empty["repository"]["projects"] == 0
    assert empty["timeline"] == []
    assert empty["daily"] == []


def test_pending_approvals_combines_plan_terminal_changeset_and_runtime_execution(
    database: SQLiteDatabase, tmp_path: Path,
):
    _insert_project(database, tmp_path)
    now = datetime.now(UTC).isoformat()
    with database._lock, database._db() as connection:
        connection.execute(
            """INSERT INTO plans
               (id,project_id,user_id,goal,state,created_at,updated_at)
               VALUES ('plan-pending','project-1','user-1','Approve plan',
                       'AWAITING_APPROVAL',?,?)""",
            (now, now),
        )
        connection.execute(
            """INSERT INTO changesets
               (id,project_id,user_id,operation,path,risk_classification,diff,
                approval_state,created_at)
               VALUES ('change-pending','project-1','user-1','edit','src/main.py',
                       'low','diff','PENDING',?)""",
            (now,),
        )
        connection.execute(
            """INSERT INTO coding_sessions
               (id,project_id,user_id,goal,state,plan_id,created_at,updated_at)
               VALUES ('coding-1','project-1','user-1','Run approved changes',
                       'APPROVED',NULL,?,?)""",
            (now, now),
        )
        connection.execute(
            """INSERT INTO runtime_sessions
               (id,project_id,user_id,goal,state,coding_session_id,repair_attempts,
                max_repair_attempts,created_at,updated_at)
               VALUES ('runtime-1','project-1','user-1','Run approved changes',
                       'RUNNING','coding-1',0,1,?,?)""",
            (now, now),
        )
        connection.execute(
            """INSERT INTO coding_actions
               (id,session_id,project_id,user_id,kind,state,description,
                created_at,updated_at)
               VALUES ('action-approved','coding-1','project-1','user-1',
                       'FILE_CHANGE','APPROVED','Approved edit',?,?)""",
            (now, now),
        )
        connection.execute(
            """INSERT INTO coding_actions
               (id,session_id,project_id,user_id,kind,state,description,
                created_at,updated_at)
               VALUES ('action-unrelated','coding-1','project-1','user-1',
                       'SUMMARY','PROPOSED','Non-approval action',?,?)""",
            (now, now),
        )

    database.insert_terminal_execution(TerminalExecution(
        id="terminal-pending",
        project_id="project-1",
        user_id="user-1",
        command=["python", "main.py"],
        working_directory=str(tmp_path),
        risk_score=1,
        risk_classification="low",
        timeout_seconds=30,
        approval_required=True,
        state=ExecutionState.PENDING,
        preview="Run main.py",
        created_at=datetime.now(UTC),
    ))
    database.insert_terminal_execution(TerminalExecution(
        id="terminal-other-user",
        project_id="project-1",
        user_id="user-2",
        command=["python", "--version"],
        working_directory=str(tmp_path),
        risk_score=0,
        risk_classification="low",
        timeout_seconds=10,
        approval_required=False,
        state=ExecutionState.PENDING,
        preview="Check Python",
    ))

    approvals = database.list_pending_approvals("user-1")
    assert {item["kind"] for item in approvals} == {
        "plan", "terminal", "changeset", "runtime_execution",
    }
    by_kind = {item["kind"]: item for item in approvals}
    assert by_kind["plan"]["id"] == "plan-pending"
    assert by_kind["terminal"]["id"] == "terminal-pending"
    assert by_kind["changeset"]["id"] == "change-pending"
    assert by_kind["runtime_execution"]["id"] == "runtime-1"
    assert by_kind["runtime_execution"]["runtime_id"] == "runtime-1"
    assert {
        item["id"] for item in database.list_pending_approvals("user-2")
    } == {"terminal-other-user"}

    with database._lock, database._db() as connection:
        connection.execute(
            "UPDATE coding_actions SET state='PROPOSED' WHERE id='action-approved'",
        )
    assert all(
        item["kind"] != "runtime_execution"
        for item in database.list_pending_approvals("user-1")
    )


def test_terminal_execution_state_logs_and_history_persist_across_reopen(
    tmp_path: Path,
):
    path = tmp_path / "terminal-persistence.db"
    database = SQLiteDatabase(path)
    database.initialize()
    _insert_project(database, tmp_path)
    execution = TerminalExecution(
        id="terminal-1",
        project_id="project-1",
        user_id="user-1",
        command=["python", "main.py"],
        working_directory=str(tmp_path),
        risk_score=2,
        risk_classification="low",
        timeout_seconds=20,
        approval_required=True,
        state=ExecutionState.PENDING,
        preview="Run approved command",
    )
    database.insert_terminal_execution(execution)
    initial = database.get_terminal_execution("terminal-1", "user-1")
    assert initial is not None
    assert initial.state is ExecutionState.PENDING
    assert initial.started_at is None
    assert initial.finished_at is None

    started_at = datetime.now(UTC).isoformat()
    database.set_terminal_execution_state(
        "terminal-1", "user-1", ExecutionState.RUNNING.value,
        started_at=started_at,
    )
    finished_at = datetime.now(UTC).isoformat()
    completed = database.set_terminal_execution_state(
        "terminal-1", "user-1", ExecutionState.COMPLETED.value,
        stdout="finished", stderr="", exit_code=0, finished_at=finished_at,
    )
    assert completed.stdout == "finished"
    assert completed.stderr == ""
    assert completed.exit_code == 0
    assert completed.started_at.isoformat() == started_at
    assert completed.finished_at.isoformat() == finished_at
    with pytest.raises(LookupError):
        database.set_terminal_execution_state(
            "missing-terminal", "user-1", ExecutionState.FAILED.value,
        )

    database.append_terminal_log("terminal-1", "stdout", "line one")
    database.append_terminal_log("terminal-1", "stderr", "warning")
    logs = database.list_terminal_logs("terminal-1", "user-1")
    assert [(item["stream"], item["line"]) for item in logs] == [
        ("stdout", "line one"), ("stderr", "warning"),
    ]
    assert database.list_terminal_logs("terminal-1", "another-user") == []
    assert [item.id for item in database.list_terminal_history("project-1", "user-1")] == [
        "terminal-1",
    ]
    assert [item.id for item in database.list_terminal_history_for_user("user-1")] == [
        "terminal-1",
    ]
    assert database.list_terminal_history("project-1", "another-user") == []
    database.close()

    reopened = SQLiteDatabase(path)
    reopened.initialize()
    try:
        persisted = reopened.get_terminal_execution("terminal-1", "user-1")
        assert persisted is not None
        assert persisted.state is ExecutionState.COMPLETED
        assert persisted.stdout == "finished"
        assert persisted.exit_code == 0
        assert len(reopened.list_terminal_logs("terminal-1", "user-1")) == 2
    finally:
        reopened.close()
