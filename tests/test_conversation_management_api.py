from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


@pytest.fixture
def api_client(tmp_path: Path, monkeypatch) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "conversations.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            yield client
    finally:
        get_settings.cache_clear()


def test_conversation_history_can_be_searched_renamed_archived_and_deleted(
    api_client: TestClient,
):
    created = api_client.post(
        "/conversations",
        json={"user_id": "chat-owner", "title": "New chat"},
    )
    assert created.status_code == 201
    conversation_id = created.json()["id"]

    user_turn = api_client.post(
        f"/conversations/{conversation_id}/messages",
        json={
            "user_id": "chat-owner", "role": "user",
            "content": "Plan a local-first release",
        },
    )
    assistant_turn = api_client.post(
        f"/conversations/{conversation_id}/messages",
        json={
            "user_id": "chat-owner", "role": "assistant",
            "content": "Start with a verified offline release.",
        },
    )
    assert user_turn.status_code == assistant_turn.status_code == 201

    messages = api_client.get(
        f"/conversations/{conversation_id}/messages",
        params={"user_id": "chat-owner"},
    )
    assert [item["role"] for item in messages.json()] == ["user", "assistant"]
    assert messages.json()[0]["id"]

    search = api_client.get(
        "/conversations",
        params={"user_id": "chat-owner", "query": "offline release"},
    )
    assert search.status_code == 200
    assert [item["id"] for item in search.json()] == [conversation_id]

    renamed = api_client.patch(
        f"/conversations/{conversation_id}",
        json={"user_id": "chat-owner", "title": "Release planning"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Release planning"

    archived = api_client.patch(
        f"/conversations/{conversation_id}",
        json={"user_id": "chat-owner", "archived": True},
    )
    assert archived.status_code == 200
    assert archived.json()["archived"] is True
    assert api_client.get(
        "/conversations", params={"user_id": "chat-owner", "archived": False},
    ).json() == []
    assert api_client.get(
        "/conversations", params={"user_id": "chat-owner", "archived": True},
    ).json()[0]["id"] == conversation_id

    deleted = api_client.delete(
        f"/conversations/{conversation_id}",
        params={"user_id": "chat-owner"},
    )
    assert deleted.status_code == 204
    assert api_client.get(
        f"/conversations/{conversation_id}/messages",
        params={"user_id": "chat-owner"},
    ).status_code == 404


def test_conversation_routes_do_not_disclose_or_mutate_another_users_chat(
    api_client: TestClient,
):
    created = api_client.post(
        "/conversations",
        json={"user_id": "owner", "conversation_id": "private-chat"},
    )
    assert created.status_code == 201

    assert api_client.get(
        "/conversations", params={"user_id": "other-user"},
    ).json() == []
    assert api_client.get(
        "/conversations/private-chat/messages",
        params={"user_id": "other-user"},
    ).status_code == 404
    assert api_client.patch(
        "/conversations/private-chat",
        json={"user_id": "other-user", "title": "Changed"},
    ).status_code == 404
    assert api_client.delete(
        "/conversations/private-chat", params={"user_id": "other-user"},
    ).status_code == 404
    assert api_client.post(
        "/conversations/private-chat/messages",
        json={"user_id": "other-user", "role": "user", "content": "intrusion"},
    ).status_code == 404


def test_conversation_routes_validate_updates_and_conflicting_ids(
    api_client: TestClient,
):
    payload = {"user_id": "chat-owner", "conversation_id": "fixed-chat"}
    assert api_client.post("/conversations", json=payload).status_code == 201
    assert api_client.post("/conversations", json=payload).status_code == 409
    assert api_client.patch(
        "/conversations/fixed-chat", json={"user_id": "chat-owner"},
    ).status_code == 422
    assert api_client.patch(
        "/conversations/fixed-chat",
        json={"user_id": "chat-owner", "title": "   "},
    ).status_code == 422


def test_conversation_can_be_pinned_forked_and_edited(api_client: TestClient):
    created = api_client.post(
        "/conversations",
        json={"user_id": "chat-owner", "conversation_id": "source-chat"},
    )
    assert created.status_code == 201
    api_client.post(
        "/conversations/source-chat/messages",
        json={"user_id": "chat-owner", "role": "user", "content": "Original prompt"},
    )
    api_client.post(
        "/conversations/source-chat/messages",
        json={"user_id": "chat-owner", "role": "assistant", "content": "Old answer"},
    )

    pinned = api_client.patch(
        "/conversations/source-chat",
        json={"user_id": "chat-owner", "pinned": True},
    )
    assert pinned.status_code == 200
    assert pinned.json()["pinned"] is True
    fork = api_client.post(
        "/conversations/source-chat/fork", json={"user_id": "chat-owner"},
    )
    assert fork.status_code == 201
    fork_id = fork.json()["id"]
    assert api_client.get(
        f"/conversations/{fork_id}/messages", params={"user_id": "chat-owner"},
    ).json()[1]["content"] == "Old answer"

    user_message = api_client.get(
        "/conversations/source-chat/messages", params={"user_id": "chat-owner"},
    ).json()[0]
    edited = api_client.put(
        f"/conversations/source-chat/messages/{user_message['id']}",
        json={"user_id": "chat-owner", "content": "Edited prompt"},
    )
    assert edited.status_code == 200
    assert [(item["role"], item["content"]) for item in edited.json()] == [
        ("user", "Edited prompt"),
    ]


def test_memory_suggestions_need_user_review(api_client: TestClient):
    database = api_client.app.state.database
    database.create_conversation("suggestion-chat", "chat-owner")
    database.create_memory_suggestion(
        "suggestion-1", "chat-owner", "suggestion-chat", "preference",
        "Prefers concise summaries",
    )

    pending = api_client.get(
        "/memory/suggestions", params={"user_id": "chat-owner"},
    )
    assert pending.status_code == 200
    assert pending.json()[0]["status"] == "pending"

    accepted = api_client.post(
        "/memory/suggestions/suggestion-1/review",
        json={"user_id": "chat-owner", "accept": True},
    )
    assert accepted.status_code == 200
    assert accepted.json()["content"] == "Prefers concise summaries"
    assert api_client.get(
        "/memory/suggestions", params={"user_id": "chat-owner"},
    ).json() == []
    assert api_client.post(
        "/memory/suggestions/suggestion-1/review",
        json={"user_id": "chat-owner", "accept": False},
    ).status_code == 404
