import asyncio
from collections.abc import Generator
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.domain.services import (
    AuthorizationService,
    ConversationService,
    MemoryService,
    TaskService,
)
from app.infrastructure.memory import InMemoryVectorStore
from app.infrastructure.router import DeterministicModelRouter
from app.infrastructure.sqlite import SQLiteDatabase
from app.infrastructure.tools import ToolDefinition, ToolRegistry
from app.intelligence.models import ModelDefinition, TaskCategory
from app.intelligence.services import (
    InferenceManager,
    ModelHealthService,
    RoutingPolicyService,
    StaticModelRegistry,
)


@pytest.fixture
def database(tmp_path: Path) -> Generator[SQLiteDatabase, None, None]:
    database = SQLiteDatabase(tmp_path / "test.db")
    database.initialize()
    yield database
    database.close()


def test_sqlite_conversation_state(database: SQLiteDatabase):
    service = ConversationService(database)
    service.append("conversation-1", "user-1", "user", "hello")
    assert service.messages("conversation-1", "user-1") == [{"role": "user", "content": "hello"}]


def test_sqlite_conversation_management_is_user_scoped_and_persistent(database: SQLiteDatabase):
    database.create_conversation("chat-1", "user-1")
    database.append_message("chat-1", "user-1", "user", "Plan a release")
    database.append_message("chat-1", "user-1", "assistant", "Here is a plan.")

    conversation = database.get_conversation("chat-1", "user-1")
    assert conversation is not None
    assert conversation["title"] == "Plan a release"
    assert conversation["preview"] == "Here is a plan."
    assert database.list_conversation_messages("chat-1", "user-1")[0]["content"] == "Plan a release"
    assert database.list_conversations("user-1", "release")[0]["id"] == "chat-1"
    assert database.list_conversations("user-2") == []
    with pytest.raises(ValueError, match="does not belong"):
        database.append_message("chat-1", "user-2", "user", "Unauthorized")

    updated = database.update_conversation("chat-1", "user-1", title="Release plan", archived=True)
    assert updated is not None
    assert updated["title"] == "Release plan"
    assert updated["archived"] is True
    assert database.list_conversations("user-1", archived=False) == []
    assert database.list_conversations("user-1", archived=True)[0]["id"] == "chat-1"
    assert database.delete_conversation("chat-1", "user-1")
    assert database.get_conversation("chat-1", "user-1") is None


def test_memory_metadata_and_recall(database: SQLiteDatabase):
    service = MemoryService(database, InMemoryVectorStore())
    service.remember("OMNIS uses SQLite", "user-1")
    assert service.recall("SQLite", "user-1")[0].content == "OMNIS uses SQLite"


def test_authorization_rejects_destructive_action():
    decision = AuthorizationService().authorize("tool.execute", "user-1", destructive=True)
    assert not decision.allowed


def test_router_is_deterministic():
    settings = Settings()
    router = DeterministicModelRouter(settings)
    assert router.route("debug this code").model == settings.default_coding_model
    assert router.route("summarize this").model == settings.default_summary_model
    assert router.route("hello").model == settings.default_general_model


def test_routing_policy_keeps_first_model_for_shared_specialty():
    registry = StaticModelRegistry([
        ModelDefinition("llama3:8b", (TaskCategory.GENERAL_CONVERSATION,), capabilities=("fallback",)),
        ModelDefinition("mistral:7b", (TaskCategory.GENERAL_CONVERSATION,), capabilities=("fallback",)),
    ])
    decision = RoutingPolicyService(registry).decide(TaskCategory.GENERAL_CONVERSATION)
    assert decision.primary_model == "llama3:8b"


def test_unsupported_memory_backend_is_rejected():
    with pytest.raises(ValidationError):
        Settings.model_validate({"memory_vector_backend": "chroma"})


def test_tool_registry_is_explicit():
    registry = ToolRegistry()
    registry.register(ToolDefinition("read_file", "Read a file", {"type": "object"}))
    assert registry.get("read_file").risk_level == "read"
    with pytest.raises(KeyError):
        registry.get("missing")


def test_model_health_marks_unreachable_ollama_as_unavailable_without_blocking():
    class UnreachableProvider:
        async def available_models(self):
            raise httpx.ConnectError("connection refused")

    registry = StaticModelRegistry([
        ModelDefinition(
            "llama3:8b",
            (TaskCategory.GENERAL_CONVERSATION,),
            capabilities=("fallback",),
        )
    ])
    service = ModelHealthService(UnreachableProvider(), registry)

    result = asyncio.run(asyncio.wait_for(service.check_async(), timeout=1.0))

    assert len(result) == 1
    assert result[0].model == "llama3:8b"
    assert result[0].available is False
    assert result[0].error is not None


def test_inference_manager_returns_offline_fallback_when_registry_has_no_available_models():
    class UnreachableProvider:
        async def generate(self, request):
            raise AssertionError("provider should not be called when models are unavailable")

    registry = StaticModelRegistry([
        ModelDefinition("llama3:8b", (TaskCategory.GENERAL_CONVERSATION,), capabilities=("fallback",)),
        ModelDefinition("mistral:7b", (TaskCategory.GENERAL_CONVERSATION,), capabilities=("fallback",)),
    ])
    registry.set_availability(set())
    manager = InferenceManager(
        UnreachableProvider(),
        registry,
        RoutingPolicyService(registry),
        type("Repository", (), {"record": lambda self, result: None})(),
    )

    inference = manager.infer("hello there", TaskCategory.GENERAL_CONVERSATION)

    assert "Offline fallback" in inference.text
    assert inference.fallback_used is True
    assert inference.model == "llama3:8b"


def test_task_state_is_persisted(database: SQLiteDatabase):
    task_id = TaskService(database).create("user-1", "Index project")
    task = TaskService(database).get(task_id, "user-1")
    assert task is not None
    assert task["status"] == "pending"
