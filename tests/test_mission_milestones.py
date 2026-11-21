from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.infrastructure.sqlite import SQLiteDatabase
from app.knowledge_graph.service import KnowledgeGraphService
from app.main import app
from app.missions.service import MissionService


def test_milestone_lifecycle_is_persisted_and_projected_into_mission_progress(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "milestones.db")
    database.initialize()
    service = MissionService(database)
    mission = service.create("user-1", "Launch", "Launch the product")
    goal = service.create_goal(mission.id, "user-1", "Release")
    milestone = service.create_milestone(mission.id, goal.id, "user-1", "Ship beta")

    pending = service.snapshot(mission.id, "user-1")
    assert pending["milestones"] == [milestone]
    assert pending["progress"]["milestone_percent"] == 0
    assert pending["progress"]["total_milestones"] == 1

    completed = service.update_milestone(
        mission.id, milestone.id, "user-1", status="completed",
    )
    snapshot = service.snapshot(mission.id, "user-1")
    assert completed.status == "completed"
    assert snapshot["progress"]["milestone_percent"] == 100
    assert snapshot["progress"]["completed_milestones"] == 1
    assert snapshot["progress"]["percent"] == 50

    graph = KnowledgeGraphService(database).rebuild("user-1")
    assert graph["entities"] >= 3
    graph_data = database.knowledge_graph("user-1")
    assert any(entity["entity_id"] == milestone.id for entity in graph_data["entities"])
    assert any(
        edge["source_id"] == goal.id and edge["target_id"] == milestone.id
        and edge["relation"] == "contains"
        for edge in graph_data["relationships"]
    )
    database.close()


def test_milestone_api_create_update_and_mission_snapshot(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "api-milestones.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    get_settings.cache_clear()
    with TestClient(app) as client:
        mission_response = client.post(
            "/missions",
            json={"user_id": "milestone-user", "title": "Launch", "purpose": "Ship beta"},
        )
        assert mission_response.status_code == 201
        mission_id = mission_response.json()["id"]

        goal_response = client.post(
            f"/missions/{mission_id}/goals",
            json={"user_id": "milestone-user", "title": "Release"},
        )
        assert goal_response.status_code == 201
        goal_id = goal_response.json()["id"]

        milestone_response = client.post(
            f"/missions/{mission_id}/goals/{goal_id}/milestones",
            json={"user_id": "milestone-user", "title": "Ship beta"},
        )
        assert milestone_response.status_code == 201
        milestone_id = milestone_response.json()["id"]

        update = client.patch(
            f"/missions/{mission_id}/milestones/{milestone_id}",
            json={"user_id": "milestone-user", "status": "completed"},
        )
        assert update.status_code == 200
        assert update.json()["status"] == "completed"

        snapshot = client.get(
            f"/missions/{mission_id}?user_id=milestone-user",
        )
        assert snapshot.status_code == 200
        assert snapshot.json()["progress"]["milestone_percent"] == 100
    get_settings.cache_clear()
