from datetime import UTC, datetime
from pathlib import Path

from app.infrastructure.memory import EmbeddingVectorStore
from app.infrastructure.sqlite import SQLiteDatabase
from app.memory.models import Memory
from app.memory.repositories import SQLiteMemoryRepository
from app.memory.service import MemoryService


class FakeEmbeddingProvider:
    def embed_sync(self, model: str, text: str) -> list[float]:
        words = text.lower().split()
        return [
            float("authentication" in words or "login" in words),
            float("database" in words or "storage" in words),
            float("weather" in words),
        ]


class BatchFakeEmbeddingProvider(FakeEmbeddingProvider):
    def __init__(self):
        self.batch_calls = 0
        self.batch_sizes = []

    def embed_many_sync(self, model: str, texts: list[str]) -> list[list[float]]:
        self.batch_calls += 1
        self.batch_sizes.append(len(texts))
        return [self.embed_sync(model, text) for text in texts]


def test_hydration_batches_missing_memory_embeddings(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "batch-semantic.db")
    database.initialize()
    provider = BatchFakeEmbeddingProvider()
    repository = SQLiteMemoryRepository(database)
    store = EmbeddingVectorStore(provider, "mxbai-embed-large")
    try:
        for index, content in enumerate((
            "OAuth authentication for login",
            "Database storage settings",
            "Weather forecast details",
        )):
            repository.create(Memory(
                id=f"memory-{index}", content=content, type="long_term", source="test",
                timestamp=datetime.now(UTC), confidence=0.8, importance=0.7,
                scope="user", provenance={}, user_id="user-1",
            ))

        MemoryService(repository, store).search(query="login authentication", user_id="user-1")

        assert provider.batch_calls == 1
        assert provider.batch_sizes == [3]
    finally:
        database.close()


def test_hybrid_semantic_search_and_duplicate_detection(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "semantic.db")
    database.initialize()
    try:
        store = EmbeddingVectorStore(FakeEmbeddingProvider(), "mxbai-embed-large")
        service = MemoryService(SQLiteMemoryRepository(database), store)
        first = service.store(
            content="The login flow uses OAuth authentication.",
            user_id="user-1", type="long_term", source="test", confidence=0.9,
            importance=0.8, scope="user", provenance={},
        )
        service.store(
            content="The weather forecast is sunny.",
            user_id="user-1", type="long_term", source="test", confidence=0.5,
            importance=0.5, scope="user", provenance={},
        )
        results = service.search(query="How does user sign in?", user_id="user-1")
        assert results[0].id == first.id
        duplicate = service.store(
            content="The login flow uses OAuth authentication.",
            user_id="user-1", type="long_term", source="test", confidence=0.9,
            importance=0.8, scope="user", provenance={},
        )
        assert service.duplicates(duplicate)
    finally:
        database.close()
