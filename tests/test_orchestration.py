from pathlib import Path

from app.infrastructure.sqlite import SQLiteDatabase
from app.intelligence.models import InferenceResult
from app.orchestration import MultiAgentOrchestrationService


class FakeIntelligence:
    def __init__(self):
        self.calls = []

    def infer(self, prompt, task):
        self.calls.append(task)
        return InferenceResult(
            text=f"{task.value} contribution",
            model=f"model-{task.value}",
            task=task,
            confidence=0.8,
            latency_ms=1.0,
            estimated_cost=0.0,
        )


def test_orchestration_runs_ordered_handoffs_and_persists_history(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "orchestration.db")
    database.initialize()
    try:
        intelligence = FakeIntelligence()
        result = MultiAgentOrchestrationService(
            intelligence, database,
        ).orchestrate("build a feature", user_id="user-1")
        assert [step.agent for step in result.steps] == [
            "mission", "knowledge", "repository", "coding",
            "verification", "repair", "reflection",
        ]
        assert len(intelligence.calls) == 7
        assert result.confidence == 0.8
        assert result.verifications[0]["status"] == "reviewed"
        assert result.reflections[0]["status"] == "reflected"
        history = database.list_orchestration_history(user_id="user-1")
        assert history[0]["request_id"] == result.request_id
        assert len(history[0]["steps"]) == 7
    finally:
        database.close()
