from pathlib import Path

from app.consciousness.service import ConsciousnessService
from app.infrastructure.sqlite import SQLiteDatabase
from app.projects.models import Project
from app.repair.models import ErrorCategory, RepairRecord


def test_consciousness_derives_patterns_and_weekly_learning(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "consciousness.db")
    database.initialize()
    project = Project(
        "project-1", "user-1", "Portfolio", str(tmp_path), str(tmp_path),
        ["Python"], ["FastAPI"], ["pip"], False,
    )
    database.insert_project(project)
    for index in range(2):
        database.insert_repair_record(RepairRecord(
            id=f"repair-{index}",
            project_id="project-1",
            user_id="user-1",
            execution_id=None,
            error="test failed",
            category=ErrorCategory.TEST,
            repair="rerun tests",
            outcome="FAILED",
            confidence=0.7,
            created_at=f"2026-11-0{index + 1}T00:00:00+00:00",
        ))
    data = ConsciousnessService(database).refresh("user-1")
    assert data["learnings"][0]["evidence_count"] == 2
    assert any(item["kind"] == "repeated_failure" for item in data["insights"])
    assert any(item["pattern_type"] == "failure" for item in data["patterns"])
    awareness = ConsciousnessService(database).awareness("user-1")
    assert len(awareness["learning_timeline"]) >= 2
    assert any(item["pattern_type"] == "failure" for item in awareness["failure_patterns"])
    assert "knowledge_graph" in awareness
    database.close()
