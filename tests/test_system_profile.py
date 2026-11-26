from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


def test_system_profile_reports_offline_ollama_without_failing(tmp_path, monkeypatch):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "sys.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            response = client.get("/system/profile")
            assert response.status_code == 200
            body = response.json()
            assert body["ollama"]["reachable"] is False
            assert body["pull_commands"] == []  # cannot know what is missing while offline
            assert body["recommended_tier"] in {"lite", "standard", "plus"}
            assert set(body["tiers"]) == {"lite", "standard", "plus"}
            assert body["hardware"]["ram_gb"] > 0
            assert all(not item["installed"] for item in body["active_models"].values())
            assert body["cascade"]["enabled"] is True
    finally:
        get_settings.cache_clear()
