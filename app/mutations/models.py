from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum


class ApprovalState(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    EXECUTED = "EXECUTED"
    ROLLED_BACK = "ROLLED_BACK"


@dataclass(frozen=True)
class ChangeSet:
    id: str
    project_id: str
    user_id: str
    operation: str
    path: str
    risk_classification: str
    old_content: str | None
    new_content: str | None
    diff: str
    baseline_hash: str | None
    approval_state: ApprovalState
    created_at: datetime
    approved_at: datetime | None = None
    executed_at: datetime | None = None


def utc_now() -> datetime:
    return datetime.now(UTC)
