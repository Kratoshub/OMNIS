from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


def test_api_route_coverage_happy_path(monkeypatch, tmp_path: Path):
    database_path = tmp_path / "route-coverage.db"
    project_root = tmp_path / "projects"
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(project_root))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            monkeypatch.setattr(client.app.state.world_awareness, "_fetch", lambda *_args: [])
            assert client.get("/health").status_code == 200
            assert client.get("/identity").status_code == 200
            assert client.get("/identity/creator").status_code == 200
            assert client.get("/identity/mission").status_code == 200
            assert client.get("/identity/origin").status_code == 200

            assert client.get("/consciousness/summary", params={"user_id": "u1"}).status_code == 200
            assert client.get("/consciousness/insights", params={"user_id": "u1"}).status_code == 200
            assert client.get("/consciousness/patterns", params={"user_id": "u1"}).status_code == 200
            assert client.get("/consciousness/learnings", params={"user_id": "u1"}).status_code == 200
            assert client.get("/consciousness/reasoning", params={"user_id": "u1"}).status_code == 200
            assert client.get("/consciousness/awareness", params={"user_id": "u1"}).status_code == 200
            assert client.get("/world-awareness", params={"user_id": "u1"}).status_code == 200
            assert client.post("/world-awareness/sync", json={"user_id": "u1"}).status_code == 200
            assert client.get("/world-awareness/query", params={"user_id": "u1", "question": "What is the project status?"}).status_code == 200
            assert client.get("/growth", params={"user_id": "u1"}).status_code == 200
            assert client.get("/evolution/weekly", params={"user_id": "u1"}).status_code == 200
            assert client.get("/evolution/monthly", params={"user_id": "u1"}).status_code == 200
            assert client.get("/evolution/confidence", params={"user_id": "u1"}).status_code == 200

            project = client.post("/projects", json={"user_id": "u1", "name": "demo"})
            assert project.status_code == 201
            project_id = project.json()["id"]
            assert client.get("/projects", params={"user_id": "u1"}).status_code == 200
            assert client.get(f"/projects/{project_id}/summary", params={"user_id": "u1"}).status_code == 200
            assert client.post(f"/projects/{project_id}/active", json={"user_id": "u1"}).status_code == 200
            assert client.post(f"/projects/{project_id}/analyze", json={"user_id": "u1"}).status_code == 200
            assert client.post(
                f"/projects/{project_id}/summary",
                json={"user_id": "u1", "summary": "A demo project"},
            ).status_code == 200
            assert client.get(f"/projects/{project_id}/context", params={"user_id": "u1", "query": "status"}).status_code == 200
            assert client.post(
                f"/projects/{project_id}/notes",
                json={"user_id": "u1", "content": "Project note", "kind": "summary"},
            ).status_code == 201
            assert client.post(
                f"/projects/{project_id}/context",
                json={"user_id": "u1", "query": "What is the current state?", "limit": 5},
            ).status_code == 200
            assert client.get(f"/projects/{project_id}/architecture", params={"user_id": "u1"}).status_code == 200
            assert client.get(f"/projects/{project_id}/graph", params={"user_id": "u1"}).status_code == 200
            assert client.get(f"/projects/{project_id}/symbols", params={"user_id": "u1"}).status_code == 200

            memory = client.post(
                "/memory",
                json={
                    "user_id": "u1",
                    "content": "Project signal",
                    "type": "project",
                    "source": "manual",
                    "confidence": 0.85,
                    "importance": 0.7,
                    "scope": "project",
                    "provenance": {"source": "test"},
                    "project_id": project_id,
                },
            )
            assert memory.status_code == 201
            memory_id = memory.json()["id"]
            assert client.get("/memory", params={"user_id": "u1", "project_id": project_id, "limit": 10}).status_code == 200
            assert client.get("/memory/search", params={"user_id": "u1", "query": "signal", "project_id": project_id, "limit": 5}).status_code == 200
            assert client.get(f"/memories/{memory_id}", params={"user_id": "u1"}).status_code == 200

            task = client.post("/tasks", json={"user_id": "u1", "title": "Ship demo"})
            assert task.status_code == 201
            task_id = task.json()["id"]
            assert client.get(f"/tasks/{task_id}", params={"user_id": "u1"}).status_code == 200
            assert client.get("/tasks", params={"user_id": "u1"}).status_code == 200

            mission = client.post("/missions", json={"user_id": "u1", "title": "Launch", "purpose": "Ship the demo"})
            assert mission.status_code == 201
            mission_id = mission.json()["id"]
            goal = client.post(
                f"/missions/{mission_id}/goals",
                json={"user_id": "u1", "title": "Research", "description": "Evaluate the release path"},
            )
            assert goal.status_code == 201
            goal_id = goal.json()["id"]
            milestone = client.post(
                f"/missions/{mission_id}/goals/{goal_id}/milestones",
                json={"user_id": "u1", "title": "Draft launch plan"},
            )
            assert milestone.status_code == 201
            milestone_id = milestone.json()["id"]
            assert client.get(f"/missions/{mission_id}", params={"user_id": "u1"}).status_code == 200
            assert client.get(f"/missions/{mission_id}/progress", params={"user_id": "u1"}).status_code == 200
            assert client.get(f"/missions/{mission_id}/next-action", params={"user_id": "u1"}).status_code == 200
            assert client.patch(
                f"/missions/{mission_id}/milestones/{milestone_id}",
                json={"user_id": "u1", "status": "completed"},
            ).status_code == 200

            plan = client.post("/plans", json={"user_id": "u1", "project_id": project_id, "goal": "Ship release"})
            assert plan.status_code == 201
            plan_id = plan.json()["id"]
            step_id = plan.json()["steps"][0]["id"]
            assert client.post(
                f"/plans/{plan_id}/checkpoint",
                params={"user_id": "u1", "step_id": step_id},
            ).status_code == 200
            assert client.get(f"/plans/{plan_id}", params={"user_id": "u1"}).status_code == 200
            assert client.get("/plans", params={"project_id": project_id, "user_id": "u1"}).status_code == 200
            assert client.post(f"/plans/{plan_id}/submit", json={"user_id": "u1"}).status_code == 200
            assert client.post(f"/plans/{plan_id}/approve", json={"user_id": "u1"}).status_code == 200
            assert client.get(f"/plans/{plan_id}/review", params={"user_id": "u1"}).status_code == 200
            assert client.post(f"/plans/{plan_id}/execute", json={"user_id": "u1"}).status_code == 200

            assert client.get("/approvals", params={"user_id": "u1"}).status_code == 200
            assert client.get("/executions", params={"user_id": "u1"}).status_code == 200
            assert client.get("/tools", params={"user_id": "u1"}).status_code == 200
            assert client.get("/tools/audit", params={"user_id": "u1"}).status_code == 200
            assert client.post(
                "/tools/file.discovery/execute",
                json={"user_id": "u1", "input": {"path": str(project_root), "pattern": "**/*.py", "recursive": True}},
            ).status_code in {200, 403}

            assert client.post(
                "/actions",
                json={
                    "user_id": "u1", "action": "create_task",
                    "payload": {"title": "Review release"},
                },
            ).status_code == 200

            coding_session = client.post(
                "/coding/sessions",
                json={"user_id": "u1", "project_id": project_id, "goal": "Add release validation"},
            )
            assert coding_session.status_code == 201
            session_id = coding_session.json()["id"]
            assert client.get(f"/coding/sessions/{session_id}", params={"user_id": "u1"}).status_code == 200
            assert client.post(f"/coding/sessions/{session_id}/analyze", json={"user_id": "u1"}).status_code == 200
            assert client.post(f"/coding/sessions/{session_id}/plan", json={"user_id": "u1"}).status_code == 200
            assert client.post(f"/coding/sessions/{session_id}/submit", json={"user_id": "u1"}).status_code == 200
            assert client.post(f"/coding/sessions/{session_id}/approve", json={"user_id": "u1"}).status_code == 200

            runtime = client.post(
                "/runtime",
                json={"user_id": "u1", "project_id": project_id, "goal": "Run code review", "max_repair_attempts": 1},
            )
            assert runtime.status_code == 201
            runtime_id = runtime.json()["id"]
            assert client.get(f"/runtime/{runtime_id}", params={"user_id": "u1"}).status_code == 200
            assert client.get("/runtimes", params={"user_id": "u1"}).status_code == 200
            assert client.get(f"/runtime/{runtime_id}/events", params={"user_id": "u1"}).status_code == 200

            assert client.get("/events", params={"since_id": 0}).status_code == 200
    finally:
        get_settings.cache_clear()
