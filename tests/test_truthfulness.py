from datetime import UTC, datetime

import pytest

from app.integration.models import AgentRequest, AgentResponse, Intent
from app.intelligence.evidence import EvidenceReport
from app.truthfulness_service import TruthfulnessService


def request(message: str) -> AgentRequest:
    return AgentRequest(
        "r1", "u1", message, None, Intent.QUESTION, "RECEIVED", None,
        None, datetime.now(UTC),
    )


def empty_evidence() -> EvidenceReport:
    return EvidenceReport([], [], [], [], [], [])


def test_unsupported_question_is_blocked():
    response = AgentResponse("r1", Intent.QUESTION, "ANSWERED", "unsupported claim", {})
    result = TruthfulnessService().enforce(
        request("Who created you?"), response, empty_evidence(), 0.95,
    )
    assert result.status == "INSUFFICIENT_EVIDENCE"
    assert result.data["truthfulness"] == {
        "truthfulness": False,
        "confidence": 0.0,
        "evidence_count": 0,
        "verification_passed": False,
        "reason": "INSUFFICIENT EVIDENCE",
    }


def test_greeting_is_allowed_without_factual_evidence():
    response = AgentResponse("r1", Intent.QUESTION, "ANSWERED", "Hello", {})
    result = TruthfulnessService().enforce(
        request("hi"), response, empty_evidence(), 0.35,
    )
    assert result.status == "ANSWERED"
    assert result.data["truthfulness"]["truthfulness"] is True


def test_unrelated_memory_does_not_authorize_a_factual_answer():
    response = AgentResponse(
        "r1", Intent.QUESTION, "ANSWERED", "You work for Acme.", {},
    )
    evidence = EvidenceReport(
        [], [], [], [], [{"content": "The weather was sunny yesterday."}], [],
    )
    result = TruthfulnessService().enforce(
        request("What company do I work for?"), response, evidence, 0.95,
    )
    assert result.status == "INSUFFICIENT_EVIDENCE"


@pytest.mark.parametrize(
    "question",
    [
        "Who owns this computer?",
        "What company do I work for?",
        "What did I do yesterday?",
        "What is my salary?",
    ],
)
def test_personal_fact_questions_are_blocked_without_supporting_evidence(question):
    response = AgentResponse(
        "r1", Intent.QUESTION, "ANSWERED", "An unsupported factual answer.", {},
    )

    result = TruthfulnessService().enforce(
        request(question), response, empty_evidence(), 0.99,
    )

    assert result.status == "INSUFFICIENT_EVIDENCE"
    assert result.message.startswith("INSUFFICIENT EVIDENCE:")


def test_name_question_uses_matching_first_party_conversation_evidence():
    response = AgentResponse(
        "r1", Intent.QUESTION, "UNVERIFIED",
        "I couldn't verify a reliable answer for that yet.",
        {"question_type": "personal_fact"},
    )

    result = TruthfulnessService().enforce(
        request("What is my name?"),
        response,
        empty_evidence(),
        0.4,
        conversation_history="user: My name is John.\nassistant: I will remember that.",
    )

    assert result.status == "ANSWERED"
    assert result.message == "You told me your name is John."
    assert result.data["verification"]["source"] == "conversation_history"
    assert result.data["truthfulness"]["evidence_count"] == 1
    assert result.data["evidence"]["conversation"] == [
        {
            "content": "My name is John.", "kind": "conversation",
            "fact": "name", "value": "John",
        },
    ]


def test_name_question_prefers_first_party_name_over_model_guess():
    response = AgentResponse(
        "r1", Intent.QUESTION, "ANSWERED", "Your name is John.",
        {"question_type": "personal_fact"},
    )

    result = TruthfulnessService().enforce(
        request("What is my name?"),
        response,
        empty_evidence(),
        0.95,
        conversation_history="user: My name is Jane.",
    )

    assert result.status == "ANSWERED"
    assert result.message == "You told me your name is Jane."


def test_name_question_uses_persisted_first_party_memory_across_conversations():
    response = AgentResponse(
        "r1", Intent.QUESTION, "ANSWERED", "I could not find your name.",
        {
            "question_type": "personal_fact",
            "memories": [{
                "kind": "long_term",
                "content": "My name is John.",
                "source": "memory",
                "provenance": {"role": "user"},
            }],
        },
    )

    result = TruthfulnessService().enforce(
        request("What is my name?"), response, empty_evidence(), 0.4,
    )

    assert result.status == "ANSWERED"
    assert result.message == "You told me your name is John."
    assert result.data["verification"]["source"] == "user_memory"


def test_follow_up_uses_explicit_example_language_preference():
    response = AgentResponse(
        "r1", Intent.QUESTION, "UNVERIFIED",
        "I couldn't verify a reliable answer for that yet.",
        {"question_type": "general_knowledge"},
    )

    result = TruthfulnessService().enforce(
        request("Which language should you use for examples?"),
        response,
        empty_evidence(),
        0.4,
        conversation_history="user: I prefer examples in Python.",
    )

    assert result.status == "ANSWERED"
    assert result.message == "You prefer examples in Python, so I'll use Python."
    assert result.data["verification"]["source"] == "conversation_history"


def test_general_knowledge_requires_a_review_and_does_not_need_repository_evidence():
    response = AgentResponse(
        "r1", Intent.QUESTION, "ANSWERED", "A database management system stores data.",
        {
            "question_type": "general_knowledge",
            "verification": {
                "source": "general_knowledge_review",
                "verification_passed": True,
            },
        },
    )

    result = TruthfulnessService().enforce(
        request("What is DBMS?"), response, empty_evidence(), 0.82,
        verification_passed=True,
    )

    assert result.status == "ANSWERED"
    assert result.data["truthfulness"]["truthfulness"] is True
    assert result.data["truthfulness"]["evidence_count"] == 0


def test_general_knowledge_review_cannot_bypass_personal_fact_gate():
    response = AgentResponse(
        "r1", Intent.QUESTION, "ANSWERED", "You earn $100,000.",
        {
            "question_type": "general_knowledge",
            "verification": {
                "source": "general_knowledge_review",
                "verification_passed": True,
            },
        },
    )

    result = TruthfulnessService().enforce(
        request("What is my salary?"), response, empty_evidence(), 0.99,
        verification_passed=True,
    )

    assert result.status == "INSUFFICIENT_EVIDENCE"


def test_unverified_general_answer_is_not_reported_as_missing_repository_evidence():
    response = AgentResponse(
        "r1", Intent.QUESTION, "ANSWERED", "Possibly inaccurate answer.",
        {"question_type": "general_knowledge"},
    )

    result = TruthfulnessService().enforce(
        request("What is DBMS?"), response, empty_evidence(), 0.3,
        verification_passed=False,
    )

    assert result.status == "UNVERIFIED"
    assert "INSUFFICIENT EVIDENCE" not in result.message
    assert result.data["verification"]["verification_passed"] is False
