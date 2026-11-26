from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


def test_unified_chat_prompt_creates_project_mission_memory_tasks_plan_and_executes_inline(
    tmp_path: Path, monkeypatch,
):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "unified.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/experience/requests",
                json={"user_id": "founder-1", "message": "Help me build my startup"},
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["status"] == "AWAITING_APPROVAL"
            wf = body["data"]["unified_workflow"]
            assert wf["project"]["name"] == "Startup"
            assert wf["mission"]["title"] == "Mission: Startup"
            assert len(wf["tasks"]) == 3
            assert wf["plan"]["state"] == "AWAITING_APPROVAL"

            # Live Context Inspector reflects everything immediately
            ctx = client.get("/system/context", params={"user_id": "founder-1"}).json()
            assert ctx["current_project"]["name"] == "Startup"
            assert ctx["active_mission"]["title"] == "Mission: Startup"
            assert len(ctx["pending_approvals"]) == 1
            assert ctx["execution_state"]["status"] == "AWAITING_APPROVAL"

            # Inline approval & execution completes the plan, tasks, and mission milestones
            executed = client.post(
                "/system/orchestrate/approve-execute",
                json={
                    "user_id": "founder-1",
                    "plan_id": wf["plan"]["id"],
                    "mission_id": wf["mission"]["id"],
                },
            )
            assert executed.status_code == 200
            ex_body = executed.json()
            assert ex_body["state"] == "COMPLETED"
            assert ex_body["verification_passed"] is True
            assert ex_body["mission_progress_percent"] == 100

            ctx_after = client.get("/system/context", params={"user_id": "founder-1"}).json()
            assert ctx_after["pending_approvals"] == []
            assert ctx_after["execution_state"]["status"] == "VERIFIED"
    finally:
        get_settings.cache_clear()


def test_personal_intelligence_extracts_all_six_categories_from_natural_chat(
    tmp_path: Path, monkeypatch,
):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "personal.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            client.post(
                "/experience/requests",
                json={
                    "user_id": "student-1",
                    "message": (
                        "My goal is to master distributed consensus. "
                        "I'm interested in local AI systems. "
                        "I'm working on a Rust storage engine. "
                        "I prefer concise diagrams. "
                        "Every morning I read one paper. "
                        "I usually run pytest before commits."
                    ),
                },
            )
            entries = client.get(
                "/system/profile/personal", params={"user_id": "student-1"},
            ).json()
            categories = {item["category"] for item in entries}
            assert {
                "goal",
                "interest",
                "recurring_project",
                "communication_preference",
                "habit",
                "workflow",
            } <= categories
    finally:
        get_settings.cache_clear()
