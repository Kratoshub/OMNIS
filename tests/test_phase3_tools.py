from pathlib import Path

import pytest

from app.domain.services import AuthorizationService
from app.infrastructure.sqlite import SQLiteDatabase
from app.tools.contracts import ToolContract
from app.tools.read_only import (
    file_discovery,
    file_read,
    folder_discovery,
    project_discovery,
    repository_structure,
)
from app.tools.registry import ToolRegistry
from app.tools.service import ToolExecutionError, ToolExecutionService


def build_service(tmp_path: Path) -> tuple[ToolExecutionService, SQLiteDatabase]:
    database = SQLiteDatabase(tmp_path / "tools.db")
    database.initialize()
    registry = ToolRegistry()
    registry.register(
        ToolContract(
            "file.read", "Read text", {"type": "object"}, {"type": "object"},
        ),
        file_read,
    )
    return ToolExecutionService(registry, AuthorizationService(), database, [tmp_path]), database


def test_read_only_tools_discover_and_read(tmp_path: Path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("print('ok')", encoding="utf-8")
    assert file_discovery({"path": str(tmp_path)})["files"] == ["src/main.py"]
    assert folder_discovery({"path": str(tmp_path)})["folders"] == ["src"]
    assert file_read({"path": str(tmp_path / "src" / "main.py")})["content"] == "print('ok')"
    assert project_discovery({"path": str(tmp_path)})["name"] == tmp_path.name
    assert repository_structure({"path": str(tmp_path), "max_depth": 2})["entries"]


def test_execution_is_authorized_bounded_and_audited(tmp_path: Path):
    path = tmp_path / "readme.txt"
    path.write_text("hello", encoding="utf-8")
    service, database = build_service(tmp_path)
    result = service.execute("file.read", "user-1", {"path": str(path)})
    assert result["content"] == "hello"
    audit = database.list_tool_audit("user-1")
    assert audit[0]["tool_name"] == "file.read"
    assert audit[0]["success"] == 1
    database.close()


def test_execution_rejects_outside_root_and_unknown_tool(tmp_path: Path):
    service, database = build_service(tmp_path)
    with pytest.raises(PermissionError):
        service.execute("file.read", "user-1", {"path": str(tmp_path.parent / "outside.txt")})
    with pytest.raises(ToolExecutionError):
        service.execute("missing", "user-1", {})
    assert len(database.list_tool_audit("user-1")) == 2
    database.close()


def test_registry_rejects_writes():
    registry = ToolRegistry()
    with pytest.raises(ValueError):
        registry.register(
            ToolContract("delete", "Delete", {}, {}, risk_classification="destructive", destructive=True),
            lambda _: {},
        )
