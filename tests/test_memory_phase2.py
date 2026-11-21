from collections.abc import Generator
from datetime import timedelta
from pathlib import Path

import pytest

from app.infrastructure.memory import InMemoryVectorStore
from app.infrastructure.sqlite import SQLiteDatabase
from app.memory.models import utc_now
from app.memory.repositories import SQLiteMemoryRepository
from app.memory.service import MemoryNotFoundError, MemoryService, MemoryValidationError


@pytest.fixture
def memory_service(
    tmp_path: Path,
) -> Generator[tuple[MemoryService, SQLiteDatabase], None, None]:
    database = SQLiteDatabase(tmp_path / "memory.db")
    database.initialize()
    service = MemoryService(SQLiteMemoryRepository(database), InMemoryVectorStore())
    yield service, database
    database.close()


def store(service: MemoryService, **overrides):
    values = {
        "content": "OMNIS stores project architecture decisions",
        "user_id": "user-1",
        "type": "project",
        "source": "user",
        "confidence": 0.9,
        "importance": 0.8,
        "scope": "project",
        "provenance": {"conversation_id": "conversation-1", "author": "user"},
        "project_id": "project-1",
    }
    values.update(overrides)
    return service.store(**values)


def test_store_and_retrieve_preserve_required_metadata(memory_service):
    service, _ = memory_service
    memory = store(service)
    retrieved = service.retrieve(memory.id, "user-1")
    assert retrieved == memory
    assert retrieved.type == "project"
    assert retrieved.source == "user"
    assert retrieved.provenance["conversation_id"] == "conversation-1"


def test_search_applies_scope_and_scores(memory_service):
    service, _ = memory_service
    store(service, content="important project architecture", importance=1.0)
    store(service, content="unrelated project note", importance=0.1)
    results = service.search(query="architecture", user_id="user-1", scope="project", project_id="project-1")
    assert results[0].content == "important project architecture"


def test_update_and_delete(memory_service):
    service, _ = memory_service
    memory = store(service)
    updated = service.update(memory.id, "user-1", content="updated decision", confidence=0.7)
    assert service.retrieve(memory.id, "user-1").content == "updated decision"
    assert updated.confidence == 0.7
    service.delete(memory.id, "user-1")
    with pytest.raises(MemoryNotFoundError):
        service.retrieve(memory.id, "user-1")


def test_short_term_recency_is_ranked(memory_service):
    service, _ = memory_service
    old = store(service, type="short_term", scope="user", project_id=None,
                content="shared context", timestamp=utc_now() - timedelta(days=90))
    recent = store(service, type="short_term", scope="user", project_id=None,
                   content="shared context", timestamp=utc_now())
    assert service.search(query="shared context", user_id="user-1")[0].id == recent.id
    assert old.id != recent.id


def test_hundred_memories_persist_and_scoped_search_finds_the_matching_record(memory_service):
    service, database = memory_service
    target = None
    for index in range(100):
        memory = store(
            service,
            content=(
                "rare quartz deadline for portfolio launch"
                if index == 57 else f"unrelated archive record {index}"
            ),
        )
        if index == 57:
            target = memory
    store(
        service, user_id="other-user",
        content="rare quartz deadline for portfolio launch",
    )

    results = service.search(
        query="rare quartz deadline", user_id="user-1", scope="project",
        project_id="project-1",
    )

    assert len(database.list_memories("user-1")) == 100
    assert results
    assert target is not None
    assert results[0].id == target.id
    assert all(item.user_id == "user-1" for item in results)


def test_scope_and_score_validation(memory_service):
    service, _ = memory_service
    with pytest.raises(MemoryValidationError):
        store(service, scope="project", project_id=None)
    with pytest.raises(MemoryValidationError):
        store(service, confidence=1.1)


def test_memory_api_lifecycle(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "api.db"))
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.main import app

    get_settings.cache_clear()
    with TestClient(app) as client:
        payload = {
            "user_id": "api-user",
            "content": "API memory",
            "type": "long_term",
            "source": "test",
            "confidence": 0.9,
            "importance": 0.7,
            "scope": "user",
            "provenance": {"test": True},
        }
        response = client.post("/memories", json=payload)
        assert response.status_code == 201
        memory_id = response.json()["id"]

        response = client.get(f"/memories/{memory_id}", params={"user_id": "api-user"})
        assert response.status_code == 200
        assert response.json()["type"] == "long_term"

        response = client.put(
            f"/memories/{memory_id}",
            params={"user_id": "api-user"},
            json={"content": "Updated API memory"},
        )
        assert response.status_code == 200
        assert response.json()["content"] == "Updated API memory"

        response = client.delete(f"/memories/{memory_id}", params={"user_id": "api-user"})
        assert response.status_code == 204
