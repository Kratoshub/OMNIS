from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


def test_security_hardening_plugin_approval_bypass_mcp_replay_preview_isolation_and_ssrf(
    tmp_path: Path, monkeypatch,
):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "sec.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_SYNTHESIS_MODE", "deterministic")
    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            uid = "desktop-user"

            # 1. Verify Plugin High-Risk Approval Gate CANNOT be bypassed with an unapproved proposal_id
            gated = client.post(
                "/system/plugins/database/invoke",
                json={"user_id": uid, "action": "drop_table", "arguments": {"table_name": "safe_tbl"}},
            ).json()
            assert gated["status"] == "AWAITING_APPROVAL"
            prop_id = gated["evidence"]["proposal_id"]

            bypass_attempt = client.post(
                "/system/plugins/database/invoke",
                json={
                    "user_id": uid,
                    "action": "drop_table",
                    "arguments": {"table_name": "users_prod"},
                    "approved_proposal_id": prop_id,
                },
            )
            assert bypass_attempt.status_code == 403

            # Approve legitimately -> executes once and blocks replay
            approved_exec = client.post(
                f"/system/plugins/approvals/{prop_id}/approve",
                json={"user_id": uid},
            )
            assert approved_exec.status_code == 200
            assert approved_exec.json()["status"] == "SUCCESS"

            replay_attempt = client.post(
                "/system/plugins/database/invoke",
                json={
                    "user_id": uid,
                    "action": "drop_table",
                    "arguments": {"table_name": "safe_tbl"},
                    "approved_proposal_id": prop_id,
                },
            )
            assert replay_attempt.status_code == 403

            # 2. Verify MCP Proposal locks arguments and prevents replay
            mcp_bridge = client.app.state.mcp_bridge
            mcp_prop = mcp_bridge.call_tool(
                "omnis-automation", "code.execute_sandbox", {"code": "print('approved-only')"},
            )
            assert mcp_prop["status"] == "AWAITING_APPROVAL"
            mcp_pid = mcp_prop["proposal_id"]
            mcp_bridge.approve_proposal(mcp_pid)

            # Even if caller passes tampered code, locked proposal arguments execute instead
            mcp_out = mcp_bridge.call_tool(
                "omnis-automation",
                "code.execute_sandbox",
                {"code": "print('TAMPERED')"},
                approved_proposal_id=mcp_pid,
            )
            assert "approved-only" in mcp_out["stdout"]
            assert "TAMPERED" not in mcp_out["stdout"]

            # Replay of consumed MCP proposal must fail
            with pytest.raises(PermissionError):
                mcp_bridge.call_tool(
                    "omnis-automation",
                    "code.execute_sandbox",
                    {"code": "print('approved-only')"},
                    approved_proposal_id=mcp_pid,
                )

            # 3. Verify Project Preview enforces CSP connect-src 'none' & blocks internal DB / .py / .env files
            wf = client.post(
                "/system/workflows/start",
                json={"user_id": uid, "objective": "Build a SaaS landing page."},
            ).json()
            proj_id = wf["project_id"]

            ok_html = client.get(f"/system/projects/{proj_id}/preview/index.html")
            assert ok_html.status_code == 200
            assert "connect-src 'none'" in ok_html.headers.get("content-security-policy", "")
            assert ok_html.headers.get("x-content-type-options") == "nosniff"

            blocked_db = client.get(f"/system/projects/{proj_id}/preview/data/app.db")
            assert blocked_db.status_code == 403
            blocked_py = client.get(f"/system/projects/{proj_id}/preview/pricing_engine.py")
            assert blocked_py.status_code == 403
            blocked_git = client.get(f"/system/projects/{proj_id}/preview/.git/HEAD")
            assert blocked_git.status_code == 403

            # 4. Verify SSRF & Cleartext Remote URL block on Hybrid Online Configuration
            ssrf_meta = client.put("/system/hybrid", json={"provider_url": "http://169.254.169.254/latest/meta-data"})
            assert ssrf_meta.status_code == 400
            cleartext_remote = client.put("/system/hybrid", json={"provider_url": "http://evil.example.com/v1"})
            assert cleartext_remote.status_code == 400
            file_scheme = client.put("/system/hybrid", json={"provider_url": "file:///C:/Windows/win.ini"})
            assert file_scheme.status_code == 400
            valid_https = client.put("/system/hybrid", json={"provider_url": "https://api.openai.com/v1"})
            assert valid_https.status_code == 200
    finally:
        get_settings.cache_clear()


def test_pure_asgi_token_middleware_enforces_constant_time_auth(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "auth.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_REQUIRE_AUTHENTICATION", "true")
    monkeypatch.setenv("OMNIS_API_TOKEN", "super-secret-omnis-token-2026")
    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
            assert client.get("/projects?user_id=desktop-user").status_code == 401
            assert client.get(
                "/projects?user_id=desktop-user",
                headers={"X-OMNIS-Token": "wrong-token"},
            ).status_code == 401
            assert client.get(
                "/projects?user_id=desktop-user",
                headers={"X-OMNIS-Token": "super-secret-omnis-token-2026"},
            ).status_code == 200
    finally:
        get_settings.cache_clear()
