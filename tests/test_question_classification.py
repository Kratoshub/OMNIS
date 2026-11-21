import pytest

from app.intelligence.question_classification import (
    QuestionClassifier,
    QuestionType,
)


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("What is DBMS?", QuestionType.GENERAL_KNOWLEDGE),
        ("Teach me Python", QuestionType.GENERAL_KNOWLEDGE),
        ("Explain React", QuestionType.GENERAL_KNOWLEDGE),
        ("How does DNS work?", QuestionType.GENERAL_KNOWLEDGE),
        ("What calls VerificationService?", QuestionType.REPOSITORY_INTELLIGENCE),
        ("What depends on MemoryService?", QuestionType.REPOSITORY_INTELLIGENCE),
        ("What breaks if AuthService changes?", QuestionType.REPOSITORY_INTELLIGENCE),
        ("Who created you?", QuestionType.IDENTITY),
        ("What is OMNIS?", QuestionType.IDENTITY),
        ("What is my goal?", QuestionType.MISSION),
        ("What mission am I working on?", QuestionType.MISSION),
        ("What happened in AI today?", QuestionType.WORLD_AWARENESS),
        ("What is my salary?", QuestionType.PERSONAL_FACT),
        ("Who am I?", QuestionType.PERSONAL_FACT),
    ],
)
def test_question_classifier_routes_question_types(question, expected):
    assert QuestionClassifier().classify(question) == expected
