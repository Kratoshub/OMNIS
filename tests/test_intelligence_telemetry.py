from datetime import UTC, datetime
from pathlib import Path

from app.infrastructure.sqlite import SQLiteDatabase
from app.integration.models import AgentRequest, Intent
from app.integration.repositories import SQLiteRequestRepository
from app.intelligence.telemetry import IntelligenceTelemetryService


def test_empty_telemetry_is_explicitly_unavailable(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "telemetry.db")
    database.initialize()
    metrics = IntelligenceTelemetryService(database).metrics("user-1")
    assert metrics["evidence"]["evidence_count"] == 0
    assert metrics["evidence"]["coverage"] is None
    assert metrics["reflection"]["quality"] is None
    assert metrics["verification"]["success_rate"] is None
    assert metrics["routing"]["fallback_rate"] is None
    assert metrics["repair"]["success_rate"] is None
    assert metrics["models"]["average_latency_ms"] is None
    database.close()


def test_retrieval_telemetry_aggregates_saved_response_metrics(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "retrieval-telemetry.db")
    database.initialize()
    repository = SQLiteRequestRepository(database)
    request = AgentRequest(
        id="request-1", user_id="user-1", message="Where is AuthService?",
        project_id="project-1", intent=Intent.QUESTION, status="RECEIVED",
        response=None, runtime_id=None, created_at=datetime.now(UTC),
    )
    repository.create(request)
    repository.update(
        request.id, request.user_id, "ANSWERED",
        {
            "retrieval": {
                "evidence_coverage": 0.6,
                "evidence_recall": 0.75,
                "evidence_precision": 0.8,
                "failed_retrievals": ["repository", "world_awareness"],
                "retrieval_errors": 1,
                "source_metrics": {
                    "knowledge_graph": {"status": "matched"},
                    "memory": {"status": "no_match"},
                    "repository": {"status": "failed"},
                },
            },
        },
    )

    metrics = IntelligenceTelemetryService(database).metrics("user-1")["retrieval"]

    assert metrics["requests"] == 1
    assert metrics["evidence_coverage"] == 0.6
    assert metrics["evidence_recall"] == 0.75
    assert metrics["evidence_precision"] == 0.8
    assert metrics["failed_retrievals"] == 2
    assert metrics["retrieval_errors"] == 1
    assert metrics["sources"] == {
        "knowledge_graph": {"matched": 1, "no_match": 0, "failed": 0},
        "memory": {"matched": 0, "no_match": 1, "failed": 0},
        "repository": {"matched": 0, "no_match": 0, "failed": 1},
    }
    database.close()
