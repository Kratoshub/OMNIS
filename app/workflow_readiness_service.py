import re
from dataclasses import dataclass
from pathlib import Path


class WorkflowReadinessError(RuntimeError):
    def __init__(self, message: str):
        super().__init__(message)
        self.user_message = message


@dataclass(frozen=True)
class WorkflowReadiness:
    goal: str
    project_id: str
    project_name: str
    mission_id: str
    checks: dict[str, str]
    approval_state: str
    project_created: bool
    mission_created: bool

    def as_dict(self) -> dict:
        return {
            "goal": self.goal,
            "project_id": self.project_id,
            "project_name": self.project_name,
            "mission_id": self.mission_id,
            "checks": self.checks,
            "approval_state": self.approval_state,
            "project_created": self.project_created,
            "mission_created": self.mission_created,
        }


class WorkflowReadinessService:
    """Prepares explicit workflow prerequisites without bypassing approval gates."""

    _named_project = re.compile(
        r"\bproject\s+(?:called|named)\s+"
        r"(?:['\"]([^'\"]+)['\"]|([A-Za-z0-9][A-Za-z0-9 _.-]*?))"
        r"(?=\s+and\s+|[,.!?;]|$)",
        re.IGNORECASE,
    )

    def __init__(self, projects, missions, projects_root: Path):
        self._projects = projects
        self._missions = missions
        self._projects_root = Path(projects_root)

    def prepare(
        self,
        user_id: str,
        goal: str,
        project_id: str | None = None,
    ) -> WorkflowReadiness:
        if not goal.strip():
            raise WorkflowReadinessError(
                "Tell me what you want to build or run so I can prepare the workspace."
            )

        checks = {"required_context": "ready", "approval_state": "awaiting"}
        project = self._find_project(user_id, project_id, goal)
        project_created = False
        if project is None:
            name = self._project_name(goal)
            try:
                project = self._projects.create_named(user_id, name, self._projects_root)
                project = self._projects.set_active(project.id, user_id)
            except (OSError, ValueError, RuntimeError) as exc:
                raise WorkflowReadinessError(
                    "I couldn't prepare the project workspace. Check the Projects area "
                    "and its folder permissions, then try again."
                ) from exc
            project_created = True
            checks["project_id"] = "created"
            checks["active_project"] = "set"
        else:
            checks["project_id"] = "ready"
            if not getattr(project, "is_active", False):
                try:
                    project = self._projects.set_active(project.id, user_id)
                except (OSError, LookupError, RuntimeError) as exc:
                    raise WorkflowReadinessError(
                        "I found the project but couldn't make it active. Open Projects, "
                        "select the workspace, and retry."
                    ) from exc
            checks["active_project"] = "ready"

        root = Path(project.root_path)
        if not root.is_dir():
            raise WorkflowReadinessError(
                f"The project “{project.name}” is registered, but its folder is unavailable. "
                "Open Projects and choose a valid workspace folder."
            )
        checks["required_repository"] = "ready"
        checks["required_files"] = (
            "available" if any(root.iterdir()) else "not_required_for_new_workspace"
        )

        mission = next(
            (item for item in self._missions.list(user_id) if item.status == "active"),
            None,
        )
        mission_created = False
        work_goal = self._work_goal(goal)
        if mission is None:
            title = self._mission_title(work_goal)
            try:
                mission = self._missions.create(user_id, title, work_goal)
                mission_created = True
            except (OSError, ValueError, RuntimeError) as exc:
                raise WorkflowReadinessError(
                    "I prepared the project, but couldn't save its mission context. "
                    "Review Mission Center and retry."
                ) from exc

        try:
            title = self._mission_title(work_goal)
            goal_record = next(
                (item for item in self._missions.goals(mission.id, user_id)
                 if item.title.casefold() == title.casefold()),
                None,
            )
            if goal_record is None:
                goal_record = self._missions.create_goal(
                    mission.id, user_id, title, work_goal,
                )
            self._missions.link_project(mission.id, goal_record.id, project.id, user_id)
        except (OSError, ValueError, LookupError, RuntimeError) as exc:
            raise WorkflowReadinessError(
                "I prepared the workspace, but couldn't connect it to mission context. "
                "Review Mission Center and retry."
            ) from exc

        checks["mission_id"] = "created" if mission_created else "ready"
        checks["required_context"] = "ready"
        checks["approval_state"] = "approval_required"
        return WorkflowReadiness(
            goal=work_goal,
            project_id=project.id,
            project_name=project.name,
            mission_id=mission.id,
            checks=checks,
            approval_state="approval_required",
            project_created=project_created,
            mission_created=mission_created,
        )

    def _find_project(self, user_id: str, project_id: str | None, goal: str):
        if project_id:
            try:
                return self._projects.get(project_id, user_id)
            except LookupError as exc:
                raise WorkflowReadinessError(
                    "I couldn't find that workspace. Select an existing project or ask "
                    "me to create a new one."
                ) from exc
        projects = self._projects.list(user_id)
        match = self._named_project.search(goal)
        if match:
            name = next(group for group in match.groups() if group is not None).strip()
            named = next(
                (item for item in projects if item.name.casefold() == name.casefold()),
                None,
            )
            if named is not None:
                return named
            return None
        active = next((item for item in projects if getattr(item, "is_active", False)), None)
        if active is not None:
            return active
        return None

    def _project_name(self, goal: str) -> str:
        match = self._named_project.search(goal)
        if match:
            name = next(group for group in match.groups() if group is not None).strip()
        else:
            name = self._mission_title(goal)
        name = re.sub(r'[<>:"/\\|?*]', " ", name)
        name = re.sub(r"\s+", " ", name).strip(" .")
        return name[:80] or "New project"

    @classmethod
    def _mission_title(cls, goal: str) -> str:
        cleaned = re.sub(
            r"^\s*(?:please\s+)?(?:create|build|make|develop|implement)\s+"
            r"(?:(?:me|us)\s+)?(?:a|an|the)?\s*",
            "",
            cls._work_goal(goal),
            flags=re.IGNORECASE,
        ).strip(" .")
        return cleaned[:120] or "Complete requested work"

    @classmethod
    def _work_goal(cls, goal: str) -> str:
        cleaned = re.sub(
            r"^\s*(?:please\s+)?create\s+(?:a\s+)?project\s+"
            r"(?:called|named)\s+['\"][^'\"]+['\"]\s*(?:and\s+)?",
            "",
            goal.strip(),
            count=1,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.;")
        return cleaned or goal.strip()
