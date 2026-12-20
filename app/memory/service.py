import math
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.memory.models import MEMORY_SCOPES, MEMORY_TYPES, Memory, utc_now
from app.memory.ports import MemoryRepository, MemoryVectorStore


class MemoryValidationError(ValueError):
    pass


class MemoryNotFoundError(LookupError):
    pass


class MemoryService:
    def __init__(self, repository: MemoryRepository, vector_store: MemoryVectorStore):
        self._repository = repository
        self._vector_store = vector_store

    def store(
        self,
        *,
        content: str,
        user_id: str,
        type: str,
        source: str,
        confidence: float,
        importance: float,
        scope: str,
        provenance: dict[str, Any],
        project_id: str | None = None,
        conversation_id: str | None = None,
        timestamp: datetime | None = None,
    ) -> Memory:
        self._validate(content, user_id, type, source, confidence, importance, scope, provenance,
                       project_id, conversation_id)
        from app.memory.lifecycle import normalize_memory_key

        clean_content = content.strip()
        # Fast exact-duplicate write-gate for automatic conversation/chat captures
        # (never blocks explicit manual/API/test store() calls so duplicate detection & recency stay intact)
        new_key = normalize_memory_key(clean_content)
        if new_key and source.strip() in {"agent_experience", "chat_auto", "conversation_summary"}:
            try:
                existing = self._repository.list_for_search(user_id, scope, project_id, conversation_id)
                for prev in existing[:120]:
                    if normalize_memory_key(prev.content) == new_key:
                        if importance > prev.importance or confidence > prev.confidence:
                            return self.update(
                                prev.id,
                                user_id,
                                importance=max(prev.importance, importance),
                                confidence=max(prev.confidence, confidence),
                                timestamp=timestamp or utc_now(),
                            )
                        return prev
            except Exception:  # noqa: BLE001
                pass

        memory = Memory(
            id=str(uuid4()),
            content=clean_content,
            type=type,
            source=source.strip(),
            timestamp=timestamp or utc_now(),
            confidence=confidence,
            importance=importance,
            scope=scope,
            provenance=provenance,
            user_id=user_id,
            project_id=project_id,
            conversation_id=conversation_id,
        )
        self._repository.create(memory)
        self._vector_store.upsert([memory])
        return memory

    def retrieve(self, memory_id: str, user_id: str) -> Memory:
        memory = self._repository.get(memory_id, user_id)
        if memory is None:
            raise MemoryNotFoundError(memory_id)
        return memory

    def update(self, memory_id: str, user_id: str, **changes: Any) -> Memory:
        current = self.retrieve(memory_id, user_id)
        values = {field: getattr(current, field) for field in (
            "content", "type", "source", "timestamp", "confidence", "importance",
            "scope", "provenance", "project_id", "conversation_id",
        )}
        values.update({key: value for key, value in changes.items() if key in values})
        self._validate(
            values["content"], user_id, values["type"], values["source"],
            values["confidence"], values["importance"], values["scope"], values["provenance"],
            values["project_id"], values["conversation_id"],
        )
        updated = Memory(id=current.id, user_id=user_id, **values)
        self._repository.update(updated)
        self._vector_store.upsert([updated])
        return updated

    def delete(self, memory_id: str, user_id: str) -> None:
        if not self._repository.delete(memory_id, user_id):
            raise MemoryNotFoundError(memory_id)
        self._vector_store.delete(memory_id)

    def search(
        self,
        *,
        query: str,
        user_id: str,
        limit: int = 10,
        scope: str | None = None,
        project_id: str | None = None,
        conversation_id: str | None = None,
    ) -> list[Memory]:
        if not query.strip():
            raise MemoryValidationError("query must not be empty")
        if limit < 1 or limit > 100:
            raise MemoryValidationError("limit must be between 1 and 100")
        candidates = self._repository.list_for_search(user_id, scope, project_id, conversation_id)
        hydrate = getattr(self._vector_store, "hydrate", None)
        if hydrate is not None:
            hydrate(candidates)
        by_id = {memory.id: memory for memory in candidates}
        scored_search = getattr(self._vector_store, "search_scored", None)
        vector_scores = (
            scored_search(query, user_id, min(limit * 4, 100), scope, project_id, conversation_id)
            if scored_search else None
        )
        ids = (
            [item["id"] for item in vector_scores]
            if vector_scores is not None
            else self._vector_store.search(query, user_id, limit, scope, project_id, conversation_id)
        )
        matched = [by_id[memory_id] for memory_id in ids if memory_id in by_id]
        if not matched:
            matched = candidates
        query_tokens = set(query.lower().split())
        semantic_by_id = {
            item["id"]: float(item["score"]) for item in vector_scores or []
        }
        ranked = sorted(
            matched,
            key=lambda memory: (
                semantic_by_id.get(memory.id, 0.0) * 0.8
                + self._score(memory, query_tokens) * 0.2
                if vector_scores is not None else self._score(memory, query_tokens)
            ),
            reverse=True,
        )
        return ranked[:limit]

    def duplicates(self, memory: Memory, threshold: float = 0.97) -> list[str]:
        detector = getattr(self._vector_store, "duplicates", None)
        return detector(memory, threshold) if detector else []

    def clusters(self, user_id: str, threshold: float = 0.82) -> list[list[str]]:
        clusterer = getattr(self._vector_store, "clusters", None)
        if clusterer is not None:
            hydrate = getattr(self._vector_store, "hydrate", None)
            if hydrate is not None:
                hydrate(self._repository.list_for_search(user_id))
        return clusterer(user_id, threshold) if clusterer else []

    @staticmethod
    def _score(memory: Memory, query_tokens: set[str]) -> float:
        content_tokens = set(memory.content.lower().split())
        lexical = len(query_tokens & content_tokens) / max(len(query_tokens), 1)
        age_days = max(
            0.0,
            (datetime.now(UTC) - memory.timestamp.astimezone(UTC)).total_seconds() / 86400,
        )
        recency = math.exp(-age_days / 30)
        return lexical * 0.4 + memory.confidence * 0.25 + memory.importance * 0.2 + recency * 0.15

    @staticmethod
    def _validate(content: str, user_id: str, type: str, source: str, confidence: float,
                  importance: float, scope: str, provenance: dict[str, Any],
                  project_id: str | None, conversation_id: str | None) -> None:
        if not content or not content.strip():
            raise MemoryValidationError("content must not be empty")
        if not user_id or not user_id.strip():
            raise MemoryValidationError("user_id must not be empty")
        if type not in MEMORY_TYPES:
            raise MemoryValidationError(f"type must be one of {sorted(MEMORY_TYPES)}")
        if not source or not source.strip():
            raise MemoryValidationError("source must not be empty")
        if not 0 <= confidence <= 1:
            raise MemoryValidationError("confidence must be between 0 and 1")
        if not 0 <= importance <= 1:
            raise MemoryValidationError("importance must be between 0 and 1")
        if scope not in MEMORY_SCOPES:
            raise MemoryValidationError(f"scope must be one of {sorted(MEMORY_SCOPES)}")
        if not isinstance(provenance, dict):
            raise MemoryValidationError("provenance must be an object")
        if scope == "project" and not project_id:
            raise MemoryValidationError("project scope requires project_id")
        if scope == "conversation" and not conversation_id:
            raise MemoryValidationError("conversation scope requires conversation_id")
