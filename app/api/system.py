"""System profile API: what hardware OMNIS runs on and which models it should use.

Powers the first-run setup wizard. Read-only: it reports and recommends, it never pulls models
or changes configuration on its own.
"""
from __future__ import annotations

from dataclasses import asdict
from typing import Any

import httpx
from fastapi import APIRouter, Request, Response

from app.config import get_settings
from app.hardware import (
    TIER_PROFILES,
    ModelTier,
    detect_hardware,
    models_to_pull,
    select_tier,
)

router = APIRouter(prefix="/system", tags=["system"])

_ROLE_LABELS = {
    "default_general_model": "General conversation",
    "default_coding_model": "Coding",
    "default_summary_model": "Summaries",
    "default_reasoning_model": "Reasoning and planning",
    "default_coding_model_large": "Escalation (hard tasks)",
    "default_verification_model": "Verification",
}


@router.get("/profile")
async def system_profile(request: Request) -> dict:
    settings = get_settings()
    hardware = detect_hardware()
    recommended = select_tier(hardware)
    legacy_tiers = (ModelTier.LITE, ModelTier.STANDARD, ModelTier.PLUS)
    legacy_recommended = recommended if recommended in legacy_tiers else ModelTier.PLUS

    provider = request.app.state.model_provider
    installed: set[str] = set()
    ollama_reachable = True
    try:
        import asyncio

        installed = await asyncio.wait_for(provider.available_models(), timeout=3.5)
    except (OSError, TimeoutError, RuntimeError, ValueError, httpx.HTTPError):
        ollama_reachable = False

    def has(model: str) -> bool:
        return model in installed or f"{model}:latest" in installed

    active_models = {
        field: {
            "role": label, "model": getattr(settings, field),
            "installed": ollama_reachable and has(getattr(settings, field)),
        }
        for field, label in _ROLE_LABELS.items()
    }
    return {
        "hardware": asdict(hardware),
        "recommended_tier": legacy_recommended.value,
        "configured_tier": settings.model_tier,
        "tiers": {
            tier.value: {
                "models": sorted(set(TIER_PROFILES[tier].values())),
                "missing": models_to_pull(tier, installed, settings.embedding_model)
                if ollama_reachable else [],
            }
            for tier in legacy_tiers
        },
        "ollama": {"reachable": ollama_reachable, "base_url": settings.ollama_base_url},
        "active_models": active_models,
        "embedding_model": {
            "model": settings.embedding_model,
            "installed": ollama_reachable and has(settings.embedding_model),
        },
        "cascade": {
            "enabled": settings.cascade_enabled,
            "escalation_model": settings.default_coding_model_large,
        },
        "pull_commands": [
            f"ollama pull {m}"
            for m in models_to_pull(recommended, installed, settings.embedding_model)
        ] if ollama_reachable else [],
    }


@router.get("/mcp/servers")
def list_mcp_servers(request: Request) -> list[dict]:
    return request.app.state.mcp_bridge.list_servers()


@router.post("/mcp/servers", status_code=201)
def register_mcp_server(request: Request, payload: dict) -> dict:
    from fastapi import HTTPException

    from app.tools.mcp import MCPServerConfig, MCPToolSpec

    try:
        tools = [
            MCPToolSpec(
                name=str(item["name"]),
                description=str(item.get("description", "")),
                input_schema=dict(item.get("input_schema", {"type": "object"})),
                risk_tier=str(item.get("risk_tier", "read_only")),
            )
            for item in payload.get("tools", [])
        ]
        config = MCPServerConfig(
            id=str(payload["id"]),
            name=str(payload["name"]),
            transport=str(payload.get("transport", "http")),
            endpoint=str(payload.get("endpoint", "")),
            tools=tools,
            enabled=bool(payload.get("enabled", True)),
        )
        request.app.state.mcp_bridge.register_server(config)
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return next(s for s in request.app.state.mcp_bridge.list_servers() if s["id"] == config.id)


@router.post("/mcp/servers/{server_id}/toggle")
def toggle_mcp_server(request: Request, server_id: str, payload: dict) -> dict:
    from fastapi import HTTPException

    try:
        return request.app.state.mcp_bridge.set_enabled(
            server_id, bool(payload.get("enabled", False)),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/mcp/proposals")
def list_mcp_proposals(request: Request) -> list[dict]:
    return request.app.state.mcp_bridge.list_proposals()


@router.post("/mcp/proposals/{proposal_id}/approve")
def approve_mcp_proposal(request: Request, proposal_id: str) -> dict:
    from fastapi import HTTPException

    try:
        return request.app.state.mcp_bridge.approve_proposal(proposal_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/mcp/call")
def call_mcp_tool(request: Request, payload: dict) -> dict:
    import time

    from fastapi import HTTPException

    started = time.perf_counter()
    server_id = str(payload.get("server_id", ""))
    tool_name = str(payload.get("tool_name", ""))
    arguments = payload.get("arguments")
    if not isinstance(arguments, dict):
        arguments = {}
    approved_proposal_id = payload.get("approved_proposal_id")
    try:
        result = request.app.state.mcp_bridge.call_tool(
            server_id,
            tool_name,
            arguments,
            approved_proposal_id=str(approved_proposal_id) if approved_proposal_id else None,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "server_id": server_id,
        "tool_name": tool_name,
        "result": result,
        "total_latency_ms": round((time.perf_counter() - started) * 1000, 3),
    }


@router.get("/profile/personal")
def list_personal_profile(
    request: Request, user_id: str = "desktop-user", category: str | None = None,
) -> list[dict]:
    return request.app.state.personal_profile.list_entries(user_id, category=category)


@router.put("/profile/personal")
def upsert_personal_profile(request: Request, payload: dict) -> dict:
    from fastapi import HTTPException

    user_id = str(payload.get("user_id", "desktop-user"))
    try:
        return request.app.state.personal_profile.upsert_entry(
            user_id=user_id,
            key=str(payload.get("key", "")),
            value=str(payload.get("value", "")),
            why=str(payload.get("why", "Explicit user preference")),
            category=payload.get("category"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/profile/personal/{memory_id}")
def forget_personal_profile_entry(
    request: Request, memory_id: str, user_id: str = "desktop-user",
) -> dict:
    from fastapi import HTTPException

    if not request.app.state.personal_profile.forget_entry(user_id, memory_id):
        raise HTTPException(status_code=404, detail="profile entry not found")
    return {"forgotten": memory_id}


@router.get("/nudges")
def list_proactive_nudges(request: Request, user_id: str = "desktop-user") -> list[dict]:
    return request.app.state.proactive_partner.list_intelligent_nudges(user_id)


@router.post("/nudges/{nudge_id}/dismiss")
def dismiss_proactive_nudge(request: Request, nudge_id: str, payload: dict | None = None) -> dict:
    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    mode = str(body.get("mode", "dismiss_until_change"))
    snooze_days = int(body.get("snooze_days", 3))
    fp = body.get("state_fingerprint")
    state = request.app.state.proactive_partner.dismiss_nudge(
        user_id,
        nudge_id,
        mode=mode,
        snooze_days=snooze_days,
        state_fingerprint=str(fp) if fp is not None else None,
    )
    request.app.state.proactive_nudges.dismiss(user_id, nudge_id)
    return {"dismissed": nudge_id, **state}


@router.get("/wakeup-schedule")
def get_desktop_wakeup_schedule(request: Request, user_id: str = "desktop-user") -> dict:
    return request.app.state.proactive_partner.get_wakeup_schedule(user_id)


@router.put("/wakeup-schedule")
def configure_desktop_wakeup_schedule(request: Request, payload: dict) -> dict:
    from fastapi import HTTPException

    user_id = str(payload.get("user_id", "desktop-user"))
    try:
        return request.app.state.proactive_partner.configure_wakeup_schedule(
            user_id,
            enabled=payload.get("enabled"),
            morning_time=payload.get("morning_time"),
            respect_dnd=payload.get("respect_dnd"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/wakeup-schedule/check")
def check_desktop_wakeup_due(request: Request, payload: dict | None = None) -> dict:
    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    return request.app.state.proactive_partner.check_due_wakeup(
        user_id,
        local_time_hhmm=body.get("local_time_hhmm"),
        local_date_ymd=body.get("local_date_ymd"),
        os_dnd_active=bool(body.get("os_dnd_active", False)),
        force=bool(body.get("force", False)),
    )


@router.get("/briefing")
def get_daily_briefing(request: Request, user_id: str = "desktop-user") -> dict:
    return request.app.state.proactive_partner.daily_briefing(user_id)


@router.get("/continuity")
def get_session_continuity(request: Request, user_id: str = "desktop-user") -> dict:
    return request.app.state.proactive_partner.session_continuity(user_id)


@router.get("/attention")
def get_attention_signals(request: Request, user_id: str = "desktop-user") -> dict:
    return request.app.state.proactive_partner.detect_attention_signals(user_id)


@router.post("/proactive/simulate-activity")
def simulate_multi_day_activity(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.proactive_partner.record_activity_timestamps(
        user_id,
        project_days_ago=payload.get("project_days_ago"),
        approval_hours_ago=payload.get("approval_hours_ago"),
        task_days_ago=payload.get("task_days_ago"),
        repeated_failures=payload.get("repeated_failures"),
    )


@router.get("/hybrid")
def get_hybrid_status(request: Request) -> dict:
    return request.app.state.hybrid_online.status()


@router.put("/hybrid")
def configure_hybrid_online(request: Request, payload: dict) -> dict:
    from fastapi import HTTPException

    try:
        return request.app.state.hybrid_online.configure(
            online_enabled=payload.get("online_enabled"),
            provider_url=payload.get("provider_url"),
            model=payload.get("model"),
            api_key=payload.get("api_key"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/hybrid/preview-redaction")
def preview_hybrid_redaction(request: Request, payload: dict) -> dict:
    return request.app.state.hybrid_online.preview_redaction(str(payload.get("prompt", "")))


@router.get("/context")
def get_live_context_snapshot(
    request: Request,
    user_id: str = "desktop-user",
    project_id: str | None = None,
    conversation_id: str | None = None,
) -> dict:
    return request.app.state.live_context_inspector.snapshot(
        user_id=user_id, project_id=project_id, conversation_id=conversation_id,
    )


@router.post("/orchestrate")
def orchestrate_unified_workspace(request: Request, payload: dict) -> dict:
    from fastapi import HTTPException

    user_id = str(payload.get("user_id", "desktop-user"))
    message = str(payload.get("message", "")).strip()
    if not message:
        raise HTTPException(status_code=400, detail="message must not be empty")
    project_id = payload.get("project_id")
    return request.app.state.unified_orchestrator.orchestrate(
        user_id=user_id,
        message=message,
        project_id=str(project_id) if project_id else None,
    )


@router.post("/orchestrate/approve-execute")
def approve_and_execute_unified_workflow(request: Request, payload: dict) -> dict:
    from fastapi import HTTPException

    user_id = str(payload.get("user_id", "desktop-user"))
    plan_id = str(payload.get("plan_id", "")).strip()
    if not plan_id:
        raise HTTPException(status_code=400, detail="plan_id is required")
    mission_id = payload.get("mission_id")
    try:
        return request.app.state.unified_orchestrator.approve_and_execute(
            user_id=user_id,
            plan_id=plan_id,
            mission_id=str(mission_id) if mission_id else None,
        )
    except (KeyError, LookupError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/watcher")
def get_project_watcher_status(request: Request, user_id: str | None = None) -> dict:
    return request.app.state.project_watcher.status(user_id=user_id)


@router.post("/watcher/scan")
def trigger_project_watcher_scan(request: Request, payload: dict | None = None) -> dict:
    body = payload or {}
    user_id = body.get("user_id")
    project_id = body.get("project_id")
    events = request.app.state.project_watcher.scan_now(
        user_id=str(user_id) if user_id else None,
        project_id=str(project_id) if project_id else None,
        wait_for_index=True,
    )
    return {
        "scanned": True,
        "changes_detected": len(events),
        "events": events,
    }


def _handle_google_errors(fn):
    from functools import wraps

    from fastapi import HTTPException

    from app.integrations.google_suite import (
        GoogleApiError,
        GoogleAuthRequiredError,
        GoogleOnlineRequiredError,
    )

    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except GoogleOnlineRequiredError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except GoogleAuthRequiredError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (GoogleApiError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return wrapper


@router.get("/google")
def get_google_suite_dashboard(request: Request, user_id: str = "desktop-user") -> dict:
    return request.app.state.google_suite.dashboard(user_id)


@router.put("/google/config")
@_handle_google_errors
def configure_google_suite(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.configure(user_id, payload)


@router.post("/google/oauth/start")
@_handle_google_errors
def start_google_oauth_flow(request: Request, payload: dict | None = None) -> dict:
    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    default_cb = f"{str(request.base_url).rstrip('/')}/system/google/oauth/callback"
    redirect_uri = str(body.get("redirect_uri") or default_cb)
    enabled_services = body.get("enabled_services")
    service_access_modes = body.get("service_access_modes")
    select_account = bool(body.get("select_account", False))
    return request.app.state.google_suite.start_oauth_login(
        user_id,
        redirect_uri=redirect_uri,
        enabled_services=enabled_services if isinstance(enabled_services, list) else None,
        service_access_modes=service_access_modes if isinstance(service_access_modes, dict) else None,
        select_account=select_account,
    )


@router.get("/google/oauth/callback")
def google_oauth_callback(
    request: Request,
    code: str = "",
    state: str = "",
    error: str = "",
):
    import html as html_mod

    from fastapi.responses import HTMLResponse

    if error or not code:
        msg = html_mod.escape(error or "Authorization code was not provided by Google.")
        return HTMLResponse(
            f"<html><body style='background:#050505;color:#E8EDF4;font-family:system-ui;padding:56px;text-align:center'>"
            f"<h2 style='color:#D8B863;letter-spacing:0.14em'>OMNIS · GOOGLE WORKSPACE</h2>"
            f"<p style='color:#A8B4C7'>Sign-in was canceled: {msg}</p>"
            f"<p style='color:#7A8596'>You may close this browser tab and return to OMNIS.</p></body></html>",
            status_code=400,
        )
    try:
        default_cb = f"{str(request.base_url).rstrip('/')}/system/google/oauth/callback"
        status = request.app.state.google_suite.complete_oauth_callback(
            code=code,
            state=state,
            fallback_redirect_uri=default_cb,
        )
        acct = html_mod.escape(str(status.get("account_email") or "your Google account"))
        return HTMLResponse(
            f"<html><body style='background:#050505;color:#E8EDF4;font-family:system-ui;padding:56px;text-align:center'>"
            f"<div style='max-width:460px;margin:0 auto;padding:32px;border-radius:18px;background:#0B0F14;border:1px solid rgba(216,184,99,0.38)'>"
            f"<h2 style='color:#ECD289;margin:0 0 10px;letter-spacing:0.08em'>Connected to OMNIS</h2>"
            f"<p style='color:#E8EDF4;margin:0 0 12px'>Signed in as <strong style='color:#38E8FF'>{acct}</strong></p>"
            f"<p style='color:#A8B4C7;font-size:14px'>Encrypted tokens stored locally. Your approved Google Workspace services are synchronizing now.</p>"
            f"<p style='color:#7A8596;font-size:13px;margin-top:18px'>You can safely close this tab and return to OMNIS.</p></div></body></html>",
            status_code=200,
        )
    except Exception as exc:  # noqa: BLE001
        err_text = html_mod.escape(str(exc))
        return HTMLResponse(
            f"<html><body style='background:#050505;color:#E8EDF4;font-family:system-ui;padding:56px;text-align:center'>"
            f"<h2 style='color:#EF4444'>Google Sign-In Failed</h2><p style='color:#A8B4C7'>{err_text}</p></body></html>",
            status_code=400,
        )


@router.post("/google/logout")
def logout_google_suite(request: Request, payload: dict | None = None) -> dict:
    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    revoke = bool(body.get("revoke", True))
    remove_account = bool(body.get("remove_account", True))
    return request.app.state.google_suite.logout(user_id, revoke=revoke, remove_account=remove_account)


@router.post("/google/sync")
@_handle_google_errors
def sync_google_suite(request: Request, payload: dict | None = None) -> dict:
    user_id = str((payload or {}).get("user_id", "desktop-user"))
    return request.app.state.google_suite.sync_all(user_id)


@router.post("/google/command")
@_handle_google_errors
def run_google_natural_command(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    message = str(payload.get("message", "")).strip()
    if not message:
        raise ValueError("message must not be empty")
    return request.app.state.google_suite.execute_natural_command(
        user_id,
        message,
        inference_manager=getattr(request.app.state, "intelligence", None),
    )


# --- Live Calendar CRUD ---
@router.post("/google/calendar/events")
@_handle_google_errors
def create_live_calendar_event(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.create_calendar_event(
        user_id,
        title=str(payload.get("title") or ""),
        start_iso=str(payload.get("start_iso") or ""),
        duration_minutes=int(payload.get("duration_minutes") or 45),
        location=str(payload.get("location") or ""),
        description=str(payload.get("description") or ""),
        attendees=payload.get("attendees") if isinstance(payload.get("attendees"), list) else None,
    )


@router.patch("/google/calendar/events/{event_id}")
@_handle_google_errors
def update_live_calendar_event(request: Request, event_id: str, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.update_calendar_event(
        user_id,
        event_id,
        title=payload.get("title"),
        start_iso=payload.get("start_iso"),
        duration_minutes=payload.get("duration_minutes"),
        location=payload.get("location"),
        description=payload.get("description"),
    )


@router.delete("/google/calendar/events/{event_id}")
@_handle_google_errors
def delete_live_calendar_event(
    request: Request, event_id: str, user_id: str = "desktop-user",
) -> dict:
    return request.app.state.google_suite.delete_calendar_event(user_id, event_id)


# --- Live Google Maps ---
@router.post("/google/maps/route")
@_handle_google_errors
def compute_google_maps_route(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.compute_route(
        user_id,
        origin=str(payload.get("origin") or ""),
        destination=str(payload.get("destination") or ""),
        mode=str(payload.get("mode") or "driving"),
        event_title=payload.get("event_title"),
        event_time_iso=payload.get("event_time_iso"),
    )


@router.get("/google/maps/places")
@_handle_google_errors
def search_google_maps_places(
    request: Request,
    query: str,
    user_id: str = "desktop-user",
    near: str | None = None,
) -> dict:
    return {
        "places": request.app.state.google_suite.search_places(user_id, query, near),
    }


# --- Live Gmail ---
@router.post("/google/gmail/send")
@_handle_google_errors
def send_live_gmail_message(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.send_gmail_message(
        user_id,
        to=str(payload.get("to") or ""),
        subject=str(payload.get("subject") or ""),
        body=str(payload.get("body") or ""),
        thread_id=payload.get("thread_id"),
    )


@router.post("/google/gmail/reply-proposal")
@_handle_google_errors
def propose_gated_gmail_reply(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    to_addr = str(payload.get("to") or "").strip()
    subject = str(payload.get("subject") or "Re: Message").strip()
    body = str(payload.get("body") or "").strip()
    thread_id = payload.get("thread_id")
    if not to_addr or not body:
        from fastapi import HTTPException

        raise HTTPException(status_code=400, detail="Both recipient ('to') and reply 'body' are required.")
    return request.app.state.google_suite.propose_action(
        user_id,
        service="gmail",
        action_type="gmail.send_message",
        title=f"Send Gmail reply to {to_addr}: {subject}",
        payload={"to": to_addr, "subject": subject, "body": body, "thread_id": thread_id},
    )


@router.post("/google/gmail/messages/{message_id}/modify")
@_handle_google_errors
def modify_live_gmail_message(request: Request, message_id: str, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.modify_gmail_message(
        user_id,
        message_id,
        mark_read=bool(payload.get("mark_read", False)),
        archive=bool(payload.get("archive", False)),
    )


@router.post("/google/gmail/extract-tasks")
@_handle_google_errors
def extract_gmail_to_omnis_tasks(request: Request, payload: dict | None = None) -> dict:
    user_id = str((payload or {}).get("user_id", "desktop-user"))
    return request.app.state.google_suite.sync_gmail_to_omnis_tasks(user_id)


# --- Live Google Drive & Docs ---
@router.post("/google/drive/docs")
@_handle_google_errors
def create_live_google_doc(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.create_google_doc(
        user_id,
        title=str(payload.get("title") or ""),
        content=str(payload.get("content") or ""),
    )


@router.post("/google/drive/docs/{doc_id}/append")
@_handle_google_errors
def append_live_google_doc(request: Request, doc_id: str, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.append_google_doc(
        user_id, doc_id, str(payload.get("text") or ""),
    )


@router.patch("/google/drive/files/{file_id}")
@_handle_google_errors
def rename_live_drive_file(request: Request, file_id: str, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.rename_drive_file(
        user_id, file_id, str(payload.get("title") or ""),
    )


@router.post("/google/drive/index-memory")
@_handle_google_errors
def index_google_drive_to_memory(request: Request, payload: dict | None = None) -> dict:
    user_id = str((payload or {}).get("user_id", "desktop-user"))
    return request.app.state.google_suite.sync_drive_to_memory(user_id)


# --- Live Google Tasks ---
@router.post("/google/tasks")
@_handle_google_errors
def create_live_google_task(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.create_google_task(
        user_id,
        title=str(payload.get("title") or ""),
        notes=str(payload.get("notes") or ""),
        due_iso=payload.get("due_iso"),
    )


@router.patch("/google/tasks/{task_id}")
@_handle_google_errors
def update_live_google_task(request: Request, task_id: str, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.update_google_task(
        user_id,
        task_id,
        title=payload.get("title"),
        notes=payload.get("notes"),
        completed=payload.get("completed"),
    )


@router.delete("/google/tasks/{task_id}")
@_handle_google_errors
def delete_live_google_task(
    request: Request, task_id: str, user_id: str = "desktop-user",
) -> dict:
    return request.app.state.google_suite.delete_google_task(user_id, task_id)


# --- Approval-Gated Mail -> To-Do Proposals, Unified Delete & AI Completion Coaching ---
@router.post("/google/todo/approve-proposal")
@_handle_google_errors
def approve_mail_todo_proposal(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.approve_mail_todo_proposal(
        user_id,
        email_id=str(payload.get("email_id") or ""),
        title=str(payload.get("title") or ""),
        notes=str(payload.get("notes") or ""),
        due_iso=payload.get("due_iso") or payload.get("due"),
        kind=str(payload.get("kind") or "task"),
        inference_manager=getattr(request.app.state, "intelligence", None),
    )


@router.post("/google/todo/dismiss-proposal")
@_handle_google_errors
def dismiss_mail_todo_proposal(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.dismiss_mail_todo_proposal(
        user_id,
        email_id=str(payload.get("email_id") or ""),
    )


@router.delete("/google/todo/{task_id}")
@_handle_google_errors
def delete_unified_todo_task(
    request: Request,
    task_id: str,
    user_id: str = "desktop-user",
    source: str = "google_tasks",
) -> dict:
    return request.app.state.google_suite.delete_todo_task(
        user_id,
        task_id=task_id,
        source=source,
    )


@router.post("/google/todo/suggest")
@_handle_google_errors
def suggest_todo_completion(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    tips = request.app.state.google_suite.generate_task_completion_suggestions(
        user_id,
        title=str(payload.get("title") or ""),
        context=str(payload.get("context") or ""),
        due=payload.get("due"),
        kind=str(payload.get("kind") or "task"),
        task_id=payload.get("task_id"),
        inference_manager=getattr(request.app.state, "intelligence", None),
    )
    return {"suggestions": tips, "task_id": payload.get("task_id")}


# --- Approval Gate & Automations ---
@router.post("/google/actions/{action_id}/approve")
@_handle_google_errors
def approve_google_pending_action(
    request: Request, action_id: str, payload: dict | None = None,
) -> dict:
    user_id = str((payload or {}).get("user_id", "desktop-user"))
    return request.app.state.google_suite.approve_action(user_id, action_id)


@router.post("/google/actions/{action_id}/reject")
@_handle_google_errors
def reject_google_pending_action(
    request: Request, action_id: str, payload: dict | None = None,
) -> dict:
    user_id = str((payload or {}).get("user_id", "desktop-user"))
    return request.app.state.google_suite.reject_action(user_id, action_id)


@router.post("/google/automations")
def upsert_google_automation(request: Request, payload: dict) -> dict:
    import uuid

    user_id = str(payload.get("user_id", "desktop-user"))
    rule_id = str(payload.get("id") or f"gauto-{uuid.uuid4().hex[:8]}")
    return request.app.state.database.upsert_google_automation_rule(
        rule_id=rule_id,
        user_id=user_id,
        name=str(payload.get("name") or "Custom Google Automation"),
        trigger_kind=str(payload.get("trigger_kind") or "interval"),
        schedule_expr=str(payload.get("schedule_expr") or "every_15m"),
        action_kind=str(payload.get("action_kind") or "sync_all"),
        enabled=bool(payload.get("enabled", True)),
    )


@router.post("/google/automations/{rule_id}/run")
@_handle_google_errors
def run_google_automation_now(
    request: Request, rule_id: str, payload: dict | None = None,
) -> dict:
    user_id = str((payload or {}).get("user_id", "desktop-user"))
    return request.app.state.google_suite.run_automation_rule(user_id, rule_id)


# --- V2 Google Workspace Intelligence Endpoints ---
@router.post("/google/gmail/drafts")
@_handle_google_errors
def create_live_gmail_draft(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.create_gmail_draft(
        user_id,
        to=str(payload.get("to") or ""),
        subject=str(payload.get("subject") or ""),
        body=str(payload.get("body") or ""),
        thread_id=payload.get("thread_id"),
    )


@router.get("/google/calendar/events/{event_id}/brief")
@_handle_google_errors
def get_google_meeting_brief(
    request: Request, event_id: str, user_id: str = "desktop-user",
) -> dict:
    return request.app.state.google_suite.build_meeting_brief(user_id, event_id)


@router.post("/google/attach")
@_handle_google_errors
def attach_google_item_to_omnis(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.attach_item_to_omnis(
        user_id,
        service=str(payload.get("service") or ""),
        item_id=str(payload.get("item_id") or ""),
        target=str(payload.get("target") or "memory"),
        project_id=payload.get("project_id"),
    )


@router.get("/google/morning-briefing")
def get_google_morning_briefing(request: Request, user_id: str = "desktop-user") -> dict:
    return request.app.state.google_suite.morning_briefing(user_id)


@router.get("/brain/partitions")
def get_brain_partitions(request: Request, user_id: str = "desktop-user") -> dict:
    router_svc = getattr(request.app.state, "brain_router", None)
    if router_svc is None:
        return {"router": "unavailable", "total_domains": 0, "partitions": []}
    return router_svc.partition_status(user_id)


@router.post("/google/accounts/switch")
@_handle_google_errors
def switch_google_workspace_account(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    account_email = str(payload.get("account_email") or "").strip()
    if not account_email:
        raise ValueError("account_email is required")
    return request.app.state.google_suite.switch_account(user_id, account_email)


@router.post("/google/cache/purge")
def purge_google_workspace_cache(request: Request, payload: dict | None = None) -> dict:
    user_id = str((payload or {}).get("user_id", "desktop-user"))
    return request.app.state.google_suite.purge_local_cache(user_id)


@router.get("/google/security")
def get_google_workspace_security(request: Request, user_id: str = "desktop-user") -> dict:
    return request.app.state.google_suite.security_summary(user_id)


@router.get("/google/gmail/messages/{message_id}")
@_handle_google_errors
def get_google_gmail_message_detail(
    request: Request, message_id: str, user_id: str = "desktop-user",
) -> dict:
    return request.app.state.google_suite.get_gmail_message_detail(user_id, message_id)


@router.post("/google/gmail/smart-reply")
@_handle_google_errors
def generate_google_smart_reply(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    email_id = str(payload.get("email_id") or "").strip()
    if not email_id:
        raise ValueError("email_id is required")
    return request.app.state.google_suite.generate_smart_reply(
        user_id,
        email_id=email_id,
        tone=str(payload.get("tone") or "professional"),
        custom_instruction=str(payload.get("custom_instruction") or ""),
        use_llm=bool(payload.get("use_llm", True)),
        inference_manager=getattr(request.app.state, "intelligence", None),
    )


@router.post("/google/memory-candidates/approve")
@_handle_google_errors
def approve_google_memory_candidate(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.approve_memory_candidate(
        user_id,
        candidate_id=str(payload.get("candidate_id") or ""),
        content=str(payload.get("content") or ""),
        source_service=str(payload.get("source_service") or "google"),
        source_id=str(payload.get("source_id") or ""),
        project_id=payload.get("project_id"),
    )


@router.post("/google/memory-candidates/dismiss")
def dismiss_google_memory_candidate(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.dismiss_memory_candidate(
        user_id, str(payload.get("candidate_id") or ""),
    )


@router.post("/google/actions/propose")
@_handle_google_errors
def propose_google_external_action(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.propose_action(
        user_id,
        service=str(payload.get("service") or "google"),
        action_type=str(payload.get("action_type") or ""),
        title=str(payload.get("title") or "Google Workspace External Action"),
        payload=dict(payload.get("payload") or {}),
    )


# --- Unified Conversation Brain (Phases 1–6) ---
@router.get("/conversation/state")
def get_omnis_state_model(
    request: Request,
    user_id: str = "desktop-user",
    project_id: str | None = None,
    conversation_id: str | None = None,
) -> dict:
    return request.app.state.conversation_brain.build_state_model(
        user_id, project_id=project_id, conversation_id=conversation_id,
    )


@router.get("/conversation/routing")
def list_conversation_routing_decisions(
    request: Request, user_id: str = "desktop-user", limit: int = 30,
) -> list[dict]:
    return request.app.state.database.list_conversation_routing_logs(user_id, limit=limit)


@router.post("/conversation/classify")
def classify_and_rank_prompt(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    prompt = str(payload.get("message") or payload.get("prompt") or "").strip()
    use_llm = bool(payload.get("use_llm", False))
    brain = request.app.state.conversation_brain
    entity_matches = brain.entity_graph.match_prompt_entities(user_id, prompt)
    cls_res = brain.intent_router.classify(
        prompt, entity_matches=entity_matches, use_llm_tiebreaker=use_llm,
    )
    rank_res = brain.context_router.rank(prompt, cls_res, entity_matches=entity_matches)
    return {**cls_res, **rank_res, "matched_entities": entity_matches}


@router.get("/conversation/entities")
def list_cross_source_entities(
    request: Request, user_id: str = "desktop-user",
) -> dict:
    return request.app.state.conversation_brain.entity_graph.build_graph(user_id)


@router.get("/conversation/entities/dossier")
def get_cross_source_entity_dossier(
    request: Request, user_id: str = "desktop-user", query: str = "",
) -> dict:
    dossier = request.app.state.conversation_brain.entity_graph.build_dossier(user_id, query)
    return dossier or {"entity": None, "query": query, "found": False}


@router.get("/conversation/observations")
def list_proactive_chat_observations(
    request: Request, user_id: str = "desktop-user",
) -> list[dict]:
    return request.app.state.conversation_brain.list_observations(user_id)


@router.post("/conversation/observations/{obs_id}/dismiss")
def dismiss_proactive_chat_observation(
    request: Request, obs_id: str, payload: dict | None = None,
) -> dict:
    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    fp = body.get("state_fingerprint")
    return request.app.state.conversation_brain.dismiss_observation(
        user_id, obs_id, state_fingerprint=str(fp) if fp is not None else None,
    )


# --- Autonomous Software Execution Engine & Workflow Progress Center ---
@router.get("/workflows/capabilities")
def get_autonomous_workflow_capabilities(request: Request) -> dict:
    return request.app.state.autonomous_engine.get_workflow_capabilities()


@router.post("/projects/{project_id}/run")
def run_generated_fullstack_app(
    request: Request, project_id: str, payload: dict | None = None,
) -> dict:
    from fastapi import HTTPException

    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    restart = bool(body.get("restart", False))
    try:
        proj = request.app.state.project_service.get(project_id, user_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=f"Project not found: {project_id}") from exc
    try:
        return request.app.state.live_app_runner.start(project_id, proj.root_path, restart=restart)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/projects/{project_id}/stop")
def stop_generated_fullstack_app(request: Request, project_id: str) -> dict:
    return request.app.state.live_app_runner.stop(project_id)


@router.get("/projects/{project_id}/runner-status")
def get_generated_fullstack_app_status(
    request: Request, project_id: str, user_id: str = "desktop-user",
) -> dict:
    root_path = None
    try:
        proj = request.app.state.project_service.get(project_id, user_id)
        root_path = getattr(proj, "root_path", None)
    except Exception:  # noqa: BLE001
        pass
    return request.app.state.live_app_runner.status(project_id, root_path=root_path)


@router.get("/workflows")
def list_autonomous_workflows(
    request: Request, user_id: str = "desktop-user", limit: int = 20,
) -> list[dict]:
    return request.app.state.autonomous_engine.list_workflows(user_id, limit=limit)


def _analyze_workflow_image_attachment(
    request: Request,
    name: str,
    image_base64: str,
) -> str:
    """Use an installed local Ollama vision model to analyze an attached wireframe/mockup if available."""
    synth = getattr(getattr(request.app.state, "autonomous_engine", None), "_synthesis", None)
    if synth is None:
        return f"[Attached image: {name}]"
    try:
        caps = synth.detect_capabilities()
        vision_models = caps.get("vision_models") or []
        if not vision_models:
            return (
                f"[Attached image: {name} — no local vision model installed; "
                "use filename & Project Brief context]"
            )
        vision_model = str(vision_models[0])
        import httpx

        resp = httpx.post(
            f"{synth.ollama_base_url}/api/generate",
            json={
                "model": vision_model,
                "prompt": (
                    "Describe the application UI, layout, navigation, sections, entities, "
                    "data fields, and visual style shown in this image concisely for a software architect."
                ),
                "images": [image_base64],
                "stream": False,
            },
            timeout=httpx.Timeout(connect=10.0, read=60.0, write=30.0, pool=10.0),
        )
        resp.raise_for_status()
        summary = str(resp.json().get("response") or "").strip()
        if summary:
            return f"[Vision analysis of {name} via {vision_model}]\n{summary[:1800]}"
    except Exception:  # noqa: BLE001
        pass
    return f"[Attached image: {name}]"


@router.post("/workflows/start")
def start_autonomous_workflow(request: Request, payload: dict) -> dict:
    from fastapi import HTTPException

    from app.api.attachments import extract_attachments

    user_id = str(payload.get("user_id", "desktop-user"))
    project_name = str(payload.get("project_name") or "").strip() or None
    objective = str(
        payload.get("project_brief")
        or payload.get("objective")
        or payload.get("message")
        or ""
    ).strip()

    raw_attachments = payload.get("attachments") or []
    attachment_sections: list[str] = []
    if isinstance(raw_attachments, list) and raw_attachments:
        try:
            extracted, _ = extract_attachments(raw_attachments)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        for att in extracted:
            if att.get("kind") == "text":
                text_body = str(att.get("text") or "").strip()[:3000]
                if text_body:
                    attachment_sections.append(
                        f"--- Attached File: {att['name']} ---\n{text_body}"
                    )
            elif att.get("kind") == "image":
                attachment_sections.append(
                    _analyze_workflow_image_attachment(
                        request,
                        str(att.get("name") or "image"),
                        str(att.get("image_base64") or ""),
                    )
                )

    if attachment_sections:
        attached_block = "\n\nATTACHED REFERENCE SPECIFICATIONS:\n" + "\n\n".join(attachment_sections)
        objective = f"{objective}{attached_block}".strip()

    if not objective:
        raise HTTPException(status_code=400, detail="project_brief or objective is required")
    return request.app.state.autonomous_engine.execute_objective(
        user_id,
        objective,
        project_id=payload.get("project_id"),
        project_name=project_name,
        inject_self_healing_demo=bool(payload.get("inject_self_healing_demo", True)),
        run_async=bool(payload.get("run_async", False)),
        synthesis_mode=payload.get("synthesis_mode"),
    )


_PREVIEW_ALLOWED_SUFFIXES = frozenset({
    ".html", ".htm", ".css", ".js", ".mjs", ".svg", ".png", ".jpg", ".jpeg",
    ".webp", ".gif", ".ico", ".woff", ".woff2", ".ttf", ".json", ".txt", ".md",
})
_PREVIEW_BLOCKED_DIRS = frozenset({".git", "data", "__pycache__", "scripts", "tests", ".venv"})
_PREVIEW_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'none'; "
    "form-action 'none'; "
    "frame-src 'none'; "
    "child-src 'none'; "
    "worker-src 'none'; "
    "object-src 'none'; "
    "base-uri 'none'"
)


@router.get("/projects/{project_id}/preview/{file_path:path}")
def serve_synthesized_project_preview(
    request: Request,
    project_id: str,
    file_path: str = "index.html",
    user_id: str = "desktop-user",
):
    import mimetypes
    from pathlib import Path

    from fastapi import HTTPException
    from fastapi.responses import FileResponse

    rel = (file_path or "index.html").strip().lstrip("/\\") or "index.html"
    proj = None
    try:
        proj = request.app.state.project_service.get(project_id, user_id)
    except LookupError:
        db = request.app.state.database
        with db._lock:
            row = db._db().execute(
                "SELECT root_path FROM projects WHERE id=?", (project_id,),
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Project not found")
        root = Path(str(row["root_path"])).resolve()
    else:
        root = Path(proj.root_path).resolve()

    target = (root / rel).resolve()
    if root not in target.parents and target != root:
        raise HTTPException(status_code=403, detail="Unsafe preview path")
    if target.is_dir():
        target = (target / "index.html").resolve()

    rel_parts = target.relative_to(root).parts
    if any(part.startswith(".") or part.lower() in _PREVIEW_BLOCKED_DIRS for part in rel_parts):
        raise HTTPException(status_code=403, detail="Access to internal workspace path is forbidden")
    if target.suffix.lower() not in _PREVIEW_ALLOWED_SUFFIXES:
        raise HTTPException(status_code=403, detail=f"Preview file type not permitted: {target.suffix}")
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"Preview asset not found: {rel}")

    media_type, _ = mimetypes.guess_type(str(target))
    if target.suffix.lower() in {".js", ".mjs"}:
        media_type = "application/javascript"
    elif target.suffix.lower() == ".svg":
        media_type = "image/svg+xml"
    return FileResponse(
        path=str(target),
        media_type=media_type or "application/octet-stream",
        headers={
            "Content-Security-Policy": _PREVIEW_CSP,
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
        },
    )


@router.get("/workflows/{workflow_id}")
def get_autonomous_workflow_snapshot(
    request: Request, workflow_id: str, user_id: str = "desktop-user",
) -> dict:
    from fastapi import HTTPException

    try:
        return request.app.state.autonomous_engine.get_workflow(workflow_id, user_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/workflows/{workflow_id}/pause")
def pause_autonomous_workflow(
    request: Request, workflow_id: str, payload: dict | None = None,
) -> dict:
    from fastapi import HTTPException

    user_id = str((payload or {}).get("user_id", "desktop-user"))
    try:
        return request.app.state.autonomous_engine.pause_workflow(workflow_id, user_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/workflows/{workflow_id}/resume")
def resume_autonomous_workflow(
    request: Request, workflow_id: str, payload: dict | None = None,
) -> dict:
    from fastapi import HTTPException

    user_id = str((payload or {}).get("user_id", "desktop-user"))
    try:
        return request.app.state.autonomous_engine.resume_workflow(workflow_id, user_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/workflows/{workflow_id}/cancel")
def cancel_autonomous_workflow(
    request: Request, workflow_id: str, payload: dict | None = None,
) -> dict:
    from fastapi import HTTPException

    user_id = str((payload or {}).get("user_id", "desktop-user"))
    try:
        return request.app.state.autonomous_engine.cancel_workflow(workflow_id, user_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/workflows/{workflow_id}")
def delete_autonomous_workflow(
    request: Request, workflow_id: str, user_id: str = "desktop-user",
) -> dict:
    from fastapi import HTTPException

    try:
        return request.app.state.autonomous_engine.delete_workflow(workflow_id, user_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/workflows/{workflow_id}/upgrade")
def upgrade_autonomous_workflow(
    request: Request, workflow_id: str, payload: dict,
) -> dict:
    from fastapi import HTTPException

    user_id = str(payload.get("user_id", "desktop-user"))
    instruction = str(payload.get("instruction") or payload.get("objective") or "").strip()
    try:
        return request.app.state.autonomous_engine.upgrade_workflow(
            workflow_id, user_id, instruction,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- Self-Maintaining Memory Bank Health & Compaction ---
@router.get("/memory/health")
def get_memory_bank_health(request: Request, user_id: str = "desktop-user") -> dict:
    from pathlib import Path

    from app.memory.lifecycle import MemoryLifecycleService

    db = request.app.state.database
    db_path = Path(str(getattr(db, "path", None) or getattr(db, "_path", "data/omnis.db")))
    return MemoryLifecycleService().health_report(db_path, user_id)


@router.post("/memory/compact")
def compact_memory_bank(request: Request, payload: dict | None = None) -> dict:
    from pathlib import Path

    from app.memory.lifecycle import MemoryLifecycleService

    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    db = request.app.state.database
    db_path = Path(str(getattr(db, "path", None) or getattr(db, "_path", "data/omnis.db")))
    return MemoryLifecycleService().compact_and_clean(
        db_path,
        user_id,
        memory_service=getattr(request.app.state, "memory_service", None),
    )


@router.post("/workflows/{workflow_id}/check-breach")
def check_workflow_deadline_breach(
    request: Request, workflow_id: str, payload: dict | None = None,
) -> dict:
    from fastapi import HTTPException

    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    sim_elapsed = body.get("simulated_elapsed_seconds")
    blocker = body.get("blocker")
    try:
        return request.app.state.autonomous_engine.check_deadline_breach(
            workflow_id,
            user_id,
            simulated_elapsed_seconds=float(sim_elapsed) if sim_elapsed is not None else None,
            blocker=str(blocker) if blocker else None,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# --- Phase 8: OMNIS Unified 8-Category Notification Center ---
@router.get("/notifications")
def get_notification_hub(
    request: Request,
    user_id: str = "desktop-user",
    category: str | None = None,
    sync_ambient: bool = True,
) -> dict:
    return request.app.state.notification_service.list_hub(
        user_id, category=category, sync_ambient=sync_ambient,
    )


@router.post("/notifications/create")
def create_custom_notification(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.notification_service.notify(
        user_id,
        category=str(payload.get("category") or "execution"),
        title=str(payload.get("title") or "OMNIS Notification"),
        message=str(payload.get("message") or ""),
        severity=str(payload.get("severity") or "info"),
        related_url=str(payload.get("related_url") or "/"),
        related_label=str(payload.get("related_label") or "Open"),
        related_id=payload.get("related_id"),
    )


@router.post("/notifications/read-all")
def mark_all_notifications_read(request: Request, payload: dict | None = None) -> dict:
    user_id = str((payload or {}).get("user_id", "desktop-user"))
    return request.app.state.notification_service.mark_all_read(user_id)


@router.post("/notifications/{notif_id}/read")
def mark_single_notification_read(
    request: Request, notif_id: str, payload: dict | None = None,
) -> dict:
    from fastapi import HTTPException

    user_id = str((payload or {}).get("user_id", "desktop-user"))
    try:
        return request.app.state.notification_service.mark_read(user_id, notif_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/notifications/{notif_id}/dismiss")
def dismiss_single_notification(
    request: Request, notif_id: str, payload: dict | None = None,
) -> dict:
    from fastapi import HTTPException

    user_id = str((payload or {}).get("user_id", "desktop-user"))
    try:
        return request.app.state.notification_service.dismiss(user_id, notif_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/notifications/{notif_id}/snooze")
def snooze_single_notification(
    request: Request, notif_id: str, payload: dict | None = None,
) -> dict:
    from fastapi import HTTPException

    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    minutes = int(body.get("minutes", 60))
    try:
        return request.app.state.notification_service.snooze(user_id, notif_id, minutes=minutes)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# --- OMNIS First-Class Plugin Ecosystem & Evidence Audit ---
@router.get("/ui-pack")
def get_omnis_offline_ui_pack() -> dict:
    from app.omnis_ui import get_ui_pack_status

    return get_ui_pack_status()


@router.get("/plugins")
def list_omnis_plugins(request: Request, include_health: bool = True) -> list[dict]:
    return request.app.state.plugin_registry.list_plugins(include_health=include_health)


@router.get("/plugins/executions")
def list_omnis_plugin_executions(
    request: Request,
    user_id: str = "desktop-user",
    workflow_id: str | None = None,
    plugin_id: str | None = None,
    limit: int = 40,
) -> list[dict]:
    return request.app.state.plugin_registry.list_executions(
        user_id, workflow_id=workflow_id, plugin_id=plugin_id, limit=limit,
    )


@router.get("/plugins/approvals")
def list_omnis_plugin_pending_approvals(
    request: Request, user_id: str = "desktop-user",
) -> list[dict]:
    return request.app.state.plugin_registry.list_pending_approvals(user_id)


@router.post("/plugins/approvals/{proposal_id}/approve")
def approve_omnis_plugin_proposal(
    request: Request, proposal_id: str, payload: dict | None = None,
) -> dict:
    from fastapi import HTTPException

    user_id = str((payload or {}).get("user_id", "desktop-user"))
    try:
        return request.app.state.plugin_registry.approve_and_execute_proposal(user_id, proposal_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/plugins/approvals/{proposal_id}/reject")
def reject_omnis_plugin_proposal(
    request: Request, proposal_id: str, payload: dict | None = None,
) -> dict:
    from fastapi import HTTPException

    user_id = str((payload or {}).get("user_id", "desktop-user"))
    try:
        return request.app.state.plugin_registry.reject_proposal(user_id, proposal_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/plugins/{plugin_id}")
def get_single_omnis_plugin(request: Request, plugin_id: str) -> dict:
    from fastapi import HTTPException

    try:
        return request.app.state.plugin_registry.get_plugin(plugin_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/plugins/{plugin_id}")
def configure_single_omnis_plugin(
    request: Request, plugin_id: str, payload: dict,
) -> dict:
    from fastapi import HTTPException

    try:
        return request.app.state.plugin_registry.configure_plugin(
            plugin_id,
            enabled=payload.get("enabled"),
            granted_permissions=payload.get("granted_permissions"),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/plugins/{plugin_id}/invoke")
def invoke_omnis_plugin_action(
    request: Request, plugin_id: str, payload: dict,
) -> dict:
    from fastapi import HTTPException

    user_id = str(payload.get("user_id", "desktop-user"))
    action_name = str(payload.get("action") or payload.get("action_name") or "").strip()
    if not action_name:
        raise HTTPException(status_code=400, detail="action is required")
    arguments = payload.get("arguments")
    if not isinstance(arguments, dict):
        arguments = {}
    try:
        return request.app.state.plugin_registry.invoke(
            user_id,
            plugin_id,
            action_name,
            arguments,
            workflow_id=payload.get("workflow_id"),
            approved_proposal_id=payload.get("approved_proposal_id"),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# First-Run Onboarding Flow (Owner-first, local-first, real-progress NDJSON)
# ---------------------------------------------------------------------------


def _ndjson_stream(events):
    import json

    for event in events:
        yield json.dumps(event) + "\n"


@router.get("/onboarding/status")
def get_onboarding_status(
    request: Request, user_id: str = "desktop-user",
) -> dict:
    return request.app.state.onboarding_service.get_status(user_id)


@router.put("/onboarding/owner")
def save_onboarding_owner(request: Request, payload: dict) -> dict:
    from fastapi import HTTPException

    user_id = str(payload.get("user_id", "desktop-user"))
    try:
        return request.app.state.onboarding_service.save_owner_profile(
            user_id,
            display_name=str(payload.get("display_name", "")),
            primary_role=str(payload.get("primary_role", "general")),
            communication_style=str(payload.get("communication_style", "balanced")),
            preferred_title=str(payload.get("preferred_title", "")),
            primary_focus=str(payload.get("primary_focus", "")),
            timezone=str(payload.get("timezone", "")),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/onboarding/scan")
def stream_onboarding_hardware_scan(
    request: Request, payload: dict | None = None,
):
    from fastapi.responses import StreamingResponse

    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    events = request.app.state.onboarding_service.stream_hardware_scan(user_id)
    return StreamingResponse(
        _ndjson_stream(events),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache"},
    )


@router.post("/onboarding/ollama/install")
def stream_onboarding_ollama_install(
    request: Request, payload: dict | None = None,
):
    from fastapi.responses import StreamingResponse

    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    events = request.app.state.onboarding_service.stream_install_ollama(user_id)
    return StreamingResponse(
        _ndjson_stream(events),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache"},
    )


@router.post("/onboarding/models/install")
def stream_onboarding_model_install(request: Request, payload: dict):
    from fastapi import HTTPException
    from fastapi.responses import StreamingResponse

    user_id = str(payload.get("user_id", "desktop-user"))
    tier = str(payload.get("tier", "standard"))
    custom_models = payload.get("custom_models")
    if custom_models is not None and not isinstance(custom_models, dict):
        raise HTTPException(status_code=400, detail="custom_models must be an object")

    gen = request.app.state.onboarding_service.stream_install_models(
        user_id,
        tier=tier,
        custom_models=custom_models,
    )
    # Prime generator once so upfront tier/tag validation errors return HTTP 400
    try:
        first_event = next(gen)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except StopIteration:
        first_event = None

    def _chained():
        if first_event is not None:
            yield first_event
        yield from gen

    return StreamingResponse(
        _ndjson_stream(_chained()),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache"},
    )


@router.post("/onboarding/models/cancel")
def cancel_onboarding_model_install(
    request: Request, payload: dict | None = None,
) -> dict:
    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    model_name = body.get("model_name")
    return request.app.state.onboarding_service.cancel_model_install(
        user_id,
        model_name=str(model_name) if model_name else None,
    )


@router.post("/onboarding/models/retry")
def stream_onboarding_model_retry(
    request: Request, payload: dict | None = None,
):
    from fastapi.responses import StreamingResponse

    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    model_name = body.get("model_name")
    events = request.app.state.onboarding_service.stream_retry_models(
        user_id,
        model_name=str(model_name) if model_name else None,
    )
    return StreamingResponse(
        _ndjson_stream(events),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache"},
    )


@router.post("/onboarding/initialize")
def initialize_onboarding_workspace(
    request: Request, payload: dict | None = None,
) -> dict:
    from fastapi import HTTPException

    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    selected_tier = body.get("selected_tier")
    custom_models = body.get("custom_models")
    if custom_models is not None and not isinstance(custom_models, dict):
        raise HTTPException(status_code=400, detail="custom_models must be an object")
    try:
        return request.app.state.onboarding_service.initialize_workspace(
            user_id,
            selected_tier=str(selected_tier) if selected_tier else None,
            custom_models=custom_models,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/onboarding/skip")
def skip_onboarding(request: Request, payload: dict | None = None) -> dict:
    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    return request.app.state.onboarding_service.skip(user_id)


# ---------------------------------------------------------------------------
# OMNIS V2.5 — Core Panic Button & Intelligence Stabilization System
# ---------------------------------------------------------------------------
@router.post("/stabilize/panic")
def trigger_intelligence_panic(request: Request, payload: dict | None = None) -> dict:
    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    return request.app.state.stabilizer.trigger_panic(
        user_id,
        reason=str(body.get("reason") or "Manual stabilization requested"),
        anomaly_type=str(body.get("anomaly_type") or "manual_panic"),
        active_project_id=str(body.get("active_project_id")) if body.get("active_project_id") else None,
        conversation_id=str(body.get("conversation_id")) if body.get("conversation_id") else None,
        active_model=str(body.get("active_model") or "local"),
        elapsed_ms=int(body.get("elapsed_ms") or 0),
        previous_core_state=str(body.get("previous_core_state") or "AI_THINKING"),
    )


@router.post("/stabilize/recover")
def recover_from_stabilization(request: Request, payload: dict | None = None) -> dict:
    from fastapi import HTTPException

    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    action = str(body.get("action") or "resume")
    snapshot_id = str(body.get("snapshot_id")) if body.get("snapshot_id") else None
    try:
        return request.app.state.stabilizer.recover(
            user_id,
            action=action,
            snapshot_id=snapshot_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/stabilize/status")
def get_stabilization_status(request: Request) -> dict:
    return request.app.state.stabilizer.status()


# ---------------------------------------------------------------------------
# OMNIS V2 CP-1 — Real-Time OS Notifications & Quiet Hours Preferences
# ---------------------------------------------------------------------------
@router.get("/notifications/preferences")
def get_os_notification_preferences(
    request: Request, user_id: str = "desktop-user",
) -> dict:
    return request.app.state.notification_alerts.get_preferences(user_id)


@router.post("/notifications/preferences")
def update_os_notification_preferences(
    request: Request, payload: dict | None = None,
) -> dict:
    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    return request.app.state.notification_alerts.update_preferences(user_id, body)


@router.post("/notifications/test-os-alert")
def emit_test_os_alert(
    request: Request, payload: dict | None = None,
) -> dict:
    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    return request.app.state.notification_alerts.emit_test_alert(
        user_id,
        title=str(body.get("title") or "OMNIS Real-Time OS Alerts Active"),
        body=str(body.get("body") or "High-signal alerts for approvals, workflows, stabilization & Google updates are live."),
        route=str(body.get("route") or "/activity"),
    )


# ---------------------------------------------------------------------------
# OMNIS V2 CP-2 — Deep Repository Intelligence, Surgical Edits & User Profile
# ---------------------------------------------------------------------------
@router.get("/projects/{project_id}/deep-intelligence")
def get_project_deep_intelligence(
    request: Request, project_id: str, user_id: str = "desktop-user",
) -> dict:
    from fastapi import HTTPException

    from app.intelligence.deep_repo import inspect_repository_deep

    try:
        proj = request.app.state.project_service.get(project_id, user_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=f"Project not found: {project_id}") from exc
    try:
        data = inspect_repository_deep(project_id, proj.name, proj.root_path)
    except (ValueError, PermissionError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    data["decisions"] = request.app.state.deep_repo_manager.list_decisions(project_id)
    data["surgical_proposals"] = request.app.state.deep_repo_manager.list_proposals(project_id)
    return data


@router.get("/projects/{project_id}/file-content")
def read_project_repo_file(
    request: Request, project_id: str, path: str, user_id: str = "desktop-user",
) -> dict:
    from fastapi import HTTPException

    try:
        proj = request.app.state.project_service.get(project_id, user_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=f"Project not found: {project_id}") from exc
    try:
        return request.app.state.deep_repo_manager.read_repo_file(proj.root_path, path)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/projects/{project_id}/surgical-edit/propose")
def propose_project_surgical_edit(
    request: Request, project_id: str, payload: dict,
) -> dict:
    from fastapi import HTTPException

    user_id = str(payload.get("user_id", "desktop-user"))
    try:
        proj = request.app.state.project_service.get(project_id, user_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=f"Project not found: {project_id}") from exc
    try:
        prop = request.app.state.deep_repo_manager.propose_surgical_edit(
            project_id,
            proj.root_path,
            rel_path=str(payload.get("rel_path") or ""),
            new_content=str(payload.get("new_content") or ""),
            reason=str(payload.get("reason") or ""),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        request.app.state.event_bus.publish(
            "approval.created",
            {"title": f"Surgical Edit: {prop['rel_path']}", "reason": prop["reason"], "project_id": project_id},
        )
    except Exception:  # noqa: BLE001
        pass
    return prop


@router.post("/projects/{project_id}/surgical-edit/{proposal_id}/approve")
def approve_project_surgical_edit(
    request: Request, project_id: str, proposal_id: str,
) -> dict:
    from fastapi import HTTPException

    try:
        return request.app.state.deep_repo_manager.approve_surgical_edit(project_id, proposal_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, PermissionError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/projects/{project_id}/surgical-edit/{proposal_id}/rollback")
def rollback_project_surgical_edit(
    request: Request, project_id: str, proposal_id: str,
) -> dict:
    from fastapi import HTTPException

    try:
        return request.app.state.deep_repo_manager.rollback_surgical_edit(project_id, proposal_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, PermissionError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/projects/{project_id}/decisions")
def list_project_decisions(request: Request, project_id: str) -> list[dict]:
    return request.app.state.deep_repo_manager.list_decisions(project_id)


@router.post("/projects/{project_id}/decisions")
def add_project_decision(request: Request, project_id: str, payload: dict) -> dict:
    from fastapi import HTTPException

    title = str(payload.get("title") or "").strip()
    rationale = str(payload.get("rationale") or "").strip()
    if not title or not rationale:
        raise HTTPException(status_code=400, detail="Both title and rationale are required.")
    return request.app.state.deep_repo_manager.add_decision(
        project_id,
        title=title,
        rationale=rationale,
        rejected_alternatives=str(payload.get("rejected_alternatives") or ""),
        status=str(payload.get("status") or "accepted"),
    )


@router.get("/user-intelligence")
def get_user_intelligence(request: Request, user_id: str = "desktop-user") -> dict:
    return request.app.state.user_intelligence.get_profile(user_id)


@router.post("/user-intelligence/refresh")
def refresh_user_intelligence(request: Request, payload: dict | None = None) -> dict:
    user_id = str((payload or {}).get("user_id", "desktop-user"))
    return request.app.state.user_intelligence.refresh_profile(user_id)


@router.post("/user-intelligence/toggle")
def toggle_user_intelligence(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.user_intelligence.set_learning_enabled(
        user_id, bool(payload.get("learning_enabled", True)),
    )


@router.post("/user-intelligence/trait")
def upsert_user_intelligence_trait(request: Request, payload: dict) -> dict:
    from fastapi import HTTPException

    user_id = str(payload.get("user_id", "desktop-user"))
    try:
        return request.app.state.user_intelligence.add_or_update_trait(
            user_id,
            category=str(payload.get("category") or "Coding Style"),
            value=str(payload.get("value") or ""),
            trait_id=str(payload["trait_id"]) if payload.get("trait_id") else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/user-intelligence/trait/{trait_id}")
def delete_user_intelligence_trait(
    request: Request, trait_id: str, user_id: str = "desktop-user",
) -> dict:
    return request.app.state.user_intelligence.delete_trait(user_id, trait_id)


# ---------------------------------------------------------------------------
# OMNIS V2 CP-3 — 3-Mode OmniRoute + Ponytail + Canonical Shared Context
# ---------------------------------------------------------------------------
def _sync_active_project_into_omniroute(
    request: Request,
    user_id: str = "desktop-user",
    preferred_project_id: str | None = None,
) -> None:
    """Keep OmniRoute's Canonical Shared Context Envelope synced with the real active Project Brain.

    Never overwrites an already-synced active project/workflow with an arbitrary list[0] fallback.
    """
    engine = getattr(request.app.state, "omniroute_engine", None)
    proj_svc = getattr(request.app.state, "project_service", None)
    if engine is None or proj_svc is None:
        return
    try:
        projects = list(proj_svc.list(user_id) or [])
        if not projects:
            return
        current_env = engine.get_shared_envelope()
        target = None
        if preferred_project_id:
            target = next((p for p in projects if str(p.id) == str(preferred_project_id)), None)
        if target is None:
            # Preserve existing synced project if it still exists; only default to projects[0] when empty
            existing_id = current_env.get("project_id")
            if existing_id and any(str(p.id) == str(existing_id) for p in projects):
                return
            target = next((p for p in projects if getattr(p, "is_active", False)), None) or projects[0]
        if target is not None and (
            current_env.get("project_id") != str(target.id) or current_env.get("project_name") != str(target.name)
        ):
            engine.sync_project_context(
                project_id=str(target.id),
                project_name=str(target.name),
            )
    except Exception:  # noqa: BLE001
        pass


@router.get("/omniroute/status")
def get_omniroute_status(
    request: Request,
    user_id: str = "desktop-user",
    force: bool = False,
    project_id: str | None = None,
) -> dict:
    _sync_active_project_into_omniroute(request, user_id=user_id, preferred_project_id=project_id)
    return request.app.state.omniroute_engine.status(force_probe=force)


@router.post("/omniroute/mode")
def set_omniroute_mode(request: Request, payload: dict) -> dict:
    from fastapi import HTTPException

    try:
        _sync_active_project_into_omniroute(request, user_id=str(payload.get("user_id", "desktop-user")))
        return request.app.state.omniroute_engine.set_mode(
            str(payload.get("mode") or "local"),
            omniroute_url=str(payload["omniroute_url"]) if payload.get("omniroute_url") else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/omniroute/setup")
def setup_omniroute_gateway(request: Request, payload: dict | None = None) -> dict:
    body = payload or {}
    _sync_active_project_into_omniroute(request, user_id=str(body.get("user_id", "desktop-user")))
    return request.app.state.omniroute_engine.setup_or_start_omniroute(
        allow_install=bool(body.get("allow_install", True)),
        async_mode=bool(body.get("async_mode", False)),
    )


@router.post("/omniroute/api-key")
def save_omniroute_api_key(request: Request, payload: dict) -> dict:
    api_key = str(payload.get("api_key") or "").strip()
    return request.app.state.omniroute_engine.set_api_key(api_key)


@router.post("/omniroute/oauth/{provider_id}")
def start_omniroute_oauth(request: Request, provider_id: str) -> dict:
    from fastapi import HTTPException

    try:
        return request.app.state.omniroute_engine.launch_oauth_provider(provider_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/omniroute/quick-connect/{provider_id}")
def quick_connect_omniroute_provider(request: Request, provider_id: str) -> dict:
    from fastapi import HTTPException

    try:
        return request.app.state.omniroute_engine.quick_connect_provider(provider_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/omniroute/sync-context")
def sync_omniroute_ecosystem_context(request: Request, payload: dict | None = None) -> dict:
    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    if body.get("project_id") or body.get("project_name"):
        request.app.state.omniroute_engine.sync_project_context(
            project_id=str(body["project_id"]) if body.get("project_id") else None,
            project_name=str(body.get("project_name") or ""),
            architecture_contract=body.get("architecture_contract") if isinstance(body.get("architecture_contract"), dict) else None,
            active_goal=str(body["active_goal"]) if body.get("active_goal") else None,
        )
    else:
        _sync_active_project_into_omniroute(request, user_id=user_id)
    return request.app.state.omniroute_engine.status(force_probe=True)


@router.post("/omniroute/stop")
def stop_omniroute_gateway(request: Request) -> dict:
    return request.app.state.omniroute_engine.stop_omniroute()


@router.post("/omniroute/ponytail-preview")
def preview_ponytail_compression(payload: dict) -> dict:
    from app.runtime.omniroute_engine import ponytail_compress_and_redact

    return ponytail_compress_and_redact(
        str(payload.get("text") or ""),
        redact_pii=bool(payload.get("redact_pii", True)),
    )


@router.get("/omniroute/handoff-envelope")
def get_shared_handoff_envelope(request: Request) -> dict:
    return request.app.state.omniroute_engine.get_shared_envelope()


@router.post("/omniroute/handoff-envelope")
def update_shared_handoff_envelope(request: Request, payload: dict) -> dict:
    return request.app.state.omniroute_engine.update_shared_envelope(payload)


# ---------------------------------------------------------------------------
# OMNIS V2 CP-4 — Signature Built-In OMNIS Voice (Zero User API Keys)
# ---------------------------------------------------------------------------
@router.get("/voice/status")
def get_signature_voice_status(request: Request, user_id: str = "desktop-user") -> dict:
    return request.app.state.voice_engine.get_status(user_id)


@router.post("/voice/preferences")
def update_signature_voice_preferences(request: Request, payload: dict | None = None) -> dict:
    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    return request.app.state.voice_engine.update_preferences(user_id, body)


@router.post("/voice/speak")
def speak_signature_omnis_voice(request: Request, payload: dict) -> Any:
    from fastapi.responses import Response

    user_id = str(payload.get("user_id", "desktop-user"))
    text = str(payload.get("text") or "").strip()
    wav_bytes, engine_used = request.app.state.voice_engine.synthesize_wav(text, user_id=user_id)
    return Response(
        content=wav_bytes,
        media_type="audio/wav",
        headers={"X-OMNIS-Voice-Engine": engine_used},
    )


@router.post("/voice/listen")
def listen_local_omnis_voice(request: Request, payload: dict | None = None) -> dict:
    body = payload or {}
    timeout_seconds = int(body.get("timeout_seconds") or 8)
    return request.app.state.voice_engine.listen_once(timeout_seconds=timeout_seconds)


# ---------------------------------------------------------------------------
# OMNIS V2 CP-5 — OMNIS Analytic Intelligence, Branded PDF & Data Analysis Skill
# ---------------------------------------------------------------------------
@router.get("/analytics/overview")
def get_omnis_analytic_intelligence(
    request: Request,
    user_id: str = "desktop-user",
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    return request.app.state.analytic_intelligence.get_snapshot(
        user_id,
        start_date=start_date,
        end_date=end_date,
    )


@router.post("/analytics/export-pdf", response_model=None)
def export_omnis_analytics_pdf(request: Request, payload: dict | None = None) -> Response | dict:
    import base64
    from datetime import datetime

    from fastapi import HTTPException

    body = payload or {}
    user_id = str(body.get("user_id", "desktop-user"))
    owner_name = str(body.get("owner_name") or "OMNIS Owner")
    start_date = str(body["start_date"]) if body.get("start_date") else None
    end_date = str(body["end_date"]) if body.get("end_date") else None
    try:
        pdf_bytes = request.app.state.analytic_intelligence.export_branded_pdf(
            user_id,
            owner_name=owner_name,
            start_date=start_date,
            end_date=end_date,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    dl_name = f"OMNIS_V2_Analytic_Intelligence_{stamp}.pdf"
    if str(body.get("encoding") or "").lower() == "base64":
        return {
            "filename": dl_name,
            "content_base64": base64.b64encode(pdf_bytes).decode("ascii"),
            "size_bytes": len(pdf_bytes),
        }
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{dl_name}"'},
    )


@router.post("/analytics/data-analyze")
def analyze_uploaded_dataset(request: Request, payload: dict) -> dict:
    import base64

    from fastapi import HTTPException

    from app.analytics.analytic_intelligence import profile_and_query_dataset

    filename = str(payload.get("filename") or "dataset.csv")
    b64 = str(payload.get("content_base64") or "").strip()
    raw_text = str(payload.get("content_text") or "")
    if b64:
        try:
            raw_bytes = base64.b64decode(b64)
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid base64 dataset payload.") from exc
    elif raw_text.strip():
        raw_bytes = raw_text.encode("utf-8")
    else:
        raise HTTPException(status_code=400, detail="Provide content_base64 or content_text.")

    use_ai = payload.get("use_ai", True) is not False
    inference_mgr = getattr(request.app.state, "intelligence", None) if use_ai else None

    try:
        return profile_and_query_dataset(
            filename=filename,
            raw_bytes=raw_bytes,
            question=str(payload.get("question") or ""),
            sql_query=str(payload.get("sql_query") or ""),
            row_limit=int(payload.get("row_limit") or 50),
            inference_manager=inference_mgr,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/analytics/data-export-pdf", response_model=None)
def export_data_analysis_report_pdf(request: Request, payload: dict) -> Response | dict:
    import base64
    import re
    from datetime import datetime
    from pathlib import Path

    from fastapi import HTTPException

    from app.analytics.analytic_intelligence import (
        export_data_analysis_pdf,
        profile_and_query_dataset,
    )

    filename = str(payload.get("filename") or "dataset.csv")
    owner_name = str(payload.get("owner_name") or "OMNIS Owner")
    question = str(payload.get("question") or "")
    sql_query = str(payload.get("sql_query") or "")
    row_limit = int(payload.get("row_limit") or 50)

    profile = payload.get("profile")
    if not isinstance(profile, dict) or not profile.get("columns"):
        b64 = str(payload.get("content_base64") or "").strip()
        if not b64:
            raise HTTPException(status_code=400, detail="Provide profile or content_base64 to export PDF.")
        try:
            raw_bytes = base64.b64decode(b64)
            inference_mgr = getattr(request.app.state, "intelligence", None)
            profile = profile_and_query_dataset(
                filename=filename,
                raw_bytes=raw_bytes,
                question=question,
                sql_query=sql_query,
                row_limit=row_limit,
                inference_manager=inference_mgr,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    pdf_bytes = export_data_analysis_pdf(profile, owner_name=owner_name, question=question)
    safe_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(filename).stem).strip("_") or "dataset"
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    dl_name = f"OMNIS_Data_Report_{safe_stem}_{stamp}.pdf"
    if str(payload.get("encoding") or "").lower() == "base64":
        return {
            "filename": dl_name,
            "content_base64": base64.b64encode(pdf_bytes).decode("ascii"),
            "size_bytes": len(pdf_bytes),
        }
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{dl_name}"'},
    )


# ---------------------------------------------------------------------------
# OMNIS V2 — Local-Mode Live Web Search / Air-Gap Privacy Toggle
# ---------------------------------------------------------------------------
@router.get("/web-access")
def get_web_access_status() -> dict:
    from app.intelligence.web_search import is_internet_reachable, is_web_access_enabled

    return {
        "web_access_enabled": is_web_access_enabled(),
        "internet_reachable": is_internet_reachable(),
    }


@router.post("/web-access")
def update_web_access_status(payload: dict) -> dict:
    from app.intelligence.web_search import set_web_access_enabled

    enabled = bool(payload.get("enabled", True))
    return set_web_access_enabled(enabled)


# ---------------------------------------------------------------------------
# OMNIS V2 CP-6 — Maximum Security Firewall & Profile / Factory Reset
# ---------------------------------------------------------------------------
@router.get("/security/firewall-status")
def get_security_firewall_status(request: Request) -> dict:
    return request.app.state.security_firewall.status()


@router.post("/security/firewall-scan")
def run_security_firewall_scan(request: Request, payload: dict) -> dict:
    from app.security.firewall import inspect_prompt_injection, scrub_secrets, validate_outbound_url

    text = str(payload.get("text") or "")
    url = str(payload.get("url") or "").strip()
    inj = inspect_prompt_injection(text, source="manual_scan")
    scrubbed, secrets_found = scrub_secrets(inj["sanitized_text"])
    url_check = validate_outbound_url(url) if url else None
    blocked = bool(inj["threat_detected"] or (url_check and not url_check["allowed"]))
    if blocked or secrets_found > 0:
        request.app.state.security_firewall.record_event(
            "firewall_scan_flagged",
            f"injection={inj['rules_triggered']} secrets={secrets_found} url_ok={url_check['allowed'] if url_check else True}",
            blocked=blocked,
            source="firewall_scanner",
        )
    return {
        "safe": not blocked and secrets_found == 0,
        "injection": inj,
        "secrets_scrubbed": secrets_found,
        "sanitized_text": scrubbed,
        "url_check": url_check,
    }


@router.get("/profile/overview")
def get_user_profile_overview(request: Request, user_id: str = "desktop-user") -> dict:
    install = request.app.state.analytic_intelligence.get_install_info()
    owner_name = ""
    try:
        ob = request.app.state.onboarding_service.status(user_id)
        owner_name = str((ob.get("owner_profile") or {}).get("display_name") or "")
    except Exception:  # noqa: BLE001
        pass

    google_email = ""
    google_connected = False
    try:
        gd = request.app.state.google_suite.dashboard(user_id)
        google_connected = bool(gd.get("connected"))
        google_email = str(gd.get("account_email") or "")
    except Exception:  # noqa: BLE001
        pass

    projects_count = 0
    try:
        projects_count = len(list(request.app.state.project_service.list(user_id) or []))
    except Exception:  # noqa: BLE001
        pass

    memories_count = 0
    try:
        if hasattr(request.app.state.memory_service, "list_all"):
            memories_count = len(list(request.app.state.memory_service.list_all(user_id) or []))
        elif hasattr(request.app.state.memory_service, "_repository"):
            memories_count = len(list(request.app.state.memory_service._repository.list(user_id) or []))
    except Exception:  # noqa: BLE001
        pass

    installed_models: list[str] = []
    try:
        prof = request.app.state.onboarding_service.system_profile()
        installed_models = list((prof.get("ollama") or {}).get("installed_models") or [])
    except Exception:  # noqa: BLE001
        pass

    fw = request.app.state.security_firewall.status()
    return {
        "user_id": user_id,
        "owner_name": owner_name or "OMNIS Owner",
        "install": install,
        "google_connected": google_connected,
        "google_email": google_email,
        "projects_count": projects_count,
        "memories_count": memories_count,
        "ollama_models_count": len(installed_models),
        "ollama_models": installed_models,
        "firewall_active": fw["firewall_active"],
        "audit_chain_valid": fw["audit_chain"]["valid"],
    }


@router.post("/profile/factory-reset")
def factory_reset_omnis_user_data(request: Request, payload: dict) -> dict:
    """Wipe all OMNIS user data cleanly E2E while strictly preserving installed Ollama models."""
    from fastapi import HTTPException

    confirm = str(payload.get("confirm_phrase") or "").strip().upper()
    if confirm != "DELETE OMNIS DATA":
        raise HTTPException(
            status_code=400,
            detail='Confirmation phrase mismatch. Type "DELETE OMNIS DATA" to proceed.',
        )

    user_id = str(payload.get("user_id", "desktop-user"))

    try:
        request.app.state.google_suite.logout(user_id, revoke=False)
    except Exception:  # noqa: BLE001
        pass

    db = request.app.state.database
    wiped_tables: list[str] = []
    try:
        conn = db._db()
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE 'schema_%'"
        ).fetchall()
        for row in rows:
            tname = str(row[0])
            if not tname.replace("_", "").isalnum():
                continue
            try:
                conn.execute(f'DELETE FROM "{tname}"')
                wiped_tables.append(tname)
            except Exception:  # noqa: BLE001
                pass
        conn.commit()
    except Exception:  # noqa: BLE001
        pass

    try:
        from pathlib import Path

        raw_db_path = getattr(request.app.state.database, "path", None) or getattr(request.app.state.database, "_path", None)
        data_dir = Path(str(raw_db_path)).parent if raw_db_path else None
        if data_dir and data_dir.is_dir():
            for fname in (
                "user_intelligence.json",
                "project_decisions.json",
                "notification_prefs.json",
                "omniroute_state.json",
                "voice_prefs.json",
                "install_meta.json",
                "google_todo_decisions.json",
                "web_access_config.json",
            ):
                p = data_dir / fname
                if p.is_file():
                    p.unlink(missing_ok=True)
    except Exception:  # noqa: BLE001
        pass

    request.app.state.security_firewall.record_event(
        "factory_reset_completed",
        f"Wiped {len(wiped_tables)} SQLite tables & local state for {user_id}; Ollama models preserved.",
        blocked=False,
        source="profile_settings",
    )

    return {
        "ok": True,
        "wiped_tables_count": len(wiped_tables),
        "ollama_models_preserved": True,
        "relaunch_setup_wizard": True,
    }
