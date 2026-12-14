import asyncio
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.actions.models import ActionCommand, ActionType
from app.api.attachments import extract_attachments
from app.coding.models import CodingAction, CodingSession
from app.coding.services import CodingSessionNotFoundError, CodingWorkflowError
from app.config import get_settings
from app.domain.services import (
    AuthorizationService,
    ConversationService,
    TaskService,
)
from app.execution.models import ExecutionAuditEvent, ExecutionRun
from app.infrastructure.router import DeterministicModelRouter
from app.integration.models import AgentRequest, AgentResponse
from app.integration.services import IntegrationRequestError, IntegrationRequestNotFoundError
from app.intelligence.models import TaskCategory
from app.intelligence.services import TaskClassifier
from app.memory.models import Memory
from app.memory.service import MemoryNotFoundError, MemoryService, MemoryValidationError
from app.mutations.models import ChangeSet
from app.mutations.service import ChangeSetNotFoundError, MutationValidationError
from app.planning.models import Plan
from app.planning.service import PlanNotFoundError, PlanStateError
from app.projects.service import ProjectNotFoundError
from app.runtime.models import RuntimeEvent, RuntimeSession
from app.runtime.services import RuntimeNotFoundError, RuntimeStateError
from app.terminal.models import TerminalExecution
from app.terminal.service import TerminalExecutionNotFoundError, TerminalValidationError
from app.tools.service import ToolExecutionError

router = APIRouter()
_authorization = AuthorizationService()


def _approval_snapshot(request: Request, user_id: str) -> dict[tuple[str, str], str]:
    return {
        (str(item["kind"]), str(item["id"])): str(item.get("state", ""))
        for item in request.app.state.database.list_pending_approvals(user_id)
    }


async def _read_json_body(request: Request) -> dict[str, object]:
    try:
        payload = await request.json()
    except (ValueError, RuntimeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _resolve_user_id(request: Request, user_id: str | None = None,
                    payload: dict[str, object] | None = None) -> str:
    if user_id and user_id.strip():
        return user_id
    query_user_id = request.query_params.get("user_id")
    if query_user_id and query_user_id.strip():
        return query_user_id
    candidate = payload or {}
    value = candidate.get("user_id")
    if isinstance(value, str) and value.strip():
        return value
    raise HTTPException(status_code=422, detail="user_id is required")


def _expire_due_approvals(request: Request) -> None:
    request.app.state.approval_expiry.expire_due()


def _publish_approval_changes(
    request: Request,
    user_id: str,
    before: dict[tuple[str, str], str],
) -> None:
    try:
        after = _approval_snapshot(request, user_id)
    except RuntimeError:
        # Ignore generator teardown races after FastAPI lifespan has closed SQLite on shutdown.
        return
    added = [
        {"kind": kind, "id": item_id, "state": state}
        for (kind, item_id), state in after.items()
        if (kind, item_id) not in before
    ]
    resolved = [
        {"kind": kind, "id": item_id}
        for kind, item_id in before
        if (kind, item_id) not in after
    ]
    updated = [
        {"kind": kind, "id": item_id, "state": state}
        for (kind, item_id), state in after.items()
        if (kind, item_id) in before and before[(kind, item_id)] != state
    ]
    if added or resolved or updated:
        request.app.state.event_bus.publish(
            "approval.changed",
            {
                "user_id": user_id, "added": added,
                "resolved": resolved, "updated": updated,
            },
        )


@router.head("/health")
def health_head() -> None:
    return None


class MessageInput(BaseModel):
    user_id: str = Field(min_length=1)
    role: str
    content: str = Field(min_length=1)


class ConversationInput(BaseModel):
    user_id: str = Field(min_length=1)
    conversation_id: str | None = None
    title: str = Field(default="New chat", min_length=1, max_length=120)


class ConversationUpdateInput(BaseModel):
    user_id: str = Field(min_length=1)
    title: str | None = Field(default=None, min_length=1, max_length=120)
    archived: bool | None = None
    pinned: bool | None = None


class ConversationForkInput(BaseModel):
    user_id: str = Field(min_length=1)


class ConversationMessageEditInput(BaseModel):
    user_id: str = Field(min_length=1)
    content: str = Field(min_length=1, max_length=100_000)


class MemorySuggestionReviewInput(BaseModel):
    user_id: str = Field(min_length=1)
    accept: bool


class MemoryInput(BaseModel):
    user_id: str = Field(min_length=1)
    content: str = Field(min_length=1)
    type: str
    source: str = Field(min_length=1)
    confidence: float = Field(ge=0, le=1)
    importance: float = Field(ge=0, le=1)
    scope: str
    provenance: dict[str, object]
    project_id: str | None = None
    conversation_id: str | None = None
    timestamp: datetime | None = None


class MemoryUpdateInput(BaseModel):
    content: str | None = Field(default=None, min_length=1)
    type: str | None = None
    source: str | None = Field(default=None, min_length=1)
    confidence: float | None = Field(default=None, ge=0, le=1)
    importance: float | None = Field(default=None, ge=0, le=1)
    scope: str | None = None
    provenance: dict[str, object] | None = None
    project_id: str | None = None
    conversation_id: str | None = None
    timestamp: datetime | None = None


class WorldAwarenessSyncInput(BaseModel):
    user_id: str = Field(min_length=1)


class TaskInput(BaseModel):
    user_id: str = Field(min_length=1)
    title: str = Field(min_length=1)


class TaskStatusInput(BaseModel):
    user_id: str = Field(min_length=1)
    status: str = Field(pattern="^(pending|in_progress|completed|failed|cancelled)$")


class ToolExecutionInput(BaseModel):
    user_id: str = Field(min_length=1)
    input: dict[str, object] = Field(default_factory=dict)


class ProjectInput(BaseModel):
    user_id: str = Field(min_length=1)
    path: str | None = Field(default=None, min_length=1)
    name: str | None = Field(default=None, min_length=1)


class ProjectNoteInput(BaseModel):
    user_id: str = Field(min_length=1)
    content: str = Field(min_length=1)
    kind: str = Field(pattern="^(summary|architecture|decision)$")


class MissionInput(BaseModel):
    user_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    purpose: str = Field(min_length=1)


class MissionUpdateInput(BaseModel):
    user_id: str = Field(min_length=1)
    title: str | None = Field(default=None, min_length=1)
    purpose: str | None = Field(default=None, min_length=1)
    status: str | None = None


class GoalInput(BaseModel):
    user_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = ""


class MilestoneInput(BaseModel):
    user_id: str = Field(min_length=1)
    title: str = Field(min_length=1)


class MilestoneUpdateInput(BaseModel):
    user_id: str = Field(min_length=1)
    title: str | None = Field(default=None, min_length=1)
    status: str | None = Field(
        default=None,
        pattern="^(pending|in_progress|completed|cancelled)$",
    )


class MissionLinkInput(BaseModel):
    user_id: str = Field(min_length=1)
    goal_id: str = Field(min_length=1)
    project_id: str | None = None
    task_id: str | None = None


class DecisionInput(BaseModel):
    user_id: str = Field(min_length=1)
    decision: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    outcome: str | None = None
    mission_id: str | None = None
    confidence: float = Field(default=0.7, ge=0, le=1)


class ProjectContextInput(BaseModel):
    user_id: str = Field(min_length=1)
    query: str = Field(min_length=1)
    limit: int = Field(default=10, ge=1, le=100)


class MutationRequest(BaseModel):
    user_id: str = Field(min_length=1)
    project_id: str = Field(min_length=1)
    path: str = Field(min_length=1)
    content: str | None = None


class ReplaceTextRequest(MutationRequest):
    old_text: str = Field(min_length=1)
    new_text: str
    replace_all: bool = False


class StructuredUpdateRequest(MutationRequest):
    updates: dict[str, object]


class ChangeSetActionRequest(BaseModel):
    user_id: str = Field(min_length=1)


class TerminalPreviewRequest(BaseModel):
    user_id: str = Field(min_length=1)
    project_id: str = Field(min_length=1)
    command: list[str] = Field(min_length=1)
    working_directory: str | None = None
    timeout_seconds: int = Field(default=60, ge=1, le=600)


class TerminalActionRequest(BaseModel):
    user_id: str = Field(min_length=1)


class PlanRequest(BaseModel):
    user_id: str = Field(min_length=1)
    project_id: str = Field(min_length=1)
    goal: str = Field(min_length=1)


class PlanActionRequest(BaseModel):
    user_id: str = Field(min_length=1)
    reason: str | None = None


class AutonomousExecutionRequest(BaseModel):
    user_id: str = Field(min_length=1)
    max_attempts: int = Field(default=2, ge=1, le=5)


class CodingSessionRequest(BaseModel):
    user_id: str = Field(min_length=1)
    project_id: str = Field(min_length=1)
    goal: str = Field(min_length=1)


class CodingFileChangeRequest(BaseModel):
    user_id: str = Field(min_length=1)
    path: str = Field(min_length=1)
    content: str


class CodingRefactorRequest(CodingFileChangeRequest):
    old_text: str = Field(min_length=1)


class CodingVerificationRequest(BaseModel):
    user_id: str = Field(min_length=1)
    command: list[str] = Field(min_length=1)


class CodingActionRequest(BaseModel):
    user_id: str = Field(min_length=1)


class VerifiedWorkflowRequest(BaseModel):
    user_id: str = Field(min_length=1)
    max_retries: int = Field(default=3, ge=0, le=3)


class RepairAnalysisRequest(BaseModel):
    user_id: str = Field(min_length=1)
    error: str = Field(min_length=1)
    command: list[str] | None = None


class RepairRunRequest(RepairAnalysisRequest):
    selected_suggestion: int = Field(default=0, ge=0)


class RuntimeGoalRequest(BaseModel):
    user_id: str = Field(min_length=1)
    project_id: str = Field(min_length=1)
    goal: str = Field(min_length=1)
    max_repair_attempts: int = Field(default=1, ge=0, le=3)


class AgentRequestInput(BaseModel):
    user_id: str = Field(min_length=1)
    message: str = Field(min_length=1)
    project_id: str | None = None
    tool_input: dict[str, object] | None = None
    runtime_id: str | None = None


class AttachmentInput(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=1, max_length=11_200_000)


class ExperienceRequestInput(AgentRequestInput):
    conversation_id: str | None = None
    attachments: list[AttachmentInput] = Field(default_factory=list, max_length=8)
    response_instruction: str | None = Field(default=None, pattern="^(regenerate|continue|longer|shorter)$")
    include_user_turn: bool = True


class ApprovalInput(BaseModel):
    user_id: str = Field(min_length=1)


class IntelligenceInferenceInput(BaseModel):
    prompt: str = Field(min_length=1)
    task: str | None = None
    intent: str | None = None
    system: str | None = None
    debate: bool = False


class CollaborationInput(BaseModel):
    prompt: str = Field(min_length=1)
    task: str | None = None
    intent: str | None = None
    context: str = ""


class OrchestrationInput(CollaborationInput):
    user_id: str | None = None
    project_id: str | None = None


class BenchmarkInput(BaseModel):
    prompts: list[str] = Field(min_length=1, max_length=20)
    task: str


class ActionInput(BaseModel):
    user_id: str = Field(min_length=1)
    action: str
    payload: dict[str, object] = {}
    project_id: str | None = None


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/identity")
def identity(request: Request) -> dict:
    return request.app.state.identity_service.get()


@router.get("/identity/creator")
def identity_creator(request: Request) -> dict:
    return request.app.state.identity_service.creator()


@router.get("/identity/mission")
def identity_mission(request: Request) -> dict[str, str]:
    return {"mission": request.app.state.identity_service.mission()}


@router.get("/identity/origin")
def identity_origin(request: Request) -> dict[str, str]:
    return {"origin": request.app.state.identity_service.origin()}


@router.get("/consciousness/summary")
def consciousness_summary(user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("memory.read", user_id)
    return request.app.state.consciousness_service.summary(user_id)


@router.get("/consciousness/insights")
def consciousness_insights(user_id: str, request: Request) -> list[dict]:
    _authorize_project("memory.read", user_id)
    return request.app.state.consciousness_service.refresh(user_id)["insights"]


@router.get("/consciousness/patterns")
def consciousness_patterns(user_id: str, request: Request) -> list[dict]:
    _authorize_project("memory.read", user_id)
    return request.app.state.consciousness_service.refresh(user_id)["patterns"]


@router.get("/consciousness/learnings")
def consciousness_learnings(user_id: str, request: Request) -> list[dict]:
    _authorize_project("memory.read", user_id)
    return request.app.state.consciousness_service.refresh(user_id)["learnings"]


@router.get("/consciousness/reasoning")
def consciousness_reasoning(user_id: str, request: Request) -> list[dict]:
    _authorize_project("memory.read", user_id)
    return request.app.state.consciousness_service.refresh(user_id)["reasoning"]


@router.get("/consciousness/awareness")
def consciousness_awareness(user_id: str, request: Request) -> dict:
    _authorize_project("memory.read", user_id)
    return request.app.state.consciousness_service.awareness(user_id)


@router.get("/world-awareness")
def world_awareness(user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("memory.read", user_id)
    return request.app.state.world_awareness.dashboard(user_id)


@router.post("/world-awareness/sync")
def world_awareness_sync(data: WorldAwarenessSyncInput, request: Request) -> dict[str, object]:
    _authorize_project("memory.write", data.user_id)
    return request.app.state.world_awareness.sync(data.user_id)


@router.get("/world-awareness/query")
def world_awareness_query(user_id: str, question: str, request: Request) -> dict[str, object]:
    _authorize_project("memory.read", user_id)
    return request.app.state.world_awareness.query(user_id, question)


@router.get("/growth")
def growth_report(user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("memory.read", user_id)
    return request.app.state.evolution_service.growth_report(user_id)


@router.get("/evolution/weekly")
def evolution_weekly(user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("memory.read", user_id)
    return request.app.state.evolution_service.report(user_id, "weekly")


@router.get("/evolution/monthly")
def evolution_monthly(user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("memory.read", user_id)
    return request.app.state.evolution_service.report(user_id, "monthly")


@router.get("/evolution/project")
def evolution_project(user_id: str, request: Request,
                      project_id: str | None = None) -> dict[str, object]:
    _authorize_project("memory.read", user_id)
    return request.app.state.evolution_service.project_report(user_id, project_id)


@router.get("/evolution/confidence")
def evolution_confidence(user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("memory.read", user_id)
    return request.app.state.evolution_service.confidence_report(user_id)


@router.post("/consciousness/decisions", status_code=201)
def create_consciousness_decision(data: DecisionInput, request: Request) -> dict[str, object]:
    _authorize_project("memory.write", data.user_id)
    decision_id = str(uuid4())
    request.app.state.database.insert_decision(
        decision_id, data.user_id, data.mission_id, data.decision,
        data.rationale, data.outcome, data.confidence,
    )
    return {
        "id": decision_id, "user_id": data.user_id, "mission_id": data.mission_id,
        "decision": data.decision, "rationale": data.rationale,
        "outcome": data.outcome, "confidence": data.confidence,
    }


@router.get("/events")
def events(request: Request, since_id: int = 0) -> list[dict[str, object]]:
    return request.app.state.event_bus.since(since_id)


@router.get("/jobs/{job_id}")
def get_job(job_id: str, user_id: str, request: Request) -> dict[str, object]:
    job = request.app.state.jobs.get(job_id, user_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return {
        "id": job.id, "kind": job.kind, "state": job.state.value,
        "attempts": job.attempts, "max_attempts": job.max_attempts,
        "error": job.error, "created_at": job.created_at.isoformat(),
        "updated_at": job.updated_at.isoformat(),
    }


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str, user_id: str, request: Request) -> dict[str, object]:
    try:
        job = request.app.state.jobs.cancel(job_id, user_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="job not found") from exc
    return {"id": job.id, "state": job.state.value, "error": job.error}


@router.get("/events/stream")
def event_stream(request: Request, since_id: int = 0) -> StreamingResponse:
    async def generate():
        cursor = since_id
        event_bus = request.app.state.event_bus
        loop = asyncio.get_running_loop()
        last_heartbeat = loop.time()
        sleep_fn = getattr(asyncio, "sleep", None)
        cancelled_err = getattr(asyncio, "CancelledError", Exception)
        try:
            while not await request.is_disconnected():
                if sleep_fn is not None and hasattr(event_bus, "since"):
                    batch = event_bus.since(cursor)
                    if not batch:
                        await sleep_fn(0.25)
                        batch = event_bus.since(cursor)
                else:
                    batch = await asyncio.to_thread(event_bus.wait_since, cursor, 1.0)
                if await request.is_disconnected():
                    return
                if not batch:
                    if loop.time() - last_heartbeat >= 15:
                        yield ": heartbeat\n\n"
                        last_heartbeat = loop.time()
                    continue
                for event in batch:
                    cursor = max(cursor, int(event["id"]))
                    yield f"id: {event['id']}\ndata: {json.dumps(event)}\n\n"
        except (cancelled_err, GeneratorExit):
            return

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/approvals")
def list_approvals(user_id: str, request: Request) -> list[dict[str, object]]:
    _authorize_project("project.read", user_id)
    pending = list(request.app.state.approval_expiry.list_pending(user_id))
    # Merge approval-gated Google Workspace actions (meetings, emails, tasks, docs) into Unified Approval Center
    try:
        google_actions = request.app.state.database.list_google_pending_actions(
            user_id, state="AWAITING_APPROVAL",
        )
        for act in google_actions:
            payload = act.get("payload") if isinstance(act.get("payload"), dict) else {}
            sched = str(payload.get("scheduled_at") or payload.get("start_iso") or "")
            summary = f"Google {str(act.get('service') or 'workspace').title()} · {act.get('action_type')}"
            if sched:
                summary += f" · {sched[:16].replace('T', ' ')}"
            pending.append({
                "id": str(act["id"]),
                "kind": "google_action",
                "service": str(act.get("service") or "google"),
                "action_type": str(act.get("action_type") or ""),
                "title": str(act.get("title") or "Google Workspace Action"),
                "summary": summary,
                "payload": payload,
                "state": "PENDING",
                "created_at": str(act.get("created_at") or ""),
            })
    except Exception:  # noqa: BLE001
        pass
    return pending


@router.post("/approvals/{approval_id}/approve")
def approve_approval(approval_id: str, data: ApprovalInput,
                     request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    _expire_due_approvals(request)
    # Check approval-gated Google Workspace actions first (gact-*)
    try:
        google_actions = request.app.state.database.list_google_pending_actions(
            data.user_id, state="AWAITING_APPROVAL",
        )
        g_item = next((row for row in google_actions if row["id"] == approval_id), None)
    except Exception:  # noqa: BLE001
        g_item = None
    if g_item is not None:
        try:
            executed = request.app.state.google_suite.approve_action(data.user_id, approval_id)
            request.app.state.event_bus.publish(
                "approval.approved",
                {"id": approval_id, "kind": "google_action", "service": g_item.get("service"), "user_id": data.user_id},
            )
            return {"status": "SUCCESS", "kind": "google_action", "id": approval_id, "result": executed}
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    item = next(
        (row for row in request.app.state.database.list_pending_approvals(data.user_id)
         if row["id"] == approval_id),
        None,
    )
    if item is None:
        raise HTTPException(status_code=404, detail="approval not found")
    try:
        if item["kind"] == "plan":
            request.app.state.planning_service.approve(approval_id, data.user_id)
        elif item["kind"] == "terminal":
            request.app.state.terminal_service.approve(approval_id, data.user_id)
        else:
            request.app.state.mutation_service.approve(approval_id, data.user_id)
        request.app.state.event_bus.publish(
            "approval.approved", {"id": approval_id, "kind": item["kind"], "user_id": data.user_id},
        )
        return {"status": "SUCCESS", "kind": item["kind"], "id": approval_id}
    except (LookupError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/approvals/{approval_id}/reject")
def reject_approval(approval_id: str, data: ApprovalInput,
                    request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    _expire_due_approvals(request)
    try:
        google_actions = request.app.state.database.list_google_pending_actions(
            data.user_id, state="AWAITING_APPROVAL",
        )
        g_item = next((row for row in google_actions if row["id"] == approval_id), None)
    except Exception:  # noqa: BLE001
        g_item = None
    if g_item is not None:
        request.app.state.google_suite.reject_action(data.user_id, approval_id)
        request.app.state.event_bus.publish(
            "approval.rejected", {"id": approval_id, "kind": "google_action", "user_id": data.user_id},
        )
        return {"status": "SUCCESS", "kind": "google_action", "id": approval_id}

    item = next(
        (row for row in request.app.state.database.list_pending_approvals(data.user_id)
         if row["id"] == approval_id),
        None,
    )
    if item is None:
        raise HTTPException(status_code=404, detail="approval not found")
    try:
        if item["kind"] == "terminal":
            request.app.state.terminal_service.reject(approval_id, data.user_id)
        elif item["kind"] == "changeset":
            request.app.state.mutation_service.reject(approval_id, data.user_id)
        else:
            raise ValueError("plan rejection is not supported; use plan review")
        request.app.state.event_bus.publish(
            "approval.rejected", {"id": approval_id, "kind": item["kind"], "user_id": data.user_id},
        )
        return {"status": "SUCCESS", "kind": item["kind"], "id": approval_id}
    except (LookupError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/executions")
def list_executions(user_id: str, request: Request) -> list[dict[str, object]]:
    _authorize_project("project.read", user_id)
    return [
        _terminal_response(item)
        for item in request.app.state.database.list_terminal_history_for_user(user_id)
    ]


@router.post("/projects/{project_id}/repairs/analyze")
def analyze_repair(project_id: str, data: RepairAnalysisRequest,
                   request: Request) -> dict[str, object]:
    _authorize_project("project.read", data.user_id)
    request.app.state.project_service.get(project_id, data.user_id)
    history = request.app.state.repair_engine.history(project_id, data.user_id)
    category = request.app.state.repair_engine.classify(data.error, data.command)
    suggestions = request.app.state.repair_engine.suggest(data.error, data.command, history)
    return {
        "category": category.value,
        "suggestions": [
            {"description": item.description, "command": item.command,
             "confidence": item.confidence, "evidence": item.evidence}
            for item in suggestions
        ],
        "success_rate": request.app.state.repair_engine.success_rate(project_id, data.user_id),
    }


@router.post("/projects/{project_id}/repairs/run")
def run_repair(project_id: str, data: RepairRunRequest,
               request: Request) -> dict[str, object]:
    """Create an approval-safe repair proposal; it never mutates files by itself."""
    _authorize_project("project.read", data.user_id)
    request.app.state.project_service.get(project_id, data.user_id)
    history = request.app.state.repair_engine.history(project_id, data.user_id)
    suggestions = request.app.state.repair_engine.suggest(data.error, data.command, history)
    if data.selected_suggestion >= len(suggestions):
        raise HTTPException(status_code=422, detail="selected repair suggestion does not exist")
    selected = suggestions[data.selected_suggestion]
    record = request.app.state.repair_engine.record(
        project_id, data.user_id, data.error, selected.description,
        "PROPOSED", selected.confidence,
    )
    return {
        "status": "AWAITING_APPROVAL",
        "repair_id": record.id,
        "suggestion": {
            "description": selected.description, "command": selected.command,
            "confidence": selected.confidence, "evidence": selected.evidence,
        },
    }


@router.get("/repairs/{repair_id}")
def get_repair(repair_id: str, user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("project.read", user_id)
    record = request.app.state.repair_engine.get(repair_id, user_id)
    if record is None:
        raise HTTPException(status_code=404, detail="repair record not found")
    return record.__dict__ | {"category": record.category.value}


@router.get("/projects/{project_id}/repairs")
def repair_history(project_id: str, user_id: str, request: Request,
                   limit: int = 50) -> dict[str, object]:
    _authorize_project("project.read", user_id)
    request.app.state.project_service.get(project_id, user_id)
    records = request.app.state.repair_engine.history(project_id, user_id, limit)
    return {
        "success_rate": request.app.state.repair_engine.success_rate(project_id, user_id),
        "records": [record.__dict__ | {"category": record.category.value} for record in records],
    }


@router.post("/actions")
def dispatch_action(data: ActionInput, request: Request) -> dict[str, object]:
    try:
        command = ActionCommand(
            ActionType(data.action), data.user_id, data.payload, data.project_id,
        )
        result = request.app.state.action_dispatcher.dispatch(command)
        return {
            "outcome": result.outcome.value,
            "action": result.action.value,
            "message": result.message,
            "data": result.data,
            "error": result.error,
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _experience_options(
    data: ExperienceRequestInput,
    attachments: list[dict[str, str]],
) -> dict[str, object]:
    options: dict[str, object] = {}
    if attachments:
        options["attachments"] = attachments
    if data.response_instruction is not None:
        options["response_instruction"] = data.response_instruction
    if not data.include_user_turn:
        options["include_user_turn"] = False
    return options


@router.post("/experience/requests")
def handle_experience_request(data: ExperienceRequestInput,
                              request: Request) -> dict[str, object]:
    try:
        attachments, _ = extract_attachments([
            item.model_dump() for item in data.attachments
        ])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    approvals_before = _approval_snapshot(request, data.user_id)
    try:
        response = request.app.state.experience.handle(
            data.user_id, data.message, data.project_id, data.conversation_id,
            data.tool_input, data.runtime_id,
            **_experience_options(data, attachments),
        )
        return _agent_response(response)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        _publish_approval_changes(request, data.user_id, approvals_before)


@router.post("/experience/stream")
def stream_experience_request(data: ExperienceRequestInput,
                              request: Request) -> StreamingResponse:
    try:
        attachments, _ = extract_attachments([
            item.model_dump() for item in data.attachments
        ])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    def body():
        approvals_before = _approval_snapshot(request, data.user_id)
        try:
            for event in request.app.state.experience.stream(
                data.user_id, data.message, data.project_id, data.conversation_id,
                data.tool_input, data.runtime_id,
                **_experience_options(data, attachments),
            ):
                yield json.dumps({
                    "event_type": event.event_type,
                    "message": event.message,
                    "data": event.data,
                }) + "\n"
        except Exception as exc:  # noqa: BLE001 - convert stream failures to client-visible events
            yield json.dumps({
                "event_type": "error", "message": str(exc), "data": {},
            }) + "\n"
        finally:
            _publish_approval_changes(request, data.user_id, approvals_before)

    return StreamingResponse(body(), media_type="application/x-ndjson")


@router.post("/experience/runtime/{runtime_id}/approve")
def approve_experience_runtime(runtime_id: str, data: ApprovalInput,
                                request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        return _runtime_session_response(
            request.app.state.experience_approvals.approve_runtime(
                runtime_id, data.user_id,
            )
        )
    except (RuntimeNotFoundError, RuntimeStateError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/experience/coding-actions/{action_id}/approve")
def approve_experience_action(action_id: str, data: ApprovalInput,
                               request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        return _coding_action_response(
            request.app.state.experience_approvals.approve_action(
                action_id, data.user_id,
            )
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/experience/coding-actions/{action_id}/reject")
def reject_experience_action(action_id: str, data: ApprovalInput,
                              request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        return _coding_action_response(
            request.app.state.coding_agent.reject_action(action_id, data.user_id)
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/agent/requests")
def handle_agent_request(data: AgentRequestInput, request: Request) -> dict[str, object]:
    try:
        return _agent_response(
            request.app.state.omnis_agent.handle(
                data.user_id, data.message, data.project_id, data.tool_input,
                data.runtime_id,
            )
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (IntegrationRequestError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/agent/requests/{request_id}")
def get_agent_request(request_id: str, user_id: str,
                      request: Request) -> dict[str, object]:
    try:
        return _agent_request_response(
            request.app.state.omnis_agent.get_request(request_id, user_id),
        )
    except IntegrationRequestNotFoundError as exc:
        raise HTTPException(status_code=404, detail="agent request not found") from exc


@router.get("/agent/requests/{request_id}/explainability")
def get_agent_explainability(request_id: str, user_id: str,
                             request: Request) -> dict[str, object]:
    try:
        item = request.app.state.omnis_agent.get_request(request_id, user_id)
        response = item.response or {}
        if not isinstance(response, dict) or not response.get("explainability"):
            raise HTTPException(status_code=404, detail="explainability trace not available")
        return response["explainability"]
    except IntegrationRequestNotFoundError as exc:
        raise HTTPException(status_code=404, detail="agent request not found") from exc


@router.post("/plans", status_code=201)
def create_plan(plan: PlanRequest, request: Request) -> dict[str, object]:
    _authorize_project("project.write", plan.user_id)
    try:
        return _plan_response(request.app.state.planning_service.create(
            plan.project_id, plan.user_id, plan.goal,
        ))
    except (ValueError, PermissionError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/plans")
def list_plans(project_id: str, user_id: str, request: Request) -> list[dict[str, object]]:
    _authorize_project("project.read", user_id)
    try:
        return [
            _plan_response(item)
            for item in request.app.state.planning_service.list(project_id, user_id)
        ]
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail="project not found") from exc


@router.get("/plans/{plan_id}")
def get_plan(plan_id: str, user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("project.read", user_id)
    try:
        return _plan_response(request.app.state.planning_service.get(plan_id, user_id))
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=404, detail="plan not found") from exc


@router.post("/plans/{plan_id}/submit")
def submit_plan(plan_id: str, action: PlanActionRequest,
                request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    _expire_due_approvals(request)
    try:
        return _plan_response(request.app.state.planning_service.submit(plan_id, action.user_id))
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=404, detail="plan not found") from exc
    except PlanStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/plans/{plan_id}/approve")
def approve_plan(plan_id: str, action: PlanActionRequest,
                 request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    _expire_due_approvals(request)
    try:
        return _plan_response(request.app.state.planning_service.approve(plan_id, action.user_id))
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=404, detail="plan not found") from exc
    except PlanStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/plans/{plan_id}/execute")
def execute_plan(plan_id: str, action: PlanActionRequest,
                 request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    _expire_due_approvals(request)
    try:
        return _plan_response(request.app.state.plan_execution_service.execute(
            plan_id, action.user_id,
        ))
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=404, detail="plan not found") from exc
    except PlanStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/plans/{plan_id}/checkpoint")
def checkpoint_plan(plan_id: str, step_id: str, user_id: str,
                    request: Request) -> dict[str, object]:
    _authorize_project("project.write", user_id)
    try:
        return _plan_response(request.app.state.planning_service.checkpoint(
            plan_id, user_id, step_id,
        ))
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=404, detail="plan not found") from exc
    except (PlanStateError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/plans/{plan_id}/replan")
def replan_plan(plan_id: str, action: PlanActionRequest,
                request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    try:
        return _plan_response(request.app.state.planning_service.replan(
            plan_id, action.user_id, action.reason or "manual replan",
        ))
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=404, detail="plan not found") from exc
    except PlanStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/plans/{plan_id}/review")
def review_plan(plan_id: str, user_id: str, request: Request) -> list[str]:
    _authorize_project("project.read", user_id)
    try:
        return request.app.state.planning_service.review(plan_id, user_id)
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=404, detail="plan not found") from exc


@router.post("/coding/sessions", status_code=201)
def create_coding_session(data: CodingSessionRequest, request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        return _coding_session_response(request.app.state.coding_agent.create(
            data.project_id, data.user_id, data.goal,
        ))
    except (CodingWorkflowError, PermissionError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/coding/sessions/{session_id}")
def get_coding_session(session_id: str, user_id: str,
                       request: Request) -> dict[str, object]:
    _authorize_project("project.read", user_id)
    try:
        return _coding_session_response(request.app.state.coding_agent.get(
            session_id, user_id,
        ))
    except CodingSessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="coding session not found") from exc


@router.post("/coding/sessions/{session_id}/analyze")
def analyze_coding_session(session_id: str, action: CodingActionRequest,
                           request: Request) -> dict[str, object]:
    _authorize_project("project.read", action.user_id)
    try:
        return _coding_session_response(request.app.state.coding_agent.analyze(
            session_id, action.user_id,
        ))
    except CodingSessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="coding session not found") from exc
    except CodingWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/coding/sessions/{session_id}/plan")
def plan_coding_session(session_id: str, action: CodingActionRequest,
                        request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    try:
        return _coding_session_response(request.app.state.coding_agent.plan(
            session_id, action.user_id,
        ))
    except CodingSessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="coding session not found") from exc
    except CodingWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/coding/sessions/{session_id}/submit")
def submit_coding_session(session_id: str, action: CodingActionRequest,
                          request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    try:
        return _coding_session_response(request.app.state.coding_agent.submit(
            session_id, action.user_id,
        ))
    except CodingSessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="coding session not found") from exc
    except CodingWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/coding/sessions/{session_id}/approve")
def approve_coding_session(session_id: str, action: CodingActionRequest,
                           request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    try:
        return _coding_session_response(request.app.state.coding_agent.approve(
            session_id, action.user_id,
        ))
    except CodingSessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="coding session not found") from exc
    except CodingWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/coding/sessions/{session_id}/file-change", status_code=201)
def propose_coding_file_change(session_id: str, data: CodingFileChangeRequest,
                               request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        return _coding_action_response(request.app.state.coding_agent.propose_file_change(
            session_id, data.user_id, data.path, data.content,
        ))
    except (CodingSessionNotFoundError, CodingWorkflowError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/coding/sessions/{session_id}/edit", status_code=201)
def propose_coding_edit(session_id: str, data: CodingFileChangeRequest,
                        request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        return _coding_action_response(request.app.state.coding_agent.propose_edit(
            session_id, data.user_id, data.path, data.content,
        ))
    except (CodingSessionNotFoundError, CodingWorkflowError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/coding/sessions/{session_id}/refactor", status_code=201)
def propose_coding_refactor(session_id: str, data: CodingRefactorRequest,
                            request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        return _coding_action_response(request.app.state.coding_agent.propose_refactor(
            session_id, data.user_id, data.path, data.old_text, data.content,
        ))
    except (CodingSessionNotFoundError, CodingWorkflowError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/coding/sessions/{session_id}/verification", status_code=201)
def propose_coding_verification(session_id: str, data: CodingVerificationRequest,
                                request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        return _coding_action_response(request.app.state.coding_agent.propose_verification(
            session_id, data.user_id, data.command,
        ))
    except (CodingSessionNotFoundError, CodingWorkflowError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/coding/sessions/{session_id}/quality-gates", status_code=201)
def create_quality_gates(session_id: str, action: CodingActionRequest,
                         request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    try:
        gates = request.app.state.verified_coding.quality_gates(session_id, action.user_id)
        return {"session_id": session_id, "gates": [
            {"phase": gate.phase.value, "command": gate.command, "action_id": gate.action_id}
            for gate in gates
        ]}
    except (CodingSessionNotFoundError, CodingWorkflowError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/coding/sessions/{session_id}/verified-execute")
def execute_verified_coding(session_id: str, action: VerifiedWorkflowRequest,
                            request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    try:
        report = request.app.state.verified_coding.execute_verified(
            session_id, action.user_id, action.max_retries,
        )
        return {
            "session_id": report.session_id, "status": report.status,
            "phase": report.phase.value, "gates": report.gates,
            "failure": report.failure, "rolled_back": report.rolled_back,
        }
    except CodingSessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="coding session not found") from exc
    except CodingWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/coding/sessions/{session_id}/actions")
def list_coding_actions(session_id: str, user_id: str,
                        request: Request) -> list[dict[str, object]]:
    _authorize_project("project.read", user_id)
    try:
        return [
            _coding_action_response(item)
            for item in request.app.state.coding_agent.actions(session_id, user_id)
        ]
    except CodingSessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="coding session not found") from exc


@router.post("/coding/actions/{action_id}/approve")
def approve_coding_action(action_id: str, data: CodingActionRequest,
                          request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        return _coding_action_response(request.app.state.coding_agent.approve_action(
            action_id, data.user_id,
        ))
    except CodingWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/coding/sessions/{session_id}/execute")
def execute_coding_session(session_id: str, data: CodingActionRequest,
                           request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        return _coding_session_response(request.app.state.coding_agent.execute(
            session_id, data.user_id,
        ))
    except CodingSessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="coding session not found") from exc
    except CodingWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/coding/sessions/{session_id}/rollback")
def rollback_coding_session(session_id: str, data: CodingActionRequest,
                            request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        return _coding_session_response(request.app.state.coding_agent.rollback(
            session_id, data.user_id,
        ))
    except CodingSessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="coding session not found") from exc
    except CodingWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/runtime", status_code=201)
def start_runtime(data: RuntimeGoalRequest, request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        return _runtime_session_response(request.app.state.omnis_runtime.start(
            data.project_id, data.user_id, data.goal, data.max_repair_attempts,
        ))
    except (RuntimeStateError, PermissionError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/runtime/{runtime_id}/prepare")
def prepare_runtime(runtime_id: str, action: CodingActionRequest,
                    request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    try:
        return _runtime_session_response(request.app.state.omnis_runtime.prepare(
            runtime_id, action.user_id,
        ))
    except RuntimeNotFoundError as exc:
        raise HTTPException(status_code=404, detail="runtime session not found") from exc
    except (RuntimeStateError, CodingWorkflowError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/runtime/{runtime_id}/approve")
def approve_runtime(runtime_id: str, action: CodingActionRequest,
                    request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    try:
        return _runtime_session_response(request.app.state.omnis_runtime.approve(
            runtime_id, action.user_id,
        ))
    except RuntimeNotFoundError as exc:
        raise HTTPException(status_code=404, detail="runtime session not found") from exc
    except (RuntimeStateError, CodingWorkflowError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/runtime/{runtime_id}/execute")
def execute_runtime(runtime_id: str, action: CodingActionRequest,
                    request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    _expire_due_approvals(request)
    try:
        return _runtime_session_response(request.app.state.omnis_runtime.execute(
            runtime_id, action.user_id,
        ))
    except RuntimeNotFoundError as exc:
        raise HTTPException(status_code=404, detail="runtime session not found") from exc
    except RuntimeStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/runtime/{runtime_id}/tick")
def tick_runtime(runtime_id: str, action: CodingActionRequest,
                 request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    try:
        return _runtime_session_response(request.app.state.agent_loop.tick(
            runtime_id, action.user_id,
        ))
    except RuntimeNotFoundError as exc:
        raise HTTPException(status_code=404, detail="runtime session not found") from exc
    except (RuntimeStateError, CodingWorkflowError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/runtime/{runtime_id}")
def get_runtime(runtime_id: str, user_id: str,
                request: Request) -> dict[str, object]:
    _authorize_project("project.read", user_id)
    try:
        return _runtime_session_response(request.app.state.omnis_runtime.get(
            runtime_id, user_id,
        ))
    except RuntimeNotFoundError as exc:
        raise HTTPException(status_code=404, detail="runtime session not found") from exc


@router.get("/runtimes")
def list_runtimes(user_id: str, request: Request) -> list[dict[str, object]]:
    _authorize_project("project.read", user_id)
    return [
        _runtime_session_response(session)
        for session in request.app.state.omnis_runtime.list_for_user(user_id)
    ]


@router.get("/runtime/{runtime_id}/events")
def runtime_events(runtime_id: str, user_id: str,
                   request: Request) -> list[dict[str, object]]:
    _authorize_project("project.read", user_id)
    try:
        return [
            _runtime_event_response(event)
            for event in request.app.state.omnis_runtime.events(runtime_id, user_id)
        ]
    except RuntimeNotFoundError as exc:
        raise HTTPException(status_code=404, detail="runtime session not found") from exc


@router.post("/plans/{plan_id}/autonomous-execution", status_code=201)
def start_autonomous_execution(
    plan_id: str, action: AutonomousExecutionRequest, request: Request,
) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    try:
        run = request.app.state.execution_coordinator.start(
            plan_id, action.user_id, action.max_attempts,
        )
        return _execution_run_response(run)
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=404, detail="plan not found") from exc
    except (PlanStateError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/executions/{run_id}")
def get_autonomous_execution(run_id: str, user_id: str,
                             request: Request) -> dict[str, object]:
    _authorize_project("project.read", user_id)
    try:
        return _execution_run_response(
            request.app.state.execution_coordinator.get(run_id, user_id),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="execution not found") from exc


@router.post("/executions/{run_id}/resume")
def resume_autonomous_execution(run_id: str, action: PlanActionRequest,
                                request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    try:
        return _execution_run_response(
            request.app.state.execution_coordinator.resume(run_id, action.user_id),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="execution not found") from exc
    except PlanStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/executions/{run_id}/events")
def autonomous_execution_events(run_id: str, user_id: str,
                                request: Request) -> list[dict[str, object]]:
    _authorize_project("project.read", user_id)
    try:
        return [
            _execution_event_response(event)
            for event in request.app.state.execution_coordinator.events(run_id, user_id)
        ]
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="execution not found") from exc


@router.get("/tools")
def list_tools(request: Request) -> list[dict[str, object]]:
    contracts = request.app.state.tool_registry.list() + request.app.state.mutation_registry.list()
    return [
        {
            "name": contract.name,
            "description": contract.description,
            "input_schema": contract.input_schema,
            "output_schema": contract.output_schema,
            "risk_classification": contract.risk_classification,
            "destructive": contract.destructive,
        }
        for contract in contracts
    ]


@router.post("/tools/{tool_name}/execute")
def execute_tool(tool_name: str, execution: ToolExecutionInput, request: Request) -> dict[str, object]:
    try:
        return request.app.state.tool_service.execute(
            tool_name, execution.user_id, execution.input,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ToolExecutionError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/tools/audit")
def list_tool_audit(user_id: str, request: Request) -> list[dict[str, object]]:
    decision = _authorization.authorize("tool.list", user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    return request.app.state.database.list_tool_audit(user_id)


@router.post("/terminal/preview", status_code=201)
def preview_terminal(request_data: TerminalPreviewRequest, request: Request) -> dict[str, object]:
    _authorize_project("project.write", request_data.user_id)
    try:
        execution = request.app.state.terminal_service.preview(
            request_data.project_id, request_data.user_id, request_data.command,
            request_data.working_directory, request_data.timeout_seconds,
        )
        return _terminal_response(execution)
    except (TerminalValidationError, PermissionError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/execution/run", status_code=201)
def preview_execution(request_data: TerminalPreviewRequest, request: Request) -> dict[str, object]:
    return preview_terminal(request_data, request)


@router.get("/terminal/history")
def terminal_history(project_id: str, user_id: str, request: Request) -> list[dict[str, object]]:
    _authorize_project("project.read", user_id)
    return [
        _terminal_response(item)
        for item in request.app.state.terminal_service.history(project_id, user_id)
    ]


@router.get("/execution/history")
def execution_history(user_id: str, request: Request,
                      project_id: str | None = None) -> list[dict[str, object]]:
    _authorize_project("project.read", user_id)
    if project_id:
        executions = request.app.state.terminal_service.history(project_id, user_id)
    else:
        executions = request.app.state.database.list_terminal_history_for_user(user_id)
    return [_terminal_response(item) for item in executions]


@router.get("/terminal/{execution_id}/logs")
def terminal_logs(execution_id: str, user_id: str, request: Request) -> list[dict[str, str]]:
    _authorize_project("project.read", user_id)
    try:
        return request.app.state.terminal_service.logs(execution_id, user_id)
    except TerminalExecutionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="execution not found") from exc


@router.get("/terminal/{execution_id}")
def get_terminal_execution(execution_id: str, user_id: str,
                           request: Request) -> dict[str, object]:
    _authorize_project("project.read", user_id)
    try:
        return _terminal_response(request.app.state.terminal_service.get(execution_id, user_id))
    except TerminalExecutionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="execution not found") from exc


@router.post("/terminal/{execution_id}/approve")
def approve_terminal(execution_id: str, action: TerminalActionRequest,
                     request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    _expire_due_approvals(request)
    try:
        return _terminal_response(request.app.state.terminal_service.approve(
            execution_id, action.user_id,
        ))
    except TerminalExecutionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="execution not found") from exc
    except TerminalValidationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/terminal/{execution_id}/reject")
def reject_terminal(execution_id: str, action: TerminalActionRequest,
                    request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    try:
        return _terminal_response(request.app.state.terminal_service.reject(
            execution_id, action.user_id,
        ))
    except TerminalExecutionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="execution not found") from exc


@router.post("/terminal/{execution_id}/execute")
def execute_terminal(execution_id: str, action: TerminalActionRequest,
                     request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    _expire_due_approvals(request)
    try:
        return _terminal_response(request.app.state.terminal_service.execute(
            execution_id, action.user_id,
        ))
    except TerminalExecutionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="execution not found") from exc
    except TerminalValidationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/terminal/{execution_id}/cancel")
def cancel_terminal(execution_id: str, action: TerminalActionRequest,
                    request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    try:
        return _terminal_response(request.app.state.terminal_service.cancel(
            execution_id, action.user_id,
        ))
    except TerminalExecutionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="execution not found") from exc
    except TerminalValidationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/projects", status_code=201)
def register_project(project: ProjectInput, request: Request) -> dict[str, object]:
    _authorize_project("project.write", project.user_id)
    try:
        if project.path:
            result = request.app.state.project_service.register(project.user_id, project.path)
        elif project.name:
            result = request.app.state.project_service.create_named(
                project.user_id, project.name, get_settings().projects_root,
            )
        else:
            raise ValueError("path or name is required")
        request.app.state.event_bus.publish(
            "project.created", {"id": result.id, "name": result.name, "user_id": project.user_id},
        )
        return _project_response(result)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _mission_response(mission, request: Request | None = None) -> dict[str, object]:
    response = {
        "id": mission.id, "user_id": mission.user_id, "title": mission.title,
        "purpose": mission.purpose, "status": mission.status,
        "created_at": mission.created_at, "updated_at": mission.updated_at,
    }
    if request is not None:
        response["strategic_context"] = request.app.state.strategic_intelligence.assess(
            user_id=mission.user_id,
            kind="mission_update",
            title=mission.title,
            content=f"{mission.purpose} Status: {mission.status}.",
            source="OMNIS mission registry",
            confidence=1.0,
            importance=0.8,
            mission_id=mission.id,
            record_id=mission.id,
            timestamp=mission.updated_at.isoformat(),
        )
    return response


def _goal_response(goal) -> dict[str, object]:
    return {
        "id": goal.id, "mission_id": goal.mission_id, "user_id": goal.user_id,
        "title": goal.title, "description": goal.description, "status": goal.status,
        "created_at": goal.created_at, "updated_at": goal.updated_at,
    }


def _milestone_response(milestone) -> dict[str, object]:
    return {
        "id": milestone.id,
        "goal_id": milestone.goal_id,
        "mission_id": milestone.mission_id,
        "user_id": milestone.user_id,
        "title": milestone.title,
        "status": milestone.status,
        "created_at": milestone.created_at,
        "updated_at": milestone.updated_at,
    }


@router.get("/missions")
def list_missions(user_id: str, request: Request) -> list[dict[str, object]]:
    _authorize_project("project.read", user_id)
    return [_mission_response(item, request) for item in request.app.state.mission_service.list(user_id)]


@router.post("/missions", status_code=201)
def create_mission(data: MissionInput, request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        mission = request.app.state.mission_service.create(data.user_id, data.title, data.purpose)
        request.app.state.event_bus.publish("mission.created", {
            "id": mission.id, "user_id": data.user_id,
        })
        return _mission_response(mission, request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/missions/{mission_id}")
def get_mission(mission_id: str, user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("project.read", user_id)
    try:
        snapshot = request.app.state.mission_service.snapshot(mission_id, user_id)
        return {
            "mission": _mission_response(snapshot["mission"], request),
            "goals": [_goal_response(goal) for goal in snapshot["goals"]],
            "milestones": [
                _milestone_response(item) for item in snapshot["milestones"]
            ],
            "progress": snapshot["progress"],
            "bottleneck": snapshot["bottleneck"],
            "next_action": snapshot["next_action"],
        }
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="mission not found") from exc


@router.patch("/missions/{mission_id}")
def update_mission(mission_id: str, data: MissionUpdateInput,
                   request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        mission = request.app.state.mission_service.update(
            mission_id, data.user_id, data.title, data.purpose, data.status,
        )
        return _mission_response(mission, request)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="mission not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/missions/{mission_id}/progress")
def mission_progress(mission_id: str, user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("project.read", user_id)
    try:
        return request.app.state.mission_service.snapshot(mission_id, user_id)["progress"]
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="mission not found") from exc


@router.get("/missions/{mission_id}/next-action")
def mission_next_action(mission_id: str, user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("project.read", user_id)
    try:
        snapshot = request.app.state.mission_service.snapshot(mission_id, user_id)
        return {"bottleneck": snapshot["bottleneck"], "next_action": snapshot["next_action"]}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="mission not found") from exc


@router.post("/missions/{mission_id}/goals", status_code=201)
def create_goal(mission_id: str, data: GoalInput, request: Request) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        return _goal_response(request.app.state.mission_service.create_goal(
            mission_id, data.user_id, data.title, data.description,
        ))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="mission not found") from exc


@router.post("/missions/{mission_id}/goals/{goal_id}/milestones", status_code=201)
def create_milestone(
    mission_id: str, goal_id: str, data: MilestoneInput, request: Request,
) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        milestone = request.app.state.mission_service.create_milestone(
            mission_id, goal_id, data.user_id, data.title,
        )
        request.app.state.event_bus.publish(
            "mission.milestone.created",
            {"id": milestone.id, "mission_id": mission_id, "user_id": data.user_id},
        )
        return _milestone_response(milestone)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="mission or goal not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.patch("/missions/{mission_id}/milestones/{milestone_id}")
def update_milestone(
    mission_id: str, milestone_id: str, data: MilestoneUpdateInput, request: Request,
) -> dict[str, object]:
    _authorize_project("project.write", data.user_id)
    try:
        milestone = request.app.state.mission_service.update_milestone(
            mission_id, milestone_id, data.user_id,
            title=data.title, status=data.status,
        )
        request.app.state.event_bus.publish(
            "mission.milestone.updated",
            {"id": milestone.id, "mission_id": mission_id, "user_id": data.user_id},
        )
        return _milestone_response(milestone)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="mission or milestone not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/missions/{mission_id}/links", status_code=204)
def link_mission_item(mission_id: str, data: MissionLinkInput, request: Request) -> None:
    _authorize_project("project.write", data.user_id)
    try:
        if data.project_id:
            request.app.state.mission_service.link_project(
                mission_id, data.goal_id, data.project_id, data.user_id,
            )
        elif data.task_id:
            request.app.state.mission_service.link_task(
                mission_id, data.goal_id, data.task_id, data.user_id,
            )
        else:
            raise ValueError("project_id or task_id is required")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _project_fullstack_meta(project, request: Request) -> dict[str, object]:
    import json as _json
    from pathlib import Path as _Path

    root = _Path(project.root_path)
    is_fullstack = (root / "backend" / "server.py").is_file()
    meta: dict[str, object] = {
        "is_fullstack": is_fullstack,
        "generation_mode": None,
        "generation_type": None,
        "architecture_summary": None,
        "model_used": None,
        "live_app_running": False,
        "live_app_url": None,
        "live_app_port": None,
    }
    arch_file = root / "architecture.json"
    if arch_file.is_file():
        try:
            loaded = _json.loads(arch_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                meta["generation_mode"] = loaded.get("generation_mode")
                meta["generation_type"] = loaded.get("generation_type")
                meta["architecture_summary"] = loaded.get("architecture_summary")
                meta["model_used"] = loaded.get("model_used") or loaded.get("architect_model")
        except Exception:  # noqa: BLE001, S110
            pass
    manifest_file = root / "project_manifest.json"
    if manifest_file.is_file():
        try:
            manifest_data = json.loads(manifest_file.read_text(encoding="utf-8"))
            if isinstance(manifest_data, dict):
                for key in (
                    "project_name",
                    "project_brief",
                    "domain",
                    "tagline",
                    "entity_count",
                    "relationship_count",
                    "design_score",
                    "domain_score",
                    "workflow_score",
                    "model_used",
                ):
                    if manifest_data.get(key) is not None:
                        meta[key] = manifest_data.get(key)
        except Exception:  # noqa: BLE001, S110
            pass
    runner = getattr(request.app.state, "live_app_runner", None)
    if runner is not None and is_fullstack:
        st = runner.status(project.id)
        meta["live_app_running"] = bool(st.get("running"))
        meta["live_app_url"] = st.get("url")
        meta["live_app_port"] = st.get("port")
    return meta


@router.get("/projects")
def list_projects(user_id: str, request: Request) -> list[dict[str, object]]:
    _authorize_project("project.read", user_id)
    return [
        {
            **_project_response(project),
            **_project_fullstack_meta(project, request),
            "strategic_context": request.app.state.strategic_intelligence.assess(
                user_id=user_id,
                kind="repository_fact",
                title=f"Repository: {project.name}",
                content=project.summary or project.root_path,
                source="registered_project",
                confidence=0.85,
                importance=0.7,
                project_id=project.id,
            ),
        }
        for project in request.app.state.project_service.list(user_id)
    ]


@router.delete("/projects/{project_id}", status_code=204)
def unregister_project(project_id: str, user_id: str, request: Request) -> None:
    _authorize_project("project.write", user_id)
    try:
        runner = getattr(request.app.state, "live_app_runner", None)
        if runner is not None:
            runner.stop(project_id)
        request.app.state.project_service.unregister(project_id, user_id)
        request.app.state.event_bus.publish(
            "project.deleted", {"id": project_id, "user_id": user_id},
        )
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail="project not found") from exc


@router.post("/projects/{project_id}/active")
async def set_active_project(
    project_id: str, request: Request, user_id: str | None = None,
) -> dict[str, object]:
    payload = await _read_json_body(request)
    resolved_user_id = _resolve_user_id(request, user_id, payload)
    _authorize_project("project.write", resolved_user_id)
    try:
        result = request.app.state.project_service.set_active(project_id, resolved_user_id)
        request.app.state.event_bus.publish(
            "project.activated", {"id": project_id, "user_id": resolved_user_id},
        )
        omniroute_engine = getattr(request.app.state, "omniroute_engine", None)
        if omniroute_engine is not None:
            try:
                omniroute_engine.sync_project_context(
                    project_id=str(result.id),
                    project_name=str(result.name),
                )
            except Exception:  # noqa: BLE001
                pass
        return _project_response(result)
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail="project not found") from exc


@router.post("/projects/{project_id}/analyze")
async def analyze_project(
    project_id: str, request: Request, user_id: str | None = None,
) -> dict[str, object]:
    payload = await _read_json_body(request)
    resolved_user_id = _resolve_user_id(request, user_id, payload)
    _authorize_project("project.read", resolved_user_id)
    try:
        analysis = request.app.state.project_service.analyze(project_id, resolved_user_id)
        response = _analysis_response(analysis)
        response["strategic_context"] = request.app.state.strategic_intelligence.assess(
            user_id=resolved_user_id,
            kind="repository_fact",
            title=f"Repository profile: {analysis.name}",
            content=analysis.summary(),
            source="repository_index",
            confidence=0.9,
            importance=0.8,
            project_id=project_id,
        )
        return response
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail="project not found") from exc


@router.get("/projects/{project_id}/summary")
def project_summary(project_id: str, user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("project.read", user_id)
    try:
        analysis = request.app.state.project_service.analyze(project_id, user_id)
        project = request.app.state.project_service.generate_summary(project_id, user_id)
        response = {
            **_project_response(project),
            "framework": analysis.frameworks[0] if analysis.frameworks else None,
            "language": analysis.languages[0] if analysis.languages else None,
            "package_manager": (
                analysis.package_managers[0] if analysis.package_managers else None
            ),
            "entry_points": analysis.entry_points,
            "dependencies": [dependency.name for dependency in analysis.dependencies],
            "components": sum(
                1 for symbol in analysis.symbols
                if symbol.kind in {"class", "export"}
            ),
            "services": sum(1 for symbol in analysis.symbols if symbol.kind == "function"),
            "routes": sum(1 for symbol in analysis.symbols if symbol.kind == "route"),
        }
        response["strategic_context"] = request.app.state.strategic_intelligence.assess(
            user_id=user_id,
            kind="repository_fact",
            title=f"Repository profile: {project.name}",
            content=analysis.summary(),
            source="repository_index",
            confidence=0.9,
            importance=0.8,
            project_id=project_id,
        )
        return response
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail="project not found") from exc


@router.get("/projects/{project_id}/architecture")
def project_architecture(project_id: str, user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("project.read", user_id)
    try:
        architecture = request.app.state.project_service.architecture(project_id, user_id)
        architecture["strategic_context"] = request.app.state.strategic_intelligence.assess(
            user_id=user_id,
            kind="repository_fact",
            title="Repository architecture",
            content=f"{len(architecture.get('edges', []))} dependency edges and "
                    f"{len(architecture.get('dependencies', []))} detected dependencies.",
            source="repository_index",
            confidence=0.85,
            importance=0.7,
            project_id=project_id,
        )
        return architecture
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail="project not found") from exc


@router.get("/projects/{project_id}/graph")
def project_graph(
    project_id: str, user_id: str, request: Request,
    view: str = "architecture", query: str | None = None,
) -> dict[str, object]:
    _authorize_project("project.read", user_id)
    try:
        graph = request.app.state.project_service.graph(project_id, user_id, view, query)
        context = request.app.state.database.world_context(user_id)
        for node in graph.get("nodes", []):
            node["strategic_context"] = request.app.state.strategic_intelligence.assess(
                user_id=user_id,
                kind="repository_fact",
                title=str(node.get("label", node.get("name", "Repository fact"))),
                content=str(node.get("detail", node.get("path", ""))),
                source="repository_index",
                confidence=node.get("confidence", 0.85),
                importance=0.65,
                project_id=project_id,
                record_id=str(node.get("id", "")) or None,
                context=context,
            )
        return graph
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail="project not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/projects/{project_id}/symbols")
def project_symbols(project_id: str, user_id: str, request: Request) -> list[dict[str, object]]:
    _authorize_project("project.read", user_id)
    try:
        symbols = request.app.state.project_service.symbols(project_id, user_id)
        context = request.app.state.database.world_context(user_id)
        for symbol in symbols:
            symbol["strategic_context"] = request.app.state.strategic_intelligence.assess(
                user_id=user_id,
                kind="repository_fact",
                title=str(symbol.get("name", "Repository symbol")),
                content=f"{symbol.get('kind', '')} in {symbol.get('file_path', '')}: "
                        f"{symbol.get('signature') or ''}",
                source="repository_index",
                confidence=0.85,
                importance=0.65,
                project_id=project_id,
                record_id=f"{symbol.get('file_path')}:{symbol.get('name')}",
                context=context,
            )
        return symbols
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail="project not found") from exc


@router.get("/projects/{project_id}/context")
def project_context_intelligence(
    project_id: str, user_id: str, query: str, request: Request,
) -> dict[str, object]:
    _authorize_project("project.read", user_id)
    if not query.strip():
        raise HTTPException(status_code=422, detail="query must not be empty")
    try:
        bundle = request.app.state.context_engine.assemble(user_id, query, project_id)
        return bundle.as_prompt_context()
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail="project not found") from exc


@router.post("/projects/{project_id}/summary")
async def summarize_project(
    project_id: str, request: Request, user_id: str | None = None,
) -> dict[str, object]:
    payload = await _read_json_body(request)
    resolved_user_id = _resolve_user_id(request, user_id, payload)
    _authorize_project("project.write", resolved_user_id)
    try:
        summary = str(payload.get("summary", "")).strip()
        project = (
            request.app.state.project_service.save_summary(project_id, resolved_user_id, summary)
            if summary
            else request.app.state.project_service.generate_summary(project_id, resolved_user_id)
        )
        return _project_response(project)
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail="project not found") from exc


@router.post("/projects/{project_id}/notes", status_code=201)
def add_project_note(project_id: str, note: ProjectNoteInput, request: Request) -> dict[str, str]:
    _authorize_project("project.write", note.user_id)
    try:
        request.app.state.project_service.add_note(project_id, note.user_id, note.content, note.kind)
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail="project not found") from exc
    return {"status": "stored"}


@router.post("/projects/{project_id}/context")
def project_context(project_id: str, context: ProjectContextInput,
                    request: Request) -> list[dict[str, object]]:
    _authorize_project("project.read", context.user_id)
    try:
        memories = request.app.state.project_service.context(
            project_id, context.user_id, context.query, context.limit
        )
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail="project not found") from exc
    return [_memory_response(memory, request) for memory in memories]


@router.post("/mutations/file/create", status_code=201)
def preview_create_file(request_data: MutationRequest, request: Request) -> dict[str, object]:
    _authorize_project("project.write", request_data.user_id)
    return _changeset_response(request.app.state.mutation_service.create_file(
        request_data.project_id, request_data.user_id, request_data.path,
        request_data.content or "",
    ))


@router.post("/mutations/folder/create", status_code=201)
def preview_create_folder(request_data: MutationRequest, request: Request) -> dict[str, object]:
    _authorize_project("project.write", request_data.user_id)
    return _changeset_response(request.app.state.mutation_service.create_folder(
        request_data.project_id, request_data.user_id, request_data.path,
    ))


@router.post("/mutations/file/edit", status_code=201)
def preview_edit_file(request_data: MutationRequest, request: Request) -> dict[str, object]:
    _authorize_project("project.write", request_data.user_id)
    return _changeset_response(request.app.state.mutation_service.edit_file(
        request_data.project_id, request_data.user_id, request_data.path,
        request_data.content or "",
    ))


@router.post("/mutations/file/append", status_code=201)
def preview_append_file(request_data: MutationRequest, request: Request) -> dict[str, object]:
    _authorize_project("project.write", request_data.user_id)
    return _changeset_response(request.app.state.mutation_service.append_file(
        request_data.project_id, request_data.user_id, request_data.path,
        request_data.content or "",
    ))


@router.post("/mutations/file/replace-text", status_code=201)
def preview_replace_text(request_data: ReplaceTextRequest,
                          request: Request) -> dict[str, object]:
    _authorize_project("project.write", request_data.user_id)
    return _changeset_response(request.app.state.mutation_service.replace_text(
        request_data.project_id, request_data.user_id, request_data.path,
        request_data.old_text, request_data.new_text, request_data.replace_all,
    ))


@router.post("/mutations/file/update-structured", status_code=201)
def preview_update_structured(request_data: StructuredUpdateRequest,
                              request: Request) -> dict[str, object]:
    _authorize_project("project.write", request_data.user_id)
    return _changeset_response(request.app.state.mutation_service.update_structured_file(
        request_data.project_id, request_data.user_id, request_data.path,
        request_data.updates,
    ))


@router.get("/mutations/{changeset_id}")
def get_changeset(changeset_id: str, user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("project.read", user_id)
    try:
        return _changeset_response(request.app.state.mutation_service._get(changeset_id, user_id))
    except ChangeSetNotFoundError as exc:
        raise HTTPException(status_code=404, detail="changeset not found") from exc


@router.post("/mutations/{changeset_id}/approve")
def approve_changeset(changeset_id: str, action: ChangeSetActionRequest,
                      request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    _expire_due_approvals(request)
    try:
        return _changeset_response(request.app.state.mutation_service.approve(
            changeset_id, action.user_id,
        ))
    except ChangeSetNotFoundError as exc:
        raise HTTPException(status_code=404, detail="changeset not found") from exc
    except MutationValidationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/mutations/{changeset_id}/reject")
def reject_changeset(changeset_id: str, action: ChangeSetActionRequest,
                     request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    try:
        return _changeset_response(request.app.state.mutation_service.reject(
            changeset_id, action.user_id,
        ))
    except ChangeSetNotFoundError as exc:
        raise HTTPException(status_code=404, detail="changeset not found") from exc


@router.post("/mutations/{changeset_id}/execute")
def execute_changeset(changeset_id: str, action: ChangeSetActionRequest,
                      request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    _expire_due_approvals(request)
    try:
        return _changeset_response(request.app.state.mutation_service.execute(
            changeset_id, action.user_id,
        ))
    except ChangeSetNotFoundError as exc:
        raise HTTPException(status_code=404, detail="changeset not found") from exc
    except (MutationValidationError, PermissionError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/mutations/{changeset_id}/rollback")
def rollback_changeset(changeset_id: str, action: ChangeSetActionRequest,
                       request: Request) -> dict[str, object]:
    _authorize_project("project.write", action.user_id)
    try:
        return _changeset_response(request.app.state.mutation_service.rollback(
            changeset_id, action.user_id,
        ))
    except ChangeSetNotFoundError as exc:
        raise HTTPException(status_code=404, detail="changeset not found") from exc
    except MutationValidationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/mutations/project/{project_id}/versions")
def list_versions(project_id: str, user_id: str, path: str,
                  request: Request) -> list[dict[str, object]]:
    _authorize_project("project.read", user_id)
    return [
        _changeset_response(changeset)
        for changeset in request.app.state.mutation_service.versions(project_id, user_id, path)
    ]


@router.get("/models/route")
def route_model(intent: str) -> dict[str, str]:
    from app.config import get_settings
    route = DeterministicModelRouter(get_settings()).route(intent)
    return {"model": route.model, "reason": route.reason}


@router.get("/intelligence/route")
def intelligence_route(intent: str, request: Request) -> dict[str, object]:
    task = TaskClassifier().classify(intent, intent)
    decision = request.app.state.intelligence.route(task)
    return {
        "task": decision.task.value,
        "primary_model": decision.primary_model,
        "fallback_models": list(decision.fallback_models),
        "reason": decision.reason,
        "confidence": decision.confidence,
    }


@router.get("/intelligence/health")
def intelligence_health(request: Request) -> list[dict[str, object]]:
    return [
        {
            "model": item.model,
            "available": item.available,
            "latency_ms": item.latency_ms,
            "error": item.error,
            "capabilities": list(item.capabilities),
            "checked_at": item.checked_at,
        }
        for item in request.app.state.model_health.check()
    ]


@router.get("/intelligence/registry")
def intelligence_registry(request: Request) -> list[dict[str, object]]:
    return request.app.state.model_health.registry()


@router.get("/cognitive/status")
def cognitive_status(request: Request) -> dict[str, object]:
    return request.app.state.cognitive_architecture.status()


@router.get("/knowledge-graph")
def knowledge_graph(user_id: str, request: Request,
                    refresh: bool = True) -> dict[str, object]:
    return request.app.state.knowledge_graph.graph(user_id, refresh)


@router.get("/knowledge-graph/related")
def knowledge_graph_related(user_id: str, entity_type: str, entity_id: str,
                            request: Request) -> dict[str, object]:
    return request.app.state.knowledge_graph.related(user_id, entity_type, entity_id)


@router.get("/knowledge-graph/supports")
def knowledge_graph_supports(user_id: str, entity_type: str, entity_id: str,
                             request: Request) -> dict[str, object]:
    return request.app.state.knowledge_graph.supports(user_id, entity_type, entity_id)


@router.get("/knowledge-graph/missions/{mission_id}")
def knowledge_graph_mission(mission_id: str, user_id: str,
                            request: Request) -> dict[str, object]:
    return request.app.state.knowledge_graph.mission(user_id, mission_id)


@router.get("/knowledge-graph/learned")
def knowledge_graph_learned(topic: str, user_id: str,
                            request: Request) -> dict[str, object]:
    return request.app.state.knowledge_graph.learned(user_id, topic)


@router.get("/knowledge-graph/services/{service_id}/impact")
def knowledge_graph_service_impact(service_id: str, user_id: str,
                                   request: Request) -> dict[str, object]:
    return request.app.state.knowledge_graph.related(user_id, "service", service_id)


class VerificationInput(BaseModel):
    claim: str = Field(min_length=1)
    evidence: list[dict[str, object]] = Field(default_factory=list)
    subject: str = "claim"
    operation: str = "validate"


@router.post("/verification/verify")
def verify_claim(data: VerificationInput, request: Request) -> dict[str, object]:
    try:
        return request.app.state.verification_agent.verify(
            data.claim, evidence=data.evidence, subject=data.subject,
            operation=data.operation,
        ).as_dict()
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/verification/repository")
def verify_repository(data: VerificationInput, request: Request) -> dict[str, object]:
    return request.app.state.verification_agent.validate_repository_claim(
        data.claim, data.evidence,
    ).as_dict()


@router.post("/verification/plan")
def verify_plan(data: VerificationInput, request: Request) -> dict[str, object]:
    return request.app.state.verification_agent.validate_coding_plan(
        data.claim, data.evidence,
    ).as_dict()


@router.post("/verification/patch")
def verify_patch(data: VerificationInput, request: Request) -> dict[str, object]:
    return request.app.state.verification_agent.validate_patch(
        data.claim, data.evidence,
    ).as_dict()


@router.post("/verification/repair")
def verify_repair(data: VerificationInput, request: Request) -> dict[str, object]:
    return request.app.state.verification_agent.validate_repair(
        data.claim, data.evidence,
    ).as_dict()


@router.post("/verification/impact")
def verify_impact(data: VerificationInput, request: Request) -> dict[str, object]:
    return request.app.state.verification_agent.validate_impact(
        data.claim, data.evidence,
    ).as_dict()


@router.get("/search/semantic")
def semantic_search(query: str, user_id: str, request: Request,
                    scope: str | None = None, project_id: str | None = None,
                    limit: int = 10) -> dict[str, object]:
    records = _memory_service(request).search(
        query=query, user_id=user_id, scope=scope, project_id=project_id, limit=limit,
    )
    return {
        "query": query,
        "results": [
            {
                "id": item.id, "content": item.content, "type": item.type,
                "confidence": item.confidence, "importance": item.importance,
                "project_id": item.project_id, "source": item.source,
            }
            for item in records
        ],
        "search": {"mode": "semantic_hybrid", "embedding_model": get_settings().embedding_model},
    }


@router.get("/search/project")
def project_search(query: str, user_id: str, request: Request,
                   project_id: str | None = None, limit: int = 10) -> dict[str, object]:
    return semantic_search(query, user_id, request, "project" if project_id else None,
                           project_id, limit)


@router.get("/search/mission")
def mission_search(query: str, user_id: str, request: Request,
                   limit: int = 10) -> dict[str, object]:
    return request.app.state.knowledge_graph.learned(user_id, query)


@router.get("/search/knowledge")
def knowledge_search(query: str, user_id: str, request: Request,
                     limit: int = 10) -> dict[str, object]:
    return request.app.state.knowledge_graph.learned(user_id, query)


@router.get("/search/repository")
def repository_search(query: str, user_id: str, request: Request,
                      limit: int = 10) -> dict[str, object]:
    return request.app.state.knowledge_graph.learned(user_id, query)


@router.get("/search/memory/clusters")
def memory_clusters(user_id: str, request: Request,
                    threshold: float = 0.82) -> dict[str, object]:
    return {
        "embedding_model": get_settings().embedding_model,
        "threshold": threshold,
        "clusters": _memory_service(request).clusters(user_id, threshold),
    }


@router.get("/intelligence/performance")
def intelligence_performance(request: Request, limit: int = 100) -> list[dict[str, object]]:
    return request.app.state.intelligence.performance(limit)


@router.get("/intelligence/metrics")
def intelligence_metrics(user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("memory.read", user_id)
    return request.app.state.intelligence_telemetry.metrics(user_id)


@router.get("/intelligence/evidence")
def intelligence_evidence(user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("memory.read", user_id)
    return request.app.state.intelligence_telemetry.evidence(user_id)


@router.get("/intelligence/reflection")
def intelligence_reflection(user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("memory.read", user_id)
    return request.app.state.intelligence_telemetry.reflection(user_id)


@router.get("/intelligence/models")
def intelligence_models(user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("memory.read", user_id)
    return request.app.state.intelligence_telemetry.models(user_id)


@router.get("/intelligence/verification")
def intelligence_verification(user_id: str, request: Request) -> dict[str, object]:
    _authorize_project("memory.read", user_id)
    return request.app.state.intelligence_telemetry.verification(user_id)


@router.post("/intelligence/infer")
def intelligence_infer(data: IntelligenceInferenceInput, request: Request) -> dict[str, object]:
    try:
        task = (
            TaskCategory(data.task)
            if data.task
            else TaskClassifier().classify(data.intent or "", data.prompt)
        )
        result = request.app.state.intelligence.infer(
            data.prompt, task, data.system, data.debate,
        )
        return {
            "text": result.text,
            "model": result.model,
            "task": result.task.value,
            "confidence": result.confidence,
            "latency_ms": result.latency_ms,
            "estimated_cost": result.estimated_cost,
            "fallback_used": result.fallback_used,
            "compared_models": list(result.compared_models),
            "evaluation": result.evaluation,
        }
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/agents/collaborate")
def agents_collaborate(data: CollaborationInput, request: Request) -> dict[str, object]:
    try:
        task = (
            TaskCategory(data.task)
            if data.task
            else TaskClassifier().classify(data.intent or "", data.prompt)
        )
        result = request.app.state.agent_orchestrator.collaborate(
            data.prompt, task, data.context,
        )
        return {
            "task": result.task.value,
            "response": result.response,
            "confidence": result.confidence,
            "selected_agents": list(result.selected_agents),
            "disagreement": result.disagreement,
            "consensus_model": result.consensus_model,
            "telemetry_id": result.telemetry_id,
            "opinions": [
                {
                    "agent": opinion.agent,
                    "model": opinion.response.model,
                    "confidence": opinion.response.confidence,
                    "text": opinion.response.text,
                }
                for opinion in result.opinions
            ],
            "verification": result.metadata.get("verification"),
            "cognitive_exchange": result.metadata.get("cognitive_exchange"),
        }
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/agents/orchestrate")
def agents_orchestrate(data: OrchestrationInput,
                       request: Request) -> dict[str, object]:
    try:
        return request.app.state.multi_agent_orchestration.orchestrate(
            data.prompt, user_id=data.user_id, project_id=data.project_id,
            context=data.context,
        ).as_dict()
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/agents/orchestration/history")
def agents_orchestration_history(request: Request, limit: int = 100,
                                 user_id: str | None = None) -> list[dict]:
    return request.app.state.multi_agent_orchestration.history(limit, user_id)


@router.get("/agents/telemetry")
def agents_telemetry(request: Request, limit: int = 100) -> list[dict[str, object]]:
    return request.app.state.agent_orchestrator.telemetry(limit)


@router.post("/agents/benchmark")
def agents_benchmark(data: BenchmarkInput, request: Request) -> dict[str, object]:
    try:
        results = request.app.state.agent_orchestrator.benchmark(
            data.prompts, TaskCategory(data.task),
        )
        return {
            "task": data.task,
            "results": [
                {
                    "response": result.response,
                    "confidence": result.confidence,
                    "duration_ms": result.metadata.get("duration_ms"),
                    "selected_agents": list(result.selected_agents),
                    "disagreement": result.disagreement,
                    "telemetry_id": result.telemetry_id,
                }
                for result in results
            ],
        }
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/conversations/{conversation_id}/messages", status_code=201)
def append_message(conversation_id: str, message: MessageInput, request: Request) -> dict[str, str]:
    decision = _authorization.authorize("conversation.write", message.user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    try:
        ConversationService(request.app.state.database).append(
            conversation_id, message.user_id, message.role, message.content,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Conversation not found") from exc
    return {"conversation_id": conversation_id, "status": "stored"}


@router.post("/conversations", status_code=201)
def create_conversation(data: ConversationInput, request: Request) -> dict[str, object]:
    decision = _authorization.authorize("conversation.write", data.user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    conversation_id = data.conversation_id or str(uuid4())
    try:
        return request.app.state.database.create_conversation(
            conversation_id, data.user_id, data.title,
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Conversation already exists") from exc


@router.get("/conversations")
def list_conversations(
    user_id: str,
    request: Request,
    query: str = "",
    archived: bool | None = None,
) -> list[dict[str, object]]:
    decision = _authorization.authorize("conversation.read", user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    return request.app.state.database.list_conversations(user_id, query, archived)


@router.patch("/conversations/{conversation_id}")
def update_conversation(
    conversation_id: str,
    data: ConversationUpdateInput,
    request: Request,
) -> dict[str, object]:
    decision = _authorization.authorize("conversation.write", data.user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    if data.title is None and data.archived is None and data.pinned is None:
        raise HTTPException(status_code=422, detail="At least one conversation field is required")
    if data.title is not None and not data.title.strip():
        raise HTTPException(status_code=422, detail="Conversation title must not be empty")
    conversation = request.app.state.database.update_conversation(
        conversation_id, data.user_id, title=data.title, archived=data.archived,
        pinned=data.pinned,
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


@router.post("/conversations/{conversation_id}/fork", status_code=201)
def fork_conversation(
    conversation_id: str, data: ConversationForkInput, request: Request,
) -> dict[str, object]:
    decision = _authorization.authorize("conversation.write", data.user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    try:
        conversation = request.app.state.database.fork_conversation(
            conversation_id, data.user_id, str(uuid4()),
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Unable to fork conversation") from exc
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


@router.put("/conversations/{conversation_id}/messages/{message_id}")
def edit_conversation_message(
    conversation_id: str, message_id: int,
    data: ConversationMessageEditInput, request: Request,
) -> list[dict[str, object]]:
    decision = _authorization.authorize("conversation.write", data.user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    if not data.content.strip():
        raise HTTPException(status_code=422, detail="Message must not be empty")
    database = request.app.state.database
    if not database.update_user_message(
        conversation_id, data.user_id, message_id, data.content.strip(),
    ):
        raise HTTPException(status_code=404, detail="User message not found")
    return database.list_conversation_messages(conversation_id, data.user_id)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: str, user_id: str, request: Request,
) -> None:
    decision = _authorization.authorize("conversation.write", user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    if not request.app.state.database.delete_conversation(conversation_id, user_id):
        raise HTTPException(status_code=404, detail="Conversation not found")


@router.get("/conversations/{conversation_id}/messages")
def list_messages(conversation_id: str, user_id: str, request: Request) -> list[dict[str, object]]:
    decision = _authorization.authorize("conversation.read", user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    database = request.app.state.database
    if database.get_conversation(conversation_id, user_id) is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return database.list_conversation_messages(conversation_id, user_id)


@router.post("/memories", status_code=201)
def remember(memory: MemoryInput, request: Request) -> dict[str, object]:
    decision = _authorization.authorize("memory.write", memory.user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    record = _memory_service(request).store(**memory.model_dump())
    request.app.state.event_bus.publish(
        "memory.created", {"id": record.id, "user_id": memory.user_id},
    )
    return _memory_response(record, request)


@router.post("/memory", status_code=201)
def create_memory_alias(memory: MemoryInput, request: Request) -> dict[str, object]:
    return remember(memory, request)


@router.get("/memory/suggestions")
def list_memory_suggestions(user_id: str, request: Request) -> list[dict[str, object]]:
    _authorize_memory("memory.read", user_id)
    return request.app.state.database.list_memory_suggestions(user_id)


@router.post("/memory/suggestions/{suggestion_id}/review")
def review_memory_suggestion(
    suggestion_id: str, data: MemorySuggestionReviewInput, request: Request,
) -> dict[str, object]:
    _authorize_memory("memory.write", data.user_id)
    database = request.app.state.database
    suggestion = next(
        (
            item for item in database.list_memory_suggestions(data.user_id)
            if item["id"] == suggestion_id
        ),
        None,
    )
    if suggestion is None:
        raise HTTPException(status_code=404, detail="Memory suggestion not found")
    if data.accept:
        record = _memory_service(request).store(
            content=str(suggestion["content"]), user_id=data.user_id,
            type="long_term", source="reviewed_suggestion", confidence=0.85,
            importance=0.75, scope="user",
            conversation_id=str(suggestion["conversation_id"]),
            provenance={
                "suggestion_id": suggestion_id,
                "category": suggestion["category"],
                "reviewed_by_user": True,
            },
        )
        response = _memory_response(record, request)
    else:
        response = {"id": suggestion_id, "status": "rejected"}
    reviewed = database.review_memory_suggestion(
        suggestion_id, data.user_id, "accepted" if data.accept else "rejected",
    )
    if reviewed is None:
        raise HTTPException(status_code=409, detail="Memory suggestion was already reviewed")
    return response


@router.get("/memories")
def recall(user_id: str, query: str, request: Request, project_id: str | None = None) -> list[dict[str, object]]:
    decision = _authorization.authorize("memory.read", user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    records = _memory_service(request).search(query=query, user_id=user_id, project_id=project_id)
    return [_memory_response(record, request) for record in records]


@router.get("/memory")
def list_memory(user_id: str, request: Request, project_id: str | None = None) -> list[dict[str, object]]:
    _authorize_memory("memory.read", user_id)
    records = request.app.state.database.list_memories(user_id, project_id=project_id)
    return [_memory_response(record, request) for record in records]


@router.get("/memories/search")
def search_memories(
    user_id: str,
    query: str,
    request: Request,
    limit: int = 10,
    scope: str | None = None,
    project_id: str | None = None,
    conversation_id: str | None = None,
) -> list[dict[str, object]]:
    _authorize_memory("memory.read", user_id)
    try:
        records = _memory_service(request).search(
            query=query, user_id=user_id, limit=limit, scope=scope,
            project_id=project_id, conversation_id=conversation_id,
        )
        return [_memory_response(record, request) for record in records]
    except MemoryValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/memory/search")
def search_memory_alias(
    user_id: str, query: str, request: Request, limit: int = 10,
    project_id: str | None = None,
) -> list[dict[str, object]]:
    return search_memories(user_id, query, request, limit, None, project_id, None)


@router.get("/memories/{memory_id}")
def get_memory(memory_id: str, user_id: str, request: Request) -> dict[str, object]:
    _authorize_memory("memory.read", user_id)
    try:
        return _memory_response(_memory_service(request).retrieve(memory_id, user_id), request)
    except MemoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail="memory not found") from exc


@router.put("/memories/{memory_id}")
def update_memory(memory_id: str, user_id: str, changes: MemoryUpdateInput,
                  request: Request) -> dict[str, object]:
    _authorize_memory("memory.write", user_id)
    try:
        updates = {key: value for key, value in changes.model_dump().items() if value is not None}
        return _memory_response(_memory_service(request).update(memory_id, user_id, **updates), request)
    except MemoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail="memory not found") from exc
    except MemoryValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/memories/{memory_id}", status_code=204)
def delete_memory(memory_id: str, user_id: str, request: Request) -> None:
    _authorize_memory("memory.write", user_id)
    try:
        _memory_service(request).delete(memory_id, user_id)
        request.app.state.event_bus.publish(
            "memory.deleted", {"id": memory_id, "user_id": user_id},
        )
    except MemoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail="memory not found") from exc


def _memory_service(request: Request) -> MemoryService:
    return request.app.state.memory_service


def _authorize_memory(action: str, user_id: str) -> None:
    decision = _authorization.authorize(action, user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)


def _authorize_project(action: str, user_id: str) -> None:
    decision = _authorization.authorize(action, user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)


def _project_response(project) -> dict[str, object]:
    has_preview = False
    if project.root_path:
        try:
            proot = Path(project.root_path)
            has_preview = (proot / "index.html").is_file() or (proot / "dist" / "index.html").is_file()
        except OSError:
            has_preview = False
    return {
        "id": project.id, "user_id": project.user_id, "name": project.name,
        "root_path": project.root_path, "repository_root": project.repository_root,
        "languages": project.languages, "frameworks": project.frameworks,
        "package_managers": project.package_managers,
        "is_git_repository": project.is_git_repository, "summary": project.summary,
        "is_active": project.is_active,
        "has_live_preview": has_preview,
        "live_preview_url": f"/system/projects/{project.id}/preview/index.html" if has_preview else None,
        "created_at": project.created_at.isoformat(),
        "updated_at": project.updated_at.isoformat(),
    }


def _analysis_response(analysis) -> dict[str, object]:
    return {
        "root_path": analysis.root_path, "repository_root": analysis.repository_root,
        "name": analysis.name, "languages": analysis.languages,
        "frameworks": analysis.frameworks, "package_managers": analysis.package_managers,
        "is_git_repository": analysis.is_git_repository, "folders": analysis.folders,
        "entry_points": analysis.entry_points,
        "configuration_files": analysis.configuration_files,
        "files": [file.__dict__ for file in analysis.files],
        "symbols": [symbol.__dict__ for symbol in analysis.symbols],
        "dependencies": [dependency.__dict__ for dependency in analysis.dependencies],
    }


def _memory_response(memory: Memory, request: Request | None = None) -> dict[str, object]:
    response = {
        "id": memory.id,
        "content": memory.content,
        "type": memory.type,
        "source": memory.source,
        "timestamp": memory.timestamp.isoformat(),
        "confidence": memory.confidence,
        "importance": memory.importance,
        "scope": memory.scope,
        "provenance": memory.provenance,
        "user_id": memory.user_id,
        "project_id": memory.project_id,
        "conversation_id": memory.conversation_id,
    }
    if request is not None:
        response["strategic_context"] = request.app.state.strategic_intelligence.assess(
            user_id=memory.user_id,
            kind="memory",
            title=memory.content[:120],
            content=memory.content,
            source=memory.source,
            confidence=memory.confidence,
            importance=memory.importance,
            project_id=memory.project_id,
            record_id=memory.id,
            timestamp=memory.timestamp.isoformat(),
        )
    return response


def _changeset_response(changeset: ChangeSet) -> dict[str, object]:
    return {
        "id": changeset.id,
        "project_id": changeset.project_id,
        "user_id": changeset.user_id,
        "operation": changeset.operation,
        "path": changeset.path,
        "risk_classification": changeset.risk_classification,
        "old_content": changeset.old_content,
        "new_content": changeset.new_content,
        "diff": changeset.diff,
        "baseline_hash": changeset.baseline_hash,
        "approval_state": changeset.approval_state.value,
        "created_at": changeset.created_at.isoformat(),
        "approved_at": changeset.approved_at.isoformat() if changeset.approved_at else None,
        "executed_at": changeset.executed_at.isoformat() if changeset.executed_at else None,
    }


def _terminal_response(execution: TerminalExecution) -> dict[str, object]:
    return {
        "id": execution.id,
        "project_id": execution.project_id,
        "user_id": execution.user_id,
        "command": execution.command,
        "working_directory": execution.working_directory,
        "risk_score": execution.risk_score,
        "risk_classification": execution.risk_classification,
        "timeout_seconds": execution.timeout_seconds,
        "approval_required": execution.approval_required,
        "state": execution.state.value,
        "preview": execution.preview,
        "stdout": execution.stdout,
        "stderr": execution.stderr,
        "exit_code": execution.exit_code,
        "created_at": execution.created_at.isoformat() if execution.created_at else None,
        "started_at": execution.started_at.isoformat() if execution.started_at else None,
        "finished_at": execution.finished_at.isoformat() if execution.finished_at else None,
    }


def _plan_response(plan: Plan) -> dict[str, object]:
    return {
        "id": plan.id,
        "project_id": plan.project_id,
        "user_id": plan.user_id,
        "goal": plan.goal,
        "state": plan.state.value,
        "summary": plan.summary,
        "checkpoint_step_id": plan.checkpoint_step_id,
        "failure_reason": plan.failure_reason,
        "created_at": plan.created_at.isoformat(),
        "updated_at": plan.updated_at.isoformat(),
        "steps": [
            {
                "id": step.id,
                "sequence": step.sequence,
                "title": step.title,
                "description": step.description,
                "action_type": step.action_type,
                "action_payload": step.action_payload,
                "dependencies": step.dependencies,
                "requires_approval": step.requires_approval,
                "state": step.state.value,
                "result": step.result,
                "error": step.error,
            }
            for step in plan.steps
        ],
    }


def _execution_run_response(run: ExecutionRun) -> dict[str, object]:
    return {
        "id": run.id,
        "plan_id": run.plan_id,
        "project_id": run.project_id,
        "user_id": run.user_id,
        "state": run.state.value,
        "attempt": run.attempt,
        "max_attempts": run.max_attempts,
        "summary": run.summary,
        "failure_reason": run.failure_reason,
        "created_at": run.created_at.isoformat(),
        "updated_at": run.updated_at.isoformat(),
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
    }


def _execution_event_response(event: ExecutionAuditEvent) -> dict[str, object]:
    return {
        "id": event.id,
        "run_id": event.run_id,
        "plan_id": event.plan_id,
        "user_id": event.user_id,
        "event_type": event.event_type,
        "step_id": event.step_id,
        "details": event.details,
        "created_at": event.created_at.isoformat(),
    }


def _coding_session_response(session: CodingSession) -> dict[str, object]:
    return {
        "id": session.id,
        "project_id": session.project_id,
        "user_id": session.user_id,
        "goal": session.goal,
        "state": session.state.value,
        "plan_id": session.plan_id,
        "analysis": session.analysis,
        "summary": session.summary,
        "failure_reason": session.failure_reason,
        "created_at": session.created_at.isoformat(),
        "updated_at": session.updated_at.isoformat(),
    }


def _coding_action_response(action: CodingAction) -> dict[str, object]:
    return {
        "id": action.id,
        "session_id": action.session_id,
        "project_id": action.project_id,
        "user_id": action.user_id,
        "kind": action.kind.value,
        "state": action.state.value,
        "description": action.description,
        "changeset_id": action.changeset_id,
        "terminal_execution_id": action.terminal_execution_id,
        "result": action.result,
        "created_at": action.created_at.isoformat(),
        "updated_at": action.updated_at.isoformat(),
    }


def _runtime_session_response(session: RuntimeSession) -> dict[str, object]:
    return {
        "id": session.id,
        "project_id": session.project_id,
        "user_id": session.user_id,
        "goal": session.goal,
        "state": session.state.value,
        "coding_session_id": session.coding_session_id,
        "context": session.context,
        "summary": session.summary,
        "failure_reason": session.failure_reason,
        "repair_attempts": session.repair_attempts,
        "max_repair_attempts": session.max_repair_attempts,
        "created_at": session.created_at.isoformat(),
        "updated_at": session.updated_at.isoformat(),
    }


def _runtime_event_response(event: RuntimeEvent) -> dict[str, object]:
    return {
        "id": event.id,
        "runtime_id": event.runtime_id,
        "user_id": event.user_id,
        "event_type": event.event_type,
        "details": event.details,
        "created_at": event.created_at.isoformat(),
    }


def _agent_response(response: AgentResponse) -> dict[str, object]:
    payload = {
        "request_id": response.request_id,
        "intent": response.intent.value,
        "status": response.status,
        "message": response.message,
        "data": response.data,
    }
    truthfulness = response.data.get("truthfulness")
    if isinstance(truthfulness, dict):
        payload.update({
            "truthfulness": truthfulness.get("truthfulness", False),
            "confidence": truthfulness.get("confidence", 0.0),
            "evidence_count": truthfulness.get("evidence_count", 0),
            "verification_passed": truthfulness.get("verification_passed", False),
        })
    return payload


def _agent_request_response(agent_request: AgentRequest) -> dict[str, object]:
    return {
        "id": agent_request.id,
        "user_id": agent_request.user_id,
        "message": agent_request.message,
        "project_id": agent_request.project_id,
        "intent": agent_request.intent.value,
        "status": agent_request.status,
        "response": agent_request.response,
        "runtime_id": agent_request.runtime_id,
        "created_at": agent_request.created_at.isoformat(),
    }


@router.post("/tasks", status_code=201)
def create_task(task: TaskInput, request: Request) -> dict[str, str]:
    decision = _authorization.authorize("conversation.write", task.user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    task_id = TaskService(request.app.state.database).create(task.user_id, task.title)
    return {"id": task_id, "status": "pending"}


@router.get("/tasks/{task_id}")
def get_task(task_id: str, user_id: str, request: Request) -> dict[str, str]:
    decision = _authorization.authorize("conversation.read", user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    task = TaskService(request.app.state.database).get(task_id, user_id)
    if task is None:
        raise HTTPException(status_code=404, detail="task not found")
    return task


@router.get("/tasks")
def list_tasks(user_id: str, request: Request) -> list[dict[str, str]]:
    decision = _authorization.authorize("conversation.read", user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    return TaskService(request.app.state.database).list(user_id)


@router.patch("/tasks/{task_id}")
def update_task(task_id: str, data: TaskStatusInput, request: Request) -> dict[str, str]:
    decision = _authorization.authorize("conversation.write", data.user_id)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason)
    try:
        task = TaskService(request.app.state.database).update_status(
            task_id, data.user_id, data.status,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="task not found") from exc
    request.app.state.event_bus.publish("task.updated", task)
    return task
