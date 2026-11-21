from pathlib import Path
from typing import Any, cast

from app.context_engine import ContextEngine
from app.infrastructure.memory import InMemoryVectorStore
from app.infrastructure.sqlite import SQLiteDatabase
from app.memory.repositories import SQLiteMemoryRepository
from app.memory.service import MemoryService
from app.projects.analyzer import FilesystemProjectAnalyzer
from app.projects.repositories import SQLiteProjectRepository
from app.projects.service import ProjectService


def test_repository_index_extracts_symbols_and_edges(tmp_path: Path):
    root = tmp_path / "portfolio"
    root.mkdir()
    (root / "app.py").write_text(
        "from service import AuthService\n"
        "class App:\n"
        "    pass\n"
        "def health():\n"
        "    return {'ok': True}\n"
        "app.get('/health')\n",
        encoding="utf-8",
    )
    (root / "service.py").write_text(
        "class AuthService:\n"
        "    pass\n",
        encoding="utf-8",
    )
    database = SQLiteDatabase(tmp_path / "omnis.db")
    database.initialize()
    service = ProjectService(
        SQLiteProjectRepository(database), FilesystemProjectAnalyzer(),
        MemoryService(SQLiteMemoryRepository(database), InMemoryVectorStore()),
    )

    project = service.register("user", str(root))
    symbols = cast(list[dict[str, Any]], service.symbols(project.id, "user"))
    architecture = cast(dict[str, Any], service.architecture(project.id, "user"))
    graph = cast(dict[str, Any], service.graph(project.id, "user", "architecture", "What uses AuthService?"))

    assert any(item["name"] == "App" and item["kind"] == "class" for item in symbols)
    assert any(item["name"] == "health" and item["kind"] == "function" for item in symbols)
    assert any(item["kind"] == "route" for item in symbols)
    assert architecture["edges"][0]["target_path"] == "service.py"
    assert any(node["label"] == "AuthService" for node in graph["nodes"])
    assert any(edge["source"] == "file:app.py" for edge in graph["edges"])
    assert any(edge["target_symbol"] == "AuthService" for edge in architecture["semantic_edges"])
    assert "app.py" in graph["impact"]["used_by"]
    assert database.list_memories("user", project_id=project.id)
    database.close()


def test_repository_acceptance_returns_only_labeled_symbol_callers(tmp_path: Path):
    root = tmp_path / "omnis-fixture"
    root.mkdir()
    (root / "auth.py").write_text(
        "class AuthService:\n"
        "    pass\n",
        encoding="utf-8",
    )
    (root / "login.py").write_text(
        "from auth import AuthService\n"
        "def login():\n"
        "    return AuthService()\n",
        encoding="utf-8",
    )
    (root / "tests").mkdir()
    (root / "tests" / "test_auth.py").write_text(
        "from auth import AuthService\n"
        "def test_auth_service():\n"
        "    assert AuthService() is not None\n",
        encoding="utf-8",
    )
    (root / "unrelated.py").write_text(
        "class OtherService:\n"
        "    pass\n",
        encoding="utf-8",
    )
    database = SQLiteDatabase(tmp_path / "repository-acceptance.db")
    database.initialize()
    try:
        memory = MemoryService(SQLiteMemoryRepository(database), InMemoryVectorStore())
        projects = ProjectService(
            SQLiteProjectRepository(database), FilesystemProjectAnalyzer(), memory,
        )
        project = projects.register("user", str(root))
        projects.architecture(project.id, "user")
        context = ContextEngine(database, memory, projects).assemble(
            "user", "What calls AuthService?", project.id,
        )
        result = cast(dict[str, Any], context.repository_questions[0].content)

        calls = [
            edge for edge in result["related_edges"] if edge.get("kind") == "call"
        ]
        assert {
            (edge["source_path"], edge["source_symbol"], edge["target_symbol"])
            for edge in calls
        } == {
            ("login.py", "login", "AuthService"),
            ("tests/test_auth.py", "test_auth_service", "AuthService"),
        }
        assert {file["path"] for file in result["related_files"]} == {
            "auth.py", "login.py", "tests/test_auth.py",
        }
        assert all(file["path"] != "unrelated.py" for file in result["related_files"])
    finally:
        database.close()
