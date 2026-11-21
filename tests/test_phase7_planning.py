from pathlib import Path

import pytest

from app.domain.services import AuthorizationService
from app.infrastructure.memory import InMemoryVectorStore
from app.infrastructure.sqlite import SQLiteDatabase
from app.memory.repositories import SQLiteMemoryRepository
from app.memory.service import MemoryService
from app.planning.models import PlanState, StepState
from app.planning.repositories import SQLitePlanRepository
from app.planning.service import PlanExecutionService, PlanningService, PlanStateError
from app.projects.analyzer import FilesystemProjectAnalyzer
from app.projects.repositories import SQLiteProjectRepository
from app.projects.service import ProjectService


@pytest.fixture
def planning_context(tmp_path: Path):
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
    yield planning, project.id, database
    database.close()


def test_goal_decomposition_and_persistence(planning_context):
    planning, project_id, _ = planning_context
    plan = planning.create(project_id, "user-1", "Create JWT Authentication")
    assert plan.state == PlanState.DRAFT
    assert len(plan.steps) == 7
    assert plan.steps[1].dependencies == [plan.steps[0].id]
    assert planning.get(plan.id, "user-1").goal == "Create JWT Authentication"
    assert planning.review(plan.id, "user-1")


def test_approval_and_resumable_checkpoint_execution(planning_context):
    planning, project_id, _ = planning_context
    plan = planning.create(project_id, "user-1", "Run tests")
    planning.submit(plan.id, "user-1")
    planning.approve(plan.id, "user-1")

    class FakeExecutor:
        def execute_step(self, current, step):
            return {"title": step.title}

    result = planning.execute(plan.id, "user-1", FakeExecutor())
    assert result.state == PlanState.COMPLETED
    assert result.checkpoint_step_id is not None
    assert all(step.state == StepState.COMPLETED for step in result.steps)


def test_failure_recovery_and_replanning(planning_context):
    planning, project_id, _ = planning_context
    plan = planning.create(project_id, "user-1", "Build application")
    planning.submit(plan.id, "user-1")
    planning.approve(plan.id, "user-1")

    class FailingExecutor:
        def execute_step(self, current, step):
            raise RuntimeError("validation failed")

    failed = planning.execute(plan.id, "user-1", FailingExecutor())
    assert failed.state == PlanState.FAILED
    replanning = planning.replan(plan.id, "user-1", "change validation strategy")
    assert replanning.state == PlanState.REPLANNING

    class RecoveryExecutor:
        def execute_step(self, current, step):
            return {"recovered": True}

    recovered = planning.execute(plan.id, "user-1", RecoveryExecutor())
    assert recovered.state == PlanState.COMPLETED


def test_unapproved_execution_is_rejected(planning_context):
    planning, project_id, _ = planning_context
    plan = planning.create(project_id, "user-1", "Create API")
    with pytest.raises(PlanStateError):
        planning.execute(plan.id, "user-1", PlanExecutionService(planning))
