"""System profile API: what hardware OMNIS runs on and which models it should use.

Powers the first-run setup wizard. Read-only: it reports and recommends, it never pulls models
or changes configuration on its own.
"""
from __future__ import annotations

from dataclasses import asdict

import httpx
from fastapi import APIRouter, Request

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

    provider = request.app.state.model_provider
    installed: set[str] = set()
    ollama_reachable = True
    try:
        import asyncio

        installed = await asyncio.wait_for(provider.available_models(), timeout=0.75)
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
        "recommended_tier": recommended.value,
        "configured_tier": settings.model_tier,
        "tiers": {
            tier.value: {
                "models": sorted(set(TIER_PROFILES[tier].values())),
                "missing": models_to_pull(tier, installed, settings.embedding_model)
                if ollama_reachable else [],
            }
            for tier in ModelTier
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
    return request.app.state.hybrid_online.configure(
        online_enabled=payload.get("online_enabled"),
        provider_url=payload.get("provider_url"),
        model=payload.get("model"),
        api_key=payload.get("api_key"),
    )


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


@router.get("/google")
def get_google_suite_dashboard(request: Request, user_id: str = "desktop-user") -> dict:
    return request.app.state.google_suite.dashboard(user_id)


@router.put("/google/config")
def configure_google_suite(request: Request, payload: dict) -> dict:
    user_id = str(payload.get("user_id", "desktop-user"))
    return request.app.state.google_suite.configure(user_id, payload)


@router.post("/google/seed")
def seed_google_suite_workspace(request: Request, payload: dict | None = None) -> dict:
    user_id = str((payload or {}).get("user_id", "desktop-user"))
    return request.app.state.google_suite.seed_workspace_sample(user_id)


@router.post("/google/sync")
def sync_google_suite(request: Request, payload: dict | None = None) -> dict:
    user_id = str((payload or {}).get("user_id", "desktop-user"))
    return request.app.state.google_suite.sync_all(user_id)


@router.post("/google/command")
def run_google_natural_command(request: Request, payload: dict) -> dict:
    from fastapi import HTTPException

    user_id = str(payload.get("user_id", "desktop-user"))
    message = str(payload.get("message", "")).strip()
    if not message:
        raise HTTPException(status_code=400, detail="message must not be empty")
    return request.app.state.google_suite.execute_natural_command(user_id, message)


@router.post("/google/maps/route")
def compute_google_maps_route(request: Request, payload: dict) -> dict:
    from fastapi import HTTPException

    user_id = str(payload.get("user_id", "desktop-user"))
    try:
        return request.app.state.google_suite.compute_route(
            user_id,
            origin=str(payload.get("origin") or ""),
            destination=str(payload.get("destination") or ""),
            mode=str(payload.get("mode") or "driving"),
            event_title=payload.get("event_title"),
            event_time_iso=payload.get("event_time_iso"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/google/maps/places")
def search_google_maps_places(
    request: Request,
    query: str,
    user_id: str = "desktop-user",
    near: str | None = None,
) -> dict:
    return {
        "places": request.app.state.google_suite.search_places(user_id, query, near),
    }


@router.post("/google/gmail/extract-tasks")
def extract_gmail_to_omnis_tasks(request: Request, payload: dict | None = None) -> dict:
    user_id = str((payload or {}).get("user_id", "desktop-user"))
    return request.app.state.google_suite.sync_gmail_to_omnis_tasks(user_id)


@router.post("/google/drive/index-memory")
def index_google_drive_to_memory(request: Request, payload: dict | None = None) -> dict:
    user_id = str((payload or {}).get("user_id", "desktop-user"))
    return request.app.state.google_suite.sync_drive_to_memory(user_id)


@router.post("/google/actions/{action_id}/approve")
def approve_google_pending_action(
    request: Request, action_id: str, payload: dict | None = None,
) -> dict:
    from fastapi import HTTPException

    user_id = str((payload or {}).get("user_id", "desktop-user"))
    try:
        return request.app.state.google_suite.approve_action(user_id, action_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/google/actions/{action_id}/reject")
def reject_google_pending_action(
    request: Request, action_id: str, payload: dict | None = None,
) -> dict:
    from fastapi import HTTPException

    user_id = str((payload or {}).get("user_id", "desktop-user"))
    try:
        return request.app.state.google_suite.reject_action(user_id, action_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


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
def run_google_automation_now(
    request: Request, rule_id: str, payload: dict | None = None,
) -> dict:
    from fastapi import HTTPException

    user_id = str((payload or {}).get("user_id", "desktop-user"))
    try:
        return request.app.state.google_suite.run_automation_rule(user_id, rule_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
