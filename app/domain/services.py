from dataclasses import dataclass
from uuid import uuid4

from app.domain.ports import (
    ConversationStore,
    MemoryMetadataStore,
    MemoryRecord,
    TaskStore,
    VectorStore,
)
from app.memory.repositories import SQLiteMemoryRepository
from app.memory.service import MemoryService as LongTermMemoryService


@dataclass(frozen=True)
class AuthorizationDecision:
    allowed: bool
    reason: str


class AuthorizationService:
    _safe_actions = frozenset({
        "conversation.read", "conversation.write", "memory.read", "memory.write",
        "tool.list", "tool.read", "project.read", "project.write",
    })

    def authorize(self, action: str, user_id: str, *, destructive: bool = False) -> AuthorizationDecision:
        if not user_id:
            return AuthorizationDecision(False, "user identity is required")
        if destructive:
            return AuthorizationDecision(False, "destructive actions require explicit approval")
        if action not in self._safe_actions:
            return AuthorizationDecision(False, f"action is not allowed in Phase 1: {action}")
        return AuthorizationDecision(True, "allowed")


class MemoryService:
    def __init__(self, database: MemoryMetadataStore, vector_store: VectorStore):
        self._database = database
        self._vectors = vector_store

    def remember(self, content: str, user_id: str, project_id: str | None = None,
                 memory_type: str = "semantic", importance: float = 0.5) -> MemoryRecord:
        if not content.strip():
            raise ValueError("memory content must not be empty")
        repository = self._database
        if not hasattr(repository, "create"):
            repository = SQLiteMemoryRepository(repository)
        return LongTermMemoryService(repository, self._vectors).store(
            content=content, user_id=user_id, type="long_term", source="legacy",
            confidence=1.0, importance=importance, scope="project" if project_id else "user",
            provenance={"compatibility": "phase1"}, project_id=project_id,
        )

    def recall(self, query: str, user_id: str, project_id: str | None = None,
               limit: int = 10) -> list[MemoryRecord]:
        repository = self._database
        if not hasattr(repository, "list_for_search"):
            repository = SQLiteMemoryRepository(repository)
        return LongTermMemoryService(repository, self._vectors).search(
            query=query, user_id=user_id, project_id=project_id, limit=limit,
        )


class ConversationService:
    def __init__(self, database: ConversationStore):
        self._database = database

    def append(self, conversation_id: str, user_id: str, role: str, content: str) -> int:
        if role not in {"user", "assistant", "system"}:
            raise ValueError("invalid conversation role")
        return self._database.append_message(conversation_id, user_id, role, content)

    def store_attachment(
        self, attachment_id: str, user_id: str, project_id: str | None,
        conversation_id: str, message_id: int, attachment: dict[str, str],
    ) -> dict[str, object]:
        return self._database.store_conversation_attachment(
            attachment_id, user_id, project_id, conversation_id, message_id,
            attachment,
        )

    def suggest_memory(
        self, suggestion_id: str, user_id: str, conversation_id: str,
        category: str, content: str,
    ) -> None:
        self._database.create_memory_suggestion(
            suggestion_id, user_id, conversation_id, category, content,
        )

    def messages(self, conversation_id: str, user_id: str) -> list[dict[str, str]]:
        return self._database.list_messages(conversation_id, user_id)


class TaskService:
    _statuses = frozenset({"pending", "in_progress", "completed", "failed", "cancelled"})

    def __init__(self, database: TaskStore):
        self._database = database

    def create(self, user_id: str, title: str) -> str:
        if not title.strip():
            raise ValueError("task title must not be empty")
        task_id = str(uuid4())
        self._database.create_task(task_id, user_id, title, "pending")
        return task_id

    def get(self, task_id: str, user_id: str) -> dict[str, str] | None:
        return self._database.get_task(task_id, user_id)

    def list(self, user_id: str) -> list[dict[str, str]]:
        return self._database.list_tasks(user_id)

    def update_status(self, task_id: str, user_id: str, status: str) -> dict[str, str]:
        if status not in self._statuses:
            raise ValueError(f"invalid task status: {status}")
        if not self._database.update_task_status(task_id, user_id, status):
            raise LookupError(task_id)
        task = self.get(task_id, user_id)
        if task is None:
            raise LookupError(task_id)
        return task
