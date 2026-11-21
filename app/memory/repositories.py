
from app.memory.models import Memory
from app.memory.ports import MemoryRepository


class SQLiteMemoryRepository(MemoryRepository):
    def __init__(self, database):
        self._database = database

    def create(self, memory: Memory) -> Memory:
        self._database.insert_memory(memory)
        return memory

    def get(self, memory_id: str, user_id: str) -> Memory | None:
        return self._database.get_memory(memory_id, user_id)

    def update(self, memory: Memory) -> Memory:
        if not self._database.update_memory(memory):
            raise LookupError(memory.id)
        return memory

    def delete(self, memory_id: str, user_id: str) -> bool:
        return self._database.delete_memory(memory_id, user_id)

    def list_for_search(self, user_id: str, scope: str | None = None,
                        project_id: str | None = None,
                        conversation_id: str | None = None) -> list[Memory]:
        return self._database.list_memories(user_id, scope, project_id, conversation_id)

