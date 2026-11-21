from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

MEMORY_TYPES = frozenset({"long_term", "short_term", "conversation", "project"})
MEMORY_SCOPES = frozenset({"user", "conversation", "project"})


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Memory:
    id: str
    content: str
    type: str
    source: str
    timestamp: datetime
    confidence: float
    importance: float
    scope: str
    provenance: dict[str, Any]
    user_id: str
    project_id: str | None = None
    conversation_id: str | None = None

