from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class JobState(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class DurableJob:
    id: str
    kind: str
    payload: dict
    state: JobState
    attempts: int
    max_attempts: int
    user_id: str | None
    error: str | None
    created_at: datetime
    updated_at: datetime
