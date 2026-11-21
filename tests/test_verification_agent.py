from app.intelligence.models import InferenceResult, TaskCategory
from app.verification import VerificationAgent


class FakeIntelligence:
    def __init__(self):
        self.calls = 0

    def infer(self, prompt, task):
        self.calls += 1
        assert task == TaskCategory.VERIFICATION
        return InferenceResult(
            text="The evidence supports the claim.",
            model="deepseek-r1:14b",
            task=task,
            confidence=0.9,
            latency_ms=12.0,
            estimated_cost=0.0,
        )


def test_verification_agent_reports_high_risk_without_evidence():
    intelligence = FakeIntelligence()
    report = VerificationAgent(intelligence).validate_repository_claim(
        "AuthService handles login",
    )
    assert report.verification_result == "insufficient_evidence"
    assert report.risk_level == "high"
    assert report.recommended_action
    assert report.as_dict()["model"] is None
    assert "Skipped" in report.as_dict()["metadata"]["model_assessment"]
    assert intelligence.calls == 0


def test_verification_agent_accepts_repository_evidence():
    intelligence = FakeIntelligence()
    report = VerificationAgent(intelligence).validate_repository_claim(
        "AuthService handles login",
        [{"kind": "symbol", "name": "AuthService", "file_path": "auth.py",
          "claim": "AuthService handles login"}],
    )
    assert report.verification_result == "verified"
    assert report.risk_level == "low"
    assert report.confidence > 0
    assert intelligence.calls == 1


def test_exact_claim_evidence_meets_truthfulness_confidence_floor():
    claim = "AuthService handles login"
    report = VerificationAgent(FakeIntelligence()).validate_repository_claim(
        claim,
        [{
            "kind": "symbol", "name": "AuthService", "file_path": "auth.py",
            "claim": claim,
        }],
    )
    assert report.verification_result == "verified"
    assert report.confidence >= 0.7


def test_verification_agent_does_not_treat_unrelated_artifact_as_claim_support():
    report = VerificationAgent(FakeIntelligence()).validate_repository_claim(
        "AuthService deletes every user record",
        [{"kind": "symbol", "name": "AuthService", "file_path": "auth.py"}],
    )
    assert report.verification_result == "insufficient_evidence"
    assert report.risk_level == "high"


def test_verification_agent_requires_support_for_every_claim_line():
    report = VerificationAgent(FakeIntelligence()).verify(
        "First fact\nSecond fact",
        evidence=[{"kind": "world_source", "claim": "First fact"}],
        subject="world intelligence batch",
        operation="world_awareness",
    )
    assert report.verification_result == "insufficient_evidence"
    assert report.risk_level == "high"


def test_general_knowledge_review_accepts_high_confidence_supported_answer():
    class GeneralKnowledgeIntelligence(FakeIntelligence):
        def infer(self, prompt, task):
            assert "general domain knowledge only" in prompt
            return InferenceResult(
                text=(
                    "<think>Reviewing the definition.</think>\n"
                    '```json\n{"verdict":"supported","confidence":0.92,'
                    '"reason":"Accurate definition."}\n```'
                ),
                model="deepseek-r1:14b",
                task=task,
                confidence=0.9,
                latency_ms=20.0,
                estimated_cost=0.0,
            )

    report = VerificationAgent(GeneralKnowledgeIntelligence()).verify_general_knowledge(
        "What is DBMS?",
        "A database management system stores and manages data.",
    )

    assert report["verification_passed"] is True
    assert report["verification_result"] == "verified"
    assert report["source"] == "general_knowledge_review"


def test_general_knowledge_review_rejects_uncertain_or_unstructured_review():
    class UncertainIntelligence(FakeIntelligence):
        def infer(self, prompt, task):
            return InferenceResult(
                text='{"verdict":"uncertain","confidence":0.96,"reason":"Cannot confirm."}',
                model="deepseek-r1:14b",
                task=task,
                confidence=0.95,
                latency_ms=20.0,
                estimated_cost=0.0,
            )

    report = VerificationAgent(UncertainIntelligence()).verify_general_knowledge(
        "What is DBMS?",
        "An uncertain or incorrect answer.",
    )

    assert report["verification_passed"] is False
    assert report["verification_result"] == "unverified"
    assert report["risk_level"] == "high"


def test_general_knowledge_review_uses_optional_fast_model_override():
    class FastVerificationIntelligence(FakeIntelligence):
        def infer(self, prompt, task, *, model_override=None):
            assert model_override == "qwen2.5-coder:7b"
            return InferenceResult(
                text='{"verdict":"supported","confidence":0.95,"reason":"Accurate."}',
                model=model_override,
                task=task,
                confidence=0.9,
                latency_ms=6.0,
                estimated_cost=0.0,
            )

    report = VerificationAgent(
        FastVerificationIntelligence(),
        general_knowledge_model="qwen2.5-coder:7b",
    ).verify_general_knowledge("Are Python sets mutable?", "Yes, they are mutable.")

    assert report["verification_passed"] is True
    assert report["metadata"]["model"] == "qwen2.5-coder:7b"
