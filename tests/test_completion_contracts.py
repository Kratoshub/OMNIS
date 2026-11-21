from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


def test_runtime_contract_aliases(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "contracts.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    get_settings.cache_clear()
    with TestClient(app) as client:
        memory = client.post(
            "/memory",
            json={
                "user_id": "contracts", "content": "Uses FastAPI",
                "type": "long_term", "source": "test", "confidence": 1,
                "importance": 1, "scope": "user", "provenance": {},
            },
        )
        assert memory.status_code == 201
        memory_context = memory.json()["strategic_context"]
        assert memory_context["why_this_matters"]
        assert memory_context["mission_impact"]["assessment"]
        assert memory_context["project_impact"]["assessment"]
        assert memory_context["repository_impact"]["assessment"]
        assert memory_context["risk"]["assessment"]
        assert memory_context["opportunity"]["assessment"]
        assert memory_context["recommendation"]["action"]
        assert memory_context["priority"]["level"]
        assert memory_context["confidence"]["value"] == 1
        listed_memories = client.get("/memory?user_id=contracts")
        assert listed_memories.status_code == 200
        assert listed_memories.json()[0]["strategic_context"]["evidence"][0]["record_id"] == memory.json()["id"]
        assert client.get(
            "/memory/search?user_id=contracts&query=FastAPI",
        ).status_code == 200
        mission = client.post(
            "/missions",
            json={
                "user_id": "contracts",
                "title": "Build OMNIS",
                "purpose": "Create a local-first coding assistant",
            },
        )
        assert mission.status_code == 201
        assert mission.json()["strategic_context"]["why_this_matters"]
        assert mission.json()["strategic_context"]["mission_impact"]["items"][0]["id"] == mission.json()["id"]
        growth = client.get("/growth?user_id=contracts")
        assert growth.status_code == 200
        assert growth.json()["knowledge_count"]["memories"] == 1
        assert growth.json()["mission_growth"]["missions"] == 1
        assert growth.json()["learning_timeline"]
        assert client.get("/approvals?user_id=contracts").status_code == 200
        assert client.get("/runtimes?user_id=contracts").json() == []
        assert client.get("/execution/history?user_id=contracts").status_code == 200
        assert client.get("/events").status_code == 200
    get_settings.cache_clear()
