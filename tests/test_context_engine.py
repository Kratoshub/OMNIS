from pathlib import Path

from app.context_engine import ContextEngine
from app.infrastructure.memory import InMemoryVectorStore
from app.infrastructure.sqlite import SQLiteDatabase
from app.memory.repositories import SQLiteMemoryRepository
from app.memory.service import MemoryService
from app.projects.analyzer import FilesystemProjectAnalyzer
from app.projects.repositories import SQLiteProjectRepository
from app.projects.service import ProjectService


def test_context_engine_ranks_indexed_files_and_symbols(tmp_path: Path):
    root = tmp_path / "repo"
    root.mkdir()
    (root / "auth_service.py").write_text(
        "class AuthService:\n    pass\n", encoding="utf-8",
    )
    (root / "dashboard.py").write_text(
        "class Dashboard:\n    pass\n", encoding="utf-8",
    )
    (root / "config.py").write_text("DEBUG = True\n", encoding="utf-8")
    database = SQLiteDatabase(tmp_path / "omnis.db")
    database.initialize()
    memory = MemoryService(SQLiteMemoryRepository(database), InMemoryVectorStore())
    projects = ProjectService(
        SQLiteProjectRepository(database), FilesystemProjectAnalyzer(), memory,
    )
    project = projects.register("user", str(root))
    engine = ContextEngine(database, memory, projects)

    bundle = engine.assemble("user", "fix auth service login bug", project.id)

    assert bundle.files[0].content["path"] == "auth_service.py"
    assert any(item.content["name"] == "AuthService" for item in bundle.symbols)
    assert len(bundle.files) <= 12
    database.close()


def test_context_engine_recalls_persisted_attachment_in_a_follow_up_chat(
    tmp_path: Path,
):
    database = SQLiteDatabase(tmp_path / "omnis.db")
    database.initialize()
    database.create_conversation("source-chat", "user")
    message_id = database.append_message(
        "source-chat", "user", "user", "Review the launch brief",
    )
    database.store_conversation_attachment(
        "brief-1", "user", None, "source-chat", message_id,
        {
            "name": "launch-brief.txt", "kind": "text",
            "text": "The launch milestones are prototype, user testing, and release.",
        },
    )
    memory = MemoryService(
        SQLiteMemoryRepository(database), InMemoryVectorStore(),
    )
    projects = ProjectService(
        SQLiteProjectRepository(database), FilesystemProjectAnalyzer(), memory,
    )
    engine = ContextEngine(database, memory, projects)

    bundle = engine.assemble(
        "user", "What were the main points again?", project_id=None,
    )

    assert any(
        item.content["id"] == "brief-1"
        and "prototype, user testing, and release" in item.content["content"]
        for item in bundle.attachments
    )
    database.close()
