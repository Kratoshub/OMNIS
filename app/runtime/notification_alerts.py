"""OMNIS V2 Real-Time OS Notification Preferences & High-Signal Alert Classifier.

Classifies live EventBus events into high-signal Windows OS toast & tray alerts:
  - Approval Needed        -> /activity
  - Workflow Complete/Fail -> /workflows
  - Stabilization Trigger  -> /workspace
  - Urgent Google Alert    -> /google

Honors persisted per-user preferences including Mute All, OS Toasts Enabled,
Quiet Hours window, and per-category filters. Zero fake data.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_NOTIFICATION_PREFS: dict[str, Any] = {
    "os_toasts_enabled": True,
    "muted": False,
    "quiet_hours_enabled": False,
    "quiet_start_hour": 22,
    "quiet_end_hour": 7,
    "alert_approvals": True,
    "alert_workflows": True,
    "alert_stabilization": True,
    "alert_google_urgent": True,
}


def is_within_quiet_hours(prefs: dict[str, Any], now: datetime | None = None) -> bool:
    if not prefs.get("quiet_hours_enabled", False):
        return False
    dt = now or datetime.now()
    hour = dt.hour
    start = int(prefs.get("quiet_start_hour", 22)) % 24
    end = int(prefs.get("quiet_end_hour", 7)) % 24
    if start == end:
        return True
    if start < end:
        return start <= hour < end
    # Overnight window (e.g. 22:00 -> 07:00)
    return hour >= start or hour < end


def classify_event_for_os_alert(
    event_type: str,
    payload: dict[str, Any],
    prefs: dict[str, Any],
    *,
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Return structured OS alert payload if event warrants a real-time OS toast, else None."""
    ev = (event_type or "").strip().lower()
    data = payload if isinstance(payload, dict) else {}

    alert: dict[str, Any] | None = None

    if ev in {"approval.created", "approval.pending", "approval.requested"}:
        if not prefs.get("alert_approvals", True):
            return None
        title = str(data.get("title") or data.get("action") or "Approval Required")
        summary = str(data.get("reason") or data.get("summary") or "A privileged action awaits your review.")
        alert = {
            "category": "approval",
            "title": f"OMNIS Approval Needed: {title[:64]}",
            "body": summary[:160],
            "route": "/activity",
            "severity": "warning",
        }

    elif ev in {"workflow.completed", "workflow.failed", "workflow.awaiting_approval"} or (
        ev == "workflow.updated"
        and str(
            (data.get("workflow") if isinstance(data.get("workflow"), dict) else data).get("state") or ""
        ).upper()
        in {"COMPLETED", "FAILED", "AWAITING_APPROVAL"}
    ):
        if not prefs.get("alert_workflows", True):
            return None
        wf_obj = data.get("workflow") if isinstance(data.get("workflow"), dict) else data
        state = str(wf_obj.get("state") or ev.split(".")[-1]).upper()
        proj = str(wf_obj.get("project_name") or wf_obj.get("objective") or "Workflow Studio")
        if state == "COMPLETED":
            alert = {
                "category": "workflow",
                "title": f"Workflow Complete: {proj[:56]}",
                "body": "Build and verification finished cleanly. Click to open Workflow Studio.",
                "route": "/workflows",
                "severity": "success",
            }
        elif state == "FAILED":
            alert = {
                "category": "workflow",
                "title": f"Workflow Needs Attention: {proj[:52]}",
                "body": str(wf_obj.get("blocker_reason") or wf_obj.get("error") or "A stage failed verification. Inspect details in Workflow Studio.")[:160],
                "route": "/workflows",
                "severity": "error",
            }
        else:
            alert = {
                "category": "workflow",
                "title": f"Workflow Approval Needed: {proj[:52]}",
                "body": str(wf_obj.get("blocker_reason") or "Autonomous workflow paused at an approval gate. Click to review.")[:160],
                "route": "/workflows",
                "severity": "warning",
            }

    elif ev == "system.stabilization.triggered":
        if not prefs.get("alert_stabilization", True):
            return None
        diag = str(data.get("diagnosis") or "Execution safely paused. Choose a recovery path.")
        alert = {
            "category": "stabilization",
            "title": "OMNIS Core Stabilizing",
            "body": diag[:160],
            "route": "/workspace",
            "severity": "warning",
        }

    elif ev in {"google.urgent_alert", "google.meeting_soon"}:
        if not prefs.get("alert_google_urgent", True):
            return None
        alert = {
            "category": "google",
            "title": str(data.get("title") or "Google Workspace Alert")[:72],
            "body": str(data.get("body") or data.get("summary") or "Urgent workspace update detected.")[:160],
            "route": "/google",
            "severity": "info",
        }

    elif ev == "system.notification.os_alert":
        alert = {
            "category": str(data.get("category") or "system"),
            "title": str(data.get("title") or "OMNIS Real-Time Alert")[:72],
            "body": str(data.get("body") or "Real-time notification bridge verified.")[:160],
            "route": str(data.get("route") or "/activity"),
            "severity": str(data.get("severity") or "info"),
        }

    if alert is None:
        return None

    suppressed_reason: str | None = None
    if prefs.get("muted", False):
        suppressed_reason = "muted"
    elif not prefs.get("os_toasts_enabled", True):
        suppressed_reason = "os_toasts_disabled"
    elif is_within_quiet_hours(prefs, now=now) and ev != "system.notification.os_alert":
        suppressed_reason = "quiet_hours"

    return {
        **alert,
        "event_type": event_type,
        "should_notify": suppressed_reason is None,
        "suppressed_reason": suppressed_reason,
    }


class NotificationAlertManager:
    """Persists per-user real-time OS alert preferences and classifies EventBus alerts."""

    def __init__(self, storage_path: Path, *, event_bus: Any = None) -> None:
        self._storage_path = storage_path
        self._event_bus = event_bus
        self._lock = threading.RLock()
        self._prefs_by_user: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        try:
            if self._storage_path.is_file():
                raw = json.loads(self._storage_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    self._prefs_by_user = {
                        str(k): {**DEFAULT_NOTIFICATION_PREFS, **v}
                        for k, v in raw.items()
                        if isinstance(v, dict)
                    }
        except Exception:  # noqa: BLE001
            self._prefs_by_user = {}

    def _save(self) -> None:
        try:
            self._storage_path.parent.mkdir(parents=True, exist_ok=True)
            self._storage_path.write_text(
                json.dumps(self._prefs_by_user, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    def get_preferences(self, user_id: str) -> dict[str, Any]:
        with self._lock:
            base = dict(DEFAULT_NOTIFICATION_PREFS)
            stored = self._prefs_by_user.get(user_id)
            if stored:
                base.update(stored)
            base["in_quiet_hours_now"] = is_within_quiet_hours(base)
            return base

    def update_preferences(self, user_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            current = dict(DEFAULT_NOTIFICATION_PREFS)
            current.update(self._prefs_by_user.get(user_id) or {})
            for key in DEFAULT_NOTIFICATION_PREFS:
                if key not in patch:
                    continue
                val = patch[key]
                if key in {"quiet_start_hour", "quiet_end_hour"}:
                    current[key] = max(0, min(23, int(val)))
                else:
                    current[key] = bool(val)
            self._prefs_by_user[user_id] = current
            self._save()
            result = dict(current)
            result["in_quiet_hours_now"] = is_within_quiet_hours(result)
            return result

    def emit_test_alert(
        self,
        user_id: str,
        *,
        title: str = "OMNIS Real-Time OS Alerts Active",
        body: str = "High-signal alerts for approvals, workflows, stabilization & urgent workspace updates are live.",
        route: str = "/activity",
    ) -> dict[str, Any]:
        prefs = self.get_preferences(user_id)
        payload = {
            "user_id": user_id,
            "category": "system",
            "title": title,
            "body": body,
            "route": route,
            "severity": "info",
        }
        classified = classify_event_for_os_alert("system.notification.os_alert", payload, prefs)
        if self._event_bus is not None:
            try:
                self._event_bus.publish("system.notification.os_alert", payload)
            except Exception:  # noqa: BLE001
                pass
        return classified or {**payload, "should_notify": False}
