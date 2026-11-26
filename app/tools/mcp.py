"""Safe Model Context Protocol (MCP) adapter and permissioned tool bridge.

Every MCP server and tool is subject to OMNIS's safety invariants:
  * Per-server revocable permissions (disabled servers cannot be called).
  * Risk tiering: ``read_only`` tools execute through the audited tool service, whereas
    ``low_risk`` and ``high_risk`` tools never execute directly — they produce an
    ``AWAITING_APPROVAL`` proposal until the user explicitly approves.
"""
from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.tools.contracts import ToolContract
from app.tools.registry import ToolRegistry

VALID_RISK_TIERS = ("read_only", "low_risk", "high_risk")


@dataclass(frozen=True)
class MCPToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any] = field(default_factory=lambda: {"type": "object"})
    risk_tier: str = "read_only"

    def __post_init__(self) -> None:
        if self.risk_tier not in VALID_RISK_TIERS:
            raise ValueError(f"unsupported MCP risk tier: {self.risk_tier}")


@dataclass
class MCPServerConfig:
    id: str
    name: str
    transport: str  # "in_process" | "http" | "stdio"
    endpoint: str
    tools: list[MCPToolSpec] = field(default_factory=list)
    enabled: bool = True
    created_at: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"),
    )


class MCPBridgeService:
    """Manages MCP servers, revocable permissions, and approval-gated tool calls."""

    def __init__(self, tool_registry: ToolRegistry | None = None) -> None:
        self._servers: dict[str, MCPServerConfig] = {}
        self._handlers: dict[tuple[str, str], Callable[[dict[str, Any]], dict[str, Any]]] = {}
        self._pending_proposals: dict[str, dict[str, Any]] = {}
        self._tool_registry = tool_registry

    def register_server(
        self,
        config: MCPServerConfig,
        handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] | None = None,
    ) -> MCPServerConfig:
        if not re.fullmatch(r"[a-zA-Z0-9._-]+", config.id):
            raise ValueError("MCP server id must be alphanumeric/slug")
        self._servers[config.id] = config
        for tool in config.tools:
            handler = (handlers or {}).get(tool.name)
            if handler is not None:
                self._handlers[(config.id, tool.name)] = handler
            if (
                self._tool_registry is not None
                and tool.risk_tier == "read_only"
                and handler is not None
            ):
                qualified = f"mcp.{config.id}.{tool.name}"
                existing = {c.name for c in self._tool_registry.list()}
                if qualified not in existing:
                    self._tool_registry.register(
                        ToolContract(
                            name=qualified,
                            description=f"[MCP:{config.name}] {tool.description}",
                            input_schema=tool.input_schema,
                            output_schema={"type": "object"},
                            risk_classification="read_only",
                            destructive=False,
                        ),
                        self._make_guarded_handler(config.id, tool.name),
                    )
        return config

    def _make_guarded_handler(
        self, server_id: str, tool_name: str,
    ) -> Callable[[dict[str, Any]], dict[str, Any]]:
        def _invoke(arguments: dict[str, Any]) -> dict[str, Any]:
            return self.call_tool(server_id, tool_name, arguments)

        return _invoke

    def list_servers(self) -> list[dict[str, Any]]:
        return [
            {
                "id": server.id,
                "name": server.name,
                "transport": server.transport,
                "endpoint": server.endpoint,
                "enabled": server.enabled,
                "created_at": server.created_at,
                "tools": [asdict(tool) for tool in server.tools],
            }
            for server in self._servers.values()
        ]

    def set_enabled(self, server_id: str, enabled: bool) -> dict[str, Any]:
        if server_id not in self._servers:
            raise KeyError(f"unknown MCP server: {server_id}")
        self._servers[server_id].enabled = bool(enabled)
        return next(item for item in self.list_servers() if item["id"] == server_id)

    def call_tool(
        self,
        server_id: str,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        approved_proposal_id: str | None = None,
    ) -> dict[str, Any]:
        if server_id not in self._servers:
            raise KeyError(f"unknown MCP server: {server_id}")
        server = self._servers[server_id]
        if not server.enabled:
            raise PermissionError(f"MCP server '{server.name}' permission is currently revoked")
        spec = next((t for t in server.tools if t.name == tool_name), None)
        if spec is None:
            raise KeyError(f"unknown tool '{tool_name}' on MCP server '{server_id}'")

        if spec.risk_tier != "read_only":
            if not approved_proposal_id:
                proposal_id = f"mcp-prop-{uuid.uuid4().hex[:10]}"
                proposal = {
                    "proposal_id": proposal_id,
                    "status": "AWAITING_APPROVAL",
                    "server_id": server_id,
                    "tool_name": tool_name,
                    "risk_tier": spec.risk_tier,
                    "arguments": arguments,
                }
                self._pending_proposals[proposal_id] = proposal
                return proposal
            proposal = self._pending_proposals.get(approved_proposal_id)
            if not proposal or proposal.get("status") != "APPROVED":
                raise PermissionError("MCP tool execution requires an APPROVED proposal")

        handler = self._handlers.get((server_id, tool_name))
        if handler is None:
            raise RuntimeError(f"no handler bound for {server_id}.{tool_name}")
        return handler(arguments)

    def approve_proposal(self, proposal_id: str) -> dict[str, Any]:
        if proposal_id not in self._pending_proposals:
            raise KeyError(f"unknown MCP proposal: {proposal_id}")
        self._pending_proposals[proposal_id]["status"] = "APPROVED"
        return dict(self._pending_proposals[proposal_id])
