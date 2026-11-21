import json
from pathlib import Path

import pytest

from app.infrastructure.memory import InMemoryVectorStore
from app.infrastructure.sqlite import SQLiteDatabase
from app.memory.repositories import SQLiteMemoryRepository
from app.memory.service import MemoryService
from app.projects.analyzer import FilesystemProjectAnalyzer
from app.projects.repositories import SQLiteProjectRepository
from app.projects.service import ProjectNotFoundError, ProjectService


@pytest.fixture
def project_service(tmp_path: Path):
    root = tmp_path / "demo"
    root.mkdir()
    (root / ".git").mkdir()
    (root / "src").mkdir()
    (root / "src" / "main.py").write_text("from fastapi import FastAPI\n", encoding="utf-8")
    (root / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["fastapi>=0.1"]\n', encoding="utf-8"
    )
    (root / "requirements.txt").write_text("pydantic>=2\n", encoding="utf-8")
    (root / "package.json").write_text(
        json.dumps({"dependencies": {"react": "^18.0.0"}}), encoding="utf-8"
    )
    database = SQLiteDatabase(tmp_path / "projects.db")
    database.initialize()
    memory = MemoryService(SQLiteMemoryRepository(database), InMemoryVectorStore())
    service = ProjectService(
        SQLiteProjectRepository(database), FilesystemProjectAnalyzer(), memory
    )
    yield service, root, database
    database.close()


def test_analyzer_discovers_repository_and_dependencies(project_service):
    service, root, _ = project_service
    project = service.register("user-1", str(root))
    analysis = service.analyze(project.id, "user-1")
    assert analysis.repository_root == str(root)
    assert analysis.is_git_repository
    assert "Python" in analysis.languages
    assert "React" in analysis.frameworks
    assert "pip" in analysis.package_managers
    assert "src/main.py" in analysis.entry_points
    assert "pyproject.toml" in analysis.configuration_files
    assert {dependency.name for dependency in analysis.dependencies} >= {"fastapi", "pydantic", "react"}


def test_project_lifecycle_and_active_project(project_service):
    service, root, _ = project_service
    project = service.register("user-1", str(root))
    assert service.list("user-1")[0].id == project.id
    active = service.set_active(project.id, "user-1")
    assert active.is_active
    service.unregister(project.id, "user-1")
    with pytest.raises(ProjectNotFoundError):
        service.get(project.id, "user-1")


def test_deleting_active_project_activates_a_remaining_project(project_service, tmp_path):
    service, _, _ = project_service
    alpha = service.create_named("user-1", "Alpha", tmp_path / "named-projects")
    beta = service.create_named("user-1", "Beta", tmp_path / "named-projects")
    service.set_active(alpha.id, "user-1")

    service.unregister(alpha.id, "user-1")

    remaining = service.list("user-1")
    assert [project.id for project in remaining] == [beta.id]
    assert remaining[0].is_active is True


def test_deleting_last_active_project_leaves_no_active_project(project_service):
    service, root, _ = project_service
    only = service.register("user-1", str(root))
    service.set_active(only.id, "user-1")

    service.unregister(only.id, "user-1")

    assert service.list("user-1") == []


def test_summary_notes_and_context_use_project_memory(project_service):
    service, root, _ = project_service
    project = service.register("user-1", str(root))
    summarized = service.generate_summary(project.id, "user-1")
    assert summarized.summary and "demo" in summarized.summary
    service.add_note(project.id, "user-1", "Use FastAPI for the API boundary", "architecture")
    service.add_note(project.id, "user-1", "Keep SQLite as system of record", "decision")
    context = service.context(project.id, "user-1", "FastAPI SQLite")
    assert context
    assert all(memory.project_id == project.id for memory in context)
