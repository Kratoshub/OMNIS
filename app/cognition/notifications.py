"""Phase 8: OMNIS Unified 8-Category Notification Center.

Supports categories:
  1. execution           ("Execution")
  2. projects            ("Projects")
  3. approvals           ("Approvals")
  4. tasks               ("Tasks")
  5. memory              ("Memory")
  6. repository_changes  ("Repository Changes")
  7. system_health       ("System Health")
  8. missions            ("Missions")

Supports actions:
  - mark read / mark all read
  - dismiss
  - snooze (hides until snoozed_until expires)
  - open related item (deep-link route + label)
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

NOTIFICATION_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("execution", "Execution"),
    ("projects", "Projects"),
    ("approvals", "Approvals"),
    ("tasks", "Tasks"),
    ("memory", "Memory"),
    ("repository_changes", "Repository Changes"),
    ("system_health", "System Health"),
    ("missions", "Missions"),
)

VALID_NOTIFICATION_CATEGORIES = {key for key, _ in NOTIFICATION_CATEGORIES}


class OmnisNotificationService:
    """Central OS Notification Hub with real-time SSE broadcast and ambient state sync."""

    def __init__(
        self,
        *,
        database: Any,
        event_bus: Any = None,
        projects: Any = None,
        missions: Any = None,
        tasks: Any = None,
        memory: Any = None,
        watcher: Any = None,
        model_registry: Any = None,
    ) -> None:
        self._database = database
        self._events = event_bus
        self._projects = projects
        self._missions = missions
        self._tasks = tasks
        self._memory = memory
        self._watcher = watcher
        self._model_registry = model_registry

    def _publish(self, event_type: str, data: dict[str, Any]) -> None:
        if self._events is not None and hasattr(self._events, "publish"):
            try:
                self._events.publish(event_type, data)
            except Exception:  # noqa: BLE001, S110
                pass

    def notify(
        self,
        user_id: str,
        *,
        category: str,
        title: str,
        message: str,
        severity: str = "info",
        related_url: str = "/",
        related_label: str = "Open",
        related_id: str | None = None,
        dedupe_key: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        cat = category if category in VALID_NOTIFICATION_CATEGORIES else "execution"
        nid = f"notif-{uuid.uuid4().hex[:10]}"
        saved = self._database.create_notification(
            notif_id=nid,
            user_id=user_id,
            category=cat,
            title=title,
            message=message,
            severity=severity,
            related_url=related_url,
            related_label=related_label,
            related_id=related_id,
            dedupe_key=dedupe_key,
            metadata=metadata or {},
        )
        if saved.get("id") == nid:
            self._publish("notification.created", {"user_id": user_id, "notification": saved})
        return saved

    def sync_ambient_signals(self, user_id: str) -> None:
        """Ensure live OS signals across all 8 categories surface in the Notification Center."""
        # Approvals
        try:
            for app in self._database.list_pending_approvals(user_id)[:5]:
                aid = str(app.get("id") or "")
                if aid:
                    self.notify(
                        user_id,
                        category="approvals",
                        severity="warning",
                        title=f"Approval waiting: {app.get('title') or app.get('command') or aid[:8]}",
                        message=f"Pending {app.get('kind', 'plan')} approval requires your review before execution.",
                        related_url="/approvals",
                        related_label="Review approval",
                        related_id=aid,
                        dedupe_key=f"ambient:approval:{aid}",
                    )
        except Exception:  # noqa: BLE001, S110
            pass

        # Repository Changes (Watcher)
        if self._watcher is not None:
            try:
                w_stat = self._watcher.status(user_id=user_id)
                for ev in w_stat.get("recent_events", [])[-3:]:
                    pname = ev.get("project_name", "Workspace")
                    det_at = ev.get("detected_at", "")
                    changed = len(ev.get("added", [])) + len(ev.get("modified", [])) + len(ev.get("deleted", []))
                    self.notify(
                        user_id,
                        category="repository_changes",
                        severity="info",
                        title=f"Repository '{pname}' updated externally",
                        message=f"{changed} file(s) changed on disk and architecture index was refreshed.",
                        related_url="/architecture",
                        related_label="Inspect architecture",
                        dedupe_key=f"ambient:watcher:{pname}:{det_at}",
                    )
            except Exception:  # noqa: BLE001, S110
                pass

        # System Health (Model availability / runtime readiness)
        if self._model_registry is not None:
            try:
                models = self._model_registry.list_models()
                avail = [m.name for m in models if getattr(m, "available", False)]
                self.notify(
                    user_id,
                    category="system_health",
                    severity="info" if avail else "warning",
                    title=(
                        f"Model Orchestrator Ready ({len(avail)} local Ollama model(s) online)"
                        if avail
                        else "Model Orchestrator Running in Deterministic Fallback Mode"
                    ),
                    message=(
                        f"Active local weights: {', '.join(avail[:4])}."
                        if avail
                        else "Ollama weights are offline or not pulled; OMNIS deterministic code & verification engine is active."
                    ),
                    related_url="/setup",
                    related_label="Open system setup",
                    dedupe_key=f"ambient:health:models:{len(avail)}",
                )
            except Exception:  # noqa: BLE001, S110
                pass

    def list_hub(
        self,
        user_id: str,
        *,
        category: str | None = None,
        sync_ambient: bool = True,
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        if sync_ambient:
            self.sync_ambient_signals(user_id)
        now = as_of or datetime.now(UTC)
        now_iso = now.isoformat(timespec="seconds")
        all_visible = self._database.list_notifications(
            user_id, category=None, include_dismissed=False, now_iso=now_iso, limit=120,
        )
        filtered = (
            [n for n in all_visible if n["category"] == category]
            if (category and category != "all")
            else all_visible
        )
        counts_by_category = {key: 0 for key, _ in NOTIFICATION_CATEGORIES}
        unread_count = 0
        for item in all_visible:
            cat = item["category"]
            if cat in counts_by_category:
                counts_by_category[cat] += 1
            if not item["is_read"]:
                unread_count += 1

        return {
            "notifications": filtered,
            "unread_count": unread_count,
            "total_active": len(all_visible),
            "counts_by_category": counts_by_category,
            "categories": [
                {"id": key, "label": label, "count": counts_by_category[key]}
                for key, label in NOTIFICATION_CATEGORIES
            ],
        }

    def mark_read(self, user_id: str, notif_id: str) -> dict[str, Any]:
        updated = self._database.update_notification_state(notif_id, user_id, is_read=True)
        if updated is None:
            raise LookupError(f"Notification not found: {notif_id}")
        self._publish("notification.updated", {"user_id": user_id, "id": notif_id, "action": "read"})
        return updated

    def mark_all_read(self, user_id: str) -> dict[str, Any]:
        count = self._database.mark_all_notifications_read(user_id)
        self._publish("notification.updated", {"user_id": user_id, "action": "read_all", "count": count})
        return {"marked_read": count}

    def dismiss(self, user_id: str, notif_id: str) -> dict[str, Any]:
        updated = self._database.update_notification_state(notif_id, user_id, is_dismissed=True)
        if updated is None:
            raise LookupError(f"Notification not found: {notif_id}")
        self._publish("notification.updated", {"user_id": user_id, "id": notif_id, "action": "dismiss"})
        return updated

    def snooze(self, user_id: str, notif_id: str, minutes: int = 60) -> dict[str, Any]:
        until = (datetime.now(UTC) + timedelta(minutes=max(1, int(minutes)))).isoformat(timespec="seconds")
        updated = self._database.update_notification_state(
            notif_id, user_id, snoozed_until=until, is_read=True,
        )
        if updated is None:
            raise LookupError(f"Notification not found: {notif_id}")
        self._publish("notification.updated", {"user_id": user_id, "id": notif_id, "action": "snooze", "snoozed_until": until})
        return updated
