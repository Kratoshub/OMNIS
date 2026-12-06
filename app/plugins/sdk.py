"""OMNIS Plugin SDK: 10-Point Spec, Evidence-First Envelope, Permission Scopes & Approval Gate."""
from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.tools.mcp import MCPBridgeService, MCPServerConfig, MCPToolSpec

VALID_PLUGIN_RISK_TIERS = ("read_only", "workspace_safe", "high_risk")


@dataclass(frozen=True)
class PluginCapability:
    name: str
    description: str
    risk_tier: str = "read_only"
    required_scope: str = "fs:read"
    input_schema: dict[str, Any] = field(default_factory=lambda: {"type": "object"})
    output_schema: dict[str, Any] = field(default_factory=lambda: {"type": "object"})

    def __post_init__(self) -> None:
        if self.risk_tier not in VALID_PLUGIN_RISK_TIERS:
            raise ValueError(f"Unsupported plugin risk tier: {self.risk_tier}")


@dataclass(frozen=True)
class PluginTenPointSpec:
    """Enforces all 10 architectural specification fields for every OMNIS plugin."""

    id: str
    version: str
    organ_role: str  # "Eyes" | "Hands" | "Eyes + Hands" | "Eyes + Visual Proof" | "Senses + Hands"
    # 1. Plugin Name
    plugin_name: str
    # 2. Purpose
    purpose: str
    # 3. Capabilities
    capabilities: list[PluginCapability]
    # 4. Required Permissions
    required_permissions: list[str]
    # 5. API Specification
    api_specification: dict[str, Any]
    # 6. Installation Instructions
    installation_instructions: list[str]
    # 7. Example Usage
    example_usage: dict[str, Any]
    # 8. Safety Considerations
    safety_considerations: list[str]
    # 9. Verification Strategy
    verification_strategy: str
    # 10. OMNIS Integration Points
    omnis_integration_points: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "version": self.version,
            "organ_role": self.organ_role,
            "plugin_name": self.plugin_name,
            "purpose": self.purpose,
            "capabilities": [asdict(c) for c in self.capabilities],
            "required_permissions": list(self.required_permissions),
            "api_specification": dict(self.api_specification),
            "installation_instructions": list(self.installation_instructions),
            "example_usage": dict(self.example_usage),
            "safety_considerations": list(self.safety_considerations),
            "verification_strategy": self.verification_strategy,
            "omnis_integration_points": list(self.omnis_integration_points),
        }


@dataclass
class PluginExecutionEnvelope:
    """Strict Observable + Verifiable execution contract. Never assumes success without evidence."""

    plugin_id: str
    action_name: str
    status: str  # "SUCCESS" | "FAILED" | "AWAITING_APPROVAL" | "UNAVAILABLE"
    risk_tier: str
    logs: list[str]
    outputs: dict[str, Any]
    evidence: dict[str, Any]
    diagnostics: list[str] = field(default_factory=list)
    rollback: dict[str, Any] | None = None
    latency_ms: float = 0.0
    id: str = field(default_factory=lambda: f"pexec-{uuid.uuid4().hex[:10]}")

    def validate(self) -> None:
        if not self.logs:
            raise ValueError(f"Plugin '{self.plugin_id}.{self.action_name}' returned empty logs (violates Observable principle).")
        if self.status == "SUCCESS" and not self.evidence:
            raise ValueError(f"Plugin '{self.plugin_id}.{self.action_name}' claimed SUCCESS without verification evidence.")

    def to_dict(self, *, user_id: str = "desktop-user", workflow_id: str | None = None) -> dict[str, Any]:
        self.validate()
        return {
            "id": self.id,
            "user_id": user_id,
            "workflow_id": workflow_id,
            "plugin_id": self.plugin_id,
            "action_name": self.action_name,
            "status": self.status,
            "risk_tier": self.risk_tier,
            "latency_ms": round(self.latency_ms, 2),
            "logs": list(self.logs),
            "outputs": dict(self.outputs),
            "evidence": dict(self.evidence),
            "diagnostics": list(self.diagnostics),
            "rollback": dict(self.rollback) if self.rollback else None,
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }


class OmnisPlugin:
    """Base executable OMNIS OS Plugin."""

    def __init__(
        self,
        spec: PluginTenPointSpec,
        handlers: dict[str, Callable[[dict[str, Any]], PluginExecutionEnvelope]],
        health_fn: Callable[[], dict[str, Any]],
    ) -> None:
        self.spec = spec
        self._handlers = handlers
        self._health_fn = health_fn

    def health_check(self) -> dict[str, Any]:
        try:
            res = self._health_fn()
            return {
                "healthy": bool(res.get("healthy", True)),
                "mode": str(res.get("mode", "live")),
                "detail": str(res.get("detail", "Ready")),
                "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "healthy": False,
                "mode": "unavailable",
                "detail": str(exc),
                "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
            }

    def execute_action(self, action_name: str, arguments: dict[str, Any]) -> PluginExecutionEnvelope:
        if action_name not in self._handlers:
            raise KeyError(f"Plugin '{self.spec.id}' has no action '{action_name}'")
        return self._handlers[action_name](arguments)


class OmnisPluginRegistry:
    """Central runtime registry enforcing permissions, approval gates, evidence logging & MCP bridging."""

    def __init__(
        self,
        *,
        database: Any,
        mcp_bridge: MCPBridgeService | None = None,
        notifications: Any = None,
        event_bus: Any = None,
    ) -> None:
        self._database = database
        self._mcp = mcp_bridge
        self._notifications = notifications
        self._events = event_bus
        self._plugins: dict[str, OmnisPlugin] = {}

    def _publish(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._events is not None and hasattr(self._events, "publish"):
            try:
                self._events.publish(event_type, payload)
            except Exception:  # noqa: BLE001, S110
                pass

    def register(self, plugin: OmnisPlugin) -> None:
        pid = plugin.spec.id
        self._plugins[pid] = plugin
        self._database.upsert_plugin_record(
            plugin_id=pid,
            name=plugin.spec.plugin_name,
            version=plugin.spec.version,
            organ_role=plugin.spec.organ_role,
            enabled=True,
            granted_permissions=list(plugin.spec.required_permissions),
            spec=plugin.spec.to_dict(),
        )
        # Bridge read_only actions into MCPBridgeService & ToolRegistry automatically
        if self._mcp is not None:
            mcp_tools = [
                MCPToolSpec(
                    name=cap.name,
                    description=cap.description,
                    input_schema=cap.input_schema,
                    risk_tier="read_only" if cap.risk_tier == "read_only" else "high_risk",
                )
                for cap in plugin.spec.capabilities
            ]
            mcp_handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {}
            for cap in plugin.spec.capabilities:
                def _make_h(action_n: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
                    return lambda args: self.invoke(
                        "desktop-user", pid, action_n, args,
                    )
                mcp_handlers[cap.name] = _make_h(cap.name)
            try:
                self._mcp.register_server(
                    MCPServerConfig(
                        id=f"plugin.{pid}",
                        name=plugin.spec.plugin_name,
                        transport="in_process",
                        endpoint=f"omnis://plugins/{pid}",
                        tools=mcp_tools,
                        enabled=True,
                    ),
                    handlers=mcp_handlers,
                )
            except Exception:  # noqa: BLE001, S110
                pass

    def list_plugins(self, *, include_health: bool = True) -> list[dict[str, Any]]:
        persisted = {r["id"]: r for r in self._database.list_plugin_records()}
        items: list[dict[str, Any]] = []
        for pid, plugin in self._plugins.items():
            rec = persisted.get(pid) or {}
            enabled = bool(rec.get("enabled", True))
            perms = rec.get("granted_permissions", list(plugin.spec.required_permissions))
            health = plugin.health_check() if include_health else {"healthy": True, "mode": "live", "detail": "Cached"}
            items.append({
                "id": pid,
                "name": plugin.spec.plugin_name,
                "version": plugin.spec.version,
                "organ_role": plugin.spec.organ_role,
                "enabled": enabled,
                "granted_permissions": perms,
                "health": health,
                "spec": plugin.spec.to_dict(),
            })
        return items

    def get_plugin(self, plugin_id: str) -> dict[str, Any]:
        if plugin_id not in self._plugins:
            raise LookupError(f"Unknown plugin: {plugin_id}")
        plugin = self._plugins[plugin_id]
        rec = self._database.get_plugin_record(plugin_id) or {}
        return {
            "id": plugin_id,
            "name": plugin.spec.plugin_name,
            "version": plugin.spec.version,
            "organ_role": plugin.spec.organ_role,
            "enabled": bool(rec.get("enabled", True)),
            "granted_permissions": rec.get("granted_permissions", list(plugin.spec.required_permissions)),
            "health": plugin.health_check(),
            "spec": plugin.spec.to_dict(),
        }

    def configure_plugin(
        self,
        plugin_id: str,
        *,
        enabled: bool | None = None,
        granted_permissions: list[str] | None = None,
    ) -> dict[str, Any]:
        if plugin_id not in self._plugins:
            raise LookupError(f"Unknown plugin: {plugin_id}")
        self._database.set_plugin_enabled_and_permissions(
            plugin_id, enabled=enabled, granted_permissions=granted_permissions,
        )
        if self._mcp is not None and enabled is not None:
            try:
                self._mcp.set_enabled(f"plugin.{plugin_id}", enabled)
            except Exception:  # noqa: BLE001, S110
                pass
        updated = self.get_plugin(plugin_id)
        self._publish("plugin.updated", {"plugin": updated})
        return updated

    def invoke(
        self,
        user_id: str,
        plugin_id: str,
        action_name: str,
        arguments: dict[str, Any] | None = None,
        *,
        workflow_id: str | None = None,
        approved_proposal_id: str | None = None,
    ) -> dict[str, Any]:
        if plugin_id not in self._plugins:
            raise LookupError(f"Unknown plugin: {plugin_id}")
        plugin = self._plugins[plugin_id]
        rec = self._database.get_plugin_record(plugin_id) or {"enabled": True, "granted_permissions": list(plugin.spec.required_permissions)}
        if not rec.get("enabled", True):
            raise PermissionError(f"Plugin '{plugin.spec.plugin_name}' is currently disabled.")

        cap = next((c for c in plugin.spec.capabilities if c.name == action_name), None)
        if cap is None:
            raise LookupError(f"Plugin '{plugin_id}' has no capability '{action_name}'.")

        granted = set(rec.get("granted_permissions") or [])
        if cap.required_scope and cap.required_scope not in granted:
            raise PermissionError(
                f"Plugin '{plugin_id}' lacks required permission scope '{cap.required_scope}' for '{action_name}'."
            )

        args = dict(arguments or {})

        # Principle 4 (Safe): High-risk actions NEVER execute without explicit human approval
        if cap.risk_tier == "high_risk":
            if not approved_proposal_id:
                prop_id = f"pprop-{uuid.uuid4().hex[:10]}"
                title = f"[{plugin.spec.plugin_name}] {action_name}"
                proposal = self._database.create_plugin_pending_approval(
                    proposal_id=prop_id,
                    user_id=user_id,
                    plugin_id=plugin_id,
                    action_name=action_name,
                    title=title,
                    arguments=args,
                )
                env = PluginExecutionEnvelope(
                    plugin_id=plugin_id,
                    action_name=action_name,
                    status="AWAITING_APPROVAL",
                    risk_tier="high_risk",
                    logs=[f"High-risk action '{plugin_id}.{action_name}' gated cleanly at proposal {prop_id}."],
                    outputs={"proposal": proposal},
                    evidence={"approval_gate": "enforced", "proposal_id": prop_id},
                    diagnostics=[],
                )
                logged = self._database.insert_plugin_execution_log(
                    env.to_dict(user_id=user_id, workflow_id=workflow_id),
                )
                if self._notifications is not None:
                    self._notifications.notify(
                        user_id,
                        category="approvals",
                        severity="warning",
                        title=f"Plugin approval required: {plugin.spec.plugin_name} · {action_name}",
                        message=f"Destructive/external capability '{action_name}' requires your explicit approval.",
                        related_url="/tools",
                        related_label="Review in Plugin Hub",
                        related_id=prop_id,
                    )
                self._publish("approval.changed", {"user_id": user_id, "added": prop_id, "kind": "plugin_action"})
                return logged

            prop = self._database.get_plugin_pending_approval(approved_proposal_id, user_id)
            if not prop or prop["state"] != "APPROVED":
                raise PermissionError(f"Invalid or unapproved plugin proposal: {approved_proposal_id}")
            if prop.get("plugin_id") != plugin_id or prop.get("action_name") != action_name:
                raise PermissionError("Plugin proposal target mismatch.")
            args = dict(prop.get("arguments") or {})
            self._database.update_plugin_pending_approval(approved_proposal_id, user_id, "EXECUTED")

        started = time.perf_counter()
        try:
            envelope = plugin.execute_action(action_name, args)
        except Exception as exc:  # noqa: BLE001
            envelope = PluginExecutionEnvelope(
                plugin_id=plugin_id,
                action_name=action_name,
                status="FAILED",
                risk_tier=cap.risk_tier,
                logs=[f"Exception during {plugin_id}.{action_name}: {exc}"],
                outputs={},
                evidence={"exception_type": type(exc).__name__},
                diagnostics=[str(exc)],
            )
        envelope.latency_ms = (time.perf_counter() - started) * 1000.0
        saved = self._database.insert_plugin_execution_log(
            envelope.to_dict(user_id=user_id, workflow_id=workflow_id),
        )
        self._publish("plugin.executed", {"user_id": user_id, "execution": saved})
        return saved

    def approve_and_execute_proposal(self, user_id: str, proposal_id: str) -> dict[str, Any]:
        prop = self._database.get_plugin_pending_approval(proposal_id, user_id)
        if prop is None:
            raise LookupError(f"Unknown plugin proposal: {proposal_id}")
        if prop["state"] == "EXECUTED" and prop.get("result"):
            return prop["result"]
        self._database.update_plugin_pending_approval(proposal_id, user_id, "APPROVED")
        result = self.invoke(
            user_id,
            prop["plugin_id"],
            prop["action_name"],
            prop["arguments"],
            approved_proposal_id=proposal_id,
        )
        self._database.update_plugin_pending_approval(proposal_id, user_id, "EXECUTED", result=result)
        return result

    def reject_proposal(self, user_id: str, proposal_id: str) -> dict[str, Any]:
        prop = self._database.get_plugin_pending_approval(proposal_id, user_id)
        if prop is None:
            raise LookupError(f"Unknown plugin proposal: {proposal_id}")
        updated = self._database.update_plugin_pending_approval(proposal_id, user_id, "REJECTED")
        return updated or prop

    def list_executions(
        self,
        user_id: str,
        *,
        workflow_id: str | None = None,
        plugin_id: str | None = None,
        limit: int = 40,
    ) -> list[dict[str, Any]]:
        return self._database.list_plugin_execution_logs(
            user_id, workflow_id=workflow_id, plugin_id=plugin_id, limit=limit,
        )

    def list_pending_approvals(self, user_id: str) -> list[dict[str, Any]]:
        return self._database.list_plugin_pending_approvals(user_id, state="AWAITING_APPROVAL")
