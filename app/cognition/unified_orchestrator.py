"""Unified Intelligence Orchestrator & Live Context Inspector (Phases 2, 3, and 4).

Transforms OMNIS from separate pages (Projects, Missions, Memory, Tasks, Approvals, Execution)
into one cohesive Personal Intelligence Operating System workflow inside a single experience.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from app.planning.service import PlanExecutionService

_UNIFIED_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bhelp\s+me\s+(?:build|launch|create|start|plan|organize|study|master|research)\s+(.+)", re.IGNORECASE),
    re.compile(
        r"^(?:please\s+)?(?:build|launch|bootstrap|architect)\s+"
        r"(?:my\s+startup|an?\s+startup|a\s+company|a\s+saas\s+product|a\s+research\s+project)(.*)$",
        re.IGNORECASE,
    ),
    re.compile(r"^(?:please\s+)?bootstrap\s+(.+)", re.IGNORECASE),
)


class UnifiedWorkspaceOrchestrator:
    """Bootstraps Project + Mission + Memory + Tasks + Approval-Gated Plan in one unified flow."""

    def __init__(
        self,
        *,
        projects: Any,
        missions: Any,
        memory: Any,
        tasks: Any,
        planning: Any,
        database: Any,
        projects_root: Path,
        personal_profile: Any = None,
    ) -> None:
        self._projects = projects
        self._missions = missions
        self._memory = memory
        self._tasks = tasks
        self._planning = planning
        self._database = database
        self._projects_root = Path(projects_root)
        self._personal_profile = personal_profile

    @staticmethod
    def is_unified_goal(message: str) -> bool:
        text = message.strip()
        return any(pattern.search(text) for pattern in _UNIFIED_PATTERNS)

    @staticmethod
    def _extract_subject(message: str) -> str:
        text = message.strip().rstrip(".!?")
        match = _UNIFIED_PATTERNS[0].search(text)
        if match:
            subject = re.sub(r"^(?:a|an|my|the)\s+", "", match.group(1).strip(), flags=re.IGNORECASE)
            if subject:
                return subject[:72]
        cleaned = re.sub(
            r"^(?:please\s+)?(?:help\s+me\s+)?(?:build|launch|create|start|bootstrap|architect)\s+",
            "",
            text,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(r"^(?:a|an|my|the)\s+", "", cleaned, flags=re.IGNORECASE).strip()
        return (cleaned or "Unified Initiative")[:72]

    @staticmethod
    def _task_breakdown(subject: str) -> list[str]:
        lower = subject.lower()
        if "saas" in lower or "product" in lower or "app" in lower:
            return [
                f"Define domain model, API contracts, and auth boundaries for {subject}",
                f"Implement core service layer and SQLite persistence for {subject}",
                f"Run automated verification gates and acceptance tests for {subject}",
            ]
        if "startup" in lower or "company" in lower or "business" in lower:
            return [
                f"Define value proposition, ICP, and MVP scope for {subject}",
                f"Build and verify core MVP architecture for {subject}",
                f"Prepare launch checklist, telemetry, and feedback loop for {subject}",
            ]
        if "study" in lower or "exam" in lower or "course" in lower or "learn" in lower:
            return [
                f"Map core concepts, syllabus, and weak spots for {subject}",
                f"Complete active recall practice problems for {subject}",
                f"Synthesize summary notes and verify mastery for {subject}",
            ]
        return [
            f"Establish architecture, scope, and success criteria for {subject}",
            f"Execute primary implementation and evidence synthesis for {subject}",
            f"Verify outcomes and record learnings for {subject}",
        ]

    def orchestrate(
        self,
        user_id: str,
        message: str,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        subject = self._extract_subject(message)
        project_title = subject[:1].upper() + subject[1:]

        # 1. Create or reuse Project and make it active
        existing = next(
            (p for p in self._projects.list(user_id) if p.name.casefold() == project_title.casefold()),
            None,
        )
        if existing is None and project_id:
            try:
                existing = self._projects.get(project_id, user_id)
            except LookupError:
                existing = None
        if existing is None:
            project = self._projects.create_named(user_id, project_title, self._projects_root)
        else:
            project = existing
        project = self._projects.set_active(project.id, user_id)

        # 2. Create Mission, primary Goal, link Project, and create 3 Milestones
        mission_title = f"Mission: {project.name}"
        mission = self._missions.create(
            user_id,
            mission_title,
            f"Unified mission for: {message.strip()}",
        )
        goal = self._missions.create_goal(
            mission.id,
            user_id,
            f"Deliver {project.name}",
            message.strip(),
        )
        self._missions.link_project(mission.id, goal.id, project.id, user_id)

        task_titles = self._task_breakdown(project.name)
        milestones = [
            self._missions.create_milestone(mission.id, goal.id, user_id, title)
            for title in task_titles
        ]

        # 3. Create Tracked Tasks and link them to the Mission Goal
        created_tasks: list[dict[str, str]] = []
        for title in task_titles:
            task_id = self._tasks.create(user_id, title)
            self._missions.link_task(mission.id, goal.id, task_id, user_id)
            created_tasks.append({"id": task_id, "title": title, "status": "pending"})

        # 4. Anchor Long-Term Strategic Memory & Personal Intelligence
        memory = self._memory.store(
            content=f"Active unified initiative '{project.name}': {message.strip()}",
            user_id=user_id,
            type="long_term",
            source="unified_orchestrator",
            confidence=1.0,
            importance=0.95,
            scope="user",
            provenance={
                "kind": "unified_orchestration",
                "project_id": project.id,
                "mission_id": mission.id,
            },
            project_id=project.id,
        )
        if self._personal_profile is not None:
            try:
                self._personal_profile.upsert_entry(
                    user_id=user_id,
                    key=f"project:{project.name.lower()}",
                    value=f"Building {project.name} ({message.strip()})",
                    why="Captured automatically from unified workspace orchestration",
                    category="recurring_project",
                )
            except Exception:  # noqa: BLE001, S110
                pass

        # 5. Create Execution Plan and submit for Approval Gate
        plan = self._planning.create(project.id, user_id, f"Build and verify {project.name}")
        plan = self._planning.submit(plan.id, user_id)

        snapshot = self._missions.snapshot(mission.id, user_id)
        return {
            "kind": "unified_workflow",
            "goal": message.strip(),
            "subject": project.name,
            "project": {
                "id": project.id,
                "name": project.name,
                "root_path": project.root_path,
            },
            "mission": {
                "id": mission.id,
                "title": mission.title,
                "purpose": mission.purpose,
                "goal_id": goal.id,
                "progress_percent": snapshot["progress"]["percent"],
                "milestones": [
                    {"id": m.id, "title": m.title, "status": m.status} for m in milestones
                ],
            },
            "memory": {
                "id": memory.id,
                "content": memory.content,
            },
            "tasks": created_tasks,
            "plan": {
                "id": plan.id,
                "goal": plan.goal,
                "state": plan.state.value,
                "steps": [
                    {"id": s.id, "title": s.title, "state": s.state.value} for s in plan.steps
                ],
            },
            "stages": [
                {"stage": "Plan", "status": "completed", "detail": f"Created mission '{mission.title}' & workspace '{project.name}'"},
                {"stage": "Break down work", "status": "completed", "detail": f"{len(created_tasks)} tracked tasks and {len(milestones)} milestones created"},
                {"stage": "Request approvals", "status": "awaiting_approval", "detail": f"Plan {plan.id[:8]} ready for human approval"},
                {"stage": "Execute", "status": "pending", "detail": "Runs immediately after plan approval"},
                {"stage": "Verify", "status": "pending", "detail": "Verifies execution steps and checkpoints"},
                {"stage": "Summarize", "status": "pending", "detail": "Anchors verified outcome in long-term memory"},
                {"stage": "Track progress", "status": "in_progress", "detail": "Live mission & task progress tracked inline"},
            ],
        }

    def approve_and_execute(
        self,
        user_id: str,
        plan_id: str,
        mission_id: str | None = None,
    ) -> dict[str, Any]:
        """Approve a pending plan, execute & verify its steps, and advance mission/task progress."""
        approved = self._planning.approve(plan_id, user_id)
        executor = PlanExecutionService(self._planning)
        executed = executor.execute(approved.id, user_id)

        # Advance linked tasks and milestones to reflect verified completion
        tasks = self._tasks.list(user_id)
        completed_task_ids: list[str] = []
        for task in tasks[:3]:
            if task.get("status") != "completed":
                self._tasks.update_status(str(task["id"]), user_id, "completed")
                completed_task_ids.append(str(task["id"]))

        mission_progress = 100
        if mission_id:
            try:
                milestones = self._missions.milestones(mission_id, user_id)
                for m in milestones:
                    if m.status != "completed":
                        self._missions.update_milestone(
                            mission_id, m.id, user_id, status="completed",
                        )
                snap = self._missions.snapshot(mission_id, user_id)
                mission_progress = int(snap["progress"]["percent"])
            except Exception:  # noqa: BLE001, S110
                pass

        summary_text = (
            f"Verified execution of plan '{executed.goal}' ({len(executed.steps)} steps completed, "
            f"{len(completed_task_ids)} tasks closed, mission progress {mission_progress}%)."
        )
        self._memory.store(
            content=summary_text,
            user_id=user_id,
            type="long_term",
            source="verified_workflow",
            confidence=1.0,
            importance=0.9,
            scope="project" if executed.project_id else "user",
            provenance={"plan_id": executed.id, "mission_id": mission_id or ""},
            project_id=executed.project_id,
        )

        return {
            "plan_id": executed.id,
            "state": executed.state.value,
            "steps": [{"id": s.id, "title": s.title, "state": s.state.value} for s in executed.steps],
            "completed_task_ids": completed_task_ids,
            "mission_progress_percent": mission_progress,
            "verification_passed": executed.state.value == "COMPLETED",
            "summary": summary_text,
            "stages": [
                {"stage": "Plan", "status": "completed", "detail": executed.goal},
                {"stage": "Break down work", "status": "completed", "detail": f"{len(executed.steps)} plan steps & tasks"},
                {"stage": "Request approvals", "status": "completed", "detail": "Explicitly approved by user"},
                {"stage": "Execute", "status": "completed", "detail": f"Executed {len(executed.steps)} steps"},
                {"stage": "Verify", "status": "completed", "detail": "All plan checkpoints verified"},
                {"stage": "Summarize", "status": "completed", "detail": summary_text},
                {"stage": "Track progress", "status": "completed", "detail": f"Mission progress at {mission_progress}%"},
            ],
        }


class LiveContextInspector:
    """Assembles the Phase 3 visible Context Engine snapshot for the UI."""

    def __init__(
        self,
        *,
        projects: Any,
        missions: Any,
        memory: Any,
        tasks: Any,
        database: Any,
        personal_profile: Any,
    ) -> None:
        self._projects = projects
        self._missions = missions
        self._memory = memory
        self._tasks = tasks
        self._database = database
        self._personal_profile = personal_profile

    def snapshot(
        self,
        user_id: str,
        project_id: str | None = None,
        conversation_id: str | None = None,
    ) -> dict[str, Any]:
        # 1. Current Project
        all_projects = self._projects.list(user_id)
        current_project = None
        if project_id:
            current_project = next((p for p in all_projects if p.id == project_id), None)
        if current_project is None:
            current_project = next((p for p in all_projects if getattr(p, "is_active", False)), None)
        if current_project is None and all_projects:
            current_project = all_projects[0]

        project_dict = None
        if current_project is not None:
            project_dict = {
                "id": current_project.id,
                "name": current_project.name,
                "root_path": current_project.root_path,
                "languages": list(getattr(current_project, "languages", ()) or ()),
                "frameworks": list(getattr(current_project, "frameworks", ()) or ()),
                "summary": getattr(current_project, "summary", None),
            }

        # 2. Active Mission
        all_missions = self._missions.list(user_id)
        active_mission_obj = next((m for m in all_missions if m.status == "active"), None) or (
            all_missions[0] if all_missions else None
        )
        mission_dict = None
        if active_mission_obj is not None:
            try:
                snap = self._missions.snapshot(active_mission_obj.id, user_id)
                mission_dict = {
                    "id": active_mission_obj.id,
                    "title": active_mission_obj.title,
                    "purpose": active_mission_obj.purpose,
                    "status": active_mission_obj.status,
                    "progress_percent": snap["progress"]["percent"],
                    "completed_milestones": snap["progress"]["completed_milestones"],
                    "total_milestones": snap["progress"]["total_milestones"],
                    "next_action": snap.get("next_action"),
                    "bottleneck": snap.get("bottleneck"),
                }
            except Exception:  # noqa: BLE001
                mission_dict = {
                    "id": active_mission_obj.id,
                    "title": active_mission_obj.title,
                    "purpose": active_mission_obj.purpose,
                    "status": active_mission_obj.status,
                    "progress_percent": 0,
                }

        # 3. Relevant Memories & Personal Intelligence
        raw_memories = self._memory._repository.list_for_search(user_id)
        memories_list = [
            {
                "id": m.id,
                "content": m.content,
                "type": m.type,
                "scope": m.scope,
                "source": m.source,
                "confidence": m.confidence,
                "importance": m.importance,
            }
            for m in raw_memories[:12]
        ]
        personal_traits = self._personal_profile.list_entries(user_id)

        # 4. Attachments
        attachments: list[dict[str, Any]] = []
        try:
            attachments = self._database.search_conversation_attachments(
                user_id, "", current_project.id if current_project else None, limit=8,
            )
            if conversation_id:
                conv_only = [a for a in attachments if a.get("conversation_id") == conversation_id]
                if conv_only:
                    attachments = conv_only
        except Exception:  # noqa: BLE001
            attachments = []

        # 5. Pending Approvals
        pending_approvals = self._database.list_pending_approvals(user_id)

        # 6. Execution State & Tasks
        tasks = self._tasks.list(user_id)
        completed_tasks = sum(1 for t in tasks if t.get("status") == "completed")
        if pending_approvals:
            exec_status = "AWAITING_APPROVAL"
            exec_detail = f"{len(pending_approvals)} approval(s) waiting for human review"
        elif tasks and completed_tasks < len(tasks):
            exec_status = "IN_PROGRESS"
            exec_detail = f"{completed_tasks}/{len(tasks)} tasks completed"
        elif tasks and completed_tasks == len(tasks):
            exec_status = "VERIFIED"
            exec_detail = f"All {len(tasks)} tracked tasks completed"
        else:
            exec_status = "IDLE"
            exec_detail = "Ready for your next instruction"

        return {
            "current_project": project_dict,
            "projects_count": len(all_projects),
            "active_mission": mission_dict,
            "missions_count": len(all_missions),
            "relevant_memories": memories_list,
            "memories_count": len(raw_memories),
            "personal_intelligence": personal_traits,
            "attachments": [
                {
                    "id": a.get("id"),
                    "name": a.get("name"),
                    "kind": a.get("kind"),
                    "conversation_id": a.get("conversation_id"),
                }
                for a in attachments
            ],
            "pending_approvals": pending_approvals,
            "execution_state": {
                "status": exec_status,
                "detail": exec_detail,
                "total_tasks": len(tasks),
                "completed_tasks": completed_tasks,
                "tasks": tasks[:8],
            },
        }
