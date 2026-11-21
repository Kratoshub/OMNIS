from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from app.memory.models import Memory


@dataclass(frozen=True)
class ModelRequest:
    prompt: str
    model: str
    system: str | None = None
    max_output_tokens: int = 4096
    images: tuple[str, ...] = ()


@dataclass(frozen=True)
class ModelResponse:
    text: str
    model: str


class ModelProvider(Protocol):
    async def generate(self, request: ModelRequest) -> ModelResponse: ...


MemoryRecord = Memory


class VectorStore(Protocol):
    def upsert(self, records: Sequence[MemoryRecord]) -> None: ...
    def search(
        self,
        query: str,
        user_id: str,
        limit: int,
        scope: str | None = None,
        project_id: str | None = None,
        conversation_id: str | None = None,
    ) -> list[str]: ...
    def delete(self, record_id: str) -> None: ...


class ConversationStore(Protocol):
    def append_message(self, conversation_id: str, user_id: str, role: str, content: str) -> None: ...
    def list_messages(self, conversation_id: str, user_id: str) -> list[dict[str, str]]: ...


class MemoryMetadataStore(Protocol):
    def insert_memory(self, record: MemoryRecord) -> None: ...
    def get_memory(self, memory_id: str, user_id: str) -> MemoryRecord | None: ...
    def update_memory(self, record: MemoryRecord) -> bool: ...
    def delete_memory(self, memory_id: str, user_id: str) -> bool: ...
    def list_memories(
        self,
        user_id: str,
        scope: str | None = None,
        project_id: str | None = None,
        conversation_id: str | None = None,
    ) -> list[MemoryRecord]: ...


class TaskStore(Protocol):
    def create_task(self, task_id: str, user_id: str, title: str, status: str) -> None: ...
    def get_task(self, task_id: str, user_id: str) -> dict[str, str] | None: ...
    def list_tasks(self, user_id: str) -> list[dict[str, str]]: ...
    def update_task_status(self, task_id: str, user_id: str, status: str) -> bool: ...
