from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ActionOutcome(StrEnum):
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    PARTIAL = "PARTIAL"


class ActionType(StrEnum):
    CONVERSATION = "conversation"
    CREATE_PROJECT = "create_project"
    ANALYZE_PROJECT = "analyze_project"
    CREATE_MEMORY = "create_memory"
    EXECUTE_COMMAND = "execute_command"
    CREATE_TASK = "create_task"
    APPROVAL = "approval"


@dataclass(frozen=True)
class ActionCommand:
    action: ActionType
    user_id: str
    payload: dict[str, Any] = field(default_factory=dict)
    project_id: str | None = None


@dataclass(frozen=True)
class ActionResult:
    outcome: ActionOutcome
    action: ActionType
    message: str
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
