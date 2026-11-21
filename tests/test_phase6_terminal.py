from pathlib import Path

import pytest

from app.domain.services import AuthorizationService
from app.infrastructure.memory import InMemoryVectorStore
from app.infrastructure.sqlite import SQLiteDatabase
from app.memory.repositories import SQLiteMemoryRepository
from app.memory.service import MemoryService
from app.projects.analyzer import FilesystemProjectAnalyzer
from app.projects.repositories import SQLiteProjectRepository
from app.projects.service import ProjectService
from app.terminal.models import ExecutionState
from app.terminal.repositories import SQLiteTerminalExecutionRepository
from app.terminal.service import TerminalExecutionService, TerminalValidationError


@pytest.fixture
def terminal_context(tmp_path: Path):
    root = tmp_path / "project"
    root.mkdir()
    database = SQLiteDatabase(tmp_path / "omnis.db")
    database.initialize()
    memory = MemoryService(SQLiteMemoryRepository(database), InMemoryVectorStore())
    projects = ProjectService(SQLiteProjectRepository(database), FilesystemProjectAnalyzer(), memory)
    project = projects.register("user-1", str(root))
    terminal = TerminalExecutionService(
        SQLiteTerminalExecutionRepository(database), projects, AuthorizationService(), database,
    )
    yield terminal, project.id, root, database
    database.close()


def test_preview_requires_approval_and_rejects_shells(terminal_context):
    terminal, project_id, _, _ = terminal_context
    execution = terminal.preview(project_id, "user-1", ["python", "--version"])
    assert execution.state == ExecutionState.PENDING
    assert execution.approval_required
    with pytest.raises(TerminalValidationError):
        terminal.execute(execution.id, "user-1")
    with pytest.raises(TerminalValidationError):
        terminal.preview(project_id, "user-1", ["python", "--version", "&&", "whoami"])
    with pytest.raises(TerminalValidationError):
        terminal.preview(project_id, "user-1", ["powershell", "-Command", "Get-ChildItem"])


def test_execute_captures_output_logs_and_history(terminal_context):
    terminal, project_id, root, _ = terminal_context
    execution = terminal.preview(
        project_id, "user-1", ["python", "--version"], str(root), timeout_seconds=30,
    )
    terminal.approve(execution.id, "user-1")
    result = terminal.execute(execution.id, "user-1")
    assert result.state == ExecutionState.COMPLETED
    assert result.exit_code == 0
    assert result.stdout or result.stderr
    assert terminal.logs(execution.id, "user-1")
    assert terminal.history(project_id, "user-1")[0].id == execution.id


def test_working_directory_and_timeout_are_restricted(terminal_context):
    terminal, project_id, root, _ = terminal_context
    with pytest.raises(PermissionError):
        terminal.preview(project_id, "user-1", ["python", "--version"], str(root.parent))
    with pytest.raises(TerminalValidationError):
        terminal.preview(project_id, "user-1", ["python", "--version"], timeout_seconds=601)


def test_approval_rejection_and_environment_filter(terminal_context, monkeypatch):
    terminal, project_id, _, _ = terminal_context
    monkeypatch.setenv("OMNIS_TEST_SECRET", "must-not-be-inherited")
    execution = terminal.preview(project_id, "user-1", ["python", "--version"])
    rejected = terminal.reject(execution.id, "user-1")
    assert rejected.state == ExecutionState.CANCELLED
    assert "OMNIS_TEST_SECRET" not in terminal._filtered_environment()


def test_cancel_requires_approval_and_prevents_execution(terminal_context):
    terminal, project_id, _, _ = terminal_context
    execution = terminal.preview(project_id, "user-1", ["python", "--version"])

    with pytest.raises(TerminalValidationError):
        terminal.cancel(execution.id, "user-1")

    terminal.approve(execution.id, "user-1")
    cancelled = terminal.cancel(execution.id, "user-1")
    assert cancelled.state == ExecutionState.CANCELLED
    with pytest.raises(TerminalValidationError):
        terminal.execute(execution.id, "user-1")


def test_failed_command_is_recorded(terminal_context):
    terminal, project_id, _, _ = terminal_context
    execution = terminal.preview(project_id, "user-1", ["python", "--definitely-invalid"])
    terminal.approve(execution.id, "user-1")
    result = terminal.execute(execution.id, "user-1")
    assert result.state == ExecutionState.FAILED
    assert result.exit_code != 0
    assert result.stderr or result.stdout
