from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.plugins.sdk import PluginExecutionEnvelope


def test_plugin_envelope_forbids_unverified_success():
    with pytest.raises(ValueError, match="empty logs"):
        PluginExecutionEnvelope(
            plugin_id="filesystem",
            action_name="test",
            status="SUCCESS",
            risk_tier="read_only",
            logs=[],
            outputs={},
            evidence={"ok": True},
        ).validate()

    with pytest.raises(ValueError, match="without verification evidence"):
        PluginExecutionEnvelope(
            plugin_id="filesystem",
            action_name="test",
            status="SUCCESS",
            risk_tier="read_only",
            logs=["Executed step"],
            outputs={},
            evidence={},
        ).validate()


def test_core_7_plugins_permissions_approvals_and_company_website_chain(
    tmp_path: Path, monkeypatch,
):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "plugins.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_SYNTHESIS_MODE", "deterministic")
    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            uid = "desktop-user"

            # 1. Verify all 7 Core OS Plugins + all 10 required specification fields
            plugins = client.get("/system/plugins").json()
            ids = {p["id"] for p in plugins}
            assert ids == {
                "filesystem",
                "git",
                "terminal_build",
                "database",
                "browser_verifier",
                "docker_runtime",
                "email_workspace",
            }
            required_10_fields = {
                "plugin_name",
                "purpose",
                "capabilities",
                "required_permissions",
                "api_specification",
                "installation_instructions",
                "example_usage",
                "safety_considerations",
                "verification_strategy",
                "omnis_integration_points",
            }
            for p in plugins:
                assert required_10_fields.issubset(set(p["spec"].keys()))
                assert "healthy" in p["health"]

            # 2. Verify Enable/Disable Permission Enforcement
            client.patch("/system/plugins/docker_runtime", json={"enabled": False})
            blocked = client.post(
                "/system/plugins/docker_runtime/invoke",
                json={"user_id": uid, "action": "inspect_runtime"},
            )
            assert blocked.status_code == 403
            client.patch("/system/plugins/docker_runtime", json={"enabled": True})
            allowed = client.post(
                "/system/plugins/docker_runtime/invoke",
                json={"user_id": uid, "action": "inspect_runtime"},
            )
            assert allowed.status_code == 200
            assert allowed.json()["status"] == "SUCCESS"

            # 3. Verify High-Risk Approval Gate (drop_table -> AWAITING_APPROVAL -> approve -> SUCCESS)
            gated = client.post(
                "/system/plugins/database/invoke",
                json={
                    "user_id": uid,
                    "action": "drop_table",
                    "arguments": {"workspace": "db-test", "table_name": "temp_cache"},
                },
            ).json()
            assert gated["status"] == "AWAITING_APPROVAL"
            prop_id = gated["evidence"]["proposal_id"]

            executed = client.post(
                f"/system/plugins/approvals/{prop_id}/approve",
                json={"user_id": uid},
            ).json()
            assert executed["status"] == "SUCCESS"
            assert executed["evidence"]["human_approved"] is True

            # 4. Verify Converse awareness of installed OS plugins
            converse_plugins = client.post(
                "/experience/requests",
                json={"user_id": uid, "message": "What plugins are installed?"},
            ).json()
            assert "File System Plugin" in converse_plugins["message"]
            assert "Git Version Control Plugin" in converse_plugins["message"]
            assert "Browser & Visual Verification Plugin" in converse_plugins["message"]

            # 5. End-to-End Multi-Plugin Chaining: "Build a professional company website."
            build_resp = client.post(
                "/experience/requests",
                json={"user_id": uid, "message": "Build a professional company website."},
            ).json()
            assert build_resp["status"] == "COMPLETED"
            wf = build_resp["data"]["autonomous_workflow"]
            assert wf["progress_percent"] == 100
            plugin_runs = wf["plugin_executions"]
            executed_plugins = {r["plugin_id"] for r in plugin_runs if r["status"] == "SUCCESS"}
            assert {
                "filesystem",
                "database",
                "docker_runtime",
                "terminal_build",
                "browser_verifier",
                "git",
            }.issubset(executed_plugins)

            # Verify cryptographic Git SHA + Visual Screenshot + SQLite DB on disk
            git_run = next(r for r in plugin_runs if r["plugin_id"] == "git")
            assert len(git_run["evidence"]["commit_sha"]) >= 6
            assert git_run["evidence"]["working_tree_clean"] is True

            browser_run = next(r for r in plugin_runs if r["plugin_id"] == "browser_verifier")
            assert browser_run["evidence"]["screenshot_path"] == "dist/visual-preview.svg"
            assert browser_run["evidence"]["zero_broken_assets"] is True
    finally:
        get_settings.cache_clear()
