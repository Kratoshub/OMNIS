import logging
import math
import re
import time
from collections.abc import Sequence

import httpx

from app.memory.models import Memory
from app.memory.ports import MemoryVectorStore

logger = logging.getLogger(__name__)


class InMemoryVectorStore(MemoryVectorStore):
    """Deterministic development adapter; production adapters must preserve the same port."""

    def __init__(self):
        self._records: dict[str, Memory] = {}

    def upsert(self, records: Sequence[Memory]) -> None:
        self._records.update({record.id: record for record in records})

    def search(self, query: str, user_id: str, limit: int, scope: str | None = None,
               project_id: str | None = None, conversation_id: str | None = None) -> list[str]:
        tokens = set(query.lower().split())
        candidates = [
            record for record in self._records.values()
            if record.user_id == user_id
            and (scope is None or record.scope == scope)
            and (project_id is None or record.project_id == project_id)
            and (conversation_id is None or record.conversation_id == conversation_id)
        ]
        ranked = sorted(candidates, key=lambda r: (len(tokens & set(r.content.lower().split())), r.importance), reverse=True)
        return [str(record.id) for record in ranked[:max(0, limit)]]

    def delete(self, record_id: str) -> None:
        self._records.pop(record_id, None)


class EmbeddingVectorStore(MemoryVectorStore):
    """Local semantic adapter using an Ollama embedding model with hybrid reranking."""

    # Failures that mean "the embedding backend is unavailable", not "the code is wrong".
    _BACKEND_ERRORS = (OSError, TimeoutError, httpx.HTTPError, RuntimeError, ValueError)
    # After a backend failure, skip embedding calls for this long so an offline Ollama
    # does not add a connection timeout to every request (circuit breaker).
    DEGRADED_COOLDOWN_SECONDS = 30.0

    def __init__(self, provider, model: str, lexical_store=None, clock=time.monotonic):
        self._provider = provider
        self._model = model
        self._lexical = lexical_store or InMemoryVectorStore()
        self._clock = clock
        self._vectors: dict[str, tuple[Memory, list[float]]] = {}
        self._records: dict[str, Memory] = {}
        self._degraded_until = 0.0

    @property
    def degraded(self) -> bool:
        """True while semantic search is unavailable and lexical fallback is in use."""
        return self._clock() < self._degraded_until

    def _mark_degraded(self, exc: Exception) -> None:
        if not self.degraded:
            logger.warning(
                "Embedding backend unavailable (%s); using lexical memory search for %ss.",
                exc, self.DEGRADED_COOLDOWN_SECONDS,
            )
        self._degraded_until = self._clock() + self.DEGRADED_COOLDOWN_SECONDS

    def _embed_texts(self, texts: list[str]) -> list[list[float]]:
        embed_many = getattr(self._provider, "embed_many_sync", None)
        vectors = (
            embed_many(self._model, texts)
            if embed_many is not None
            else [self._provider.embed_sync(self._model, text) for text in texts]
        )
        if len(vectors) != len(texts):
            raise RuntimeError(
                "Embedding provider returned a different number of vectors than inputs.",
            )
        return vectors

    def _embed_missing(self) -> None:
        """Embed every known memory that lacks an up-to-date vector (also backfills)."""
        if self.degraded:
            return
        missing = [
            record for record in self._records.values()
            if record.id not in self._vectors
            or self._vectors[record.id][0].content != record.content
        ]
        if not missing:
            return
        try:
            vectors = self._embed_texts([record.content for record in missing])
        except self._BACKEND_ERRORS as exc:
            self._mark_degraded(exc)
            return
        self._vectors.update({
            record.id: (record, vector) for record, vector in zip(missing, vectors)
        })

    def upsert(self, records: Sequence[Memory]) -> None:
        self._lexical.upsert(records)
        for record in records:
            self._records[record.id] = record
        self._embed_missing()

    def hydrate(self, records: Sequence[Memory]) -> None:
        self.upsert(records)

    def search(self, query: str, user_id: str, limit: int, scope: str | None = None,
               project_id: str | None = None, conversation_id: str | None = None) -> list[str]:
        return [str(item["id"]) for item in self.search_scored(
            query, user_id, limit, scope, project_id, conversation_id,
        )]

    def search_scored(self, query: str, user_id: str, limit: int,
                      scope: str | None = None, project_id: str | None = None,
                      conversation_id: str | None = None) -> list[dict[str, float | str]]:
        self._embed_missing()
        tokens = set(re.findall(r"\w+", query.lower()))
        query_vector: list[float] | None = None
        if not self.degraded:
            try:
                query_vector = self._provider.embed_sync(self._model, query)
            except self._BACKEND_ERRORS as exc:
                self._mark_degraded(exc)
        if query_vector is None:
            return self._lexical_fallback(
                tokens, user_id, limit, scope, project_id, conversation_id,
            )
        candidates = []
        for memory, vector in self._vectors.values():
            if memory.user_id != user_id:
                continue
            if scope is not None and memory.scope != scope:
                continue
            if project_id is not None and memory.project_id != project_id:
                continue
            if conversation_id is not None and memory.conversation_id != conversation_id:
                continue
            semantic = self._cosine(query_vector, vector)
            lexical = len(tokens & set(re.findall(r"\w+", memory.content.lower()))) / max(len(tokens), 1)
            score = semantic * 0.72 + lexical * 0.18 + memory.confidence * 0.06 + memory.importance * 0.04
            candidates.append({"id": memory.id, "score": round(score, 6),
                               "semantic_score": round(semantic, 6),
                               "lexical_score": round(lexical, 6)})
        return sorted(candidates, key=lambda item: float(item["score"]), reverse=True)[:limit]

    def _lexical_fallback(self, tokens: set[str], user_id: str, limit: int,
                          scope: str | None, project_id: str | None,
                          conversation_id: str | None) -> list[dict[str, float | str]]:
        """Keyword + confidence/importance ranking used when embeddings are unavailable."""
        candidates = []
        for memory in self._records.values():
            if memory.user_id != user_id:
                continue
            if scope is not None and memory.scope != scope:
                continue
            if project_id is not None and memory.project_id != project_id:
                continue
            if conversation_id is not None and memory.conversation_id != conversation_id:
                continue
            lexical = len(tokens & set(re.findall(r"\w+", memory.content.lower()))) / max(
                len(tokens), 1,
            )
            score = lexical * 0.9 + memory.confidence * 0.06 + memory.importance * 0.04
            candidates.append({"id": memory.id, "score": round(score, 6),
                               "semantic_score": 0.0, "lexical_score": round(lexical, 6)})
        return sorted(candidates, key=lambda item: float(item["score"]), reverse=True)[:limit]

    def duplicates(self, record: Memory, threshold: float = 0.97) -> list[str]:
        if self.degraded:
            return []
        try:
            vector = self._provider.embed_sync(self._model, record.content)
        except self._BACKEND_ERRORS as exc:
            self._mark_degraded(exc)
            return []
        return [
            item.id for item, existing in self._vectors.values()
            if item.id != record.id and item.user_id == record.user_id
            and self._cosine(vector, existing) >= threshold
        ]

    def clusters(self, user_id: str, threshold: float = 0.82) -> list[list[str]]:
        groups: list[list[str]] = []
        for memory, vector in self._vectors.values():
            if memory.user_id != user_id:
                continue
            group = next(
                (items for items in groups if any(
                    self._cosine(vector, self._vectors[item_id][1]) >= threshold
                    for item_id in items
                )),
                None,
            )
            if group is None:
                groups.append([memory.id])
            else:
                group.append(memory.id)
        return groups

    @staticmethod
    def _cosine(left: list[float], right: list[float]) -> float:
        if not left or len(left) != len(right):
            return 0.0
        denominator = math.sqrt(sum(value * value for value in left)) * math.sqrt(
            sum(value * value for value in right)
        )
        return sum(a * b for a, b in zip(left, right)) / denominator if denominator else 0.0

    def delete(self, record_id: str) -> None:
        self._vectors.pop(record_id, None)
        self._records.pop(record_id, None)
        self._lexical.delete(record_id)

