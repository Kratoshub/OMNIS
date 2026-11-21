from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ToolContract:
    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    risk_classification: str = "read_only"
    destructive: bool = False


@dataclass(frozen=True)
class RegisteredTool:
    contract: ToolContract
    handler: Callable[[dict[str, Any]], dict[str, Any]]
