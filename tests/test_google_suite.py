from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


def test_google_suite_mcp_commands_approvals_automations_and_proactive_fusion(
    tmp_path: Path, monkeypatch,
):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "google.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            uid = "google-tester"

            # 1. Seed Google Workspace & Maps sample and verify cross-tool alerts in Attention Engine
            seeded = client.post("/system/google/seed", json={"user_id": uid}).json()
            assert len(seeded["calendar"]) >= 2
            assert len(seeded["maps"]) >= 1
            assert len(seeded["gmail"]) >= 2
            assert len(seeded["drive"]) >= 2
            assert len(seeded["tasks"]) >= 1
            assert len(seeded["proactive_alerts"]) >= 2

            attention = client.get("/system/attention", params={"user_id": uid}).json()
            assert len(attention["google_alerts"]) >= 2

            # 2. Extract priority Gmail -> OMNIS Tasks & Drive -> OMNIS Long-Term Memory
            extracted = client.post("/system/google/gmail/extract-tasks", json={"user_id": uid}).json()
            assert extracted["created_count"] >= 1
            tasks = client.get("/tasks", params={"user_id": uid}).json()
            assert any("[Gmail]" in t["title"] for t in tasks)

            indexed = client.post("/system/google/drive/index-memory", json={"user_id": uid}).json()
            assert indexed["indexed_count"] >= 2

            # 3. Natural Chat commands: Maps traffic, approval-gated Calendar + Gmail, and schedule automation
            traffic_chat = client.post(
                "/experience/requests",
                json={"user_id": uid, "message": "Check traffic to Palo Alto Research Center"},
            ).json()
            assert traffic_chat["status"] == "ANSWERED"
            assert "Google Maps Route & Live Traffic" in traffic_chat["message"]

            sched_chat = client.post(
                "/experience/requests",
                json={
                    "user_id": uid,
                    "message": 'Schedule a meeting "Architecture Signoff" at 16:00 at Mountain View Campus',
                },
            ).json()
            assert sched_chat["status"] == "AWAITING_APPROVAL"
            assert "Google Maps Commute Preview" in sched_chat["message"]

            mail_chat = client.post(
                "/experience/requests",
                json={
                    "user_id": uid,
                    "message": 'Draft an email to lead@acme.example with subject "Milestone Ready" saying "All checks green"',
                },
            ).json()
            assert mail_chat["status"] == "AWAITING_APPROVAL"

            # Approve both pending Google actions
            dash_before = client.get("/system/google", params={"user_id": uid}).json()
            pending = [a for a in dash_before["pending_actions"] if a["state"] == "AWAITING_APPROVAL"]
            assert len(pending) == 2
            for act in pending:
                approved = client.post(
                    f"/system/google/actions/{act['id']}/approve", json={"user_id": uid},
                )
                assert approved.status_code == 200
                assert approved.json()["state"] == "EXECUTED"

            dash_after = client.get("/system/google", params={"user_id": uid}).json()
            assert any(ev["title"] == "Architecture Signoff" for ev in dash_after["calendar"])
            assert any("Sent: Milestone Ready" in m["title"] for m in dash_after["gmail"])

            # 4. Verify omnis-google-suite MCP server is registered with read_only & mutating approval gates
            servers = client.get("/system/mcp/servers").json()
            google_mcp = next(s for s in servers if s["id"] == "omnis-google-suite")
            assert google_mcp["enabled"] is True
            route_mcp = client.post(
                "/system/mcp/call",
                json={
                    "server_id": "omnis-google-suite",
                    "tool_name": "google.maps_route_eta",
                    "arguments": {"user_id": uid, "origin": "Home", "destination": "SFO Airport"},
                },
            ).json()
            assert "SFO Airport" in route_mcp["result"]["title"]

            gated_mcp = client.post(
                "/system/mcp/call",
                json={
                    "server_id": "omnis-google-suite",
                    "tool_name": "google.gmail_send_message",
                    "arguments": {"user_id": uid, "to": "ops@acme.io", "subject": "Ping", "body": "Test"},
                },
            ).json()
            assert gated_mcp["result"]["status"] == "AWAITING_APPROVAL"
    finally:
        get_settings.cache_clear()
