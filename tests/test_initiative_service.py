import pytest

from app.initiative_service import InitiativeService
from app.integration.models import Intent


@pytest.mark.parametrize(
    ("message", "expected_assumptions"),
    [
        (
            "Build me a portfolio",
            ("personal portfolio website", "About, Projects, and Contact sections"),
        ),
        (
            "Create a dashboard",
            ("responsive dashboard", "sample data"),
        ),
        (
            "Build a todo app",
            ("React frontend", "browser local storage", "delete operations"),
        ),
    ],
)
def test_common_build_requests_get_disclosed_assumptions(message, expected_assumptions):
    assessment = InitiativeService().assess(message, Intent.CODE_CHANGE)

    assert assessment.execution_ready is True
    assert assessment.confidence >= 0.7
    for expected in expected_assumptions:
        assert any(expected.casefold() in item.casefold() for item in assessment.assumptions)
    assert "Assumptions:" in assessment.disclosure
    assert "Confidence:" in assessment.disclosure
    assert "not calibrated against outcomes" in assessment.disclosure
    assert "workspace readiness and human approval" in assessment.as_dict()["readiness_scope"]
    assert "Action: Proceeding automatically." in assessment.disclosure


@pytest.mark.parametrize("message", ["Build it", "Generate a project", "Create something"])
def test_missing_core_goal_requires_clarification(message):
    assessment = InitiativeService().assess(message, Intent.CODE_CHANGE)

    assert assessment.execution_ready is False
    assert assessment.confidence == 0
    assert assessment.blockers
    assert "Clarification needed:" in assessment.disclosure


def test_non_initiative_intents_do_not_receive_build_assumptions():
    assessment = InitiativeService().assess("What is a portfolio?", Intent.QUESTION)

    assert assessment.execution_ready is True
    assert assessment.assumptions == ()
