from pathlib import Path

import pytest

from app.domain.services import AuthorizationService
from app.execution.models import RunState
from app.execution.repositories import SQLiteExecutionRepository
from app.execution.services import (
    ExecutionAuditService,
    ExecutionCoordinator,
    ExecutionEngine,
    RecoveryEngine,
)
from app.infrastructure.memory import InMemoryVectorStore
from app.infrastructure.sqlite import SQLiteDatabase
from app.memory.repositories import SQLiteMemoryRepository
from app.memory.service import MemoryService
from app.planning.repositories import SQLitePlanRepository
from app.planning.service import PlanExecutionService, PlanningService
from app.projects.analyzer import FilesystemProjectAnalyzer
from app.projects.repositories import SQLiteProjectRepository
from app.projects.service import ProjectService


@pytest.fixture
def execution_context(tmp_path: Path):
    root = tmp_path / "project"
    root.mkdir()
    database = SQLiteDatabase(tmp_path / "omnis.db")
    database.initialize()
    memory = MemoryService(SQLiteMemoryRepository(database), InMemoryVectorStore())
    projects = ProjectService(SQLiteProjectRepository(database), FilesystemProjectAnalyzer(), memory)
    project = projects.register("user-1", str(root))
    planning = PlanningService(
        SQLitePlanRepository(database), projects, AuthorizationService(),
    )
    plans = PlanExecutionService(planning)
    repository = SQLiteExecutionRepository(database)
    audit = ExecutionAuditService(repository)
    recovery = RecoveryEngine(repository, planning, audit)
    yield database, project.id, planning, plans, repository, audit, recovery
    database.close()


def build_coordinator(planning, plans, repository, audit, recovery, runner, projects):
    engine = ExecutionEngine(
        repository, planning, runner, audit, recovery, projects,
    )
    return ExecutionCoordinator(engine, repository)


def test_approved_plan_runs_and_records_audit(execution_context):
    _, project_id, planning, plans, repository, audit, recovery = execution_context
    plan = planning.create(project_id, "user-1", "Run tests")
    planning.submit(plan.id, "user-1")
    planning.approve(plan.id, "user-1")

    class Runner:
        def run(self, current, step):
            return {"step": step.id}

    coordinator = build_coordinator(
        planning, plans, repository, audit, recovery, Runner(),
        planning._projects,
    )
    run = coordinator.start(plan.id, "user-1")
    assert run.state == RunState.COMPLETED
    assert run.summary is not None
    assert {
        event.event_type for event in coordinator.events(run.id, "user-1")
    } == {"EXECUTION_STARTED", "STEP_STARTED", "STEP_COMPLETED", "EXECUTION_COMPLETED"}


def test_failure_retries_then_enters_replanning(execution_context):
    _, project_id, planning, plans, repository, audit, recovery = execution_context
    plan = planning.create(project_id, "user-1", "Run tests")
    planning.submit(plan.id, "user-1")
    planning.approve(plan.id, "user-1")

    class Runner:
        def run(self, current, step):
            raise RuntimeError("test command failed")

    coordinator = build_coordinator(
        planning, plans, repository, audit, recovery, Runner(),
        planning._projects,
    )
    run = coordinator.start(plan.id, "user-1", max_attempts=2)
    assert run.state == RunState.REPLANNING
    assert run.attempt == 2
    assert len(coordinator.events(run.id, "user-1")) >= 4


def test_transient_failure_recovers_and_completes_on_retry(execution_context):
    _, project_id, planning, plans, repository, audit, recovery = execution_context
    plan = planning.create(project_id, "user-1", "Run tests")
    planning.submit(plan.id, "user-1")
    planning.approve(plan.id, "user-1")

    class FlakyRunner:
        attempts = 0

        def run(self, current, step):
            self.attempts += 1
            if self.attempts == 1:
                raise RuntimeError("temporary runner failure")
            return {"step": step.id}

    runner = FlakyRunner()
    coordinator = build_coordinator(
        planning, plans, repository, audit, recovery, runner, planning._projects,
    )
    run = coordinator.start(plan.id, "user-1", max_attempts=2)

    assert run.state == RunState.COMPLETED
    assert run.attempt == 2
    assert runner.attempts > 1
    assert "RECOVERY_RETRY" in {
        event.event_type for event in coordinator.events(run.id, "user-1")
    }


def test_unapproved_plan_cannot_start(execution_context):
    _, project_id, planning, plans, repository, audit, recovery = execution_context

    class Runner:
        def run(self, current, step):
            return {}

    coordinator = build_coordinator(
        planning, plans, repository, audit, recovery, Runner(),
        planning._projects,
    )
    plan = planning.create(project_id, "user-1", "Build application")
    with pytest.raises(ValueError):
        coordinator.start(plan.id, "user-1")
