from collections.abc import Callable
from typing import Any

from app.tools.contracts import RegisteredTool, ToolContract


class ToolRegistry:
    def __init__(self, *, read_only_only: bool = True) -> None:
        self._tools: dict[str, RegisteredTool] = {}
        self._read_only_only = read_only_only

    def register(self, contract: ToolContract, handler: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
        if contract.name in self._tools:
            raise ValueError(f"tool already registered: {contract.name}")
        if self._read_only_only and (contract.destructive or contract.risk_classification != "read_only"):
            raise ValueError("Phase 3 only permits non-destructive read-only tools")
        self._tools[contract.name] = RegisteredTool(contract, handler)

    def get(self, name: str) -> RegisteredTool:
        try:
            return self._tools[name]
        except KeyError as exc:
            raise KeyError(f"unknown tool: {name}") from exc

    def list(self) -> list[ToolContract]:
        return [tool.contract for tool in self._tools.values()]
