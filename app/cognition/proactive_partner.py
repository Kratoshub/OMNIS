"""Proactive Intelligence Engine (Phases 1–5) & Natural Partner Synthesizer.

Transforms OMNIS from a reactive chatbot into an active Personal Operating System partner:
  * Phase 1 & 5: Personal OS & Attention Engine (stalled goals, forgotten tasks, overdue approvals,
    recurring behaviors, unfinished projects, repeated failures, stalled execution).
  * Phase 2: Intelligent Nudges (contextual, ranked, dismissible, anti-spam capped at 3).
  * Phase 3: Daily / Morning Briefing (priorities, approvals, active missions, project status,
    suggested next actions).
  * Phase 4: Work Session Continuity ("What would you like to resume?" across last project,
    last mission, last chat, last execution).
  * Natural Partner Conversational Intelligence: grounded, executive-partner responses to natural
    questions and personal statements.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any


def _parse_iso(ts: Any, default: datetime) -> datetime:
    if isinstance(ts, datetime):
        return ts.astimezone(UTC) if ts.tzinfo else ts.replace(tzinfo=UTC)
    if isinstance(ts, str) and ts.strip():
        raw = ts.strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(raw)
            return parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=UTC)
        except ValueError:
            pass
    return default


class ProactiveIntelligenceEngine:
    """Computes Attention Engine signals, Intelligent Nudges, Daily Briefing, and Continuity."""

    MAX_NUDGES = 3

    def __init__(
        self,
        *,
        database: Any,
        projects: Any,
        missions: Any,
        tasks: Any,
        memory: Any,
        personal_profile: Any,
        google_suite: Any = None,
    ) -> None:
        self._database = database
        self._projects = projects
        self._missions = missions
        self._tasks = tasks
        self._memory = memory
        self._personal_profile = personal_profile
        self._google_suite = google_suite
        self._dismissed: dict[str, set[str]] = {}
        # Synthetic timestamps for multi-day simulation & precise staleness tracking
        self._project_last_worked: dict[tuple[str, str], datetime] = {}
        self._approval_created_at: dict[tuple[str, str], datetime] = {}
        self._task_created_at: dict[tuple[str, str], datetime] = {}
        self._simulated_failures: dict[str, list[dict[str, Any]]] = {}

    def _resolve_project_activity(
        self, user_id: str, project: Any, now: datetime, activity_map: dict[str, dict] | None = None,
    ) -> tuple[datetime, str, str]:
        persisted = (activity_map if activity_map is not None else self._safe_activity_map(user_id)).get(project.id)
        if persisted and persisted.get("last_worked_at"):
            dt = _parse_iso(persisted["last_worked_at"], now)
            return dt, str(persisted["last_worked_at"]), str(persisted.get("source", "system"))
        mem_dt = self._project_last_worked.get((user_id, project.id))
        if mem_dt is not None:
            return mem_dt, mem_dt.isoformat(timespec="seconds"), "memory"
        updated_raw = getattr(project, "updated_at", None)
        dt = _parse_iso(updated_raw, now)
        return dt, dt.isoformat(timespec="seconds"), "project_registered"

    def _safe_activity_map(self, user_id: str) -> dict[str, dict]:
        if hasattr(self._database, "get_project_activity_map"):
            try:
                return self._database.get_project_activity_map(user_id)
            except Exception:  # noqa: BLE001
                return {}
        return {}

    def dismiss_nudge(
        self,
        user_id: str,
        nudge_id: str,
        *,
        mode: str = "dismiss_until_change",
        snooze_days: int = 3,
        state_fingerprint: str | None = None,
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        now = as_of or datetime.now(UTC)
        normalized_mode = "snooze" if mode in {"snooze", "snooze_3d"} else "dismiss_until_change"
        resolved_fp = state_fingerprint
        if resolved_fp is None:
            # Look up the current live fingerprint of this nudge so state changes can re-trigger it
            for cand in self._build_nudge_candidates(user_id, as_of=now):
                if cand["id"] == nudge_id:
                    resolved_fp = str(cand.get("state_fingerprint", ""))
                    break
        resolved_fp = resolved_fp or ""
        snoozed_until = (
            (now + timedelta(days=max(1, int(snooze_days)))).isoformat(timespec="seconds")
            if normalized_mode == "snooze"
            else None
        )
        if hasattr(self._database, "upsert_nudge_state"):
            return self._database.upsert_nudge_state(
                user_id=user_id,
                nudge_id=nudge_id,
                mode=normalized_mode,
                state_fingerprint=resolved_fp,
                snoozed_until=snoozed_until,
            )
        self._dismissed.setdefault(user_id, set()).add(nudge_id)
        return {
            "user_id": user_id,
            "nudge_id": nudge_id,
            "mode": normalized_mode,
            "state_fingerprint": resolved_fp,
            "snoozed_until": snoozed_until,
        }

    def record_activity_timestamps(
        self,
        user_id: str,
        *,
        project_days_ago: dict[str, int] | None = None,
        approval_hours_ago: dict[str, int] | None = None,
        task_days_ago: dict[str, int] | None = None,
        repeated_failures: list[dict[str, Any]] | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Record or backdate activity timestamps (persisted in SQLite for cross-session continuity)."""
        anchor = now or datetime.now(UTC)
        for pid, days in (project_days_ago or {}).items():
            backdated = anchor - timedelta(days=int(days))
            self._project_last_worked[(user_id, pid)] = backdated
            if hasattr(self._database, "touch_project_activity"):
                try:
                    self._database.touch_project_activity(
                        user_id,
                        pid,
                        last_worked_at=backdated.isoformat(timespec="seconds"),
                        source="simulated_activity",
                    )
                except Exception:  # noqa: BLE001, S110
                    pass
        for aid, hours in (approval_hours_ago or {}).items():
            self._approval_created_at[(user_id, aid)] = anchor - timedelta(hours=int(hours))
        for tid, days in (task_days_ago or {}).items():
            self._task_created_at[(user_id, tid)] = anchor - timedelta(days=int(days))
        if repeated_failures is not None:
            self._simulated_failures[user_id] = list(repeated_failures)
        return {"recorded": True, "user_id": user_id}

    # -------------------------------------------------------------------------
    # PHASE 1 & PHASE 5: PERSONAL OS & ATTENTION ENGINE
    # -------------------------------------------------------------------------
    def detect_attention_signals(
        self,
        user_id: str,
        *,
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        now = as_of or datetime.now(UTC)
        all_projects = self._projects.list(user_id)
        all_missions = self._missions.list(user_id)
        all_tasks = self._tasks.list(user_id)
        pending_approvals = self._database.list_pending_approvals(user_id)
        personal_traits = self._personal_profile.list_entries(user_id)

        overdue_approvals: list[dict[str, Any]] = []
        stalled_goals: list[dict[str, Any]] = []
        unfinished_projects: list[dict[str, Any]] = []
        forgotten_tasks: list[dict[str, Any]] = []
        repeated_failures: list[dict[str, Any]] = []
        recurring_behaviors: list[dict[str, Any]] = []
        recommendations: list[dict[str, Any]] = []

        active_mission = next((m for m in all_missions if m.status == "active"), None) or (
            all_missions[0] if all_missions else None
        )

        # 1. Overdue & blocking approvals
        for item in pending_approvals:
            aid = str(item.get("id", ""))
            kind = str(item.get("kind", "action"))
            title = str(item.get("title") or item.get("command") or aid)
            created_dt = self._approval_created_at.get(
                (user_id, aid),
                _parse_iso(item.get("created_at"), now - timedelta(hours=2)),
            )
            hours_waiting = max(1, int((now - created_dt).total_seconds() // 3600))
            blocked_mission = active_mission.title if active_mission else None
            entry = {
                "id": aid,
                "kind": kind,
                "title": title,
                "hours_waiting": hours_waiting,
                "blocked_mission": blocked_mission,
                "summary": (
                    f"Mission '{blocked_mission}' is blocked by Approval '{title}'."
                    if blocked_mission
                    else f"Approval '{title}' has been waiting for {hours_waiting}h."
                ),
            }
            overdue_approvals.append(entry)
            recommendations.append({
                "id": f"rec-approval-{aid}",
                "priority": "critical",
                "category": "unresolved_approval",
                "title": entry["summary"],
                "action_label": "Review & approve",
                "action_to": "/approvals",
            })

        # 2. Repeated failures & stalled executions
        terminal_runs: list[dict[str, Any]] = []
        try:
            for p in all_projects:
                runs = self._database.list_terminal_executions(p.id, user_id)
                for r in runs:
                    terminal_runs.append({
                        "id": r.id,
                        "project_id": p.id,
                        "command": " ".join(r.command) if isinstance(r.command, (list, tuple)) else str(r.command),
                        "state": r.state.value if hasattr(r.state, "value") else str(r.state),
                        "exit_code": r.exit_code,
                    })
        except Exception:  # noqa: BLE001, S110
            pass

        failed_runs = [
            r for r in terminal_runs
            if r.get("state") == "FAILED" or (r.get("exit_code") not in (None, 0))
        ] + self._simulated_failures.get(user_id, [])

        if failed_runs:
            latest_fail = failed_runs[0]
            cmd_name = str(latest_fail.get("command", "execution"))
            fail_entry = {
                "id": str(latest_fail.get("id", "fail-1")),
                "command": cmd_name,
                "count": len(failed_runs),
                "summary": f"Repeated failure detected in '{cmd_name}' ({len(failed_runs)} failed attempt(s)).",
            }
            repeated_failures.append(fail_entry)
            recommendations.append({
                "id": f"rec-fail-{fail_entry['id']}",
                "priority": "high",
                "category": "repeated_failure",
                "title": f"{fail_entry['summary']} Run self-repair diagnosis.",
                "action_label": "Open repair history",
                "action_to": "/repairs",
            })

        # 3. Unfinished / abandoned projects (backed by SQLite temporal activity inference)
        activity_map = self._safe_activity_map(user_id)
        for project in all_projects:
            last_dt, last_iso, act_source = self._resolve_project_activity(
                user_id, project, now, activity_map,
            )
            days_inactive = max(0, int((now - last_dt).total_seconds() // 86400))
            if days_inactive >= 3:
                entry = {
                    "project_id": project.id,
                    "project_name": project.name,
                    "days_inactive": days_inactive,
                    "last_worked_at": last_iso,
                    "activity_source": act_source,
                    "summary": f"You have not worked on {project.name} for {days_inactive} days.",
                }
                unfinished_projects.append(entry)
                recommendations.append({
                    "id": f"rec-proj-{project.id}",
                    "priority": "medium",
                    "category": "abandoned_work",
                    "title": entry["summary"],
                    "action_label": f"Resume {project.name}",
                    "action_to": "/projects",
                })

        # 4. Stalled goals & missions
        for mission in all_missions:
            try:
                snap = self._missions.snapshot(mission.id, user_id)
                pct = int(snap["progress"]["percent"])
                bottleneck = snap.get("bottleneck")
                next_act = snap.get("next_action")
            except Exception:  # noqa: BLE001
                pct = 0
                bottleneck = None
                next_act = None
            if mission.status == "active" and pct < 100:
                blocker_title = (
                    bottleneck.get("title")
                    if isinstance(bottleneck, dict) and bottleneck.get("title")
                    else next_act.get("title")
                    if isinstance(next_act, dict) and next_act.get("title")
                    else "Awaiting next milestone completion"
                )
                entry = {
                    "mission_id": mission.id,
                    "mission_title": mission.title,
                    "progress_percent": pct,
                    "blocker": blocker_title,
                    "summary": f"Mission '{mission.title}' is at {pct}% — next milestone: {blocker_title}.",
                }
                stalled_goals.append(entry)
                recommendations.append({
                    "id": f"rec-mission-{mission.id}",
                    "priority": "medium",
                    "category": "stalled_execution",
                    "title": entry["summary"],
                    "action_label": "Advance mission",
                    "action_to": "/missions",
                })

        # 5. Forgotten tasks
        open_tasks = [
            t for t in all_tasks if str(t.get("status", "")).lower() in {"pending", "in_progress"}
        ]
        for task in open_tasks[:5]:
            tid = str(task.get("id", ""))
            title = str(task.get("title", "Untitled task"))
            created_dt = self._task_created_at.get((user_id, tid), now - timedelta(days=1))
            days_open = max(1, int((now - created_dt).total_seconds() // 86400))
            entry = {
                "task_id": tid,
                "title": title,
                "status": str(task.get("status", "pending")),
                "days_open": days_open,
                "summary": (
                    f"Forgotten task '{title}' has been open for {days_open} days."
                    if days_open >= 2
                    else f"Open task ready for completion: '{title}'."
                ),
            }
            forgotten_tasks.append(entry)
            recommendations.append({
                "id": f"rec-task-{tid}",
                "priority": "normal",
                "category": "forgotten_task",
                "title": entry["summary"],
                "action_label": "Complete task",
                "action_to": "/tasks",
            })

        # 6. Recurring behaviors (habits & workflows from Personal Intelligence)
        weekday_name = now.strftime("%A")
        for trait in personal_traits:
            cat = str(trait.get("category", ""))
            val = str(trait.get("value", ""))
            if cat in {"habit", "workflow"} and val:
                summary = (
                    f"You usually {val} (active {weekday_name} cadence)."
                    if weekday_name.lower() not in val.lower()
                    else f"Recurring habit reminder: {val}."
                )
                recurring_behaviors.append({
                    "id": str(trait.get("id")),
                    "category": cat,
                    "behavior": val,
                    "summary": summary,
                })

        # 7. Google Workspace & Maps proactive alerts (commute ETA, urgent Gmail, pending Google approvals)
        google_alerts: list[dict[str, Any]] = []
        if self._google_suite is not None:
            try:
                google_alerts = self._google_suite.proactive_alerts(user_id)
            except Exception:  # noqa: BLE001
                google_alerts = []
        for galert in google_alerts:
            recommendations.append({
                "id": f"rec-{galert['id']}",
                "priority": galert.get("priority", "high"),
                "category": f"google_{galert.get('service', 'suite')}",
                "title": galert["title"],
                "action_label": galert.get("action_label", "Open Google Suite"),
                "action_to": galert.get("action_to", "/google"),
            })

        return {
            "as_of": now.isoformat(timespec="seconds"),
            "overdue_approvals": overdue_approvals,
            "stalled_goals": stalled_goals,
            "unfinished_projects": unfinished_projects,
            "forgotten_tasks": forgotten_tasks,
            "repeated_failures": repeated_failures,
            "recurring_behaviors": recurring_behaviors,
            "google_alerts": google_alerts,
            "recommendations": recommendations[:6],
        }

    # -------------------------------------------------------------------------
    # PHASE 2: INTELLIGENT NUDGES (CONTEXTUAL, DISMISSIBLE, SNOOZABLE, ANTI-SPAM)
    # -------------------------------------------------------------------------
    def _build_nudge_candidates(
        self,
        user_id: str,
        *,
        as_of: datetime | None = None,
    ) -> list[dict[str, Any]]:
        now = as_of or datetime.now(UTC)
        signals = self.detect_attention_signals(user_id, as_of=now)
        candidates: list[dict[str, Any]] = []

        # Priority 1: Overdue / Mission-blocking approvals
        for app in signals["overdue_approvals"]:
            candidates.append({
                "id": f"nudge-approval-{app['id']}",
                "kind": "approval",
                "subkind": "overdue_approval",
                "priority": "critical",
                "title": app["summary"],
                "detail": f"Waiting {app['hours_waiting']}h behind the human approval gate.",
                "action_label": "Review approvals",
                "action_to": "/approvals",
                "state_fingerprint": f"approval:{app['id']}:{app.get('blocked_mission') or 'none'}",
            })

        # Priority 2: Repeated failures
        for fail in signals["repeated_failures"]:
            candidates.append({
                "id": f"nudge-failure-{fail['id']}",
                "kind": "repeated_failure",
                "priority": "high",
                "title": fail["summary"],
                "detail": "OMNIS Attention Engine recommends running self-repair diagnosis.",
                "action_label": "Inspect repairs",
                "action_to": "/repairs",
                "state_fingerprint": f"failure:{fail['command']}:{fail['count']}",
            })

        # Priority 2.5: Google Maps departure alerts, urgent Gmail follow-ups, & pending Google approvals
        for galert in signals.get("google_alerts", []):
            candidates.append({
                "id": f"nudge-{galert['id']}",
                "kind": f"google_{galert.get('service', 'suite')}",
                "priority": galert.get("priority", "high"),
                "title": galert["title"],
                "detail": galert.get("detail", "Google Suite proactive signal."),
                "action_label": galert.get("action_label", "Open Google Suite"),
                "action_to": galert.get("action_to", "/google"),
                "state_fingerprint": f"google:{galert['id']}:{galert['title']}",
            })

        # Priority 3: Unfinished / Inactive projects ("You have not worked on Project X for 12 days.")
        for proj in signals["unfinished_projects"]:
            candidates.append({
                "id": f"nudge-project-{proj['project_id']}",
                "kind": "unfinished_project",
                "priority": "medium",
                "title": proj["summary"],
                "detail": f"Workspace '{proj['project_name']}' has unfinished work ready to resume.",
                "action_label": f"Resume {proj['project_name']}",
                "action_to": "/projects",
                "state_fingerprint": f"inactive:{proj['project_id']}:{proj.get('last_worked_at', '')}",
            })

        # Priority 4: Stalled mission goals
        for goal in signals["stalled_goals"]:
            candidates.append({
                "id": f"nudge-mission-{goal['mission_id']}",
                "kind": "stalled_goal",
                "priority": "medium",
                "title": goal["summary"],
                "detail": "Complete the next milestone to keep mission momentum.",
                "action_label": "Open mission",
                "action_to": "/missions",
                "state_fingerprint": f"mission:{goal['mission_id']}:{goal['progress_percent']}:{goal['blocker']}",
            })

        # Priority 5: Forgotten tasks
        for task in signals["forgotten_tasks"]:
            candidates.append({
                "id": f"nudge-task-{task['task_id']}",
                "kind": "forgotten_task",
                "priority": "normal",
                "title": task["summary"],
                "detail": "Tracked in your OMNIS task queue.",
                "action_label": "Open tasks",
                "action_to": "/tasks",
                "state_fingerprint": f"task:{task['task_id']}:{task['status']}",
            })

        # Priority 6: Recurring behaviors / habits ("You usually work on this task on Fridays.")
        for beh in signals["recurring_behaviors"]:
            candidates.append({
                "id": f"nudge-habit-{beh['id']}",
                "kind": "recurring_behavior",
                "priority": "normal",
                "title": beh["summary"],
                "detail": f"Derived from your personal {beh['category']} profile.",
                "action_label": "Start in chat",
                "action_to": f"/chat?ask={beh['behavior']}",
                "state_fingerprint": f"habit:{beh['id']}:{now.strftime('%Y-%m-%d')}",
            })

        return candidates

    def _is_nudge_suppressed(
        self,
        nudge: dict[str, Any],
        persisted_states: dict[str, dict],
        memory_dismissed: set[str],
        now: datetime,
    ) -> bool:
        nid = str(nudge["id"])
        if nid in memory_dismissed:
            return True
        state = persisted_states.get(nid)
        if not state:
            return False
        mode = str(state.get("mode", "dismiss_until_change"))
        if mode == "snooze":
            snoozed_until = state.get("snoozed_until")
            if snoozed_until:
                until_dt = _parse_iso(snoozed_until, now)
                return now < until_dt
            return False
        stored_fp = str(state.get("state_fingerprint") or "")
        current_fp = str(nudge.get("state_fingerprint") or "")
        if not stored_fp:
            return True
        return stored_fp == current_fp

    def list_intelligent_nudges(
        self,
        user_id: str,
        *,
        as_of: datetime | None = None,
    ) -> list[dict[str, Any]]:
        now = as_of or datetime.now(UTC)
        persisted_states = (
            self._database.list_nudge_states(user_id)
            if hasattr(self._database, "list_nudge_states")
            else {}
        )
        memory_dismissed = self._dismissed.get(user_id, set())
        visible = [
            cand
            for cand in self._build_nudge_candidates(user_id, as_of=now)
            if not self._is_nudge_suppressed(cand, persisted_states, memory_dismissed, now)
        ]
        return visible[: self.MAX_NUDGES]

    # -------------------------------------------------------------------------
    # PHASE 3: DAILY / MORNING BRIEFING
    # -------------------------------------------------------------------------
    def daily_briefing(
        self,
        user_id: str,
        *,
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        now = as_of or datetime.now(UTC)
        signals = self.detect_attention_signals(user_id, as_of=now)
        all_projects = self._projects.list(user_id)
        all_missions = self._missions.list(user_id)
        all_tasks = self._tasks.list(user_id)
        pending_approvals = signals["overdue_approvals"]

        priorities: list[dict[str, str]] = []
        for app in pending_approvals[:2]:
            priorities.append({
                "title": app["summary"],
                "kind": "approval",
                "to": "/approvals",
            })
        for fail in signals["repeated_failures"][:1]:
            priorities.append({
                "title": fail["summary"],
                "kind": "repair",
                "to": "/repairs",
            })
        for galert in signals.get("google_alerts", [])[:2]:
            priorities.append({
                "title": galert["title"],
                "kind": f"google_{galert.get('service', 'suite')}",
                "to": galert.get("action_to", "/google"),
            })
        for goal in signals["stalled_goals"][:2]:
            priorities.append({
                "title": goal["summary"],
                "kind": "mission",
                "to": "/missions",
            })
        for task in signals["forgotten_tasks"][:2]:
            priorities.append({
                "title": task["summary"],
                "kind": "task",
                "to": "/tasks",
            })
        if not priorities:
            priorities.append({
                "title": "All queues are clear — define your next mission or build goal.",
                "kind": "onboarding",
                "to": "/chat",
            })

        active_missions_summary = []
        for m in all_missions:
            try:
                snap = self._missions.snapshot(m.id, user_id)
                pct = int(snap["progress"]["percent"])
                next_act = snap.get("next_action")
            except Exception:  # noqa: BLE001
                pct = 0
                next_act = None
            active_missions_summary.append({
                "id": m.id,
                "title": m.title,
                "status": m.status,
                "progress_percent": pct,
                "next_action": next_act.get("title") if isinstance(next_act, dict) else "All milestones complete",
            })

        project_status = []
        activity_map = self._safe_activity_map(user_id)
        for p in all_projects:
            last_dt, last_iso, act_source = self._resolve_project_activity(
                user_id, p, now, activity_map,
            )
            days_inactive = max(0, int((now - last_dt).total_seconds() // 86400))
            project_status.append({
                "id": p.id,
                "name": p.name,
                "is_active": bool(getattr(p, "is_active", False)),
                "days_inactive": days_inactive,
                "last_worked_at": last_iso,
                "activity_source": act_source,
                "status_label": (
                    f"Inactive for {days_inactive}d"
                    if days_inactive >= 3
                    else "Active workspace"
                    if getattr(p, "is_active", False)
                    else "Registered"
                ),
            })

        open_task_count = sum(
            1 for t in all_tasks if str(t.get("status", "")).lower() in {"pending", "in_progress"}
        )
        local_hour = datetime.now().hour
        briefing_period = (
            "Morning Briefing"
            if 5 <= local_hour < 12
            else "Afternoon Briefing"
            if 12 <= local_hour < 17
            else "Evening Briefing"
        )
        headline = (
            f"{briefing_period}: {len(pending_approvals)} approval(s) need your decision, "
            f"{len(active_missions_summary)} active mission(s), and {open_task_count} open task(s)."
            if (pending_approvals or active_missions_summary or open_task_count)
            else f"{briefing_period}: Your operating system is clear and ready for a new mission."
        )

        return {
            "title": briefing_period,
            "generated_at": now.isoformat(timespec="seconds"),
            "headline": headline,
            "priorities": priorities[:4],
            "approvals_count": len(pending_approvals),
            "approvals": pending_approvals[:4],
            "active_missions": active_missions_summary[:4],
            "project_status": project_status[:4],
            "suggested_next_actions": [
                {
                    "label": rec["action_label"],
                    "title": rec["title"],
                    "to": rec["action_to"],
                    "priority": rec["priority"],
                }
                for rec in signals["recommendations"][:4]
            ],
        }

    # -------------------------------------------------------------------------
    # PHASE 4: WORK SESSION CONTINUITY ("What would you like to resume?")
    # -------------------------------------------------------------------------
    def session_continuity(self, user_id: str) -> dict[str, Any]:
        all_projects = self._projects.list(user_id)
        active_project = next((p for p in all_projects if getattr(p, "is_active", False)), None) or (
            all_projects[0] if all_projects else None
        )

        all_missions = self._missions.list(user_id)
        active_mission = next((m for m in all_missions if m.status == "active"), None) or (
            all_missions[0] if all_missions else None
        )
        mission_pct = 0
        mission_next = None
        if active_mission:
            try:
                snap = self._missions.snapshot(active_mission.id, user_id)
                mission_pct = int(snap["progress"]["percent"])
                na = snap.get("next_action")
                if isinstance(na, dict):
                    mission_next = na.get("title")
            except Exception:  # noqa: BLE001, S110
                pass

        conversations: list[dict[str, Any]] = []
        try:
            conversations = self._database.list_conversations(user_id)
        except Exception:  # noqa: BLE001
            conversations = []
        last_chat = conversations[0] if conversations else None

        pending_approvals = self._database.list_pending_approvals(user_id)
        all_tasks = self._tasks.list(user_id)
        last_execution = None
        if pending_approvals:
            first_app = pending_approvals[0]
            last_execution = {
                "id": str(first_app.get("id")),
                "kind": str(first_app.get("kind", "approval")),
                "title": str(first_app.get("title") or first_app.get("command") or "Pending approval"),
                "state": "AWAITING_APPROVAL",
                "to": "/approvals",
            }
        elif all_tasks:
            first_task = all_tasks[0]
            last_execution = {
                "id": str(first_task.get("id")),
                "kind": "task",
                "title": str(first_task.get("title")),
                "state": str(first_task.get("status", "pending")).upper(),
                "to": "/tasks",
            }

        has_continuity = any([active_project, active_mission, last_chat, last_execution])
        return {
            "prompt": "What would you like to resume?",
            "has_continuity": has_continuity,
            "last_project": (
                {
                    "id": active_project.id,
                    "name": active_project.name,
                    "root_path": active_project.root_path,
                    "to": "/projects",
                }
                if active_project else None
            ),
            "last_mission": (
                {
                    "id": active_mission.id,
                    "title": active_mission.title,
                    "progress_percent": mission_pct,
                    "next_action": mission_next or active_mission.purpose,
                    "to": "/missions",
                }
                if active_mission else None
            ),
            "last_chat": (
                {
                    "id": str(last_chat.get("id")),
                    "title": str(last_chat.get("title") or "Recent conversation"),
                    "preview": str(last_chat.get("preview") or "Continue where you left off"),
                    "to": "/chat",
                }
                if last_chat else None
            ),
            "last_execution": last_execution,
        }

    # -------------------------------------------------------------------------
    # OS-LEVEL SCHEDULED DESKTOP WAKEUPS (OPT-IN TRAY DIGEST + DND)
    # -------------------------------------------------------------------------
    def get_wakeup_schedule(self, user_id: str) -> dict[str, Any]:
        sched = (
            self._database.get_wakeup_schedule(user_id)
            if hasattr(self._database, "get_wakeup_schedule")
            else {
                "user_id": user_id,
                "enabled": False,
                "morning_time": "08:30",
                "respect_dnd": True,
                "last_triggered_date": None,
                "updated_at": None,
            }
        )
        briefing = self.daily_briefing(user_id)
        top_priority = briefing["priorities"][0]["title"] if briefing["priorities"] else briefing["headline"]
        return {
            **sched,
            "digest_preview": {
                "title": "OMNIS Morning Briefing",
                "headline": briefing["headline"],
                "top_priority": top_priority,
                "approvals_count": briefing["approvals_count"],
            },
        }

    def configure_wakeup_schedule(
        self,
        user_id: str,
        *,
        enabled: bool | None = None,
        morning_time: str | None = None,
        respect_dnd: bool | None = None,
    ) -> dict[str, Any]:
        if morning_time is not None:
            cleaned = str(morning_time).strip()
            if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", cleaned):
                raise ValueError("morning_time must be in HH:MM 24-hour format (e.g. '08:30')")
            morning_time = cleaned
        if hasattr(self._database, "upsert_wakeup_schedule"):
            self._database.upsert_wakeup_schedule(
                user_id,
                enabled=enabled,
                morning_time=morning_time,
                respect_dnd=respect_dnd,
            )
        return self.get_wakeup_schedule(user_id)

    def check_due_wakeup(
        self,
        user_id: str,
        *,
        local_time_hhmm: str | None = None,
        local_date_ymd: str | None = None,
        os_dnd_active: bool = False,
        force: bool = False,
    ) -> dict[str, Any]:
        now_local = datetime.now().astimezone()
        hhmm = local_time_hhmm or now_local.strftime("%H:%M")
        today_ymd = local_date_ymd or now_local.strftime("%Y-%m-%d")
        sched = self.get_wakeup_schedule(user_id)

        if sched["respect_dnd"] and os_dnd_active:
            return {
                "should_notify": False,
                "suppressed_reason": "os_dnd_active",
                "schedule": sched,
                "digest": sched["digest_preview"],
            }

        if not force:
            if not sched["enabled"]:
                return {
                    "should_notify": False,
                    "suppressed_reason": "disabled",
                    "schedule": sched,
                    "digest": sched["digest_preview"],
                }
            if sched.get("last_triggered_date") == today_ymd:
                return {
                    "should_notify": False,
                    "suppressed_reason": "already_triggered_today",
                    "schedule": sched,
                    "digest": sched["digest_preview"],
                }
            if hhmm < sched["morning_time"]:
                return {
                    "should_notify": False,
                    "suppressed_reason": "before_scheduled_time",
                    "schedule": sched,
                    "digest": sched["digest_preview"],
                }

        if hasattr(self._database, "upsert_wakeup_schedule") and not force:
            self._database.upsert_wakeup_schedule(user_id, last_triggered_date=today_ymd)

        nudges = self.list_intelligent_nudges(user_id)
        return {
            "should_notify": True,
            "suppressed_reason": None,
            "triggered_at": now_local.isoformat(timespec="seconds"),
            "schedule": self.get_wakeup_schedule(user_id),
            "digest": {
                **sched["digest_preview"],
                "nudges_count": len(nudges),
                "top_nudge": nudges[0]["title"] if nudges else None,
            },
        }

    # -------------------------------------------------------------------------
    # NATURAL PARTNER CONVERSATIONAL INTELLIGENCE
    # -------------------------------------------------------------------------
    _PARTNER_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(r"\b(?:morning\s+briefing|daily\s+briefing|brief\s+me|what(?:'s|\s+is)\s+my\s+briefing|catch\s+me\s+up|executive\s+summary)\b", re.IGNORECASE),
        re.compile(r"\bwhat\s+should\s+i\s+(?:focus\s+on|work\s+on|do\s+next|prioritize|resume)\b", re.IGNORECASE),
        re.compile(r"\b(?:where\s+did\s+we\s+leave\s+off|what\s+would\s+you\s+like\s+me\s+to\s+resume|what\s+can\s+i\s+resume)\b", re.IGNORECASE),
        re.compile(r"\bwhat\s+needs\s+my\s+attention\b", re.IGNORECASE),
        re.compile(r"\b(?:why\s+is\s+(?:my\s+)?mission\s+blocked|is\s+anything\s+blocked|any\s+blockers|what\s+approvals\s+are\s+(?:pending|waiting)|any\s+(?:pending|overdue)\s+approvals)\b", re.IGNORECASE),
        re.compile(r"\b(?:how\s+are\s+my\s+projects\s+doing|status\s+of\s+my\s+projects|project\s+status|any\s+stalled\s+goals|any\s+forgotten\s+tasks|did\s+anything\s+fail)\b", re.IGNORECASE),
        re.compile(r"\bwhat\s+do\s+you\s+(?:know|remember)\s+about\s+(?:me|my\s+goals|my\s+habits|my\s+preferences|my\s+workflow)\b", re.IGNORECASE),
        re.compile(r"\bwhat\s+(?:are|is)\s+my\s+(?:goals?|habits?|workflows?|preferences?|priorities|active\s+mission)\b", re.IGNORECASE),
        re.compile(r"\b(?:my\s+goal\s+is|i(?:'m|\s+am)\s+interested\s+in|i\s+prefer|every\s+(?:morning|day|week|evening|monday|tuesday|wednesday|thursday|friday)|i\s+usually)\b", re.IGNORECASE),
        re.compile(r"^\s*(?:how\s+are\s+you(?:\s+doing|\s+today)?|thanks|thank\s+you(?:\s+so\s+much)?)[\s!.?]*$", re.IGNORECASE),
    )

    def can_answer_as_partner(self, message: str) -> bool:
        text = message.strip()
        return any(p.search(text) for p in self._PARTNER_PATTERNS)

    def prompt_context(self, user_id: str) -> str:
        """Compact live OS snapshot injected into general LLM reasoning so answers feel native."""
        briefing = self.daily_briefing(user_id)
        traits = self._personal_profile.list_entries(user_id)
        trait_summary = (
            "; ".join(f"{t['category']}={t['value']}" for t in traits[:5])
            if traits else "none recorded yet"
        )
        return (
            f"Live OMNIS OS state: {briefing['headline']} | "
            f"Personal intelligence traits: {trait_summary}"
        )

    def synthesize_partner_reply(self, user_id: str, message: str) -> dict[str, Any]:
        """Generate a warm, grounded, executive-partner reply from live OS state."""
        extracted = self._personal_profile.extract_from_message(user_id, message)
        briefing = self.daily_briefing(user_id)
        continuity = self.session_continuity(user_id)
        signals = self.detect_attention_signals(user_id)
        traits = self._personal_profile.list_entries(user_id)

        parts: list[str] = []
        lower = message.lower().strip()

        if re.match(r"^(?:hi+|hey+|hello|yo|good\s+(?:morning|afternoon|evening|night)|morning|afternoon|evening)\b", lower):
            parts.append(
                f"Welcome back. {briefing['headline']} Tell me what you'd like to build, review, or resume."
            )
        elif re.match(r"^(?:thanks|thank\s+you)", lower):
            next_hint = (
                f"Whenever you're ready, your top next step is: **{briefing['priorities'][0]['title']}**"
                if briefing["priorities"]
                else "Whenever you're ready for the next step, tell me what you'd like to tackle."
            )
            parts.append(f"Glad to help. {next_hint}")
        elif re.match(r"^how\s+are\s+you", lower):
            parts.append(
                f"Operating smoothly and keeping watch over your workspace. {briefing['headline']}"
            )

        if extracted:
            learned = ", ".join(
                f"**{item['category'].replace('_', ' ')}** (*{item['value']}*)"
                for item in extracted
            )
            parts.append(
                f"I've anchored that in your Personal Intelligence profile: {learned}. "
                "I'll factor this into your daily briefings and task recommendations."
            )

        if any(
            w in lower
            for w in (
                "briefing", "catch me up", "executive summary", "focus", "work on",
                "do next", "prioritize", "attention", "resume", "leave off",
            )
        ):
            parts.append(f"### {briefing['headline']}")
            if briefing["priorities"]:
                parts.append(
                    "**Top priorities right now:**\n"
                    + "\n".join(f"- {p['title']}" for p in briefing["priorities"])
                )
            if continuity["last_project"] or continuity["last_mission"]:
                resume_bits = []
                if continuity["last_project"]:
                    resume_bits.append(f"workspace **`{continuity['last_project']['name']}`**")
                if continuity["last_mission"]:
                    resume_bits.append(
                        f"mission **`{continuity['last_mission']['title']}`** ({continuity['last_mission']['progress_percent']}% complete)"
                    )
                parts.append("You can immediately resume " + " and ".join(resume_bits) + ".")

        if any(w in lower for w in ("blocked", "blocker", "approval", "fail", "stalled", "forgotten", "projects doing", "project status")):
            diag_lines: list[str] = []
            for app in signals["overdue_approvals"]:
                diag_lines.append(f"- **Approval gate**: {app['summary']}")
            for fail in signals["repeated_failures"]:
                diag_lines.append(f"- **Execution failure**: {fail['summary']}")
            for proj in briefing["project_status"]:
                diag_lines.append(f"- **Project `{proj['name']}`**: {proj['status_label']}")
            for goal in signals["stalled_goals"]:
                diag_lines.append(f"- **Mission**: {goal['summary']}")
            for task in signals["forgotten_tasks"][:3]:
                diag_lines.append(f"- **Task**: {task['summary']}")
            if diag_lines:
                parts.append("**Live workspace & attention status:**\n" + "\n".join(diag_lines))
            else:
                parts.append("No blockers, overdue approvals, or failed runs right now—your workspace is clean.")

        if any(w in lower for w in ("goal", "habit", "workflow", "prefer", "know about me", "remember about me", "active mission")) and not extracted:
            if traits:
                parts.append(
                    "**Here is what I currently hold in your Personal Intelligence profile:**\n"
                    + "\n".join(
                        f"- **{t['category'].replace('_', ' ').title()}** (`{t['key']}`): {t['value']}"
                        for t in traits
                    )
                )
            if briefing["active_missions"]:
                m = briefing["active_missions"][0]
                parts.append(
                    f"Your active mission is **{m['title']}** ({m['progress_percent']}% complete, next action: *{m['next_action']}*)."
                )
            elif not traits:
                parts.append(
                    "You haven't recorded specific personal goals or habits yet—tell me what you're aiming for (for example, *“My goal is to ship our MVP by June”*) and I'll track it across sessions."
                )

        if not parts:
            parts.append(briefing["headline"])

        reply_text = "\n\n".join(parts)
        evidence_memories = [
            {
                "id": str(t.get("id", f"trait-{idx}")),
                "kind": "memory",
                "type": "long_term",
                "source": "personal_profile",
                "content": f"{t.get('category')}: {t.get('value')}",
            }
            for idx, t in enumerate(traits[:6])
        ] or [
            {
                "id": "os-briefing-state",
                "kind": "memory",
                "type": "system_capability",
                "source": "capability_registry",
                "content": briefing["headline"],
            }
        ]
        return {
            "message": reply_text,
            "memories": evidence_memories,
            "briefing": briefing,
            "continuity": continuity,
            "attention": signals,
        }
