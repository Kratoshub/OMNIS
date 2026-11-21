from dataclasses import dataclass
from datetime import UTC, datetime


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Mission:
    id: str
    user_id: str
    title: str
    purpose: str
    status: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class Goal:
    id: str
    mission_id: str
    user_id: str
    title: str
    description: str
    status: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class Milestone:
    id: str
    goal_id: str
    mission_id: str
    user_id: str
    title: str
    status: str
    created_at: datetime
    updated_at: datetime
