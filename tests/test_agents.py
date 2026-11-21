from pathlib import Path

from app.agents.models import AgentName
from app.agents.repositories import SQLiteAgentTelemetryRepository
from app.agents.services import (
    AgentOrchestrator,
    AgentSelector,
    DisagreementDetector,
)
from app.infrastructure.sqlite import SQLiteDatabase
from app.intelligence.models import InferenceResult, TaskCategory


class FakeIntelligence:
    def __init__(self, texts=None):
        self._texts = texts or {}
        self.calls = []

    def infer(self, prompt, task, system=None):
        self.calls.append((prompt, task))
        text = self._texts.get(task, f"{task.value} contribution")
        return InferenceResult(
            text=text, model=f"model-{task.value}", task=task,
            confidence=0.8, latency_ms=1.0, estimated_cost=0.0,
        )


def test_agent_selector_assigns_specialists():
    selector = AgentSelector()
    assert selector.select(TaskCategory.CODING) == (
        AgentName.CODING, AgentName.REVIEW,
    )
    assert selector.select(TaskCategory.PLANNING) == (
        AgentName.PLANNER, AgentName.ARCHITECT,
    )


def test_disagreement_detector_flags_low_overlap():
    detector = DisagreementDetector()
    assert detector.detect([]) is False
    assert detector.detect([
        _opinion("one", "alpha beta"),
        _opinion("two", "gamma delta"),
    ]) is True


def _opinion(agent, text):
    from app.agents.models import AgentOpinion
    return AgentOpinion(
        agent, TaskCategory.CODING,
        InferenceResult(text, "model", TaskCategory.CODING, 0.8, 1, 0),
    )


def test_orchestrator_persists_consensus_telemetry(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "agents.db")
    database.initialize()
    intelligence = FakeIntelligence()
    orchestrator = AgentOrchestrator(
        intelligence, SQLiteAgentTelemetryRepository(database),
    )

    try:
        result = orchestrator.collaborate("implement a feature", TaskCategory.CODING)

        assert result.selected_agents == (AgentName.CODING, AgentName.REVIEW)
        assert result.telemetry_id is not None
        rows = orchestrator.telemetry()
        assert len(rows) == 1
        assert rows[0]["selected_agents"] == [AgentName.CODING, AgentName.REVIEW]
        assert rows[0]["task"] == TaskCategory.CODING.value
    finally:
        database.close()
