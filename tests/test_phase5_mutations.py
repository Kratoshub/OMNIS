import json
from pathlib import Path

import pytest

from app.domain.services import AuthorizationService
from app.infrastructure.memory import InMemoryVectorStore
from app.infrastructure.sqlite import SQLiteDatabase
from app.memory.repositories import SQLiteMemoryRepository
from app.memory.service import MemoryService
from app.mutations.models import ApprovalState
from app.mutations.repositories import SQLiteChangeSetRepository
from app.mutations.service import FileMutationService, MutationValidationError
from app.projects.analyzer import FilesystemProjectAnalyzer
from app.projects.repositories import SQLiteProjectRepository
from app.projects.service import ProjectService


@pytest.fixture
def mutation_context(tmp_path: Path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "config.json").write_text(json.dumps({"name": "old", "nested": {"enabled": False}}), encoding="utf-8")
    (root / "notes.txt").write_text("before\n", encoding="utf-8")
    database = SQLiteDatabase(tmp_path / "omnis.db")
    database.initialize()
    memory = MemoryService(SQLiteMemoryRepository(database), InMemoryVectorStore())
    projects = ProjectService(SQLiteProjectRepository(database), FilesystemProjectAnalyzer(), memory)
    project = projects.register("user-1", str(root))
    mutations = FileMutationService(
        SQLiteChangeSetRepository(database), projects, AuthorizationService(), database,
    )
    yield mutations, project.id, root, database
    database.close()


def test_preview_requires_approval_and_contains_diff(mutation_context):
    mutations, project_id, root, _ = mutation_context
    changeset = mutations.edit_file(project_id, "user-1", "notes.txt", "after\n")
    assert changeset.approval_state == ApprovalState.PENDING
    assert "before" in changeset.diff
    assert "after" in changeset.diff
    assert (root / "notes.txt").read_text() == "before\n"
    with pytest.raises(MutationValidationError):
        mutations.execute(changeset.id, "user-1")


def test_approve_execute_and_rollback_restores_previous_version(mutation_context):
    mutations, project_id, root, _ = mutation_context
    changeset = mutations.replace_text(
        project_id, "user-1", "notes.txt", "before", "after",
    )
    mutations.approve(changeset.id, "user-1")
    mutations.execute(changeset.id, "user-1")
    assert (root / "notes.txt").read_text() == "after\n"
    mutations.rollback(changeset.id, "user-1")
    assert (root / "notes.txt").read_text() == "before\n"


def test_create_append_structured_and_root_restriction(mutation_context):
    mutations, project_id, root, _ = mutation_context
    created = mutations.create_file(project_id, "user-1", "new.txt", "new")
    mutations.approve(created.id, "user-1")
    mutations.execute(created.id, "user-1")
    assert (root / "new.txt").read_text() == "new"

    appended = mutations.append_file(project_id, "user-1", "new.txt", "\nmore")
    mutations.approve(appended.id, "user-1")
    mutations.execute(appended.id, "user-1")
    assert (root / "new.txt").read_text() == "new\nmore"

    structured = mutations.update_structured_file(
        project_id, "user-1", "config.json", {"nested": {"enabled": True}},
    )
    mutations.approve(structured.id, "user-1")
    mutations.execute(structured.id, "user-1")
    assert json.loads((root / "config.json").read_text())["nested"]["enabled"] is True

    with pytest.raises(PermissionError):
        mutations.create_file(project_id, "user-1", "../outside.txt", "blocked")


def test_stale_preview_is_rejected(mutation_context):
    mutations, project_id, root, _ = mutation_context
    changeset = mutations.edit_file(project_id, "user-1", "notes.txt", "planned\n")
    (root / "notes.txt").write_text("changed externally\n", encoding="utf-8")
    mutations.approve(changeset.id, "user-1")
    with pytest.raises(MutationValidationError, match="changed since preview"):
        mutations.execute(changeset.id, "user-1")


def test_generated_file_preview_existing_paths_and_rollback_edge_cases(mutation_context):
    mutations, project_id, root, _ = mutation_context

    existing_preview = mutations.preview_generated_file(
        project_id, "user-1", "notes.txt", "generated\n",
    )
    assert existing_preview.operation == "edit_file"
    with pytest.raises(MutationValidationError, match="existing directory"):
        mutations.preview_generated_file(
            project_id, "user-1", ".", "not a directory",
        )
    with pytest.raises(MutationValidationError, match="file already exists"):
        mutations.create_file(project_id, "user-1", "notes.txt", "duplicate")
    with pytest.raises(MutationValidationError, match="folder already exists"):
        mutations.create_folder(project_id, "user-1", ".")

    empty_folder = mutations.create_folder(project_id, "user-1", "empty")
    mutations.approve(empty_folder.id, "user-1")
    mutations.execute(empty_folder.id, "user-1")
    mutations.rollback(empty_folder.id, "user-1")
    assert not (root / "empty").exists()

    nonempty_folder = mutations.create_folder(project_id, "user-1", "nonempty")
    mutations.approve(nonempty_folder.id, "user-1")
    mutations.execute(nonempty_folder.id, "user-1")
    (root / "nonempty" / "child.txt").write_text("preserve", encoding="utf-8")
    with pytest.raises(MutationValidationError, match="no longer empty"):
        mutations.rollback(nonempty_folder.id, "user-1")

    created_file = mutations.create_file(project_id, "user-1", "created.txt", "created")
    mutations.approve(created_file.id, "user-1")
    mutations.execute(created_file.id, "user-1")
    mutations.rollback(created_file.id, "user-1")
    assert not (root / "created.txt").exists()

    removed_file = mutations.create_file(project_id, "user-1", "removed.txt", "removed")
    mutations.approve(removed_file.id, "user-1")
    mutations.execute(removed_file.id, "user-1")
    (root / "removed.txt").unlink()
    mutations.rollback(removed_file.id, "user-1")
    assert not (root / "removed.txt").exists()
