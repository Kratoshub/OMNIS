from pathlib import Path

from fastapi.testclient import TestClient

from app.cognition.notifications import VALID_NOTIFICATION_CATEGORIES
from app.config import get_settings
from app.main import app


def test_autonomous_execution_loop_model_orchestrator_self_healing_eta_and_notifications(
    tmp_path: Path, monkeypatch,
):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "autonomous.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_SYNTHESIS_MODE", "deterministic")
    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            uid = "desktop-user"

            # 1. Single-prompt Autonomous Build ("Build a SaaS landing page.") -> 0% to 100% without follow-ups
            resp = client.post(
                "/experience/requests",
                json={"user_id": uid, "message": "Build a SaaS landing page."},
            ).json()
            assert resp["status"] == "COMPLETED"
            wf = resp["data"]["autonomous_workflow"]
            assert wf["state"] == "COMPLETED"
            assert wf["progress_percent"] == 100
            assert wf["tasks_complete"] == 6
            assert wf["tasks_remaining"] == 0
            assert wf["errors_detected"] >= 1
            assert wf["errors_fixed"] >= 1
            assert wf["success_rate"] == 100.0

            # Verify v1.3 truthful model reporting (when Ollama is offline, never display fake uninstalled models!)
            stage_models = {m["stage"]: m["active_model"] for m in wf["model_decisions"]}
            assert stage_models["Planning"] == "Offline Scaffold"
            assert stage_models["Code Generation"] == "Offline Scaffold"
            assert stage_models["Testing"] == "Offline Scaffold"
            assert stage_models["Verification"] == "Offline Scaffold"

            # Verify real files were written & repaired on disk
            projects = client.get("/projects", params={"user_id": uid}).json()
            created_proj = next(p for p in projects if p["id"] == wf["project_id"])
            proj_root = Path(created_proj["root_path"])
            assert (proj_root / "index.html").exists()
            assert (proj_root / "dist" / "bundle-manifest.json").exists()
            assert "ANNUAL_DISCOUNT: float = 0.20" in (proj_root / "pricing_engine.py").read_text(encoding="utf-8")

            # Verify Phase 9 proactive status milestones
            proactive_msgs = [u["message"] for u in wf["proactive_updates"]]
            assert any("62% complete" in m for m in proactive_msgs)
            assert "Tests are failing." in proactive_msgs
            assert "Auto-repair succeeded." in proactive_msgs
            assert "Execution completed successfully." in proactive_msgs

            # 2. High-Risk Approval Gate Safeguard (Enhancement 1)
            risky = client.post(
                "/system/workflows/start",
                json={
                    "user_id": uid,
                    "objective": "Build a deployment tool and deploy to production with rm -rf /tmp/old",
                },
            ).json()
            assert risky["risk_tier"] == "high_risk_approval_required"
            assert risky["state"] == "AWAITING_APPROVAL"
            assert risky["progress_percent"] == 20
            resumed = client.post(
                f"/system/workflows/{risky['id']}/resume",
                json={"user_id": uid},
            ).json()
            assert resumed["state"] == "COMPLETED"
            assert resumed["progress_percent"] == 100

            # 3. Phase 7 Deadline Breach Detection
            breached = client.post(
                f"/system/workflows/{wf['id']}/check-breach",
                json={
                    "user_id": uid,
                    "simulated_elapsed_seconds": 999.0,
                    "blocker": "Integration test suite ran slower than baseline",
                },
            ).json()
            assert breached["deadline_breached"] is True
            assert "Integration test suite" in breached["blocker_reason"]

            # 4. Phase 8 Unified 8-Category Notification Center (mark read, snooze, dismiss)
            hub = client.get("/system/notifications", params={"user_id": uid}).json()
            assert set(hub["counts_by_category"].keys()) == VALID_NOTIFICATION_CATEGORIES
            titles = [n["title"] for n in hub["notifications"]]
            assert "Workflow exceeded estimated completion time." in titles

            target_notif = hub["notifications"][0]
            read_res = client.post(
                f"/system/notifications/{target_notif['id']}/read",
                json={"user_id": uid},
            ).json()
            assert read_res["is_read"] is True

            snoozed = client.post(
                f"/system/notifications/{target_notif['id']}/snooze",
                json={"user_id": uid, "minutes": 60},
            ).json()
            assert snoozed["snoozed_until"] is not None
            after_snooze = client.get("/system/notifications", params={"user_id": uid}).json()
            assert target_notif["id"] not in [n["id"] for n in after_snooze["notifications"]]

            second_notif = after_snooze["notifications"][0]
            client.post(
                f"/system/notifications/{second_notif['id']}/dismiss",
                json={"user_id": uid},
            )
            after_dismiss = client.get("/system/notifications", params={"user_id": uid}).json()
            assert second_notif["id"] not in [n["id"] for n in after_dismiss["notifications"]]
    finally:
        get_settings.cache_clear()
