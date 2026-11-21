from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any


class Intent(StrEnum):
    QUESTION = "QUESTION"
    PROJECT_ACTION = "PROJECT_ACTION"
    MEMORY_ACTION = "MEMORY_ACTION"
    EXECUTION_ACTION = "EXECUTION_ACTION"
    TASK_ACTION = "TASK_ACTION"
    APPROVAL_ACTION = "APPROVAL_ACTION"
    ANALYZE_PROJECT = "ANALYZE_PROJECT"
    CREATE_PLAN = "CREATE_PLAN"
    CODE_CHANGE = "CODE_CHANGE"
    EXECUTE_COMMAND = "EXECUTE_COMMAND"
    CONTINUE_WORK = "CONTINUE_WORK"
    TOOL_REQUEST = "TOOL_REQUEST"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class AgentRequest:
    id: str
    user_id: str
    message: str
    project_id: str | None
    intent: Intent
    status: str
    response: dict[str, Any] | None
    runtime_id: str | None
    created_at: datetime


@dataclass(frozen=True)
class AgentContext:
    memories: list[dict[str, Any]]
    project: dict[str, Any] | None
    selected_tools: list[str]
    retrieval: dict[str, Any] | None = None
    sources: list[dict[str, Any]] | None = None
    attachments: list[dict[str, str]] | None = None


@dataclass(frozen=True)
class AgentResponse:
    request_id: str
    intent: Intent
    status: str
    message: str
    data: dict[str, Any]
