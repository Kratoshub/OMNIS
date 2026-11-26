from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.tools.mcp import MCPBridgeService, MCPServerConfig, MCPToolSpec
from app.tools.read_only import file_search, system_diagnostics
from app.tools.registry import ToolRegistry


def test_file_search_and_system_diagnostics(tmp_path: Path):
    (tmp_path / "notes.py").write_text("alpha\nbeta OMNIS token\ngamma", encoding="utf-8")
    result = file_search({"path": str(tmp_path), "query": "omnis"})
    assert len(result["matches"]) == 1
    assert result["matches"][0]["file"] == "notes.py"
    assert result["matches"][0]["line"] == 2
    diag = system_diagnostics({})
    assert diag["recommended_tier"] in {"lite", "standard", "plus"}
    assert diag["hardware"]["ram_gb"] > 0


def test_mcp_bridge_enforces_revocable_permissions_and_approval_gates():
    registry = ToolRegistry()
    bridge = MCPBridgeService(registry)
    bridge.register_server(
        MCPServerConfig(
            id="docs",
            name="Local Docs MCP",
            transport="in_process",
            endpoint="local://docs",
            tools=[
                MCPToolSpec("lookup", "Read documentation", risk_tier="read_only"),
                MCPToolSpec("publish", "Publish docs externally", risk_tier="high_risk"),
            ],
        ),
        handlers={
            "lookup": lambda args: {"doc": f"found:{args.get('topic')}"},
            "publish": lambda args: {"published": args.get("topic")},
        },
    )
    # Read-only MCP tool is bridged into ToolRegistry and works immediately
    assert "mcp.docs.lookup" in {c.name for c in registry.list()}
    assert bridge.call_tool("docs", "lookup", {"topic": "safety"}) == {"doc": "found:safety"}

    # High-risk MCP tool never executes silently: returns AWAITING_APPROVAL proposal
    proposal = bridge.call_tool("docs", "publish", {"topic": "v1"})
    assert proposal["status"] == "AWAITING_APPROVAL"
    with pytest.raises(PermissionError):
        bridge.call_tool("docs", "publish", {"topic": "v1"}, approved_proposal_id=proposal["proposal_id"])

    # Once approved, it executes
    bridge.approve_proposal(proposal["proposal_id"])
    executed = bridge.call_tool(
        "docs", "publish", {"topic": "v1"}, approved_proposal_id=proposal["proposal_id"],
    )
    assert executed == {"published": "v1"}

    # Revoking permission blocks even read-only calls immediately
    bridge.set_enabled("docs", False)
    with pytest.raises(PermissionError):
        bridge.call_tool("docs", "lookup", {"topic": "safety"})


def test_mcp_api_routes_register_list_and_toggle(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "mcp.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            created = client.post(
                "/system/mcp/servers",
                json={
                    "id": "calendar-ro",
                    "name": "Local Calendar",
                    "transport": "http",
                    "endpoint": "http://127.0.0.1:9100",
                    "tools": [{"name": "events", "description": "List events", "risk_tier": "read_only"}],
                },
            )
            assert created.status_code == 201
            assert created.json()["enabled"] is True

            toggled = client.post("/system/mcp/servers/calendar-ro/toggle", json={"enabled": False})
            assert toggled.status_code == 200
            assert toggled.json()["enabled"] is False

            # Built-in omnis-automation MCP server is pre-registered and responds in <50ms
            syntax = client.post(
                "/system/mcp/call",
                json={
                    "server_id": "omnis-automation",
                    "tool_name": "code.verify_syntax",
                    "arguments": {"code": "def f(x):\n    return x * 2", "language": "python"},
                },
            )
            assert syntax.status_code == 200
            assert syntax.json()["result"]["valid"] is True
            assert syntax.json()["result"]["symbols"] == ["f"]

            # Sandbox execution requires approval first, then runs in isolated subprocess
            prop = client.post(
                "/system/mcp/call",
                json={
                    "server_id": "omnis-automation",
                    "tool_name": "code.execute_sandbox",
                    "arguments": {"code": "print(6 * 7)"},
                },
            ).json()["result"]
            assert prop["status"] == "AWAITING_APPROVAL"
            proposal_id = prop["proposal_id"]

            approved = client.post(f"/system/mcp/proposals/{proposal_id}/approve")
            assert approved.status_code == 200
            executed = client.post(
                "/system/mcp/call",
                json={
                    "server_id": "omnis-automation",
                    "tool_name": "code.execute_sandbox",
                    "arguments": {"code": "print(6 * 7)"},
                    "approved_proposal_id": proposal_id,
                },
            ).json()["result"]
            assert executed["exit_code"] == 0
            assert executed["stdout"].strip() == "42"
    finally:
        get_settings.cache_clear()
