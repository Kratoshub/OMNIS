from types import SimpleNamespace

from app.intelligence.evidence_retrieval import EvidenceRetrievalService
from app.intelligence.models import InferenceResult
from app.verification import VerificationAgent


class FakeDatabase:
    def project_files(self, project_id):
        return []

    def project_symbols(self, project_id):
        return []

    def project_architecture(self, project_id):
        return {"edges": []}


class FakeMemory:
    def search(self, **kwargs):
        return [
            SimpleNamespace(
                id="memory-1",
                type="long_term",
                content="I planned a garden yesterday.",
                source="saved_note",
                confidence=0.9,
                importance=0.7,
                provenance={"created_by": "user"},
            )
        ]


class FakeKnowledgeGraph:
    def learned(self, user_id, query):
        return {
            "entities": [{
                "id": "kg-1", "entity_type": "memory",
                "label": "Garden plan", "metadata": {"detail": "yesterday"},
                "source": "knowledge_graph",
            }],
            "relationships": [],
        }


class FakeMissions:
    def list(self, user_id):
        return [SimpleNamespace(
            id="mission-1", title="Garden", purpose="Plan a garden yesterday",
            status="active",
        )]

    def goals(self, mission_id, user_id):
        return []


class FakeProjects:
    def list(self, user_id):
        return []


class FakeWorld:
    def query(self, user_id, query):
        return {"items": [{
            "id": "world-1", "title": "Yesterday's garden event",
            "summary": "Garden planning", "source": "feed",
        }]}


def test_retrieval_searches_all_sources_ranks_evidence_and_reports_metrics():
    service = EvidenceRetrievalService(
        FakeDatabase(), FakeMemory(), FakeKnowledgeGraph(), FakeMissions(),
        FakeProjects(), FakeWorld(), top_k=2,
    )

    result = service.retrieve("user-1", "What did I plan yesterday?")

    assert result.telemetry["sequence"] == [
        "knowledge_graph", "memory", "mission", "repository", "world_awareness",
    ]
    assert [item["source"] for item in result.evidence] == [
        "mission", "knowledge_graph",
    ]
    assert result.telemetry["evidence_coverage"] == 0.8
    assert result.telemetry["evidence_recall"] < 1
    assert result.telemetry["evidence_precision"] == 1
    assert "repository" in result.telemetry["failed_retrievals"]
    assert result.telemetry["retrieval_errors"] == 0


def test_source_error_is_distinguished_from_a_no_match_and_does_not_stop_search():
    class BrokenMemory(FakeMemory):
        def search(self, **kwargs):
            raise ValueError("unavailable")

    service = EvidenceRetrievalService(
        FakeDatabase(), BrokenMemory(), FakeKnowledgeGraph(), FakeMissions(),
        FakeProjects(), FakeWorld(), top_k=2,
    )

    result = service.retrieve("user-1", "What did I plan yesterday?")

    assert result.telemetry["source_metrics"]["memory"]["status"] == "failed"
    assert result.telemetry["source_metrics"]["repository"]["status"] == "no_match"
    assert result.telemetry["retrieval_errors"] == 1
    assert "memory" in result.telemetry["failed_retrievals"]
    assert result.telemetry["source_metrics"]["world_awareness"]["status"] == "matched"


def test_retrieval_can_be_limited_to_a_single_classified_source():
    class Unavailable:
        def __getattr__(self, name):
            raise AssertionError(f"unselected source was searched: {name}")

    service = EvidenceRetrievalService(
        Unavailable(), Unavailable(), Unavailable(), FakeMissions(),
        Unavailable(), Unavailable(),
    )

    result = service.retrieve(
        "user-1", "Garden mission", sources=("mission",),
    )

    assert result.telemetry["sequence"] == ["mission"]
    assert result.telemetry["source_metrics"].keys() == {"mission"}
    assert result.telemetry["evidence_coverage"] == 1.0
    assert result.evidence[0]["provenance"] == "mission_registry"


class VerificationIntelligence:
    def infer(self, prompt, task):
        return InferenceResult(
            text="The evidence supports the claim.",
            model="test-model",
            task=task,
            confidence=0.9,
            latency_ms=1,
            estimated_cost=0,
        )


def test_exactly_supported_claim_can_reach_truthfulness_confidence_threshold():
    answer = "I planned a garden yesterday."
    report = VerificationAgent(VerificationIntelligence()).verify(
        answer,
        evidence=[{
            "kind": "memory",
            "claim": answer,
            "content": answer,
            "source": "saved_note",
        }],
        subject="agent response",
        operation="response_review",
    )

    assert report.verification_result == "verified"
    assert report.risk_level == "low"
    assert report.confidence >= 0.7
