from pathlib import Path

import pytest

from app.infrastructure.memory import InMemoryVectorStore
from app.infrastructure.sqlite import SQLiteDatabase
from app.memory.repositories import SQLiteMemoryRepository
from app.memory.service import MemoryService
from app.missions.service import MissionService
from app.projects.analyzer import FilesystemProjectAnalyzer
from app.projects.repositories import SQLiteProjectRepository
from app.projects.service import ProjectService
from app.workflow_readiness_service import WorkflowReadinessService


def build_readiness(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "readiness.db")
    database.initialize()
    memory = MemoryService(SQLiteMemoryRepository(database), InMemoryVectorStore())
    projects = ProjectService(
        SQLiteProjectRepository(database), FilesystemProjectAnalyzer(), memory,
    )
    missions = MissionService(database)
    readiness = WorkflowReadinessService(projects, missions, tmp_path / "projects")
    return database, projects, missions, readiness


def test_missing_project_is_created_activated_and_linked_to_mission(tmp_path: Path):
    database, projects, missions, readiness = build_readiness(tmp_path)
    try:
        result = readiness.prepare(
            "user-1", 'Create a project called "web page" and build a website.',
        )
        project = projects.get(result.project_id, "user-1")
        mission = missions.get(result.mission_id, "user-1")

        assert project.name == "web page"
        assert result.goal == "build a website"
        assert project.is_active is True
        assert mission.status == "active"
        assert mission.title == "website"
        assert result.project_created is True
        assert result.mission_created is True
        assert result.approval_state == "approval_required"
        assert result.checks["required_repository"] == "ready"
        assert result.checks["required_files"] == "not_required_for_new_workspace"
        goals = missions.goals(mission.id, "user-1")
        assert goals
        assert database.world_context("user-1")["projects"][0]["id"] == project.id
    finally:
        database.close()


def test_existing_active_project_is_reused_and_goal_is_not_duplicated(tmp_path: Path):
    database, projects, missions, readiness = build_readiness(tmp_path)
    try:
        project = projects.create_named("user-1", "existing", tmp_path / "projects")
        projects.set_active(project.id, "user-1")
        first = readiness.prepare("user-1", "Build a website")
        second = readiness.prepare("user-1", "Build a website")

        assert first.project_id == second.project_id == project.id
        assert first.project_created is False
        assert second.mission_created is False
        assert len(missions.goals(first.mission_id, "user-1")) == 1
    finally:
        database.close()


@pytest.mark.parametrize(
    ("task_text", "expected_name"),
    [
        ("Create a project called Website", "Website"),
        ("Create portfolio project", "portfolio project"),
        ("Build a dashboard app", "dashboard app"),
        ("Build Portfolio Site", "Portfolio Site"),
    ],
)
def test_readiness_uses_descriptive_project_names(
    tmp_path: Path, task_text: str, expected_name: str,
):
    database, projects, _, readiness = build_readiness(tmp_path)
    try:
        result = readiness.prepare("user-1", task_text)
        project = projects.get(result.project_id, "user-1")

        assert project.name == expected_name
        assert project.is_active is True
        assert result.project_id
        assert result.mission_id
    finally:
        database.close()
