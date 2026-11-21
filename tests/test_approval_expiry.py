import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


def test_approval_expiry_fails_closed_notifies_and_allows_fresh_plan_approval(
    tmp_path: Path, monkeypatch,
):
    database_path = tmp_path / "approval-expiry.db"
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_APPROVAL_TIMEOUT_SECONDS", "1")
    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            user_id = "expiry-user"
            project_response = client.post(
                "/projects", json={"user_id": user_id, "name": "approval-expiry"},
            )
            assert project_response.status_code == 201
            project_id = project_response.json()["id"]

            expired_plan_response = client.post(
                "/plans",
                json={
                    "user_id": user_id,
                    "project_id": project_id,
                    "goal": "Request fresh approval after expiry",
                },
            )
            assert expired_plan_response.status_code == 201
            expired_plan_id = expired_plan_response.json()["id"]
            assert client.post(
                f"/plans/{expired_plan_id}/submit", json={"user_id": user_id},
            ).status_code == 200

            terminal_response = client.post(
                "/terminal/preview",
                json={
                    "user_id": user_id,
                    "project_id": project_id,
                    "command": ["python", "--version"],
                    "timeout_seconds": 10,
                },
            )
            assert terminal_response.status_code == 201
            expired_terminal_id = terminal_response.json()["id"]

            approved_plan_response = client.post(
                "/plans",
                json={
                    "user_id": user_id,
                    "project_id": project_id,
                    "goal": "Approve before expiry",
                },
            )
            approved_plan_id = approved_plan_response.json()["id"]
            assert client.post(
                f"/plans/{approved_plan_id}/submit", json={"user_id": user_id},
            ).status_code == 200
            assert client.post(
                f"/approvals/{approved_plan_id}/approve", json={"user_id": user_id},
            ).status_code == 200

            rejected_terminal_response = client.post(
                "/terminal/preview",
                json={
                    "user_id": user_id,
                    "project_id": project_id,
                    "command": ["python", "--version"],
                    "timeout_seconds": 10,
                },
            )
            rejected_terminal_id = rejected_terminal_response.json()["id"]
            assert client.post(
                f"/approvals/{rejected_terminal_id}/reject", json={"user_id": user_id},
            ).status_code == 200

            expired_at = (datetime.now(UTC) - timedelta(seconds=3)).isoformat()
            database = app.state.database
            with database._lock, database._db() as connection:
                connection.execute(
                    "UPDATE plans SET updated_at=? WHERE id=?",
                    (expired_at, expired_plan_id),
                )
                connection.execute(
                    "UPDATE terminal_executions SET created_at=? WHERE id=?",
                    (expired_at, expired_terminal_id),
                )

            deadline = time.monotonic() + 4
            expired_events = []
            while time.monotonic() < deadline:
                expired_events = [
                    event for event in client.get("/events").json()
                    if event["type"] == "approval.expired"
                ]
                if {
                    (event["data"]["kind"], event["data"]["id"])
                    for event in expired_events
                } >= {
                    ("plan", expired_plan_id),
                    ("terminal", expired_terminal_id),
                }:
                    break
                time.sleep(0.05)

            expired = {
                (event["data"]["kind"], event["data"]["id"])
                for event in expired_events
            }
            assert ("plan", expired_plan_id) in expired
            assert ("terminal", expired_terminal_id) in expired
            assert all(event["data"]["user_id"] == user_id for event in expired_events)

            expired_plan = client.get(
                f"/plans/{expired_plan_id}", params={"user_id": user_id},
            ).json()
            assert expired_plan["state"] == "EXPIRED"
            expired_terminal = client.get(
                f"/terminal/{expired_terminal_id}", params={"user_id": user_id},
            ).json()
            assert expired_terminal["state"] == "EXPIRED"
            assert client.post(
                f"/terminal/{expired_terminal_id}/execute", json={"user_id": user_id},
            ).status_code == 409

            pending = client.get("/approvals", params={"user_id": user_id}).json()
            assert expired_plan_id not in {item["id"] for item in pending}
            assert expired_terminal_id not in {item["id"] for item in pending}
            assert approved_plan_id not in {item["id"] for item in pending}
            rejected = client.get(
                f"/terminal/{rejected_terminal_id}", params={"user_id": user_id},
            ).json()
            assert rejected["state"] == "CANCELLED"
            approved = client.get(
                f"/plans/{approved_plan_id}", params={"user_id": user_id},
            ).json()
            assert approved["state"] == "APPROVED"

            renewed = client.post(
                f"/plans/{expired_plan_id}/submit", json={"user_id": user_id},
            )
            assert renewed.status_code == 200
            assert renewed.json()["state"] == "AWAITING_APPROVAL"
            assert expired_plan_id in {
                item["id"]
                for item in client.get("/approvals", params={"user_id": user_id}).json()
            }

        with TestClient(app) as reloaded_client:
            reloaded_plan = reloaded_client.get(
                f"/plans/{expired_plan_id}", params={"user_id": "expiry-user"},
            )
            reloaded_terminal = reloaded_client.get(
                f"/terminal/{expired_terminal_id}", params={"user_id": "expiry-user"},
            )
            assert reloaded_plan.json()["state"] == "AWAITING_APPROVAL"
            assert reloaded_terminal.json()["state"] == "EXPIRED"
    finally:
        get_settings.cache_clear()
