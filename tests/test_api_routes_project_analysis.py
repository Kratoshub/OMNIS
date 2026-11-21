import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from app.actions.events import EventBus
from app.api.routes import (
    ExperienceRequestInput,
    event_stream,
    stream_experience_request,
)
from app.config import get_settings
from app.domain.services import AuthorizationDecision
from app.main import app
from app.planning.service import PlanStateError
from app.runtime.services import RuntimeStateError


@pytest.fixture
def api_client(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "routes.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            yield client
    finally:
        get_settings.cache_clear()


def register_source_project(client: TestClient, tmp_path: Path) -> str:
    source_root = tmp_path / "source-project"
    source_root.mkdir()
    (source_root / "release.py").write_text(
        "class ReleasePlanner:\n"
        "    def build(self):\n"
        "        return 'ready'\n\n"
        "def create_release_plan():\n"
        "    return ReleasePlanner()\n",
        encoding="utf-8",
    )
    response = client.post(
        "/projects",
        json={"user_id": "route-user", "path": str(source_root)},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_project_analysis_routes_enrich_real_repository_data(
    api_client: TestClient, tmp_path: Path,
):
    project_id = register_source_project(api_client, tmp_path)

    projects = api_client.get("/projects", params={"user_id": "route-user"})
    assert projects.status_code == 200
    assert projects.json()[0]["strategic_context"]

    symbols = api_client.get(
        f"/projects/{project_id}/symbols", params={"user_id": "route-user"},
    )
    assert symbols.status_code == 200
    symbol_by_name = {item["name"]: item for item in symbols.json()}
    assert {"ReleasePlanner", "build", "create_release_plan"} <= set(symbol_by_name)
    assert all(item["strategic_context"] for item in symbol_by_name.values())

    summary = api_client.get(
        f"/projects/{project_id}/summary", params={"user_id": "route-user"},
    )
    assert summary.status_code == 200
    assert summary.json()["language"] == "Python"
    assert summary.json()["components"] == 1
    assert summary.json()["services"] >= 2
    assert summary.json()["strategic_context"]

    architecture = api_client.get(
        f"/projects/{project_id}/architecture", params={"user_id": "route-user"},
    )
    assert architecture.status_code == 200
    assert architecture.json()["strategic_context"]

    graph = api_client.get(
        f"/projects/{project_id}/graph",
        params={"user_id": "route-user", "view": "architecture"},
    )
    assert graph.status_code == 200
    assert graph.json()["nodes"]
    assert all(node["strategic_context"] for node in graph.json()["nodes"])

    context = api_client.get(
        f"/projects/{project_id}/context",
        params={"user_id": "route-user", "query": "release planner"},
    )
    assert context.status_code == 200
    assert context.json()

    empty_context = api_client.get(
        f"/projects/{project_id}/context",
        params={"user_id": "route-user", "query": "   "},
    )
    assert empty_context.status_code == 422


def test_project_routes_translate_missing_projects_and_invalid_graph_views(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    missing_project_id = "missing-project"
    missing_routes = (
        f"/projects/{missing_project_id}/summary",
        f"/projects/{missing_project_id}/architecture",
        f"/projects/{missing_project_id}/graph",
        f"/projects/{missing_project_id}/symbols",
        f"/projects/{missing_project_id}/context",
    )
    for path in missing_routes:
        params = {"user_id": user_id}
        if path.endswith("/context"):
            params["query"] = "release status"
        response = api_client.get(path, params=params)
        assert response.status_code == 404

    project_id = register_source_project(api_client, tmp_path)
    invalid_view = api_client.get(
        f"/projects/{project_id}/graph",
        params={"user_id": user_id, "view": "unsupported"},
    )
    assert invalid_view.status_code == 422
    assert "unsupported graph view" in invalid_view.json()["detail"]


def test_project_write_routes_persist_updates_and_remove_owned_projects(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)

    summary = api_client.post(
        f"/projects/{project_id}/summary",
        json={"user_id": user_id, "summary": "Release plan is validated."},
    )
    assert summary.status_code == 200
    assert summary.json()["summary"] == "Release plan is validated."

    note = api_client.post(
        f"/projects/{project_id}/notes",
        json={"user_id": user_id, "content": "Keep the release local-first.", "kind": "decision"},
    )
    assert note.status_code == 201
    assert note.json() == {"status": "stored"}
    memories = api_client.get(
        "/memory", params={"user_id": user_id, "project_id": project_id},
    )
    assert memories.status_code == 200
    assert any(item["content"] == "Keep the release local-first." for item in memories.json())

    activated = api_client.post(
        f"/projects/{project_id}/active", json={"user_id": user_id},
    )
    assert activated.status_code == 200
    assert activated.json()["id"] == project_id

    deleted = api_client.delete(
        f"/projects/{project_id}", params={"user_id": user_id},
    )
    assert deleted.status_code == 204
    assert api_client.get("/projects", params={"user_id": user_id}).json() == []
    assert api_client.delete(
        f"/projects/{project_id}", params={"user_id": user_id},
    ).status_code == 404


def test_approval_routes_cover_terminal_approval_and_unsupported_plan_rejection(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)

    terminal = api_client.post(
        "/terminal/preview",
        json={
            "user_id": user_id,
            "project_id": project_id,
            "command": ["python", "--version"],
            "timeout_seconds": 10,
        },
    )
    assert terminal.status_code == 201
    terminal_id = terminal.json()["id"]

    approved = api_client.post(
        f"/approvals/{terminal_id}/approve", json={"user_id": user_id},
    )
    assert approved.status_code == 200
    assert approved.json() == {
        "status": "SUCCESS", "kind": "terminal", "id": terminal_id,
    }

    plan = api_client.post(
        "/plans",
        json={"user_id": user_id, "project_id": project_id, "goal": "Review release"},
    )
    assert plan.status_code == 201
    plan_id = plan.json()["id"]
    assert api_client.post(
        f"/plans/{plan_id}/submit", json={"user_id": user_id},
    ).status_code == 200

    rejected = api_client.post(
        f"/approvals/{plan_id}/reject", json={"user_id": user_id},
    )
    assert rejected.status_code == 409
    assert "plan rejection is not supported" in rejected.json()["detail"]

    for action in ("approve", "reject"):
        missing = api_client.post(
            f"/approvals/unknown/{action}", json={"user_id": user_id},
        )
        assert missing.status_code == 404


def test_event_stream_delivers_events_and_stops_after_disconnect():
    event_bus = EventBus()
    event_bus.publish("mission.created", {"id": "mission-1"})
    disconnect_checks = 0

    async def is_disconnected():
        nonlocal disconnect_checks
        disconnect_checks += 1
        return disconnect_checks > 2

    request = cast(Request, SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(event_bus=event_bus)),
        is_disconnected=is_disconnected,
    ))
    response = event_stream(request)

    async def consume():
        return [chunk async for chunk in response.body_iterator]

    chunks = asyncio.run(consume())
    body = "".join(
        chunk.decode() if isinstance(chunk, bytes) else str(chunk) for chunk in chunks
    )

    assert response.media_type == "text/event-stream"
    assert len(chunks) == 1
    assert "id: 1" in body
    assert '"type": "mission.created"' in body


def test_mission_link_route_links_projects_tasks_and_reports_invalid_or_missing_resources(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    mission_response = api_client.post(
        "/missions",
        json={"user_id": user_id, "title": "Release", "purpose": "Ship safely"},
    )
    assert mission_response.status_code == 201
    mission_id = mission_response.json()["id"]
    goal_response = api_client.post(
        f"/missions/{mission_id}/goals",
        json={"user_id": user_id, "title": "Prepare"},
    )
    assert goal_response.status_code == 201
    goal_id = goal_response.json()["id"]
    task_response = api_client.post(
        "/tasks", json={"user_id": user_id, "title": "Write release notes"},
    )
    assert task_response.status_code == 201
    task_id = task_response.json()["id"]

    linked_project = api_client.post(
        f"/missions/{mission_id}/links",
        json={"user_id": user_id, "goal_id": goal_id, "project_id": project_id},
    )
    assert linked_project.status_code == 204
    linked_task = api_client.post(
        f"/missions/{mission_id}/links",
        json={"user_id": user_id, "goal_id": goal_id, "task_id": task_id},
    )
    assert linked_task.status_code == 204
    duplicate_link = api_client.post(
        f"/missions/{mission_id}/links",
        json={"user_id": user_id, "goal_id": goal_id, "task_id": task_id},
    )
    assert duplicate_link.status_code == 204

    missing_target = api_client.post(
        f"/missions/{mission_id}/links",
        json={"user_id": user_id, "goal_id": goal_id},
    )
    assert missing_target.status_code == 422
    invalid_body = api_client.post(
        f"/missions/{mission_id}/links",
        json={"user_id": user_id, "goal_id": ""},
    )
    assert invalid_body.status_code == 422
    missing_project = api_client.post(
        f"/missions/{mission_id}/links",
        json={"user_id": user_id, "goal_id": goal_id, "project_id": "missing-project"},
    )
    assert missing_project.status_code == 404
    missing_mission = api_client.post(
        "/missions/missing-mission/links",
        json={"user_id": user_id, "goal_id": goal_id, "task_id": task_id},
    )
    assert missing_mission.status_code == 404


def test_repair_run_route_records_proposal_and_rejects_invalid_selection_or_input(
    api_client: TestClient, tmp_path: Path,
):
    project_id = register_source_project(api_client, tmp_path)
    user_id = "route-user"
    terminal_history_before = api_client.get(
        "/executions", params={"user_id": user_id},
    ).json()

    proposal = api_client.post(
        f"/projects/{project_id}/repairs/run",
        json={
            "user_id": user_id,
            "error": "ModuleNotFoundError: No module named 'example'",
            "command": ["python", "app.py"],
        },
    )
    assert proposal.status_code == 200
    assert proposal.json()["status"] == "AWAITING_APPROVAL"
    assert proposal.json()["suggestion"]["confidence"] > 0
    repair_id = proposal.json()["repair_id"]

    repair = api_client.get(f"/repairs/{repair_id}", params={"user_id": user_id})
    assert repair.status_code == 200
    assert repair.json()["outcome"] == "PROPOSED"
    assert api_client.get(
        "/executions", params={"user_id": user_id},
    ).json() == terminal_history_before

    no_matching_suggestion = api_client.post(
        f"/projects/{project_id}/repairs/run",
        json={"user_id": user_id, "error": "unclassified issue", "selected_suggestion": 0},
    )
    assert no_matching_suggestion.status_code == 422
    assert "selected repair suggestion does not exist" in no_matching_suggestion.json()["detail"]

    negative_selection = api_client.post(
        f"/projects/{project_id}/repairs/run",
        json={"user_id": user_id, "error": "test failure", "selected_suggestion": -1},
    )
    assert negative_selection.status_code == 422
    invalid_body = api_client.post(
        f"/projects/{project_id}/repairs/run",
        json={"user_id": user_id},
    )
    assert invalid_body.status_code == 422


def test_analyze_project_route_handles_success_missing_project_and_missing_user(
    api_client: TestClient, tmp_path: Path,
):
    project_id = register_source_project(api_client, tmp_path)

    analyzed = api_client.post(
        f"/projects/{project_id}/analyze", json={"user_id": "route-user"},
    )
    assert analyzed.status_code == 200
    assert analyzed.json()["name"] == "source-project"
    assert analyzed.json()["strategic_context"]

    missing_project = api_client.post(
        "/projects/missing-project/analyze", json={"user_id": "route-user"},
    )
    assert missing_project.status_code == 404

    missing_user = api_client.post(
        f"/projects/{project_id}/analyze", json={},
    )
    assert missing_user.status_code == 422


def test_plan_approval_and_execution_routes_cover_state_transitions_and_errors(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    plan_response = api_client.post(
        "/plans",
        json={"user_id": user_id, "project_id": project_id, "goal": "Review release"},
    )
    assert plan_response.status_code == 201
    plan_id = plan_response.json()["id"]

    premature_execute = api_client.post(
        f"/plans/{plan_id}/execute", json={"user_id": user_id},
    )
    assert premature_execute.status_code == 409
    assert "only approved or replanning plans can run" in premature_execute.json()["detail"]

    assert api_client.post(
        f"/plans/{plan_id}/submit", json={"user_id": user_id},
    ).status_code == 200
    approved = api_client.post(
        f"/plans/{plan_id}/approve", json={"user_id": user_id},
    )
    assert approved.status_code == 200
    assert approved.json()["state"] == "APPROVED"

    repeated_approval = api_client.post(
        f"/plans/{plan_id}/approve", json={"user_id": user_id},
    )
    assert repeated_approval.status_code == 409

    executed = api_client.post(
        f"/plans/{plan_id}/execute", json={"user_id": user_id},
    )
    assert executed.status_code == 200
    assert executed.json()["state"] == "COMPLETED"

    missing_plan = api_client.post(
        "/plans/missing-plan/approve", json={"user_id": user_id},
    )
    assert missing_plan.status_code == 404
    invalid_request = api_client.post(
        f"/plans/{plan_id}/execute", json={},
    )
    assert invalid_request.status_code == 422


def test_autonomous_execution_route_covers_success_conflict_and_validation(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)

    draft = api_client.post(
        "/plans",
        json={"user_id": user_id, "project_id": project_id, "goal": "Review draft"},
    )
    draft_id = draft.json()["id"]
    conflict = api_client.post(
        f"/plans/{draft_id}/autonomous-execution",
        json={"user_id": user_id, "max_attempts": 2},
    )
    assert conflict.status_code == 409
    assert "only approved plans" in conflict.json()["detail"]

    plan = api_client.post(
        "/plans",
        json={"user_id": user_id, "project_id": project_id, "goal": "Complete release review"},
    )
    plan_id = plan.json()["id"]
    assert api_client.post(
        f"/plans/{plan_id}/submit", json={"user_id": user_id},
    ).status_code == 200
    assert api_client.post(
        f"/plans/{plan_id}/approve", json={"user_id": user_id},
    ).status_code == 200

    started = api_client.post(
        f"/plans/{plan_id}/autonomous-execution",
        json={"user_id": user_id, "max_attempts": 1},
    )
    assert started.status_code == 201
    assert started.json()["state"] == "COMPLETED"

    missing = api_client.post(
        "/plans/missing-plan/autonomous-execution",
        json={"user_id": user_id, "max_attempts": 1},
    )
    assert missing.status_code == 404
    invalid_attempts = api_client.post(
        f"/plans/{plan_id}/autonomous-execution",
        json={"user_id": user_id, "max_attempts": 6},
    )
    assert invalid_attempts.status_code == 422


def test_runtime_execute_route_requires_approval_and_handles_missing_runtime(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    runtime_response = api_client.post(
        "/runtime",
        json={"user_id": user_id, "project_id": project_id, "goal": "Understand project"},
    )
    assert runtime_response.status_code == 201
    runtime_id = runtime_response.json()["id"]

    premature = api_client.post(
        f"/runtime/{runtime_id}/execute", json={"user_id": user_id},
    )
    assert premature.status_code == 409
    assert "requires a current, unexpired approval" in premature.json()["detail"]

    assert api_client.post(
        f"/runtime/{runtime_id}/prepare", json={"user_id": user_id},
    ).status_code == 200
    approved = api_client.post(
        f"/runtime/{runtime_id}/approve", json={"user_id": user_id},
    )
    assert approved.status_code == 200
    assert approved.json()["state"] == "RUNNING"

    executed = api_client.post(
        f"/runtime/{runtime_id}/execute", json={"user_id": user_id},
    )
    assert executed.status_code == 200
    assert executed.json()["state"] == "COMPLETED"

    missing = api_client.post(
        "/runtime/missing-runtime/execute", json={"user_id": user_id},
    )
    assert missing.status_code == 404
    invalid_request = api_client.post(
        f"/runtime/{runtime_id}/execute", json={},
    )
    assert invalid_request.status_code == 422


def test_plan_checkpoint_replan_and_execution_resume_routes_cover_recovery(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    created = api_client.post(
        "/plans",
        json={"user_id": user_id, "project_id": project_id, "goal": "Recover release plan"},
    )
    assert created.status_code == 201
    plan_id = created.json()["id"]
    step_id = created.json()["steps"][0]["id"]

    checkpoint = api_client.post(
        f"/plans/{plan_id}/checkpoint",
        params={"step_id": step_id, "user_id": user_id},
    )
    assert checkpoint.status_code == 200
    assert checkpoint.json()["id"] == plan_id
    assert api_client.post(
        f"/plans/{plan_id}/checkpoint",
        params={"step_id": "missing-step", "user_id": user_id},
    ).status_code == 409
    assert api_client.post(
        "/plans/missing-plan/checkpoint",
        params={"step_id": step_id, "user_id": user_id},
    ).status_code == 404

    failed = api_client.post(
        f"/plans/{plan_id}/replan",
        json={"user_id": user_id, "reason": "retry after runner failure"},
    )
    assert failed.status_code == 409

    class FailingExecutor:
        def execute_step(self, _plan, _step):
            raise RuntimeError("simulated step failure")

    assert api_client.post(
        f"/plans/{plan_id}/submit", json={"user_id": user_id},
    ).status_code == 200
    assert api_client.post(
        f"/plans/{plan_id}/approve", json={"user_id": user_id},
    ).status_code == 200
    api_client.app.state.planning_service.execute(plan_id, user_id, FailingExecutor())
    replanned = api_client.post(
        f"/plans/{plan_id}/replan",
        json={"user_id": user_id, "reason": "recover failed step"},
    )
    assert replanned.status_code == 200
    assert replanned.json()["state"] == "REPLANNING"
    assert api_client.post(
        f"/plans/{plan_id}/replan",
        json={"user_id": user_id, "reason": "repeat recovery"},
    ).status_code == 200

    assert api_client.post(
        f"/plans/{plan_id}/approve", json={"user_id": user_id},
    ).status_code == 200
    completed = api_client.post(
        f"/plans/{plan_id}/execute", json={"user_id": user_id},
    )
    assert completed.status_code == 200
    assert completed.json()["state"] == "COMPLETED"

    approved_plan = api_client.post(
        "/plans",
        json={"user_id": user_id, "project_id": project_id, "goal": "Resume execution"},
    ).json()
    run_plan_id = approved_plan["id"]
    assert api_client.post(
        f"/plans/{run_plan_id}/submit", json={"user_id": user_id},
    ).status_code == 200
    assert api_client.post(
        f"/plans/{run_plan_id}/approve", json={"user_id": user_id},
    ).status_code == 200
    run = api_client.post(
        f"/plans/{run_plan_id}/autonomous-execution",
        json={"user_id": user_id, "max_attempts": 1},
    )
    assert run.status_code == 201
    run_id = run.json()["id"]

    resumed = api_client.post(
        f"/executions/{run_id}/resume", json={"user_id": user_id},
    )
    assert resumed.status_code == 200
    assert resumed.json()["state"] == "COMPLETED"
    assert api_client.post(
        "/executions/missing-run/resume", json={"user_id": user_id},
    ).status_code == 404


def test_runtime_tick_route_prepares_and_executes_sessions(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    runtime = api_client.post(
        "/runtime",
        json={"user_id": user_id, "project_id": project_id, "goal": "Inspect project"},
    )
    assert runtime.status_code == 201
    runtime_id = runtime.json()["id"]

    prepared = api_client.post(
        f"/runtime/{runtime_id}/tick", json={"user_id": user_id},
    )
    assert prepared.status_code == 200
    assert prepared.json()["state"] == "AWAITING_APPROVAL"

    waiting = api_client.post(
        f"/runtime/{runtime_id}/tick", json={"user_id": user_id},
    )
    assert waiting.status_code == 200
    assert waiting.json()["state"] == "AWAITING_APPROVAL"

    approved = api_client.post(
        f"/runtime/{runtime_id}/approve", json={"user_id": user_id},
    )
    assert approved.status_code == 200
    executed = api_client.post(
        f"/runtime/{runtime_id}/tick", json={"user_id": user_id},
    )
    assert executed.status_code == 200
    assert executed.json()["state"] == "COMPLETED"
    assert api_client.post(
        "/runtime/missing-runtime/tick", json={"user_id": user_id},
    ).status_code == 404


def test_verified_coding_execution_covers_completion_failure_and_invalid_requests(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    created = api_client.post(
        "/coding/sessions",
        json={"user_id": user_id, "project_id": project_id, "goal": "Review release"},
    )
    assert created.status_code == 201
    session_id = created.json()["id"]

    premature = api_client.post(
        f"/coding/sessions/{session_id}/verified-execute",
        json={"user_id": user_id, "max_retries": 1},
    )
    assert premature.status_code == 200
    assert premature.json()["status"] == "FAILED"
    assert api_client.post(
        "/coding/sessions/missing-session/verified-execute",
        json={"user_id": user_id},
    ).status_code == 404
    assert api_client.post(
        f"/coding/sessions/{session_id}/verified-execute",
        json={"user_id": user_id, "max_retries": 4},
    ).status_code == 422

    assert api_client.post(
        f"/coding/sessions/{session_id}/analyze", json={"user_id": user_id},
    ).status_code == 200
    assert api_client.post(
        f"/coding/sessions/{session_id}/plan", json={"user_id": user_id},
    ).status_code == 200
    assert api_client.post(
        f"/coding/sessions/{session_id}/submit", json={"user_id": user_id},
    ).status_code == 200
    assert api_client.post(
        f"/coding/sessions/{session_id}/approve", json={"user_id": user_id},
    ).status_code == 200

    completed = api_client.post(
        f"/coding/sessions/{session_id}/verified-execute",
        json={"user_id": user_id, "max_retries": 0},
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "SUCCESS"
    assert completed.json()["phase"] == "COMPLETED"


def test_approval_routes_cover_changeset_approval_and_rejection(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = api_client.post(
        "/projects", json={"user_id": user_id, "name": "approval-project"},
    ).json()["id"]
    project = api_client.get(
        f"/projects/{project_id}/summary", params={"user_id": user_id},
    ).json()
    project_root = Path(project["root_path"])
    source = project_root / "notes.txt"
    source.write_text("before\n", encoding="utf-8")

    def create_changeset(new_text: str) -> str:
        response = api_client.post(
            "/mutations/file/replace-text",
            json={
                "user_id": user_id,
                "project_id": project_id,
                "path": "notes.txt",
                "old_text": "before",
                "new_text": new_text,
            },
        )
        assert response.status_code == 201
        return response.json()["id"]

    approved_id = create_changeset("approved")
    approved = api_client.post(
        f"/approvals/{approved_id}/approve", json={"user_id": user_id},
    )
    assert approved.status_code == 200
    assert approved.json()["kind"] == "changeset"

    rejected_id = create_changeset("rejected")
    rejected = api_client.post(
        f"/approvals/{rejected_id}/reject", json={"user_id": user_id},
    )
    assert rejected.status_code == 200
    assert rejected.json()["kind"] == "changeset"


def test_conversation_memory_and_tool_authorization_routes_cover_allowed_and_denied(
    api_client: TestClient, monkeypatch,
):
    user_id = "route-user"
    conversation_id = "route-conversation"
    appended = api_client.post(
        f"/conversations/{conversation_id}/messages",
        json={"user_id": user_id, "role": "user", "content": "Remember the release plan."},
    )
    assert appended.status_code == 201
    listed = api_client.get(
        f"/conversations/{conversation_id}/messages", params={"user_id": user_id},
    )
    assert listed.status_code == 200
    assert listed.json()[0]["content"] == "Remember the release plan."

    memory = api_client.post(
        "/memories",
        json={
            "user_id": user_id,
            "content": "The release plan uses approval gates.",
            "type": "long_term",
            "source": "test",
            "confidence": 0.9,
            "importance": 0.8,
            "scope": "user",
            "provenance": {"test": "authorization"},
        },
    )
    assert memory.status_code == 201
    recalled = api_client.get(
        "/memories",
        params={"user_id": user_id, "query": "approval gates"},
    )
    assert recalled.status_code == 200
    assert recalled.json()

    audit = api_client.get("/tools/audit", params={"user_id": user_id})
    assert audit.status_code == 200

    def deny_authorization(_action: str, _user_id: str):
        return AuthorizationDecision(False, "denied by route test")

    monkeypatch.setattr("app.api.routes._authorization.authorize", deny_authorization)
    denied_requests = (
        api_client.post(
            f"/conversations/{conversation_id}/messages",
            json={"user_id": user_id, "role": "user", "content": "Denied message."},
        ),
        api_client.get(
            f"/conversations/{conversation_id}/messages", params={"user_id": user_id},
        ),
        api_client.post(
            "/memories",
            json={
                "user_id": user_id,
                "content": "Denied memory.",
                "type": "long_term",
                "source": "test",
                "confidence": 1,
                "importance": 0.5,
                "scope": "user",
                "provenance": {},
            },
        ),
        api_client.get(
            "/memories", params={"user_id": user_id, "query": "approval"},
        ),
        api_client.get("/tools/audit", params={"user_id": user_id}),
    )
    assert [response.status_code for response in denied_requests] == [403] * 5


def test_execution_history_filters_by_project_and_lists_all_user_runs(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    preview = api_client.post(
        "/terminal/preview",
        json={
            "user_id": user_id,
            "project_id": project_id,
            "command": ["python", "--version"],
            "timeout_seconds": 10,
        },
    )
    assert preview.status_code == 201

    all_history = api_client.get(
        "/execution/history", params={"user_id": user_id},
    )
    project_history = api_client.get(
        "/execution/history",
        params={"user_id": user_id, "project_id": project_id},
    )
    assert all_history.status_code == project_history.status_code == 200
    assert len(all_history.json()) == 1
    assert [item["id"] for item in project_history.json()] == [preview.json()["id"]]


def test_autonomous_execution_route_retries_transient_failure_and_recovers(
    api_client: TestClient, tmp_path: Path, monkeypatch,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    plan = api_client.post(
        "/plans",
        json={"user_id": user_id, "project_id": project_id, "goal": "Retry release checks"},
    ).json()
    plan_id = plan["id"]
    assert api_client.post(
        f"/plans/{plan_id}/submit", json={"user_id": user_id},
    ).status_code == 200
    assert api_client.post(
        f"/plans/{plan_id}/approve", json={"user_id": user_id},
    ).status_code == 200

    executor = api_client.app.state.plan_execution_service
    execute_step = executor.execute_step
    attempts = 0

    def fail_once_then_execute(current_plan, step):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RuntimeError("temporary executor failure")
        return execute_step(current_plan, step)

    monkeypatch.setattr(executor, "execute_step", fail_once_then_execute)
    started = api_client.post(
        f"/plans/{plan_id}/autonomous-execution",
        json={"user_id": user_id, "max_attempts": 2},
    )
    assert started.status_code == 201
    assert started.json()["state"] == "COMPLETED"
    assert started.json()["attempt"] == 2

    run_id = started.json()["id"]
    events = api_client.get(
        f"/executions/{run_id}/events", params={"user_id": user_id},
    )
    assert events.status_code == 200
    assert any(event["event_type"] == "RECOVERY_RETRY" for event in events.json())

    resumed = api_client.post(
        f"/executions/{run_id}/resume", json={"user_id": user_id},
    )
    assert resumed.status_code == 200
    assert resumed.json()["state"] == "COMPLETED"


def test_terminal_execution_routes_cover_approval_run_cancel_and_conflicts(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)

    def preview_terminal():
        return api_client.post(
            "/terminal/preview",
            json={
                "user_id": user_id,
                "project_id": project_id,
                "command": ["python", "--version"],
                "timeout_seconds": 10,
            },
        )

    missing = api_client.post(
        "/terminal/missing-execution/execute", json={"user_id": user_id},
    )
    assert missing.status_code == 404

    execution = preview_terminal()
    assert execution.status_code == 201
    execution_id = execution.json()["id"]
    premature = api_client.post(
        f"/terminal/{execution_id}/execute", json={"user_id": user_id},
    )
    assert premature.status_code == 409

    approved = api_client.post(
        f"/terminal/{execution_id}/approve", json={"user_id": user_id},
    )
    assert approved.status_code == 200
    completed = api_client.post(
        f"/terminal/{execution_id}/execute", json={"user_id": user_id},
    )
    assert completed.status_code == 200
    assert completed.json()["state"] == "COMPLETED"
    assert api_client.get(
        f"/terminal/{execution_id}", params={"user_id": user_id},
    ).json()["state"] == "COMPLETED"
    assert api_client.get(
        f"/terminal/{execution_id}/logs", params={"user_id": user_id},
    ).status_code == 200

    cannot_cancel_completed = api_client.post(
        f"/terminal/{execution_id}/cancel", json={"user_id": user_id},
    )
    assert cannot_cancel_completed.status_code == 409

    cancellable = preview_terminal()
    cancellable_id = cancellable.json()["id"]
    assert api_client.post(
        f"/terminal/{cancellable_id}/approve", json={"user_id": user_id},
    ).status_code == 200
    cancelled = api_client.post(
        f"/terminal/{cancellable_id}/cancel", json={"user_id": user_id},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["state"] == "CANCELLED"
    assert api_client.post(
        f"/terminal/{cancellable_id}/cancel", json={"user_id": user_id},
    ).status_code == 409
    assert api_client.get(
        "/terminal/missing-execution/logs", params={"user_id": user_id},
    ).status_code == 404


def test_mutation_execution_routes_cover_approval_stale_state_and_rollback(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    created = api_client.post(
        "/mutations/file/create",
        json={
            "user_id": user_id,
            "project_id": project_id,
            "path": "generated/release.txt",
            "content": "approved release content\n",
        },
    )
    assert created.status_code == 201
    changeset_id = created.json()["id"]

    assert api_client.post(
        f"/mutations/{changeset_id}/execute", json={"user_id": user_id},
    ).status_code == 409
    assert api_client.post(
        "/mutations/missing-changeset/execute", json={"user_id": user_id},
    ).status_code == 404

    approved = api_client.post(
        f"/mutations/{changeset_id}/approve", json={"user_id": user_id},
    )
    assert approved.status_code == 200
    executed = api_client.post(
        f"/mutations/{changeset_id}/execute", json={"user_id": user_id},
    )
    assert executed.status_code == 200
    assert executed.json()["approval_state"] == "EXECUTED"
    assert (tmp_path / "source-project" / "generated" / "release.txt").read_text(
        encoding="utf-8",
    ) == "approved release content\n"
    assert api_client.post(
        f"/mutations/{changeset_id}/execute", json={"user_id": user_id},
    ).status_code == 409

    rolled_back = api_client.post(
        f"/mutations/{changeset_id}/rollback", json={"user_id": user_id},
    )
    assert rolled_back.status_code == 200
    assert rolled_back.json()["approval_state"] == "ROLLED_BACK"
    assert not (tmp_path / "source-project" / "generated" / "release.txt").exists()
    assert api_client.post(
        f"/mutations/{changeset_id}/rollback", json={"user_id": user_id},
    ).status_code == 409
    assert api_client.post(
        "/mutations/missing-changeset/rollback", json={"user_id": user_id},
    ).status_code == 404


def test_coding_execution_routes_cover_approved_action_and_rollback(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    source = tmp_path / "source-project" / "release.py"
    source.write_text("status = 'draft'\n", encoding="utf-8")

    created = api_client.post(
        "/coding/sessions",
        json={"user_id": user_id, "project_id": project_id, "goal": "Finalize release status"},
    )
    assert created.status_code == 201
    session_id = created.json()["id"]
    assert api_client.post(
        f"/coding/sessions/{session_id}/execute", json={"user_id": user_id},
    ).status_code == 409
    assert api_client.post(
        "/coding/sessions/missing-session/execute", json={"user_id": user_id},
    ).status_code == 404

    for action in ("analyze", "plan", "submit", "approve"):
        response = api_client.post(
            f"/coding/sessions/{session_id}/{action}", json={"user_id": user_id},
        )
        assert response.status_code == 200

    proposed = api_client.post(
        f"/coding/sessions/{session_id}/refactor",
        json={
            "user_id": user_id,
            "path": "release.py",
            "old_text": "draft",
            "content": "final",
        },
    )
    assert proposed.status_code == 201
    action_id = proposed.json()["id"]
    assert api_client.post(
        f"/coding/actions/{action_id}/approve", json={"user_id": user_id},
    ).status_code == 200

    executed = api_client.post(
        f"/coding/sessions/{session_id}/execute", json={"user_id": user_id},
    )
    assert executed.status_code == 200
    assert executed.json()["state"] == "COMPLETED"
    assert source.read_text(encoding="utf-8") == "status = 'final'\n"
    listed_actions = api_client.get(
        f"/coding/sessions/{session_id}/actions", params={"user_id": user_id},
    )
    assert listed_actions.status_code == 200
    assert any(item["id"] == action_id for item in listed_actions.json())

    rolled_back = api_client.post(
        f"/coding/sessions/{session_id}/rollback", json={"user_id": user_id},
    )
    assert rolled_back.status_code == 200
    assert source.read_text(encoding="utf-8") == "status = 'draft'\n"
    assert api_client.post(
        f"/coding/sessions/{session_id}/execute", json={"user_id": user_id},
    ).status_code == 409
    assert api_client.post(
        "/coding/sessions/missing-session/rollback", json={"user_id": user_id},
    ).status_code == 404


def test_approval_registry_and_terminal_routes_cover_resolution_and_conflicts(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    terminal = api_client.post(
        "/terminal/preview",
        json={
            "user_id": user_id,
            "project_id": project_id,
            "command": ["python", "--version"],
        },
    )
    assert terminal.status_code == 201
    terminal_id = terminal.json()["id"]

    pending = api_client.get("/approvals", params={"user_id": user_id})
    assert pending.status_code == 200
    assert any(item["id"] == terminal_id and item["kind"] == "terminal"
               for item in pending.json())

    approved = api_client.post(
        f"/approvals/{terminal_id}/approve", json={"user_id": user_id},
    )
    assert approved.status_code == 200
    assert approved.json() == {
        "status": "SUCCESS", "kind": "terminal", "id": terminal_id,
    }
    assert api_client.get(
        "/approvals", params={"user_id": user_id},
    ).json() == []
    assert api_client.post(
        f"/approvals/{terminal_id}/approve", json={"user_id": user_id},
    ).status_code == 404
    assert api_client.post(
        f"/terminal/{terminal_id}/approve", json={"user_id": user_id},
    ).status_code == 409

    rejected_terminal = api_client.post(
        "/terminal/preview",
        json={
            "user_id": user_id,
            "project_id": project_id,
            "command": ["python", "--version"],
        },
    ).json()
    rejected = api_client.post(
        f"/approvals/{rejected_terminal['id']}/reject",
        json={"user_id": user_id},
    )
    assert rejected.status_code == 200
    assert rejected.json()["kind"] == "terminal"
    assert api_client.post(
        f"/approvals/{rejected_terminal['id']}/reject",
        json={"user_id": user_id},
    ).status_code == 404

    assert api_client.post(
        "/approvals/missing-approval/approve", json={"user_id": user_id},
    ).status_code == 404
    assert api_client.post(
        f"/approvals/{terminal_id}/reject", json={},
    ).status_code == 422


def test_runtime_and_coding_approval_routes_cover_success_missing_and_conflict(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    runtime = api_client.post(
        "/runtime",
        json={"user_id": user_id, "project_id": project_id, "goal": "Review release"},
    )
    assert runtime.status_code == 201
    runtime_id = runtime.json()["id"]
    prepared = api_client.post(
        f"/runtime/{runtime_id}/prepare", json={"user_id": user_id},
    )
    assert prepared.status_code == 200
    assert prepared.json()["state"] == "AWAITING_APPROVAL"

    runtime_approved = api_client.post(
        f"/experience/runtime/{runtime_id}/approve", json={"user_id": user_id},
    )
    assert runtime_approved.status_code == 200
    assert runtime_approved.json()["state"] == "RUNNING"
    assert api_client.post(
        f"/experience/runtime/{runtime_id}/approve", json={"user_id": user_id},
    ).status_code == 409
    assert api_client.post(
        "/experience/runtime/missing-runtime/approve", json={"user_id": user_id},
    ).status_code == 409

    session = api_client.post(
        "/coding/sessions",
        json={"user_id": user_id, "project_id": project_id, "goal": "Finalize release"},
    )
    assert session.status_code == 201
    session_id = session.json()["id"]
    for action in ("analyze", "plan", "submit", "approve"):
        assert api_client.post(
            f"/coding/sessions/{session_id}/{action}", json={"user_id": user_id},
        ).status_code == 200
    assert api_client.post(
        f"/coding/sessions/{session_id}/approve", json={"user_id": user_id},
    ).status_code == 409
    assert api_client.post(
        "/coding/sessions/missing-session/approve", json={"user_id": user_id},
    ).status_code == 404

    first_action = api_client.post(
        f"/coding/sessions/{session_id}/refactor",
        json={
            "user_id": user_id, "path": "release.py",
            "old_text": "ready", "content": "approved",
        },
    ).json()
    approved_action = api_client.post(
        f"/experience/coding-actions/{first_action['id']}/approve",
        json={"user_id": user_id},
    )
    assert approved_action.status_code == 200
    assert approved_action.json()["state"] == "APPROVED"
    assert api_client.post(
        f"/coding/actions/{first_action['id']}/approve", json={"user_id": user_id},
    ).status_code == 409

    second_action = api_client.post(
        f"/coding/sessions/{session_id}/refactor",
        json={
            "user_id": user_id, "path": "release.py",
            "old_text": "ready", "content": "rejected",
        },
    ).json()
    rejected_action = api_client.post(
        f"/experience/coding-actions/{second_action['id']}/reject",
        json={"user_id": user_id},
    )
    assert rejected_action.status_code == 200
    assert rejected_action.json()["state"] == "REJECTED"
    assert api_client.post(
        f"/experience/coding-actions/{second_action['id']}/reject",
        json={"user_id": user_id},
    ).status_code == 409
    assert api_client.post(
        "/experience/coding-actions/missing-action/approve",
        json={"user_id": user_id},
    ).status_code == 409


def test_expired_plan_approval_can_be_renewed_through_approval_routes(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    plan = api_client.post(
        "/plans",
        json={"user_id": user_id, "project_id": project_id, "goal": "Renew expired approval"},
    ).json()
    plan_id = plan["id"]
    assert api_client.post(
        f"/plans/{plan_id}/submit", json={"user_id": user_id},
    ).status_code == 200

    expiry = api_client.app.state.approval_expiry
    expiry._timeout_seconds = 1
    database = api_client.app.state.database
    with database._lock, database._db() as connection:
        connection.execute(
            "UPDATE plans SET updated_at=? WHERE id=?",
            ("2000-01-01T00:00:00+00:00", plan_id),
        )

    pending = api_client.get("/approvals", params={"user_id": user_id})
    assert pending.status_code == 200
    assert plan_id not in {item["id"] for item in pending.json()}
    expired = api_client.get(
        f"/plans/{plan_id}", params={"user_id": user_id},
    )
    assert expired.status_code == 200
    assert expired.json()["state"] == "EXPIRED"
    assert api_client.post(
        f"/approvals/{plan_id}/approve", json={"user_id": user_id},
    ).status_code == 404

    renewed = api_client.post(
        f"/plans/{plan_id}/submit", json={"user_id": user_id},
    )
    assert renewed.status_code == 200
    assert renewed.json()["state"] == "AWAITING_APPROVAL"
    assert plan_id in {
        item["id"]
        for item in api_client.get("/approvals", params={"user_id": user_id}).json()
    }
    approved = api_client.post(
        f"/approvals/{plan_id}/approve", json={"user_id": user_id},
    )
    assert approved.status_code == 200
    assert approved.json()["kind"] == "plan"


def test_agent_request_routes_persist_explainability_and_handle_failures(
    api_client: TestClient, monkeypatch,
):
    user_id = "route-user"
    response = api_client.post(
        "/agent/requests",
        json={"user_id": user_id, "message": "Hello"},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["status"] in {"ANSWERED", "COMPLETED"}
    request_id = result["request_id"]

    persisted = api_client.get(
        f"/agent/requests/{request_id}", params={"user_id": user_id},
    )
    assert persisted.status_code == 200
    assert persisted.json()["message"] == "Hello"
    assert persisted.json()["status"] == result["status"]

    explainability = api_client.get(
        f"/agent/requests/{request_id}/explainability",
        params={"user_id": user_id},
    )
    assert explainability.status_code == 200
    assert explainability.json()
    assert api_client.get(
        f"/agent/requests/{request_id}", params={"user_id": "different-user"},
    ).status_code == 404
    assert api_client.get(
        f"/agent/requests/{request_id}/explainability",
        params={"user_id": "different-user"},
    ).status_code == 404
    assert api_client.get(
        "/agent/requests/missing-request", params={"user_id": user_id},
    ).status_code == 404
    assert api_client.get(
        "/agent/requests/missing-request/explainability",
        params={"user_id": user_id},
    ).status_code == 404
    assert api_client.post(
        "/agent/requests", json={"user_id": user_id, "message": ""},
    ).status_code == 422

    agent = api_client.app.state.omnis_agent
    original_handle = agent.handle

    def deny(_user_id, *_args, **_kwargs):
        raise PermissionError("agent access denied")

    monkeypatch.setattr(agent, "handle", deny)
    denied = api_client.post(
        "/agent/requests", json={"user_id": user_id, "message": "Hello again"},
    )
    assert denied.status_code == 403
    assert denied.json()["detail"] == "agent access denied"

    def reject_invalid(_user_id, *_args, **_kwargs):
        raise ValueError("invalid agent request")

    monkeypatch.setattr(agent, "handle", reject_invalid)
    invalid = api_client.post(
        "/agent/requests", json={"user_id": user_id, "message": "Run this"},
    )
    assert invalid.status_code == 422
    assert invalid.json()["detail"] == "invalid agent request"
    monkeypatch.setattr(agent, "handle", original_handle)


def test_agent_request_retry_recovers_from_transient_pipeline_failure(
    api_client: TestClient,
):
    coordinator = api_client.app.state.omnis_agent._coordinator
    pipeline = coordinator._pipeline
    original_process = pipeline.process
    calls = 0

    def fail_once_then_process(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("temporary integration failure")
        return original_process(*args, **kwargs)

    pipeline.process = fail_once_then_process
    failed = api_client.post(
        "/agent/requests",
        json={"user_id": "route-user", "message": "Hello"},
    )
    assert failed.status_code == 200
    assert failed.json()["status"] == "PREPARATION_FAILED"

    recovered = api_client.post(
        "/agent/requests",
        json={"user_id": "route-user", "message": "Hello"},
    )
    assert recovered.status_code == 200
    assert recovered.json()["status"] in {"ANSWERED", "COMPLETED"}
    assert calls == 2


def test_coding_integration_routes_cover_state_errors_actions_and_rollback(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    source = tmp_path / "source-project" / "release.py"
    source.write_text("status = 'ready'\n", encoding="utf-8")

    created = api_client.post(
        "/coding/sessions",
        json={"user_id": user_id, "project_id": project_id, "goal": "Review release"},
    )
    assert created.status_code == 201
    session_id = created.json()["id"]
    assert api_client.get(
        f"/coding/sessions/{session_id}", params={"user_id": user_id},
    ).status_code == 200
    assert api_client.get(
        "/coding/sessions/missing-session", params={"user_id": user_id},
    ).status_code == 404

    assert api_client.post(
        f"/coding/sessions/{session_id}/plan", json={"user_id": user_id},
    ).status_code == 409
    assert api_client.post(
        f"/coding/sessions/{session_id}/submit", json={"user_id": user_id},
    ).status_code == 409
    assert api_client.post(
        f"/coding/sessions/{session_id}/approve", json={"user_id": user_id},
    ).status_code == 409
    assert api_client.post(
        f"/coding/sessions/{session_id}/quality-gates", json={"user_id": user_id},
    ).status_code == 409
    assert api_client.post(
        "/coding/sessions/missing-session/analyze", json={"user_id": user_id},
    ).status_code == 404

    analyzed = api_client.post(
        f"/coding/sessions/{session_id}/analyze", json={"user_id": user_id},
    )
    assert analyzed.status_code == 200
    assert api_client.post(
        f"/coding/sessions/{session_id}/analyze", json={"user_id": user_id},
    ).status_code == 409
    assert api_client.post(
        f"/coding/sessions/{session_id}/plan", json={"user_id": user_id},
    ).status_code == 200
    assert api_client.post(
        f"/coding/sessions/{session_id}/submit", json={"user_id": user_id},
    ).status_code == 200
    assert api_client.post(
        f"/coding/sessions/{session_id}/approve", json={"user_id": user_id},
    ).status_code == 200

    gates = api_client.post(
        f"/coding/sessions/{session_id}/quality-gates", json={"user_id": user_id},
    )
    assert gates.status_code == 201
    assert gates.json()["gates"]

    file_change = api_client.post(
        f"/coding/sessions/{session_id}/file-change",
        json={"user_id": user_id, "path": "generated.txt", "content": "generated\n"},
    )
    assert file_change.status_code == 201
    edit = api_client.post(
        f"/coding/sessions/{session_id}/edit",
        json={"user_id": user_id, "path": "release.py", "content": "status = 'edited'\n"},
    )
    assert edit.status_code == 201
    refactor = api_client.post(
        f"/coding/sessions/{session_id}/refactor",
        json={
            "user_id": user_id,
            "path": "release.py",
            "old_text": "ready",
            "content": "final",
        },
    )
    assert refactor.status_code == 201
    missing_text = api_client.post(
        f"/coding/sessions/{session_id}/refactor",
        json={
            "user_id": user_id,
            "path": "release.py",
            "old_text": "not present",
            "content": "final",
        },
    )
    assert missing_text.status_code == 422
    verification = api_client.post(
        f"/coding/sessions/{session_id}/verification",
        json={"user_id": user_id, "command": ["python", "--version"]},
    )
    assert verification.status_code == 201
    assert api_client.post(
        "/coding/sessions/missing-session/file-change",
        json={"user_id": user_id, "path": "file.txt", "content": "x"},
    ).status_code == 409
    assert api_client.post(
        "/coding/sessions/missing-session/edit",
        json={"user_id": user_id, "path": "file.txt", "content": "x"},
    ).status_code == 422
    assert api_client.post(
        "/coding/sessions/missing-session/verification",
        json={"user_id": user_id, "command": ["python", "--version"]},
    ).status_code == 422
    assert api_client.post(
        f"/coding/sessions/{session_id}/verification",
        json={"user_id": user_id, "command": []},
    ).status_code == 422
    assert api_client.get(
        f"/coding/sessions/{session_id}/actions", params={"user_id": user_id},
    ).status_code == 200
    assert api_client.get(
        "/coding/sessions/missing-session/actions", params={"user_id": user_id},
    ).status_code == 404

    failed_verification = api_client.post(
        f"/coding/sessions/{session_id}/verified-execute",
        json={"user_id": user_id, "max_retries": 0},
    )
    assert failed_verification.status_code == 200
    assert failed_verification.json()["status"] == "FAILED"
    assert failed_verification.json()["rolled_back"] is False
    assert "rollback failed" in failed_verification.json()["failure"]
    assert source.read_text(encoding="utf-8") == "status = 'ready'\n"
    assert api_client.post(
        "/coding/sessions/missing-session/verified-execute",
        json={"user_id": user_id},
    ).status_code == 404


def test_experience_request_routes_cover_success_errors_and_approval_events(
    api_client: TestClient, tmp_path: Path, monkeypatch,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    successful = api_client.post(
        "/experience/requests",
        json={"user_id": user_id, "message": "Create a project called Experience Demo"},
    )
    assert successful.status_code == 200
    assert successful.json()["status"] == "SUCCESS"
    assert any(
        item["name"] == "Experience Demo"
        for item in api_client.get("/projects", params={"user_id": user_id}).json()
    )
    assert api_client.post(
        "/experience/requests", json={"user_id": user_id, "message": ""},
    ).status_code == 422

    experience = api_client.app.state.experience

    def create_approval_then_deny(_user_id, *_args, **_kwargs):
        api_client.app.state.terminal_service.preview(
            project_id, user_id, ["python", "--version"], None, 10,
        )
        raise PermissionError("experience action denied")

    monkeypatch.setattr(experience, "handle", create_approval_then_deny)
    denied = api_client.post(
        "/experience/requests",
        json={"user_id": user_id, "message": "Run a command"},
    )
    assert denied.status_code == 403
    events = api_client.get("/events").json()
    approval_change = next(
        event for event in events
        if event["type"] == "approval.changed"
        and event["data"]["user_id"] == user_id
    )
    assert approval_change["data"]["added"]

    def invalid_request(_user_id, *_args, **_kwargs):
        raise ValueError("invalid experience request")

    monkeypatch.setattr(experience, "handle", invalid_request)
    invalid = api_client.post(
        "/experience/requests",
        json={"user_id": user_id, "message": "Run a command"},
    )
    assert invalid.status_code == 422
    assert invalid.json()["detail"] == "invalid experience request"

    def failed_stream(*_args, **_kwargs):
        raise RuntimeError("experience stream failed")

    monkeypatch.setattr(experience, "stream", failed_stream)
    streamed = api_client.post(
        "/experience/stream",
        json={"user_id": user_id, "message": "Continue"},
    )
    assert streamed.status_code == 200
    assert '"event_type": "error"' in streamed.text
    assert "experience stream failed" in streamed.text


def test_mission_routes_cover_lifecycle_progress_validation_and_recovery(
    api_client: TestClient,
):
    user_id = "route-user"
    created = api_client.post(
        "/missions",
        json={"user_id": user_id, "title": "Release", "purpose": "Ship safely"},
    )
    assert created.status_code == 201
    mission_id = created.json()["id"]
    assert api_client.get(
        "/missions", params={"user_id": user_id},
    ).json()[0]["id"] == mission_id

    snapshot = api_client.get(
        f"/missions/{mission_id}", params={"user_id": user_id},
    )
    assert snapshot.status_code == 200
    assert snapshot.json()["mission"]["title"] == "Release"
    assert api_client.get(
        f"/missions/{mission_id}/progress", params={"user_id": user_id},
    ).status_code == 200
    assert api_client.get(
        f"/missions/{mission_id}/next-action", params={"user_id": user_id},
    ).status_code == 200
    for suffix in ("", "/progress", "/next-action"):
        assert api_client.get(
            f"/missions/missing-mission{suffix}", params={"user_id": user_id},
        ).status_code == 404

    updated = api_client.patch(
        f"/missions/{mission_id}",
        json={"user_id": user_id, "title": "Release v2", "purpose": "Ship reliably",
              "status": "paused"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "paused"
    invalid_status = api_client.patch(
        f"/missions/{mission_id}",
        json={"user_id": user_id, "status": "blocked"},
    )
    assert invalid_status.status_code == 422
    assert api_client.patch(
        "/missions/missing-mission",
        json={"user_id": user_id, "title": "Missing"},
    ).status_code == 404
    resumed = api_client.patch(
        f"/missions/{mission_id}",
        json={"user_id": user_id, "status": "active"},
    )
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "active"

    goal = api_client.post(
        f"/missions/{mission_id}/goals",
        json={"user_id": user_id, "title": "Prepare", "description": "Complete checks"},
    )
    assert goal.status_code == 201
    goal_id = goal.json()["id"]
    assert api_client.post(
        f"/missions/{mission_id}/goals",
        json={"user_id": user_id, "title": ""},
    ).status_code == 422
    assert api_client.post(
        "/missions/missing-mission/goals",
        json={"user_id": user_id, "title": "Prepare"},
    ).status_code == 404

    milestone = api_client.post(
        f"/missions/{mission_id}/goals/{goal_id}/milestones",
        json={"user_id": user_id, "title": "Run tests"},
    )
    assert milestone.status_code == 201
    milestone_id = milestone.json()["id"]
    assert api_client.post(
        f"/missions/{mission_id}/goals/{goal_id}/milestones",
        json={"user_id": user_id, "title": " "},
    ).status_code == 422
    assert api_client.post(
        f"/missions/{mission_id}/goals/missing-goal/milestones",
        json={"user_id": user_id, "title": "Run tests"},
    ).status_code == 404
    assert api_client.post(
        "/missions/missing-mission/goals/missing-goal/milestones",
        json={"user_id": user_id, "title": "Run tests"},
    ).status_code == 404

    milestone_update = api_client.patch(
        f"/missions/{mission_id}/milestones/{milestone_id}",
        json={"user_id": user_id, "title": "All tests pass", "status": "completed"},
    )
    assert milestone_update.status_code == 200
    assert milestone_update.json()["title"] == "All tests pass"
    assert milestone_update.json()["status"] == "completed"
    assert api_client.patch(
        f"/missions/{mission_id}/milestones/{milestone_id}",
        json={"user_id": user_id, "title": " ", "status": "invalid"},
    ).status_code == 422
    assert api_client.patch(
        f"/missions/{mission_id}/milestones/missing-milestone",
        json={"user_id": user_id, "status": "completed"},
    ).status_code == 404
    assert api_client.patch(
        "/missions/missing-mission/milestones/missing-milestone",
        json={"user_id": user_id, "status": "completed"},
    ).status_code == 404

    refreshed = api_client.get(
        f"/missions/{mission_id}", params={"user_id": user_id},
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["milestones"][0]["status"] == "completed"


def test_diagnostics_routes_cover_reports_model_health_and_inference_failures(
    api_client: TestClient, monkeypatch,
):
    user_id = "route-user"
    consciousness = api_client.app.state.consciousness_service
    monkeypatch.setattr(consciousness, "summary", lambda selected_user: {
        "user_id": selected_user,
    })
    monkeypatch.setattr(consciousness, "refresh", lambda _selected_user: {
        "insights": [], "patterns": [], "learnings": [], "reasoning": [],
    })
    monkeypatch.setattr(consciousness, "awareness", lambda _selected_user: {})
    world_awareness = api_client.app.state.world_awareness
    monkeypatch.setattr(world_awareness, "dashboard", lambda _selected_user: {})
    monkeypatch.setattr(
        world_awareness, "sync", lambda selected_user: {"user_id": selected_user},
    )
    monkeypatch.setattr(
        world_awareness, "query",
        lambda selected_user, _question: {"user_id": selected_user, "results": []},
    )
    evolution = api_client.app.state.evolution_service
    monkeypatch.setattr(
        evolution, "growth_report", lambda selected_user: {"user_id": selected_user},
    )
    monkeypatch.setattr(
        evolution, "report",
        lambda selected_user, period: {"user_id": selected_user, "period": period},
    )
    monkeypatch.setattr(
        evolution, "project_report",
        lambda selected_user, project_id: {
            "user_id": selected_user, "project_id": project_id,
        },
    )
    monkeypatch.setattr(
        evolution, "confidence_report",
        lambda selected_user: {"user_id": selected_user},
    )
    diagnostics_gets = (
        "/consciousness/summary",
        "/consciousness/insights",
        "/consciousness/patterns",
        "/consciousness/learnings",
        "/consciousness/reasoning",
        "/consciousness/awareness",
        "/world-awareness",
        "/growth",
        "/evolution/weekly",
        "/evolution/monthly",
        "/evolution/project",
        "/evolution/confidence",
    )
    for path in diagnostics_gets:
        response = api_client.get(path, params={"user_id": user_id})
        assert response.status_code == 200, (path, response.text)

    synced = api_client.post("/world-awareness/sync", json={"user_id": user_id})
    assert synced.status_code == 200
    queried = api_client.get(
        "/world-awareness/query",
        params={"user_id": user_id, "question": "What changed?"},
    )
    assert queried.status_code == 200
    decision = api_client.post(
        "/consciousness/decisions",
        json={
            "user_id": user_id,
            "decision": "Keep the release local",
            "rationale": "The project is offline-first",
            "confidence": 0.9,
        },
    )
    assert decision.status_code == 201
    assert decision.json()["confidence"] == 0.9
    assert api_client.post(
        "/consciousness/decisions",
        json={"user_id": user_id, "decision": "", "rationale": "Missing decision"},
    ).status_code == 422

    model_health = api_client.app.state.model_health
    monkeypatch.setattr(
        model_health,
        "check",
        lambda: [SimpleNamespace(
            model="local-model", available=False, latency_ms=None, error="offline",
            capabilities=("chat",), checked_at=1.0,
        )],
    )
    monkeypatch.setattr(
        model_health, "registry", lambda: [{"model": "local-model", "enabled": True}],
    )
    health = api_client.get("/intelligence/health")
    registry = api_client.get("/intelligence/registry")
    assert health.status_code == registry.status_code == 200
    assert health.json()[0]["error"] == "offline"
    assert registry.json()[0]["model"] == "local-model"

    assert api_client.get(
        "/intelligence/route", params={"intent": "review Python code"},
    ).status_code == 200
    assert api_client.get("/cognitive/status").status_code == 200
    assert api_client.get("/intelligence/performance").status_code == 200

    telemetry = api_client.app.state.intelligence_telemetry
    for method in ("metrics", "evidence", "reflection", "models", "verification"):
        monkeypatch.setattr(
            telemetry, method,
            lambda selected_user, method_name=method: {
                "user_id": selected_user, "view": method_name,
            },
        )
        response = api_client.get(
            f"/intelligence/{method}", params={"user_id": user_id},
        )
        assert response.status_code == 200
        assert response.json()["view"] == method

    intelligence = api_client.app.state.intelligence
    monkeypatch.setattr(
        intelligence,
        "infer",
        lambda prompt, task, system, debate: SimpleNamespace(
            text=f"result for {prompt}", model="local-model", task=task,
            confidence=0.8, latency_ms=10.0, estimated_cost=0.0,
            fallback_used=False, compared_models=(), evaluation={},
        ),
    )
    inferred = api_client.post(
        "/intelligence/infer",
        json={"prompt": "Explain a function", "task": "coding", "debate": True},
    )
    assert inferred.status_code == 200
    assert inferred.json()["task"] == "coding"
    assert inferred.json()["fallback_used"] is False
    invalid_task = api_client.post(
        "/intelligence/infer", json={"prompt": "Explain", "task": "unsupported"},
    )
    assert invalid_task.status_code == 422
    assert api_client.post(
        "/intelligence/infer", json={"prompt": ""},
    ).status_code == 422

    def fail_inference(*_args, **_kwargs):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(intelligence, "infer", fail_inference)
    failed = api_client.post(
        "/intelligence/infer", json={"prompt": "Explain a function"},
    )
    assert failed.status_code == 422
    assert failed.json()["detail"] == "model unavailable"


def test_mutation_routes_cover_file_operations_approval_and_stale_previews(
    api_client: TestClient, tmp_path: Path,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    project_root = tmp_path / "source-project"
    notes = project_root / "notes.txt"
    notes.write_text("before\n", encoding="utf-8")
    config = project_root / "config.json"
    config.write_text('{"release":{"ready":false}}\n', encoding="utf-8")

    def approve_and_execute(changeset_id: str):
        approval = api_client.post(
            f"/mutations/{changeset_id}/approve", json={"user_id": user_id},
        )
        assert approval.status_code == 200
        execution = api_client.post(
            f"/mutations/{changeset_id}/execute", json={"user_id": user_id},
        )
        assert execution.status_code == 200
        return execution.json()

    folder = api_client.post(
        "/mutations/folder/create",
        json={"user_id": user_id, "project_id": project_id, "path": "docs"},
    )
    assert folder.status_code == 201
    folder_id = folder.json()["id"]
    assert api_client.get(
        f"/mutations/{folder_id}", params={"user_id": user_id},
    ).status_code == 200
    assert approve_and_execute(folder_id)["approval_state"] == "EXECUTED"
    assert (project_root / "docs").is_dir()

    edit = api_client.post(
        "/mutations/file/edit",
        json={
            "user_id": user_id, "project_id": project_id,
            "path": "notes.txt", "content": "edited\n",
        },
    )
    assert edit.status_code == 201
    edit_id = edit.json()["id"]
    assert approve_and_execute(edit_id)["approval_state"] == "EXECUTED"
    assert notes.read_text(encoding="utf-8") == "edited\n"

    append = api_client.post(
        "/mutations/file/append",
        json={
            "user_id": user_id, "project_id": project_id,
            "path": "notes.txt", "content": "appended\n",
        },
    )
    assert append.status_code == 201
    assert approve_and_execute(append.json()["id"])["approval_state"] == "EXECUTED"
    assert notes.read_text(encoding="utf-8") == "edited\nappended\n"

    structured = api_client.post(
        "/mutations/file/update-structured",
        json={
            "user_id": user_id,
            "project_id": project_id,
            "path": "config.json",
            "updates": {"release": {"ready": True}},
        },
    )
    assert structured.status_code == 201
    assert approve_and_execute(structured.json()["id"])["approval_state"] == "EXECUTED"
    assert '"ready": true' in config.read_text(encoding="utf-8")

    versions = api_client.get(
        f"/mutations/project/{project_id}/versions",
        params={"user_id": user_id, "path": "notes.txt"},
    )
    assert versions.status_code == 200
    assert len(versions.json()) >= 2

    rejected = api_client.post(
        "/mutations/file/create",
        json={
            "user_id": user_id, "project_id": project_id,
            "path": "rejected.txt", "content": "not applied",
        },
    )
    assert rejected.status_code == 201
    rejected_id = rejected.json()["id"]
    assert api_client.post(
        f"/mutations/{rejected_id}/reject", json={"user_id": user_id},
    ).status_code == 200
    assert not (project_root / "rejected.txt").exists()
    assert api_client.post(
        f"/mutations/{rejected_id}/execute", json={"user_id": user_id},
    ).status_code == 409

    stale = api_client.post(
        "/mutations/file/edit",
        json={
            "user_id": user_id, "project_id": project_id,
            "path": "notes.txt", "content": "planned\n",
        },
    )
    stale_id = stale.json()["id"]
    assert api_client.post(
        f"/mutations/{stale_id}/approve", json={"user_id": user_id},
    ).status_code == 200
    notes.write_text("changed outside OMNIS\n", encoding="utf-8")
    conflict = api_client.post(
        f"/mutations/{stale_id}/execute", json={"user_id": user_id},
    )
    assert conflict.status_code == 409
    assert "changed since preview" in conflict.json()["detail"]

    assert api_client.get(
        "/mutations/missing-changeset", params={"user_id": user_id},
    ).status_code == 404
    assert api_client.post(
        "/mutations/missing-changeset/approve", json={"user_id": user_id},
    ).status_code == 404
    assert api_client.post(
        "/mutations/missing-changeset/reject", json={"user_id": user_id},
    ).status_code == 404
    assert api_client.post(
        "/mutations/missing-changeset/execute", json={"user_id": user_id},
    ).status_code == 404
    assert api_client.post(
        "/mutations/missing-changeset/rollback", json={"user_id": user_id},
    ).status_code == 404


def test_memory_routes_cover_alias_search_update_delete_and_validation(
    api_client: TestClient,
):
    user_id = "route-user"
    created = api_client.post(
        "/memory",
        json={
            "user_id": user_id,
            "content": "Release tests must pass before publishing.",
            "type": "long_term",
            "source": "route-test",
            "confidence": 0.9,
            "importance": 0.8,
            "scope": "user",
            "provenance": {"test": "memory-api"},
        },
    )
    assert created.status_code == 201
    memory_id = created.json()["id"]
    assert created.json()["content"] == "Release tests must pass before publishing."

    listed = api_client.get("/memory", params={"user_id": user_id})
    assert listed.status_code == 200
    assert memory_id in {item["id"] for item in listed.json()}
    searched = api_client.get(
        "/memories/search",
        params={"user_id": user_id, "query": "release tests", "limit": 5},
    )
    assert searched.status_code == 200
    assert memory_id in {item["id"] for item in searched.json()}
    alias_search = api_client.get(
        "/memory/search", params={"user_id": user_id, "query": "publishing"},
    )
    assert alias_search.status_code == 200
    assert alias_search.json()
    assert api_client.get(
        "/memories/search", params={"user_id": user_id, "query": "release", "limit": 0},
    ).status_code == 422
    assert api_client.get(
        "/memories/search", params={"user_id": user_id, "query": " "},
    ).status_code == 422

    retrieved = api_client.get(
        f"/memories/{memory_id}", params={"user_id": user_id},
    )
    assert retrieved.status_code == 200
    assert retrieved.json()["source"] == "route-test"
    assert api_client.get(
        f"/memories/{memory_id}", params={"user_id": "different-user"},
    ).status_code == 404
    assert api_client.get(
        "/memories/missing-memory", params={"user_id": user_id},
    ).status_code == 404

    updated = api_client.put(
        f"/memories/{memory_id}",
        params={"user_id": user_id},
        json={"content": "Release checks are complete.", "importance": 0.95},
    )
    assert updated.status_code == 200
    assert updated.json()["content"] == "Release checks are complete."
    assert updated.json()["importance"] == 0.95
    assert api_client.put(
        f"/memories/{memory_id}",
        params={"user_id": user_id},
        json={"confidence": 2},
    ).status_code == 422
    assert api_client.put(
        "/memories/missing-memory",
        params={"user_id": user_id},
        json={"content": "No record"},
    ).status_code == 404

    deleted = api_client.delete(
        f"/memories/{memory_id}", params={"user_id": user_id},
    )
    assert deleted.status_code == 204
    events = api_client.get(
        "/events", params={"since_id": 0},
    ).json()
    assert {
        event["type"] for event in events
        if event["data"].get("id") == memory_id
    } >= {"memory.created", "memory.deleted"}
    assert api_client.delete(
        f"/memories/{memory_id}", params={"user_id": user_id},
    ).status_code == 404

    clusters = api_client.get(
        "/search/memory/clusters",
        params={"user_id": user_id, "threshold": 0.75},
    )
    assert clusters.status_code == 200
    assert clusters.json()["threshold"] == 0.75


def test_project_intelligence_routes_cover_repairs_graph_search_and_verification(
    api_client: TestClient, tmp_path: Path, monkeypatch,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    analysis = api_client.post(
        f"/projects/{project_id}/repairs/analyze",
        json={
            "user_id": user_id,
            "error": "ModuleNotFoundError: No module named 'example'",
            "command": ["python", "release.py"],
        },
    )
    assert analysis.status_code == 200
    assert analysis.json()["category"]

    proposal = api_client.post(
        f"/projects/{project_id}/repairs/run",
        json={
            "user_id": user_id,
            "error": "ModuleNotFoundError: No module named 'example'",
            "command": ["python", "release.py"],
        },
    )
    assert proposal.status_code == 200
    repair_id = proposal.json()["repair_id"]
    history = api_client.get(
        f"/projects/{project_id}/repairs", params={"user_id": user_id},
    )
    assert history.status_code == 200
    assert any(item["id"] == repair_id for item in history.json()["records"])
    assert api_client.get(
        "/repairs/missing-repair", params={"user_id": user_id},
    ).status_code == 404

    mission = api_client.post(
        "/missions",
        json={"user_id": user_id, "title": "Release", "purpose": "Ship safely"},
    ).json()
    goal = api_client.post(
        f"/missions/{mission['id']}/goals",
        json={"user_id": user_id, "title": "Validate"},
    ).json()
    assert api_client.post(
        f"/missions/{mission['id']}/links",
        json={
            "user_id": user_id, "goal_id": goal["id"], "project_id": project_id,
        },
    ).status_code == 204

    graph = api_client.get(
        "/knowledge-graph", params={"user_id": user_id},
    )
    assert graph.status_code == 200
    assert graph.json()["entities"]
    related = api_client.get(
        "/knowledge-graph/related",
        params={"user_id": user_id, "entity_type": "project", "entity_id": project_id},
    )
    assert related.status_code == 200
    assert "relationships" in related.json()
    supporting = api_client.get(
        "/knowledge-graph/supports",
        params={"user_id": user_id, "entity_type": "project", "entity_id": project_id},
    )
    assert supporting.status_code == 200
    assert "supporting" in supporting.json()
    mission_graph = api_client.get(
        f"/knowledge-graph/missions/{mission['id']}",
        params={"user_id": user_id},
    )
    assert mission_graph.status_code == 200
    assert mission_graph.json()["entity"]["entity_id"] == mission["id"]
    for path, params in (
        ("/knowledge-graph/learned", {"topic": "release"}),
        ("/knowledge-graph/services/release-service/impact", {}),
        ("/search/mission", {"query": "release"}),
        ("/search/knowledge", {"query": "release"}),
        ("/search/repository", {"query": "release"}),
    ):
        response = api_client.get(path, params={"user_id": user_id, **params})
        assert response.status_code == 200, (path, response.text)

    verification_agent = api_client.app.state.verification_agent

    def verified(*_args, **_kwargs):
        return SimpleNamespace(as_dict=lambda: {"verified": True})

    for method in (
        "verify", "validate_repository_claim", "validate_coding_plan",
        "validate_patch", "validate_repair", "validate_impact",
    ):
        monkeypatch.setattr(verification_agent, method, verified)
    verification_payload = {
        "claim": "Release is ready",
        "evidence": [{"source": "test", "content": "all checks pass"}],
    }
    for path in (
        "/verification/verify",
        "/verification/repository",
        "/verification/plan",
        "/verification/patch",
        "/verification/repair",
        "/verification/impact",
    ):
        response = api_client.post(path, json=verification_payload)
        assert response.status_code == 200, (path, response.text)
        assert response.json()["verified"] is True
    assert api_client.post(
        "/verification/verify", json={"claim": ""},
    ).status_code == 422

    def verification_failure(*_args, **_kwargs):
        raise RuntimeError("verification unavailable")

    monkeypatch.setattr(verification_agent, "verify", verification_failure)
    failed_verification = api_client.post(
        "/verification/verify", json={"claim": "Release is ready"},
    )
    assert failed_verification.status_code == 422
    assert failed_verification.json()["detail"] == "verification unavailable"


def test_monitoring_routes_cover_identity_jobs_and_action_dispatch(
    api_client: TestClient, monkeypatch,
):
    assert api_client.get("/health").json() == {"status": "ok"}
    assert api_client.head("/health").status_code == 200
    for path in ("/identity", "/identity/creator", "/identity/mission", "/identity/origin"):
        response = api_client.get(path)
        assert response.status_code == 200
        assert response.json()

    timestamp = SimpleNamespace(isoformat=lambda: "2026-01-01T00:00:00+00:00")
    job = SimpleNamespace(
        id="job-1", kind="analysis", state=SimpleNamespace(value="QUEUED"),
        attempts=0, max_attempts=3, error=None,
        created_at=timestamp, updated_at=timestamp,
    )
    jobs = api_client.app.state.jobs
    monkeypatch.setattr(jobs, "get", lambda job_id, user_id: job if job_id == job.id else None)
    found = api_client.get("/jobs/job-1", params={"user_id": "route-user"})
    assert found.status_code == 200
    assert found.json()["state"] == "QUEUED"
    assert api_client.get(
        "/jobs/missing", params={"user_id": "route-user"},
    ).status_code == 404

    monkeypatch.setattr(jobs, "cancel", lambda job_id, user_id: job)
    cancelled = api_client.post(
        "/jobs/job-1/cancel", params={"user_id": "route-user"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json() == {"id": "job-1", "state": "QUEUED", "error": None}

    def missing_job(_job_id, _user_id):
        raise LookupError("missing")

    monkeypatch.setattr(jobs, "cancel", missing_job)
    assert api_client.post(
        "/jobs/missing/cancel", params={"user_id": "route-user"},
    ).status_code == 404

    action = api_client.post(
        "/actions",
        json={
            "user_id": "route-user", "action": "create_task",
            "payload": {"title": "Monitor deployment"},
        },
    )
    assert action.status_code == 200
    assert action.json()["outcome"] == "SUCCESS"
    assert action.json()["data"]["title"] == "Monitor deployment"
    invalid_action = api_client.post(
        "/actions", json={"user_id": "route-user", "action": "unknown"},
    )
    assert invalid_action.status_code == 422


def test_runtime_routes_cover_reads_missing_sessions_and_state_conflicts(
    api_client: TestClient, tmp_path: Path, monkeypatch,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    started = api_client.post(
        "/runtime",
        json={"user_id": user_id, "project_id": project_id, "goal": "Inspect project"},
    )
    assert started.status_code == 201
    runtime_id = started.json()["id"]

    current = api_client.get(
        f"/runtime/{runtime_id}", params={"user_id": user_id},
    )
    assert current.status_code == 200
    assert current.json()["id"] == runtime_id
    runtimes = api_client.get("/runtimes", params={"user_id": user_id})
    assert runtimes.status_code == 200
    assert any(item["id"] == runtime_id for item in runtimes.json())
    events = api_client.get(
        f"/runtime/{runtime_id}/events", params={"user_id": user_id},
    )
    assert events.status_code == 200
    assert isinstance(events.json(), list)

    for path in (
        "/runtime/missing-runtime",
        "/runtime/missing-runtime/events",
    ):
        response = api_client.get(path, params={"user_id": user_id})
        assert response.status_code == 404
    for action in ("prepare", "approve"):
        response = api_client.post(
            f"/runtime/missing-runtime/{action}", json={"user_id": user_id},
        )
        assert response.status_code == 404

    assert api_client.post(
        f"/runtime/{runtime_id}/prepare", json={"user_id": user_id},
    ).status_code == 200
    assert api_client.post(
        f"/runtime/{runtime_id}/approve", json={"user_id": user_id},
    ).status_code == 200
    assert api_client.post(
        f"/runtime/{runtime_id}/execute", json={"user_id": user_id},
    ).status_code == 200
    for action in ("prepare", "approve"):
        response = api_client.post(
            f"/runtime/{runtime_id}/{action}", json={"user_id": user_id},
        )
        assert response.status_code == 409

    def fail_start(*_args, **_kwargs):
        raise RuntimeStateError("runtime cannot start")

    monkeypatch.setattr(api_client.app.state.omnis_runtime, "start", fail_start)
    failed_start = api_client.post(
        "/runtime",
        json={"user_id": user_id, "project_id": project_id, "goal": "Inspect project"},
    )
    assert failed_start.status_code == 422
    assert failed_start.json()["detail"] == "runtime cannot start"


def test_execution_routes_cover_run_lookup_terminal_history_and_rejection(
    api_client: TestClient, tmp_path: Path, monkeypatch,
):
    user_id = "route-user"
    project_id = register_source_project(api_client, tmp_path)
    plan = api_client.post(
        "/plans",
        json={"user_id": user_id, "project_id": project_id, "goal": "Run checks"},
    ).json()
    plan_id = plan["id"]
    assert api_client.post(
        f"/plans/{plan_id}/submit", json={"user_id": user_id},
    ).status_code == 200
    assert api_client.post(
        f"/plans/{plan_id}/approve", json={"user_id": user_id},
    ).status_code == 200
    run = api_client.post(
        f"/plans/{plan_id}/autonomous-execution",
        json={"user_id": user_id, "max_attempts": 1},
    )
    assert run.status_code == 201
    run_id = run.json()["id"]
    loaded_run = api_client.get(
        f"/executions/{run_id}", params={"user_id": user_id},
    )
    assert loaded_run.status_code == 200
    assert loaded_run.json()["id"] == run_id
    assert api_client.get(
        "/executions/missing-run", params={"user_id": user_id},
    ).status_code == 404
    assert api_client.get(
        "/executions/missing-run/events", params={"user_id": user_id},
    ).status_code == 404

    def reject_resume(_run_id, _user_id):
        raise PlanStateError("run cannot resume")

    monkeypatch.setattr(
        api_client.app.state.execution_coordinator, "resume", reject_resume,
    )
    resume_conflict = api_client.post(
        f"/executions/{run_id}/resume", json={"user_id": user_id},
    )
    assert resume_conflict.status_code == 409
    assert resume_conflict.json()["detail"] == "run cannot resume"

    preview = api_client.post(
        "/execution/run",
        json={
            "user_id": user_id, "project_id": project_id,
            "command": ["python", "--version"], "timeout_seconds": 10,
        },
    )
    assert preview.status_code == 201
    terminal_id = preview.json()["id"]
    terminal_history = api_client.get(
        "/terminal/history",
        params={"project_id": project_id, "user_id": user_id},
    )
    assert terminal_history.status_code == 200
    assert any(item["id"] == terminal_id for item in terminal_history.json())
    assert api_client.get(
        "/terminal/missing-execution", params={"user_id": user_id},
    ).status_code == 404

    rejected = api_client.post(
        f"/terminal/{terminal_id}/reject", json={"user_id": user_id},
    )
    assert rejected.status_code == 200
    assert rejected.json()["state"] == "CANCELLED"
    assert api_client.post(
        "/terminal/missing-execution/reject", json={"user_id": user_id},
    ).status_code == 404
    assert api_client.post(
        "/terminal/missing-execution/cancel", json={"user_id": user_id},
    ).status_code == 404


def test_task_routes_cover_authorization_validation_missing_and_state_changes(
    api_client: TestClient, monkeypatch,
):
    user_id = "route-user"
    created = api_client.post(
        "/tasks", json={"user_id": user_id, "title": "Review release"},
    )
    assert created.status_code == 201
    task_id = created.json()["id"]

    fetched = api_client.get(f"/tasks/{task_id}", params={"user_id": user_id})
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "pending"
    assert api_client.get("/tasks", params={"user_id": user_id}).json() == [fetched.json()]

    started = api_client.patch(
        f"/tasks/{task_id}",
        json={"user_id": user_id, "status": "in_progress"},
    )
    assert started.status_code == 200
    assert started.json()["status"] == "in_progress"
    completed = api_client.patch(
        f"/tasks/{task_id}",
        json={"user_id": user_id, "status": "completed"},
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert api_client.get(f"/tasks/{task_id}", params={"user_id": user_id}).json()[
        "status"
    ] == "completed"

    assert api_client.get(
        "/tasks/missing-task", params={"user_id": user_id},
    ).status_code == 404
    assert api_client.patch(
        "/tasks/missing-task",
        json={"user_id": user_id, "status": "completed"},
    ).status_code == 404
    assert api_client.patch(
        f"/tasks/{task_id}",
        json={"user_id": user_id, "status": "unknown"},
    ).status_code == 422
    assert api_client.post(
        "/tasks", json={"user_id": user_id, "title": ""},
    ).status_code == 422

    def deny_authorization(_action: str, _user_id: str):
        return AuthorizationDecision(False, "denied by route test")

    monkeypatch.setattr("app.api.routes._authorization.authorize", deny_authorization)
    assert api_client.get(
        f"/tasks/{task_id}", params={"user_id": user_id},
    ).status_code == 403
    assert api_client.get("/tasks", params={"user_id": user_id}).status_code == 403
    assert api_client.patch(
        f"/tasks/{task_id}",
        json={"user_id": user_id, "status": "cancelled"},
    ).status_code == 403


def test_event_stream_covers_empty_batches_heartbeat_and_event_delivery(monkeypatch):
    class FakeLoop:
        def __init__(self, times: list[float]):
            self._times = times
            self._index = 0

        def time(self) -> float:
            value = self._times[min(self._index, len(self._times) - 1)]
            self._index += 1
            return value

    async def consume(response):
        return [
            chunk.decode() if isinstance(chunk, bytes) else str(chunk)
            async for chunk in response.body_iterator
        ]

    monkeypatch.setattr(
        "app.api.routes.asyncio",
        SimpleNamespace(
            get_running_loop=lambda: FakeLoop([0, 1]),
            to_thread=asyncio.to_thread,
        ),
    )
    disconnect_calls = 0

    async def disconnect_after_empty_batch():
        nonlocal disconnect_calls
        disconnect_calls += 1
        return disconnect_calls > 2

    empty_request = cast(Request, SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(event_bus=EventBus())),
        is_disconnected=disconnect_after_empty_batch,
    ))
    no_heartbeat = asyncio.run(consume(event_stream(empty_request)))
    assert no_heartbeat == []

    monkeypatch.setattr(
        "app.api.routes.asyncio",
        SimpleNamespace(
            get_running_loop=lambda: FakeLoop([0, 16]),
            to_thread=asyncio.to_thread,
        ),
    )
    disconnect_calls = 0
    heartbeat = asyncio.run(consume(event_stream(empty_request)))
    assert heartbeat == [": heartbeat\n\n"]

    event_bus = EventBus()
    event_bus.publish("approval.changed", {"user_id": "route-user"})
    disconnect_calls = 0
    event_request = cast(Request, SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(event_bus=event_bus)),
        is_disconnected=disconnect_after_empty_batch,
    ))
    delivered = asyncio.run(consume(event_stream(event_request)))
    assert len(delivered) == 1
    assert '"type": "approval.changed"' in delivered[0]


def test_experience_stream_covers_event_and_empty_stream_paths():
    pending: list[dict[str, str]] = []

    def request_for(stream):
        return cast(Request, SimpleNamespace(
            app=SimpleNamespace(state=SimpleNamespace(
                database=SimpleNamespace(
                    list_pending_approvals=lambda _user_id: list(pending),
                ),
                event_bus=EventBus(),
                experience=SimpleNamespace(stream=stream),
            )),
        ))

    def consume(response):
        async def collect():
            return [
                chunk.decode() if isinstance(chunk, bytes) else str(chunk)
                async for chunk in response.body_iterator
            ]

        return asyncio.run(collect())

    data = ExperienceRequestInput(user_id="route-user", message="Build a project")
    yielded = stream_experience_request(
        data,
        request_for(lambda *_args: iter([
            SimpleNamespace(
                event_type="status", message="Working", data={"step": 1},
            ),
        ])),
    )
    output = consume(yielded)
    assert len(output) == 1
    assert '"message": "Working"' in output[0]

    empty = stream_experience_request(data, request_for(lambda *_args: iter(())))
    assert consume(empty) == []
