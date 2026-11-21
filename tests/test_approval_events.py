import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import cast

from fastapi import Request
from fastapi.testclient import TestClient

from app.actions.events import EventBus
from app.api.routes import (
    ExperienceRequestInput,
    _approval_snapshot,
    _publish_approval_changes,
    event_stream,
    stream_experience_request,
)
from app.config import get_settings
from app.main import app


def test_approval_changes_publish_events_for_new_and_resolved_items():
    pending: list[dict[str, str]] = []
    request = cast(Request, SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                database=SimpleNamespace(
                    list_pending_approvals=lambda _user_id: list(pending),
                ),
                event_bus=EventBus(),
            ),
        ),
    ))

    before = _approval_snapshot(request, "user-1")
    pending.append({"kind": "changeset", "id": "change-1", "state": "PENDING"})
    _publish_approval_changes(request, "user-1", before)

    created = request.app.state.event_bus.since()
    assert len(created) == 1
    assert created[0]["type"] == "approval.changed"
    assert created[0]["data"]["added"] == [
        {"kind": "changeset", "id": "change-1", "state": "PENDING"},
    ]

    before = _approval_snapshot(request, "user-1")
    pending.clear()
    _publish_approval_changes(request, "user-1", before)

    resolved = request.app.state.event_bus.since(created[0]["id"])
    assert len(resolved) == 1
    assert resolved[0]["data"]["resolved"] == [
        {"kind": "changeset", "id": "change-1"},
    ]


def test_chat_stream_publishes_approval_created_during_generation():
    pending: list[dict[str, str]] = []

    def stream(*_args):
        pending.append({"kind": "plan", "id": "plan-1", "state": "PENDING"})
        yield SimpleNamespace(
            event_type="status", message="AWAITING_APPROVAL", data={},
        )

    request = cast(Request, SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                database=SimpleNamespace(
                    list_pending_approvals=lambda _user_id: list(pending),
                ),
                event_bus=EventBus(),
                experience=SimpleNamespace(stream=stream),
            ),
        ),
    ))
    response = stream_experience_request(
        ExperienceRequestInput(user_id="user-1", message="Build a landing page"),
        request,
    )

    async def consume():
        return [chunk async for chunk in response.body_iterator]

    chunks = asyncio.run(consume())
    content = "".join(
        chunk.decode() if isinstance(chunk, bytes) else str(chunk) for chunk in chunks
    )

    assert "AWAITING_APPROVAL" in content
    events = request.app.state.event_bus.since()
    assert len(events) == 1
    assert events[0]["type"] == "approval.changed"
    assert events[0]["data"]["added"] == [
        {"kind": "plan", "id": "plan-1", "state": "PENDING"},
    ]


def test_event_stream_stops_after_client_disconnect():
    event_bus = EventBus()
    event_bus.publish("approval.changed", {"user_id": "user-1", "added": []})
    disconnect_checks = 0

    async def is_disconnected():
        nonlocal disconnect_checks
        disconnect_checks += 1
        return disconnect_checks > 2

    request = cast(Request, SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(event_bus=event_bus)),
        is_disconnected=is_disconnected,
    ))
    response = event_stream(request)

    async def consume():
        return [chunk async for chunk in response.body_iterator]

    chunks = asyncio.run(consume())
    content = "".join(
        chunk.decode() if isinstance(chunk, bytes) else str(chunk) for chunk in chunks
    )

    assert len(chunks) == 1
    assert "approval.changed" in content


def test_pending_approval_survives_application_restart(tmp_path: Path, monkeypatch):
    database_path = tmp_path / "restart.db"
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_REQUIRE_AUTHENTICATION", "false")
    get_settings.cache_clear()
    user_id = "restart-approval-user"

    try:
        with TestClient(app) as client:
            project_response = client.post(
                "/projects", json={"user_id": user_id, "name": "Restart project"},
            )
            assert project_response.status_code == 201
            project_id = project_response.json()["id"]
            plan_response = client.post(
                "/plans", json={
                    "user_id": user_id, "project_id": project_id,
                    "goal": "Persist pending approval",
                },
            )
            assert plan_response.status_code == 201
            plan_id = plan_response.json()["id"]
            submit_response = client.post(
                f"/plans/{plan_id}/submit", json={"user_id": user_id},
            )
            assert submit_response.status_code == 200
            memory_response = client.post(
                "/memory", json={
                    "user_id": user_id, "content": "Persisted restart memory",
                    "type": "long_term", "source": "test", "confidence": 1,
                    "importance": 0.8, "scope": "user", "provenance": {"test": True},
                },
            )
            assert memory_response.status_code == 201
            memory_id = memory_response.json()["id"]

        with TestClient(app) as client:
            approvals_response = client.get(f"/approvals?user_id={user_id}")
            memories_response = client.get(f"/memory?user_id={user_id}")

        assert approvals_response.status_code == 200
        assert any(item["id"] == plan_id for item in approvals_response.json())
        assert memories_response.status_code == 200
        assert any(item["id"] == memory_id for item in memories_response.json())
    finally:
        get_settings.cache_clear()
