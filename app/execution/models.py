from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any


class RunState(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    FAILED = "FAILED"
    REPLANNING = "REPLANNING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class ExecutionRun:
    id: str
    plan_id: str
    project_id: str
    user_id: str
    state: RunState
    attempt: int
    max_attempts: int
    summary: str | None
    failure_reason: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None


@dataclass(frozen=True)
class ExecutionAuditEvent:
    id: str
    run_id: str
    plan_id: str
    user_id: str
    event_type: str
    step_id: str | None
    details: dict[str, Any]
    created_at: datetime
