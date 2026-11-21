import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.coding.models import CodingActionKind, CodingActionState, CodingSessionState
from app.coding.services import CodingWorkflowError
from app.coding.verified import VerifiedCodingWorkflow, WorkflowPhase


def test_python_quality_gates_include_format_type_and_tests():
    commands = VerifiedCodingWorkflow._commands({
        "languages": ["Python"], "frameworks": [], "package_managers": [],
    })
    phases = [phase for phase, _ in commands]
    assert phases == [WorkflowPhase.FORMAT, WorkflowPhase.TYPE_CHECK, WorkflowPhase.TESTS]


def test_web_quality_gates_include_build():
    commands = VerifiedCodingWorkflow._commands({
        "languages": ["TypeScript"], "frameworks": ["Node.js"], "package_managers": ["npm"],
    })
    assert WorkflowPhase.BUILD in [phase for phase, _ in commands]
    npm_command = next(
        command[0]
        for _, command in commands
        if command[0] in {"npm", "npm.cmd"}
    )
    assert npm_command == ("npm.cmd" if os.name == "nt" else "npm")


def test_command_selection_falls_back_and_combines_python_and_web_gates():
    fallback = VerifiedCodingWorkflow._commands({"languages": [], "frameworks": []})
    assert fallback == [
        (WorkflowPhase.TESTS, ["python", "-m", "pytest", "-q"]),
    ]

    combined = VerifiedCodingWorkflow._commands({
        "languages": ["Python", "JavaScript", "TypeScript"],
        "frameworks": ["Node"],
    })
    assert [phase for phase, _ in combined] == [
        WorkflowPhase.FORMAT,
        WorkflowPhase.TYPE_CHECK,
        WorkflowPhase.TESTS,
        WorkflowPhase.FORMAT,
        WorkflowPhase.TYPE_CHECK,
        WorkflowPhase.BUILD,
        WorkflowPhase.TESTS,
    ]


def test_workflow_proxy_methods_delegate_to_coding_agent():
    coding = Mock()
    workflow = VerifiedCodingWorkflow(coding)

    assert workflow.create("project", "user", "goal") == coding.create.return_value
    assert workflow.context("session", "user") == coding.analyze.return_value
    assert workflow.plan("session", "user") == coding.plan.return_value
    assert workflow.submit("session", "user") == coding.submit.return_value
    coding.create.assert_called_once_with("project", "user", "goal")
    coding.analyze.assert_called_once_with("session", "user")
    coding.plan.assert_called_once_with("session", "user")
    coding.submit.assert_called_once_with("session", "user")


def test_quality_gates_require_approval_then_create_actions():
    coding = Mock()
    session = SimpleNamespace(state=CodingSessionState.PLANNED, analysis=None)
    coding.get.return_value = session
    workflow = VerifiedCodingWorkflow(coding)

    with pytest.raises(CodingWorkflowError, match="approve the coding plan"):
        workflow.quality_gates("session", "user")

    session.state = CodingSessionState.APPROVED
    session.analysis = {"languages": ["Python"], "frameworks": []}
    coding.propose_verification.side_effect = [
        SimpleNamespace(id="format-action"),
        SimpleNamespace(id="type-action"),
        SimpleNamespace(id="test-action"),
    ]
    gates = workflow.quality_gates("session", "user")

    assert [gate.phase for gate in gates] == [
        WorkflowPhase.FORMAT, WorkflowPhase.TYPE_CHECK, WorkflowPhase.TESTS,
    ]
    assert [gate.action_id for gate in gates] == [
        "format-action", "type-action", "test-action",
    ]
    assert [gate.command for gate in gates] == [
        ["ruff", "format", "."], ["mypy", "."], ["pytest", "-q"],
    ]


def test_verified_execution_success_records_repair_and_gate_snapshot():
    coding = Mock()
    coding.get.return_value = SimpleNamespace(project_id="project")
    coding.actions.return_value = [
        SimpleNamespace(
            id="action-1",
            kind=CodingActionKind.VERIFICATION,
            state=CodingActionState.APPROVED,
        ),
    ]
    repair = Mock()
    workflow = VerifiedCodingWorkflow(coding, repair)

    report = workflow.execute_verified("session", "user", max_retries=0)

    assert report.session_id == "session"
    assert report.status == "SUCCESS"
    assert report.phase is WorkflowPhase.COMPLETED
    assert report.gates == [{
        "action_id": "action-1", "kind": "VERIFICATION", "state": "APPROVED",
    }]
    assert report.failure is None
    assert not report.rolled_back
    repair.record.assert_called_once_with(
        "project", "user", "verified workflow completed",
        "No repair required", "SUCCESS", 1.0,
    )


def test_verified_execution_failure_records_suggestion_and_rolls_back():
    coding = Mock()
    coding.get.return_value = SimpleNamespace(project_id="project")
    coding.actions.return_value = []
    coding.execute.side_effect = RuntimeError("quality gate failed")
    repair = Mock()
    repair.suggest.return_value = [
        SimpleNamespace(description="install missing dependency", confidence=0.75),
    ]
    workflow = VerifiedCodingWorkflow(coding, repair)

    report = workflow.execute_verified("session", "user")

    assert report.status == "FAILED"
    assert report.phase is WorkflowPhase.FAILED
    assert report.failure == "quality gate failed"
    assert report.rolled_back
    coding.rollback.assert_called_once_with("session", "user")
    repair.record.assert_called_once_with(
        "project", "user", "quality gate failed",
        "install missing dependency", "FAILED", 0.75,
    )


def test_verified_execution_failure_uses_manual_fallback_and_reports_rollback_error():
    coding = Mock()
    coding.get.return_value = SimpleNamespace(project_id="project")
    coding.actions.return_value = []
    coding.execute.side_effect = ValueError("invalid verification command")
    coding.rollback.side_effect = RuntimeError("rollback unavailable")
    repair = Mock()
    repair.suggest.return_value = []
    workflow = VerifiedCodingWorkflow(coding, repair)

    report = workflow.execute_verified("session", "user")

    assert report.status == "FAILED"
    assert report.failure == "invalid verification command; rollback failed: rollback unavailable"
    assert not report.rolled_back
    repair.record.assert_called_once_with(
        "project", "user", "invalid verification command",
        "manual investigation", "FAILED", 0.2,
    )


def test_verified_execution_rejects_retry_counts_outside_supported_range():
    coding = Mock()
    workflow = VerifiedCodingWorkflow(coding)

    for retries in (-1, 4):
        with pytest.raises(ValueError, match="max_retries must be between 0 and 3"):
            workflow.execute_verified("session", "user", max_retries=retries)

    coding.get.assert_not_called()
