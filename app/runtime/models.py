from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any


class RuntimeState(StrEnum):
    CREATED = "CREATED"
    ANALYZING = "ANALYZING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    EXPIRED = "EXPIRED"
    RUNNING = "RUNNING"
    VERIFYING = "VERIFYING"
    REPAIR_REQUIRED = "REPAIR_REQUIRED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    STOPPED = "STOPPED"


@dataclass(frozen=True)
class RuntimeSession:
    id: str
    project_id: str
    user_id: str
    goal: str
    state: RuntimeState
    coding_session_id: str | None
    context: dict[str, Any] | None
    summary: str | None
    failure_reason: str | None
    repair_attempts: int
    max_repair_attempts: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class RuntimeEvent:
    id: str
    runtime_id: str
    user_id: str
    event_type: str
    details: dict[str, Any]
    created_at: datetime
