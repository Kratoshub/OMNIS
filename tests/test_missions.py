from pathlib import Path

from app.infrastructure.sqlite import SQLiteDatabase
from app.missions.service import MissionService


def test_mission_progress_bottleneck_and_next_action(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "missions.db")
    database.initialize()
    service = MissionService(database)
    mission = service.create("user-1", "Launch portfolio", "Ship a usable portfolio")
    goal = service.create_goal(mission.id, "user-1", "Authentication", "Secure sign-in")
    database.create_task("task-1", "user-1", "Review OAuth changes", "pending")
    service.link_task(mission.id, goal.id, "task-1", "user-1")
    snapshot = service.snapshot(mission.id, "user-1")
    assert snapshot["progress"]["percent"] == 0
    assert snapshot["bottleneck"]["title"] == "Authentication"
    assert snapshot["next_action"]["title"] == "Review OAuth changes"
    database.update_task_status("task-1", "user-1", "completed")
    assert service.snapshot(mission.id, "user-1")["progress"]["percent"] == 100
    database.close()


def test_mission_updates_are_persisted(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "missions.db")
    database.initialize()
    service = MissionService(database)
    mission = service.create("user-1", "Old", "Old purpose")
    updated = service.update(mission.id, "user-1", title="New", status="paused")
    assert updated.title == "New"
    assert updated.status == "paused"
    assert service.get(mission.id, "user-1").purpose == "Old purpose"
    database.close()
