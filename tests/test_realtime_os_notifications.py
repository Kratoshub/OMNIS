"""E2E tests for OMNIS V2 CP-1: Real-Time OS Notifications & Quiet Hours Preferences."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from app.runtime.notification_alerts import (
    NotificationAlertManager,
    classify_event_for_os_alert,
    is_within_quiet_hours,
)


def test_quiet_hours_overnight_and_daytime() -> None:
    prefs = {"quiet_hours_enabled": True, "quiet_start_hour": 22, "quiet_end_hour": 7}
    assert is_within_quiet_hours(prefs, now=datetime(2026, 12, 14, 23, 30)) is True
    assert is_within_quiet_hours(prefs, now=datetime(2026, 12, 14, 6, 15)) is True
    assert is_within_quiet_hours(prefs, now=datetime(2026, 12, 14, 14, 0)) is False


def test_classifies_high_signal_events_and_routes() -> None:
    prefs = {
        "os_toasts_enabled": True,
        "muted": False,
        "quiet_hours_enabled": False,
        "alert_approvals": True,
        "alert_workflows": True,
        "alert_stabilization": True,
        "alert_google_urgent": True,
    }
    ap = classify_event_for_os_alert("approval.created", {"title": "Send Gmail Reply"}, prefs)
    assert ap is not None and ap["route"] == "/activity" and ap["should_notify"] is True

    wf = classify_event_for_os_alert("workflow.completed", {"project_name": "Travelloop"}, prefs)
    assert wf is not None and wf["route"] == "/workflows" and wf["should_notify"] is True

    st = classify_event_for_os_alert("system.stabilization.triggered", {"diagnosis": "Loop paused"}, prefs)
    assert st is not None and st["route"] == "/workspace" and st["should_notify"] is True

    g = classify_event_for_os_alert("google.urgent_alert", {"title": "Meeting in 5m"}, prefs)
    assert g is not None and g["route"] == "/google" and g["should_notify"] is True

    # Low-signal noisy events return None
    assert classify_event_for_os_alert("heartbeat.ping", {}, prefs) is None

    # Muted suppresses delivery cleanly
    muted_ap = classify_event_for_os_alert("approval.created", {"title": "X"}, {**prefs, "muted": True})
    assert muted_ap is not None and muted_ap["should_notify"] is False and muted_ap["suppressed_reason"] == "muted"


def test_preferences_persist_and_emit_test_alert(tmp_path: Path) -> None:
    published: list[tuple[str, dict]] = []

    class _Bus:
        def publish(self, ev: str, payload: dict) -> None:
            published.append((ev, payload))

    store = tmp_path / "notif_prefs.json"
    mgr = NotificationAlertManager(store, event_bus=_Bus())
    updated = mgr.update_preferences("siva", {"quiet_hours_enabled": True, "quiet_start_hour": 23, "quiet_end_hour": 6})
    assert updated["quiet_hours_enabled"] is True
    assert updated["quiet_start_hour"] == 23

    # Reload from disk proves real persistence
    mgr2 = NotificationAlertManager(store)
    loaded = mgr2.get_preferences("siva")
    assert loaded["quiet_hours_enabled"] is True
    assert loaded["quiet_start_hour"] == 23
    assert loaded["quiet_end_hour"] == 6

    res = mgr.emit_test_alert("siva")
    assert res["should_notify"] is True
    assert published and published[0][0] == "system.notification.os_alert"
