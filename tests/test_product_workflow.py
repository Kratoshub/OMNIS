from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


def test_project_action_is_persisted_and_visible(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "workflow.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    get_settings.cache_clear()
    with TestClient(app) as client:
        result = client.post(
            "/actions",
            json={"action": "create_project", "user_id": "workflow",
                  "payload": {"name": "Portfolio"}},
        )
        assert result.status_code == 200
        body = result.json()
        assert body["outcome"] == "SUCCESS"
        projects = client.get("/projects?user_id=workflow")
        assert projects.status_code == 200
        assert projects.json()[0]["name"] == "Portfolio"
        assert client.get("/events").json()
    get_settings.cache_clear()
