import logging
import os
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.coding.models import CodingSession, CodingSessionState
from app.coding.services import CodingAgent, CodingWorkflowError

logger = logging.getLogger(__name__)


class WorkflowPhase(StrEnum):
    REQUEST = "REQUEST"
    CONTEXT = "CONTEXT"
    PLAN = "PLAN"
    PATCH = "PATCH"
    PREVIEW = "PREVIEW"
    APPROVAL = "APPROVAL"
    APPLY = "APPLY"
    FORMAT = "FORMAT"
    TYPE_CHECK = "TYPE_CHECK"
    BUILD = "BUILD"
    TESTS = "TESTS"
    VERIFICATION = "VERIFICATION"
    FAILED = "FAILED"
    COMPLETED = "COMPLETED"


@dataclass(frozen=True)
class QualityGate:
    phase: WorkflowPhase
    command: list[str]
    action_id: str


@dataclass(frozen=True)
class VerificationReport:
    session_id: str
    status: str
    phase: WorkflowPhase
    gates: list[dict[str, Any]]
    failure: str | None = None
    rolled_back: bool = False


class VerifiedCodingWorkflow:
    """Coordinates approved changes and mandatory quality gates."""

    def __init__(self, coding: CodingAgent, repair=None):
        self._coding = coding
        self._repair = repair

    def create(self, project_id: str, user_id: str, goal: str) -> CodingSession:
        return self._coding.create(project_id, user_id, goal)

    def context(self, session_id: str, user_id: str) -> CodingSession:
        return self._coding.analyze(session_id, user_id)

    def plan(self, session_id: str, user_id: str) -> CodingSession:
        return self._coding.plan(session_id, user_id)

    def submit(self, session_id: str, user_id: str) -> CodingSession:
        return self._coding.submit(session_id, user_id)

    def quality_gates(self, session_id: str, user_id: str) -> list[QualityGate]:
        session = self._coding.get(session_id, user_id)
        if session.state != CodingSessionState.APPROVED:
            raise CodingWorkflowError("approve the coding plan before creating quality gates")
        analysis = session.analysis or {}
        commands = self._commands(analysis)
        gates: list[QualityGate] = []
        for phase, command in commands:
            action = self._coding.propose_verification(session_id, user_id, command)
            gates.append(QualityGate(phase, command, action.id))
        return gates

    def execute_verified(self, session_id: str, user_id: str,
                         max_retries: int = 3) -> VerificationReport:
        if not 0 <= max_retries <= 3:
            raise ValueError("max_retries must be between 0 and 3")
        session = self._coding.get(session_id, user_id)
        gates = self._coding.actions(session_id, user_id)
        gate_data = [
            {"action_id": item.id, "kind": item.kind.value, "state": item.state.value}
            for item in gates
        ]
        try:
            self._coding.execute(session_id, user_id)
        except Exception as exc:  # noqa: BLE001 - execution failures must become workflow results
            if self._repair is not None:
                suggestions = self._repair.suggest(str(exc))
                self._repair.record(
                    session.project_id, user_id, str(exc),
                    suggestions[0].description if suggestions else "manual investigation",
                    "FAILED", suggestions[0].confidence if suggestions else 0.2,
                )
            rolled_back = False
            rollback_error = None
            try:
                self._coding.rollback(session_id, user_id)
                rolled_back = True
            except Exception as rollback_exc:
                logger.exception("Rollback failed for coding session %s", session_id)
                rollback_error = str(rollback_exc)
            return VerificationReport(
                session_id, "FAILED", WorkflowPhase.FAILED, gate_data,
                (
                    f"{exc}; rollback failed: {rollback_error}"
                    if rollback_error else str(exc)
                ),
                rolled_back,
            )
        if self._repair is not None:
            self._repair.record(
                session.project_id, user_id, "verified workflow completed",
                "No repair required", "SUCCESS", 1.0,
            )
        return VerificationReport(
            session_id, "SUCCESS", WorkflowPhase.COMPLETED, gate_data,
        )

    @staticmethod
    def _commands(analysis: dict[str, Any]) -> list[tuple[WorkflowPhase, list[str]]]:
        languages = {str(item).lower() for item in analysis.get("languages", [])}
        frameworks = {str(item).lower() for item in analysis.get("frameworks", [])}
        commands: list[tuple[WorkflowPhase, list[str]]] = []
        if "python" in languages:
            commands.extend([
                (WorkflowPhase.FORMAT, ["ruff", "format", "."]),
                (WorkflowPhase.TYPE_CHECK, ["mypy", "."]),
                (WorkflowPhase.TESTS, ["pytest", "-q"]),
            ])
        if {"javascript", "typescript"} & languages or "node" in frameworks:
            manager = "npm.cmd" if os.name == "nt" else "npm"
            commands.extend([
                (WorkflowPhase.FORMAT, [manager, "run", "format"]),
                (WorkflowPhase.TYPE_CHECK, [manager, "run", "typecheck"]),
                (WorkflowPhase.BUILD, [manager, "run", "build"]),
                (WorkflowPhase.TESTS, [manager, "test", "--", "--run"]),
            ])
        if not commands:
            commands.append((WorkflowPhase.TESTS, ["python", "-m", "pytest", "-q"]))
        return commands
