import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.coding.generation import CodeGenerationError, CodeGenerationService, GeneratedProject
from app.coding.models import CodingSessionState
from app.coding.repositories import SQLiteCodingRepository
from app.coding.services import CodingAgent
from app.domain.services import AuthorizationService
from app.infrastructure.memory import InMemoryVectorStore
from app.infrastructure.sqlite import SQLiteDatabase
from app.memory.repositories import SQLiteMemoryRepository
from app.memory.service import MemoryService
from app.mutations.repositories import SQLiteChangeSetRepository
from app.mutations.service import FileMutationService
from app.planning.repositories import SQLitePlanRepository
from app.planning.service import PlanningService
from app.projects.analyzer import FilesystemProjectAnalyzer
from app.projects.repositories import SQLiteProjectRepository
from app.projects.service import ProjectService
from app.runtime.models import RuntimeSession, RuntimeState
from app.runtime.repositories import SQLiteRuntimeRepository
from app.runtime.services import (
    AgentLoop,
    AutoRepairEngine,
    ContextManager,
    ExecutionSupervisor,
    GoalManager,
    OmnisRuntime,
    RuntimeAuditService,
    RuntimeNotFoundError,
    RuntimeStateError,
    SessionManager,
    VerificationEngine,
)
from app.terminal.repositories import SQLiteTerminalExecutionRepository
from app.terminal.service import TerminalExecutionService


@pytest.fixture
def runtime_context(tmp_path: Path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "main.py").write_text("print('ok')\n", encoding="utf-8")
    database = SQLiteDatabase(tmp_path / "omnis.db")
    database.initialize()
    memory = MemoryService(SQLiteMemoryRepository(database), InMemoryVectorStore())
    projects = ProjectService(SQLiteProjectRepository(database), FilesystemProjectAnalyzer(), memory)
    project = projects.register("user-1", str(root))
    authorization = AuthorizationService()
    mutations = FileMutationService(
        SQLiteChangeSetRepository(database), projects, authorization, database,
    )
    terminal = TerminalExecutionService(
        SQLiteTerminalExecutionRepository(database), projects, authorization, database,
    )
    planning = PlanningService(SQLitePlanRepository(database), projects, authorization)
    coding = CodingAgent(
        SQLiteCodingRepository(database), projects, planning, mutations, terminal,
        memory, authorization,
    )
    repository = SQLiteRuntimeRepository(database)
    audit = RuntimeAuditService(repository)
    context = ContextManager(projects, memory)
    goals = GoalManager(repository, projects, coding, context, authorization, audit)
    supervisor = ExecutionSupervisor(
        repository, coding, VerificationEngine(coding),
        AutoRepairEngine(repository, coding),
    )
    runtime = OmnisRuntime(
        repository, goals, supervisor, context, memory, repository, audit,
    )
    yield runtime, project.id, repository, database, coding
    database.close()


def test_runtime_prepares_and_requires_approval(runtime_context):
    runtime, project_id, _, _, _ = runtime_context
    session = runtime.start(project_id, "user-1", "Understand project")
    prepared = runtime.prepare(session.id, "user-1")
    assert prepared.state == RuntimeState.AWAITING_APPROVAL
    with pytest.raises(RuntimeStateError):
        runtime.execute(session.id, "user-1")


def test_runtime_executes_and_stores_completion_memory(runtime_context):
    runtime, project_id, _, _, _ = runtime_context
    session = runtime.start(project_id, "user-1", "Run project workflow")
    runtime.prepare(session.id, "user-1")
    runtime.approve(session.id, "user-1")
    completed = runtime.execute(session.id, "user-1")
    assert completed.state == RuntimeState.COMPLETED
    events = runtime.events(session.id, "user-1")
    assert {event.event_type for event in events} >= {
        "RUNTIME_PREPARED", "RUNTIME_APPROVED", "RUNTIME_EXECUTION_STARTED",
        "RUNTIME_COMPLETED",
    }


def test_runtime_isolates_users(runtime_context):
    runtime, project_id, _, _, _ = runtime_context
    session = runtime.start(project_id, "user-1", "Inspect")
    with pytest.raises(RuntimeNotFoundError):
        runtime.get(session.id, "user-2")


def test_runtime_history_lists_persisted_sessions_for_their_owner(runtime_context):
    runtime, project_id, _, _, _ = runtime_context
    first = runtime.start(project_id, "user-1", "Build landing page")
    second = runtime.start(project_id, "user-1", "Create project files")

    sessions = runtime.list_for_user("user-1")

    assert {session.id for session in sessions} == {first.id, second.id}
    assert runtime.list_for_user("user-2") == []


def test_generated_build_is_reviewed_approved_and_tested_before_completion(runtime_context):
    runtime, project_id, _, database, coding = runtime_context
    root = Path(database.path).parent / "project"
    test_code = (
        "from pathlib import Path\n"
        "import unittest\n"
        "\n"
        "class GeneratedProjectTests(unittest.TestCase):\n"
        "    def test_portfolio_sections_exist(self):\n"
        "        html = (Path(__file__).parents[1] / 'index.html').read_text(encoding='utf-8')\n"
        "        self.assertIn('Projects', html)\n"
        "        self.assertIn('Contact', html)\n"
        "\n"
        "if __name__ == '__main__':\n"
        "    unittest.main()\n"
    )
    generation = GeneratedProject(
        [
            {
                "path": "index.html",
                "content": "<!doctype html><main><h1>Portfolio</h1><section>Projects</section><section>Contact</section></main>",
            },
            {"path": "tests/test_omnis_generated.py", "content": test_code},
        ],
        "fixture-coder",
        "tests/test_omnis_generated.py",
    )

    class FakeGenerator:
        @staticmethod
        def is_build_request(goal):
            return "portfolio" in goal.lower()

        @staticmethod
        def generate(goal, context):
            return generation

    runtime._goals.set_generator(FakeGenerator())
    session = runtime.start(project_id, "user-1", "Build a portfolio website")
    prepared = runtime.prepare(session.id, "user-1")

    assert prepared.state == RuntimeState.AWAITING_APPROVAL
    assert prepared.context["generated_artifacts"]["files"] == [
        "index.html", "tests/test_omnis_generated.py",
    ]
    assert not (root / "index.html").exists()
    actions = coding.actions(prepared.coding_session_id, "user-1")
    proposed_actions = [
        action for action in actions
        if action.kind.value in {"FILE_CHANGE", "VERIFICATION"}
    ]
    assert {action.kind.value for action in proposed_actions} == {
        "FILE_CHANGE", "VERIFICATION",
    }
    with pytest.raises(ValueError, match="approve the coding plan"):
        coding.approve_action(proposed_actions[0].id, "user-1")

    runtime.approve(session.id, "user-1")
    approvals = database.list_pending_approvals("user-1")
    pending_action_ids = {
        row["coding_action_id"] for row in approvals
        if row["coding_action_id"] is not None
    }
    assert pending_action_ids == {action.id for action in proposed_actions}
    for action in proposed_actions:
        coding.approve_action(action.id, "user-1")

    assert any(
        item["kind"] == "runtime_execution"
        and item["runtime_id"] == session.id
        for item in database.list_pending_approvals("user-1")
    )
    completed = runtime.execute(session.id, "user-1")
    assert completed.state == RuntimeState.COMPLETED
    assert (root / "index.html").is_file()
    assert (root / "tests" / "test_omnis_generated.py").is_file()
    verification = next(
        action for action in actions if action.kind.value == "VERIFICATION"
    )
    execution = database.get_terminal_execution(
        verification.terminal_execution_id, "user-1",
    )
    assert execution is not None
    assert execution.exit_code == 0
    assert "OK" in (execution.stdout + execution.stderr)


def test_code_generation_validates_paths_and_required_test_file():
    class FakeInference:
        def __init__(self, text):
            self.text = text

        def infer(self, prompt, task, system=None):
            return type("Inference", (), {"text": self.text, "model": "fixture"})()

    files = [
        {"path": "index.html", "content": "<main>Portfolio</main>"},
        {
            "path": "tests/test_omnis_generated.py",
            "content": "import unittest\nclass TestGenerated(unittest.TestCase): pass\n"
            "if __name__ == '__main__': unittest.main()\n",
        },
    ]
    result = CodeGenerationService(FakeInference(json.dumps({"files": files}))).generate(
        "Build a portfolio", {},
    )
    assert result.model == "fixture"
    assert len(result.files) == 2
    assert not CodeGenerationService.is_build_request("Fix a typo in README")

    for invalid_path in ("../outside.py", "C:\\outside.py", "/outside.py"):
        invalid_files = [
            {**files[0], "path": invalid_path},
            files[1],
        ]
        generator = CodeGenerationService(
            FakeInference(json.dumps({"files": invalid_files})),
        )
        with pytest.raises(CodeGenerationError, match="safe project-relative"):
            generator.generate("Build a portfolio", {})


def _runtime_session(
    state: RuntimeState = RuntimeState.RUNNING,
    *,
    coding_session_id: str | None = "coding-1",
    repair_attempts: int = 0,
    max_repair_attempts: int = 1,
) -> RuntimeSession:
    now = datetime.now(UTC)
    return RuntimeSession(
        id="runtime-1", project_id="project-1", user_id="user-1",
        goal="Run checks", state=state, coding_session_id=coding_session_id,
        context=None, summary=None, failure_reason=None,
        repair_attempts=repair_attempts, max_repair_attempts=max_repair_attempts,
        created_at=now, updated_at=now,
    )


class _RuntimeRepositoryStub:
    def __init__(self, session: RuntimeSession | None):
        self.session = session

    def get(self, runtime_id: str, user_id: str):
        if (
            self.session is None or self.session.id != runtime_id
            or self.session.user_id != user_id
        ):
            return None
        return self.session

    def update(self, runtime_id: str, user_id: str, state: RuntimeState, **kwargs):
        assert self.session is not None
        assert (runtime_id, user_id) == (self.session.id, self.session.user_id)
        self.session = replace(self.session, state=state, **kwargs)
        return self.session


def test_runtime_manager_validation_authorization_and_missing_session_paths(runtime_context, monkeypatch):
    runtime, project_id, repository, _, _ = runtime_context
    with pytest.raises(RuntimeStateError, match="goal must not be empty"):
        runtime.start(project_id, "user-1", "  ")
    with pytest.raises(RuntimeStateError, match="max_repair_attempts"):
        runtime.start(project_id, "user-1", "Inspect", max_repair_attempts=4)

    authorize = runtime._goals._authorization.authorize
    monkeypatch.setattr(
        runtime._goals._authorization, "authorize",
        lambda *_args: SimpleNamespace(allowed=False, reason="denied"),
    )
    with pytest.raises(PermissionError, match="denied"):
        runtime.start(project_id, "user-1", "Inspect")

    manager = SessionManager(repository)
    with pytest.raises(RuntimeNotFoundError):
        manager.get("missing", "user-1")
    monkeypatch.setattr(runtime._goals._authorization, "authorize", authorize)
    session = runtime.start(project_id, "user-1", "Inspect")
    assert manager.get(session.id, "user-1") == session


def test_runtime_verification_and_repair_cover_missing_actions_and_exhaustion():
    class CodingStub:
        def __init__(self, actions):
            self._actions = actions

        def actions(self, _coding_session_id, _user_id):
            return self._actions

    no_coding = _runtime_session(coding_session_id=None)
    assert VerificationEngine(CodingStub([])).verify(no_coding) == {
        "passed": False, "reason": "coding session is missing",
    }

    failed_action = SimpleNamespace(
        id="action-1", state=SimpleNamespace(value="FAILED"),
    )
    verification = VerificationEngine(CodingStub([failed_action])).verify(
        _runtime_session(),
    )
    assert verification == {
        "passed": False, "failed_actions": ["action-1"], "action_count": 1,
    }

    repository = _RuntimeRepositoryStub(_runtime_session())
    repair = AutoRepairEngine(repository, CodingStub([]))
    retried = repair.repair(repository.session, "temporary failure")
    assert retried.state == RuntimeState.REPAIR_REQUIRED
    assert retried.repair_attempts == 1

    exhausted_repository = _RuntimeRepositoryStub(
        _runtime_session(repair_attempts=1, max_repair_attempts=1),
    )
    exhausted = AutoRepairEngine(exhausted_repository, CodingStub([])).repair(
        exhausted_repository.session, "retry limit reached",
    )
    assert exhausted.state == RuntimeState.FAILED
    assert exhausted.failure_reason == "retry limit reached"


def test_execution_supervisor_covers_conflicts_recovery_and_summary_fallbacks():
    base = _runtime_session()
    repository = _RuntimeRepositoryStub(base)

    class CodingStub:
        state = CodingSessionState.COMPLETED
        error = None

        def execute(self, _coding_session_id, _user_id):
            if self.error is not None:
                raise self.error
            return SimpleNamespace(state=self.state)

    class VerificationStub:
        passed = True

        def verify(self, _session):
            return {"passed": self.passed}

    class RepairStub:
        def __init__(self):
            self.calls = []

        def repair(self, session, reason):
            self.calls.append(reason)
            return replace(
                session, state=RuntimeState.REPAIR_REQUIRED, failure_reason=reason,
            )

    coding = CodingStub()
    verification = VerificationStub()
    repair = RepairStub()
    supervisor = ExecutionSupervisor(repository, coding, verification, repair)
    repository.session = _runtime_session(RuntimeState.AWAITING_APPROVAL)
    with pytest.raises(RuntimeStateError, match="approved before execution"):
        supervisor.execute("runtime-1", "user-1")

    repository.session = base
    verification.passed = False
    recovered = supervisor.execute("runtime-1", "user-1")
    assert recovered.state == RuntimeState.REPAIR_REQUIRED
    assert repair.calls[-1] == "coding workflow verification failed"

    repository.session = base
    verification.passed = True
    coding.state = CodingSessionState.FAILED
    incomplete = supervisor.execute("runtime-1", "user-1")
    assert incomplete.state == RuntimeState.REPAIR_REQUIRED

    repository.session = base
    coding.state = CodingSessionState.COMPLETED
    coding.error = RuntimeError("execution unavailable")
    recovered_exception = supervisor.execute("runtime-1", "user-1")
    assert recovered_exception.state == RuntimeState.REPAIR_REQUIRED
    assert recovered_exception.failure_reason == "execution unavailable"

    repository.session = base
    coding.error = None
    intelligence = SimpleNamespace(
        infer=lambda *_args: SimpleNamespace(text="Summarized by intelligence"),
    )
    fallback = ExecutionSupervisor(
        repository, coding, verification, repair, intelligence=intelligence,
    ).execute("runtime-1", "user-1")
    assert fallback.state == RuntimeState.COMPLETED
    assert fallback.summary == "Summarized by intelligence"

    repository.session = base
    orchestrator = SimpleNamespace(
        collaborate=lambda *_args: SimpleNamespace(response="Summarized by team"),
    )
    collaboration = ExecutionSupervisor(
        repository, coding, verification, repair,
        intelligence=intelligence, orchestrator=orchestrator,
    ).execute("runtime-1", "user-1")
    assert collaboration.summary == "Summarized by team"

    with pytest.raises(RuntimeNotFoundError):
        supervisor._get("missing", "user-1")


def test_runtime_prepare_approve_conflicts_and_agent_loop_states(runtime_context, monkeypatch):
    runtime, project_id, _, _, _ = runtime_context
    session = runtime.start(project_id, "user-1", "Inspect")
    prepared = runtime.prepare(session.id, "user-1")
    with pytest.raises(RuntimeStateError, match="only new runtime sessions"):
        runtime.prepare(session.id, "user-1")

    monkeypatch.setattr(
        runtime._goals, "_get",
        lambda *_args: replace(prepared, coding_session_id=None),
    )
    with pytest.raises(RuntimeStateError, match="not awaiting approval"):
        runtime.approve(session.id, "user-1")

    class LoopRuntime:
        def __init__(self, state):
            self.session = replace(prepared, state=state)

        def get(self, *_args):
            return self.session

        @staticmethod
        def prepare(*_args):
            return "prepared"

        @staticmethod
        def execute(*_args):
            return "executed"

    created_loop = AgentLoop(LoopRuntime(RuntimeState.CREATED))
    running_loop = AgentLoop(LoopRuntime(RuntimeState.RUNNING))
    idle_loop = AgentLoop(LoopRuntime(RuntimeState.AWAITING_APPROVAL))
    assert created_loop.tick(session.id, "user-1") == "prepared"
    assert running_loop.tick(session.id, "user-1") == "executed"
    assert idle_loop.tick(session.id, "user-1").state == RuntimeState.AWAITING_APPROVAL


def test_runtime_execution_audits_repair_and_failure_outcomes():
    initial = _runtime_session()

    class AuditStub:
        def __init__(self):
            self.events = []

        def record(self, session, event_type, details):
            self.events.append((session, event_type, details))

    for final_state, expected_event in (
        (RuntimeState.REPAIR_REQUIRED, "RUNTIME_REPAIR_REQUIRED"),
        (RuntimeState.FAILED, "RUNTIME_FAILED"),
    ):
        outcome = replace(
            initial, state=final_state, failure_reason="verification failed",
        )
        audit = AuditStub()
        runtime = OmnisRuntime(
            _RuntimeRepositoryStub(initial),
            SimpleNamespace(_get=lambda *_args: initial),
            SimpleNamespace(execute=lambda *_args, result=outcome: result),
            None,
            SimpleNamespace(store=lambda **_kwargs: None),
            None,
            audit,
        )
        assert runtime.execute(initial.id, initial.user_id) == outcome
        assert [event[1] for event in audit.events] == [
            "RUNTIME_EXECUTION_STARTED", expected_event,
        ]
