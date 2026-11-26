"""Personal profile and rate-limited, dismissible proactive nudges.

Every nudge is derived from real persisted records (pending approvals, mission bottlenecks,
or next actions) — never invented. Every personal profile entry is stored in SQLite through
``MemoryService`` with an explicit ``why`` provenance and a one-click ``forget`` action.
"""
from __future__ import annotations

from typing import Any

from app.memory.service import MemoryNotFoundError, MemoryService


class PersonalProfileService:
    """User-inspectable and editable personal profile backed by MemoryService."""

    SOURCE = "personal_profile"

    def __init__(self, memory_service: MemoryService) -> None:
        self._memory = memory_service

    def list_entries(self, user_id: str) -> list[dict[str, Any]]:
        records = self._memory._repository.list_for_search(user_id, scope="user")
        entries = [
            {
                "id": record.id,
                "key": str(record.provenance.get("key", "preference")),
                "value": record.content,
                "why": str(
                    record.provenance.get(
                        "why", "Saved by user in Personal Profile for tailored assistance.",
                    ),
                ),
                "confidence": record.confidence,
                "updated_at": record.timestamp.isoformat(timespec="seconds"),
            }
            for record in records
            if record.source == self.SOURCE or record.provenance.get("kind") == self.SOURCE
        ]
        return sorted(entries, key=lambda item: item["key"])

    def upsert_entry(
        self,
        user_id: str,
        key: str,
        value: str,
        why: str = "Explicit user preference",
    ) -> dict[str, Any]:
        clean_key = key.strip()
        clean_val = value.strip()
        if not clean_key or not clean_val:
            raise ValueError("key and value must not be empty")
        records = self._memory._repository.list_for_search(user_id, scope="user")
        existing = next(
            (
                r for r in records
                if (r.source == self.SOURCE or r.provenance.get("kind") == self.SOURCE)
                and r.provenance.get("key") == clean_key
            ),
            None,
        )
        provenance = {"kind": self.SOURCE, "key": clean_key, "why": why.strip() or "Explicit user preference"}
        if existing is not None:
            record = self._memory.update(
                existing.id,
                user_id,
                content=clean_val,
                provenance=provenance,
                confidence=1.0,
                importance=0.9,
            )
        else:
            record = self._memory.store(
                content=clean_val,
                user_id=user_id,
                type="long_term",
                source=self.SOURCE,
                confidence=1.0,
                importance=0.9,
                scope="user",
                provenance=provenance,
            )
        return {
            "id": record.id,
            "key": clean_key,
            "value": record.content,
            "why": provenance["why"],
            "confidence": record.confidence,
            "updated_at": record.timestamp.isoformat(timespec="seconds"),
        }

    def forget_entry(self, user_id: str, memory_id: str) -> bool:
        try:
            self._memory.delete(memory_id, user_id)
            return True
        except MemoryNotFoundError:
            return False


class ProactiveNudgeService:
    """Rate-limited, dismissible nudges grounded in persisted approvals and missions."""

    MAX_NUDGES = 3

    def __init__(self, database: Any, mission_service: Any) -> None:
        self._database = database
        self._missions = mission_service
        self._dismissed: dict[str, set[str]] = {}

    def dismiss(self, user_id: str, nudge_id: str) -> None:
        self._dismissed.setdefault(user_id, set()).add(nudge_id)

    def list_nudges(self, user_id: str) -> list[dict[str, Any]]:
        dismissed = self._dismissed.get(user_id, set())
        nudges: list[dict[str, Any]] = []

        # 1. Pending human approvals
        pending = self._database.list_pending_approvals(user_id)
        if pending:
            nudge_id = f"nudge-approvals-{len(pending)}"
            if nudge_id not in dismissed:
                nudges.append({
                    "id": nudge_id,
                    "kind": "approval",
                    "priority": "high",
                    "title": f"{len(pending)} action(s) awaiting your approval",
                    "detail": "Execution is paused at the safety gate until you review.",
                    "action_label": "Review approvals",
                    "action_to": "/approvals",
                })

        # 2. Active mission bottlenecks or next actions
        try:
            missions = self._missions.list_missions(user_id)
        except Exception:  # noqa: BLE001
            missions = []
        active = next((m for m in missions if m.get("status") == "active"), None)
        if active:
            mission_id = str(active["id"])
            try:
                detail = self._missions.get_mission(mission_id, user_id)
            except Exception:  # noqa: BLE001
                detail = {}
            bottleneck = detail.get("bottleneck") if isinstance(detail, dict) else None
            next_action = detail.get("next_action") if isinstance(detail, dict) else None
            if isinstance(bottleneck, dict) and bottleneck.get("title"):
                nudge_id = f"nudge-bottleneck-{mission_id}"
                if nudge_id not in dismissed:
                    nudges.append({
                        "id": nudge_id,
                        "kind": "bottleneck",
                        "priority": "medium",
                        "title": f"Mission blocker: {bottleneck['title']}",
                        "detail": f"Blocking mission '{active.get('title', '')}'.",
                        "action_label": "Open mission",
                        "action_to": "/missions",
                    })
            elif isinstance(next_action, dict) and next_action.get("title"):
                nudge_id = f"nudge-next-{mission_id}-{next_action.get('id', 'step')}"
                if nudge_id not in dismissed:
                    nudges.append({
                        "id": nudge_id,
                        "kind": "mission_next",
                        "priority": "normal",
                        "title": f"Next for '{active.get('title', 'mission')}': {next_action['title']}",
                        "detail": "Derived from your linked mission tasks.",
                        "action_label": "View tasks",
                        "action_to": "/tasks",
                    })

        return nudges[: self.MAX_NUDGES]
