from datetime import UTC, datetime

import httpx

from app.infrastructure.memory import EmbeddingVectorStore
from app.memory.models import Memory


class FlakyProvider:
    """Embedding provider that can be switched offline/online."""

    def __init__(self):
        self.online = False
        self.calls = 0

    def embed_many_sync(self, model, texts):
        self.calls += 1
        if not self.online:
            raise httpx.ConnectError("ollama offline")
        return [[float(len(text)), 1.0] for text in texts]

    def embed_sync(self, model, text):
        return self.embed_many_sync(model, [text])[0]


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def make_memory(memory_id: str, content: str) -> Memory:
    return Memory(
        id=memory_id, content=content, type="note", source="test",
        timestamp=datetime.now(UTC), confidence=0.9, importance=0.5,
        scope="long_term", provenance={}, user_id="u",
    )


def test_store_survives_offline_embeddings_and_falls_back_to_lexical_search():
    provider = FlakyProvider()
    store = EmbeddingVectorStore(provider, "embed", clock=Clock())
    store.upsert([make_memory("a", "OMNIS runs locally on a laptop"),
                  make_memory("b", "grocery list milk eggs")])  # must not raise
    assert store.degraded
    assert store.search("laptop", "u", 1) == ["a"]


def test_circuit_breaker_avoids_repeated_calls_then_recovers_and_backfills():
    provider = FlakyProvider()
    clock = Clock()
    store = EmbeddingVectorStore(provider, "embed", clock=clock)
    store.upsert([make_memory("a", "alpha note")])
    calls_after_first_failure = provider.calls
    store.upsert([make_memory("b", "beta note")])
    store.search("alpha", "u", 3)
    assert provider.calls == calls_after_first_failure  # breaker open: no new calls

    provider.online = True
    clock.now += EmbeddingVectorStore.DEGRADED_COOLDOWN_SECONDS + 1
    results = store.search("alpha note", "u", 3)
    assert not store.degraded
    assert set(results) == {"a", "b"}  # earlier memories were backfilled with vectors
