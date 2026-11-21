from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class PlanState(StrEnum):
    DRAFT = "DRAFT"
    PLANNED = "PLANNED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    EXPIRED = "EXPIRED"
    APPROVED = "APPROVED"
    RUNNING = "RUNNING"
    FAILED = "FAILED"
    REPLANNING = "REPLANNING"
    COMPLETED = "COMPLETED"


class StepState(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


@dataclass(frozen=True)
class PlanStep:
    id: str
    plan_id: str
    sequence: int
    title: str
    description: str
    action_type: str
    action_payload: dict[str, Any]
    dependencies: list[str]
    requires_approval: bool
    state: StepState = StepState.PENDING
    result: dict[str, Any] | None = None
    error: str | None = None


@dataclass(frozen=True)
class Plan:
    id: str
    project_id: str
    user_id: str
    goal: str
    state: PlanState
    summary: str | None
    created_at: datetime
    updated_at: datetime
    steps: list[PlanStep]
    checkpoint_step_id: str | None = None
    failure_reason: str | None = None


def utc_now() -> datetime:
    return datetime.now(UTC)
