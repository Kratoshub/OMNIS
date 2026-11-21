from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, object]
    risk_level: str = "read"
    destructive: bool = False


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, ToolDefinition] = {}
        self._handlers: dict[str, Callable[..., object]] = {}

    def register(self, definition: ToolDefinition, handler: Callable[..., object] | None = None) -> None:
        if definition.name in self._tools:
            raise ValueError(f"tool already registered: {definition.name}")
        self._tools[definition.name] = definition
        if handler is not None:
            self._handlers[definition.name] = handler

    def list(self) -> list[ToolDefinition]:
        return list(self._tools.values())

    def get(self, name: str) -> ToolDefinition:
        try:
            return self._tools[name]
        except KeyError as exc:
            raise KeyError(f"unknown tool: {name}") from exc

    def execute(self, tool_name: str, **kwargs: object) -> object:
        definition = self.get(tool_name)
        if tool_name not in self._handlers:
            raise RuntimeError(f"tool has no executor: {definition.name}")
        return self._handlers[tool_name](**kwargs)

