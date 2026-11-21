from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


def test_execution_monitoring_survives_reload_and_hides_unknown_or_foreign_runs(
    tmp_path: Path, monkeypatch,
):
    database_path = tmp_path / "execution-api.db"
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            project = client.post(
                "/projects", json={"user_id": "execution-owner", "name": "execution-project"},
            )
            assert project.status_code == 201
            project_id = project.json()["id"]
            plan = client.post(
                "/plans",
                json={
                    "user_id": "execution-owner",
                    "project_id": project_id,
                    "goal": "Run tests",
                },
            )
            assert plan.status_code == 201
            plan_id = plan.json()["id"]
            assert client.post(
                f"/plans/{plan_id}/submit", json={"user_id": "execution-owner"},
            ).status_code == 200
            assert client.post(
                f"/plans/{plan_id}/approve", json={"user_id": "execution-owner"},
            ).status_code == 200

            started = client.post(
                f"/plans/{plan_id}/autonomous-execution",
                json={"user_id": "execution-owner", "max_attempts": 2},
            )
            assert started.status_code == 201
            run_id = started.json()["id"]
            assert started.json()["state"] == "COMPLETED"

            monitored = client.get(
                f"/executions/{run_id}", params={"user_id": "execution-owner"},
            )
            events = client.get(
                f"/executions/{run_id}/events", params={"user_id": "execution-owner"},
            )
            assert monitored.status_code == 200
            assert monitored.json()["state"] == "COMPLETED"
            assert events.status_code == 200
            event_ids = [event["id"] for event in events.json()]
            assert event_ids

            for path in (f"/executions/{run_id}", f"/executions/{run_id}/events"):
                assert client.get(path, params={"user_id": "different-user"}).status_code == 404
            assert client.get(
                "/executions/missing-run", params={"user_id": "execution-owner"},
            ).status_code == 404
            assert client.get(
                "/executions/missing-run/events", params={"user_id": "execution-owner"},
            ).status_code == 404

            missing_project_plans = client.get(
                "/plans", params={"project_id": "missing-project", "user_id": "execution-owner"},
            )
            assert missing_project_plans.status_code == 404
            assert missing_project_plans.json()["detail"] == "project not found"

        with TestClient(app) as reloaded_client:
            reloaded_run = reloaded_client.get(
                f"/executions/{run_id}", params={"user_id": "execution-owner"},
            )
            reloaded_events = reloaded_client.get(
                f"/executions/{run_id}/events", params={"user_id": "execution-owner"},
            )
            assert reloaded_run.status_code == 200
            assert reloaded_run.json()["state"] == "COMPLETED"
            assert [event["id"] for event in reloaded_events.json()] == event_ids
    finally:
        get_settings.cache_clear()
