from __future__ import annotations

from uuid import uuid4

from app.missions.models import Goal, Milestone, Mission, utc_now


class MissionNotFoundError(LookupError):
    pass


class GoalNotFoundError(LookupError):
    pass


class MissionService:
    def __init__(self, database, identity=None):
        self._database = database
        self._identity = identity

    def create(self, user_id: str, title: str, purpose: str) -> Mission:
        if not title.strip() or not purpose.strip():
            raise ValueError("mission title and purpose are required")
        mission = Mission(str(uuid4()), user_id, title.strip(), purpose.strip(), "active",
                          utc_now(), utc_now())
        self._database.insert_mission(mission)
        self._database.insert_mission_event(mission.id, user_id, "created", {"title": mission.title})
        return mission

    def get(self, mission_id: str, user_id: str) -> Mission:
        mission = self._database.get_mission(mission_id, user_id)
        if mission is None:
            raise MissionNotFoundError(mission_id)
        return mission

    def list(self, user_id: str) -> list[Mission]:
        return self._database.list_missions(user_id)

    def goals(self, mission_id: str, user_id: str) -> list[Goal]:
        self.get(mission_id, user_id)
        return self._database.list_goals(mission_id, user_id)

    def update(self, mission_id: str, user_id: str, title: str | None = None,
               purpose: str | None = None, status: str | None = None) -> Mission:
        self.get(mission_id, user_id)
        if status is not None and status not in {"active", "paused", "completed", "archived"}:
            raise ValueError("invalid mission status")
        mission = self._database.update_mission(mission_id, user_id, title, purpose, status)
        self._database.insert_mission_event(mission_id, user_id, "updated", {
            "title": title, "purpose": purpose, "status": status,
        })
        return mission

    def create_goal(self, mission_id: str, user_id: str, title: str,
                    description: str = "") -> Goal:
        self.get(mission_id, user_id)
        if not title.strip():
            raise ValueError("goal title is required")
        goal = Goal(str(uuid4()), mission_id, user_id, title.strip(), description.strip(),
                    "pending", utc_now(), utc_now())
        self._database.insert_goal(goal)
        self._database.insert_mission_event(mission_id, user_id, "goal.created", {"id": goal.id})
        return goal

    def milestones(self, mission_id: str, user_id: str) -> list[Milestone]:
        self.get(mission_id, user_id)
        return self._database.list_milestones(mission_id, user_id)

    def create_milestone(
        self, mission_id: str, goal_id: str, user_id: str, title: str,
    ) -> Milestone:
        self.get(mission_id, user_id)
        if not title.strip():
            raise ValueError("milestone title is required")
        try:
            goal = self._database.get_goal(goal_id, mission_id, user_id)
        except LookupError as exc:
            raise GoalNotFoundError(goal_id) from exc
        if goal is None:
            raise GoalNotFoundError(goal_id)
        milestone = Milestone(
            str(uuid4()), goal_id, mission_id, user_id, title.strip(),
            "pending", utc_now(), utc_now(),
        )
        self._database.insert_milestone(milestone)
        self._database.insert_mission_event(
            mission_id, user_id, "milestone.created",
            {"id": milestone.id, "goal_id": goal_id, "title": milestone.title},
        )
        return milestone

    def update_milestone(
        self,
        mission_id: str,
        milestone_id: str,
        user_id: str,
        *,
        title: str | None = None,
        status: str | None = None,
    ) -> Milestone:
        self.get(mission_id, user_id)
        if title is not None and not title.strip():
            raise ValueError("milestone title is required")
        if status is not None and status not in {
            "pending", "in_progress", "completed", "cancelled",
        }:
            raise ValueError("invalid milestone status")
        milestone = self._database.update_milestone(
            milestone_id, mission_id, user_id, title.strip() if title else None, status,
        )
        if milestone is None:
            raise GoalNotFoundError(milestone_id)
        self._database.insert_mission_event(
            mission_id, user_id, "milestone.updated",
            {"id": milestone.id, "title": title, "status": status},
        )
        return milestone

    def link_project(self, mission_id: str, goal_id: str, project_id: str, user_id: str) -> None:
        self.get(mission_id, user_id)
        self._database.link_goal_project(mission_id, goal_id, project_id, user_id)

    def link_task(self, mission_id: str, goal_id: str, task_id: str, user_id: str) -> None:
        self.get(mission_id, user_id)
        self._database.link_goal_task(mission_id, goal_id, task_id, user_id)

    def snapshot(self, mission_id: str, user_id: str) -> dict:
        mission = self.get(mission_id, user_id)
        goals = self._database.list_goals(mission_id, user_id)
        milestones = self._database.list_milestones(mission_id, user_id)
        progress = self._database.mission_progress(mission_id, user_id)
        next_action = self._database.mission_next_action(mission_id, user_id)
        bottleneck = self._database.mission_bottleneck(mission_id, user_id)
        self._database.upsert_mission_recommendation(
            mission_id, user_id, next_action["title"] if next_action else None,
            bottleneck["title"] if bottleneck else None,
        )
        return {
            "identity": self._identity.get() if self._identity else None,
            "mission": mission, "goals": goals, "milestones": milestones,
            "progress": progress,
            "bottleneck": bottleneck, "next_action": next_action,
        }
