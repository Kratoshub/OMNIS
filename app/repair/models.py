from dataclasses import dataclass
from enum import StrEnum


class ErrorCategory(StrEnum):
    DEPENDENCY = "dependency"
    IMPORT = "import"
    SYNTAX = "syntax"
    CONFIGURATION = "configuration"
    TYPE_CHECK = "type_check"
    LINT = "lint"
    TEST = "test"
    BUILD = "build"
    TIMEOUT = "timeout"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class RepairSuggestion:
    category: ErrorCategory
    description: str
    command: list[str] | None
    confidence: float
    evidence: list[str]


@dataclass(frozen=True)
class RepairRecord:
    id: str
    project_id: str
    user_id: str
    execution_id: str | None
    error: str
    category: ErrorCategory
    repair: str
    outcome: str
    confidence: float
    created_at: str
