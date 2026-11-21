from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any


class CodingSessionState(StrEnum):
    DRAFT = "DRAFT"
    ANALYZING = "ANALYZING"
    PLANNED = "PLANNED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    GENERATING = "GENERATING"
    VERIFYING = "VERIFYING"
    FAILED = "FAILED"
    COMPLETED = "COMPLETED"
    REJECTED = "REJECTED"


class CodingActionKind(StrEnum):
    ANALYSIS = "ANALYSIS"
    PLAN = "PLAN"
    FILE_CHANGE = "FILE_CHANGE"
    VERIFICATION = "VERIFICATION"
    SUMMARY = "SUMMARY"


class CodingActionState(StrEnum):
    PROPOSED = "PROPOSED"
    APPROVED = "APPROVED"
    EXECUTED = "EXECUTED"
    FAILED = "FAILED"
    REJECTED = "REJECTED"


@dataclass(frozen=True)
class CodingSession:
    id: str
    project_id: str
    user_id: str
    goal: str
    state: CodingSessionState
    plan_id: str | None
    analysis: dict[str, Any] | None
    summary: str | None
    failure_reason: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class CodingAction:
    id: str
    session_id: str
    project_id: str
    user_id: str
    kind: CodingActionKind
    state: CodingActionState
    description: str
    changeset_id: str | None
    terminal_execution_id: str | None
    result: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime
