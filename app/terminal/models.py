from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class ExecutionState(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


@dataclass(frozen=True)
class TerminalExecution:
    id: str
    project_id: str
    user_id: str
    command: list[str]
    working_directory: str
    risk_score: int
    risk_classification: str
    timeout_seconds: int
    approval_required: bool
    state: ExecutionState
    preview: str
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    created_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
