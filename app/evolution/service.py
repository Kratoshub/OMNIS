import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any


class EvolutionService:
    def __init__(self, database):
        self._database = database

    def growth_report(self, user_id: str) -> dict[str, Any]:
        today = datetime.now(UTC).date()
        start = today - timedelta(days=29)
        source = self._database.growth_sources(user_id, start.isoformat(), today.isoformat())
        knowledge = source["knowledge"]
        knowledge_total = sum(knowledge.values())
        daily = {
            (row["kind"], row["day"]): int(row["count"])
            for row in source["daily"]
        }
        recent_knowledge = sum(
            daily.get(("knowledge", (today - timedelta(days=offset)).isoformat()), 0)
            for offset in range(7)
        )
        previous_knowledge = sum(
            daily.get(("knowledge", (today - timedelta(days=offset)).isoformat()), 0)
            for offset in range(7, 14)
        )
        learning_velocity = {
            "recent": recent_knowledge,
            "previous": previous_knowledge,
            "change": recent_knowledge - previous_knowledge
            if recent_knowledge or previous_knowledge else None,
            "trend": (
                "insufficient_data" if not recent_knowledge and not previous_knowledge else
                "accelerating" if recent_knowledge > previous_knowledge else
                "slowing" if recent_knowledge < previous_knowledge else "steady"
            ),
            "unit": "knowledge records per 7 days",
        }

        mission = source["missions"]
        goals = mission["goals"]
        mission_growth = {
            "missions": mission["total"],
            "active_missions": mission["active"],
            "goals": goals,
            "completed_goals": mission["completed_goals"],
            "activity_events": mission["activity_events"],
            "progress": round(mission["completed_goals"] / goals * 100, 1) if goals else None,
        }
        world = source["world"]
        world_awareness = {
            **world,
            "verified_rate": round(world["verified_events"] / world["events"], 3)
            if world["events"] else None,
        }
        confidence_by_day: dict[str, list[float]] = {}
        for row in source["confidence"]:
            value = row.get("confidence")
            if value is not None:
                confidence_by_day.setdefault(str(row["created_at"])[:10], []).append(float(value))
        confidence_points = [
            {
                "date": day,
                "average": round(sum(values) / len(values), 3),
                "samples": len(values),
            }
            for day, values in sorted(confidence_by_day.items())
        ]
        confidence_values = [value for values in confidence_by_day.values() for value in values]
        confidence_trends = {
            "sample_count": len(confidence_values),
            "average": round(sum(confidence_values) / len(confidence_values), 3)
            if confidence_values else None,
            "points": confidence_points,
        }

        repair_successes = sum(row["outcome"] == "SUCCESS" for row in source["repairs"])
        repair_attempts = len(source["repairs"])
        repair_success = {
            "attempts": repair_attempts,
            "successful": repair_successes,
            "rate": round(repair_successes / repair_attempts, 3) if repair_attempts else None,
        }
        verification_attempts = 0
        verification_passed = 0
        for row in source["responses"]:
            try:
                response = json.loads(row["response"])
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
            if not isinstance(response, dict):
                continue
            data = response.get("data") or {}
            if not isinstance(data, dict):
                continue
            verification = data.get("verification")
            verification_attempts += 1
            if isinstance(verification, dict) and verification.get("verification_passed") is True:
                verification_passed += 1
        verification_success = {
            "attempts": verification_attempts,
            "passed": verification_passed,
            "rate": round(verification_passed / verification_attempts, 3)
            if verification_attempts else None,
        }

        cumulative = {"knowledge": 0, "mission": 0, "world": 0}
        evolution_graph = []
        for offset in range(30):
            day = start + timedelta(days=offset)
            key = day.isoformat()
            cumulative["knowledge"] += daily.get(("knowledge", key), 0)
            cumulative["mission"] += daily.get(("mission", key), 0)
            cumulative["world"] += daily.get(("world", key), 0)
            evolution_graph.append({"date": key, **cumulative})

        learning_timeline = []
        for row in source["timeline"]:
            title = str(row["title"] or "")
            summary = str(row["summary"] or "")
            if row["kind"] == "mission":
                title = title.replace(".", " ").replace("_", " ").title()
                try:
                    details = json.loads(summary)
                except (TypeError, ValueError, json.JSONDecodeError):
                    details = {}
                if isinstance(details, dict):
                    summary = next(
                        (str(details[key]) for key in ("title", "goal", "status") if details.get(key)),
                        "",
                    )
            elif row["kind"] == "memory":
                title = title.replace("_", " ").title()
            learning_timeline.append({
                "kind": row["kind"],
                "title": title or "Recorded update",
                "summary": summary,
                "timestamp": row["created_at"],
            })
        confidence_trends["trend"] = self._confidence_trend(confidence_points)
        confidence_trends["window_days"] = 30
        return {
            "period_start": start.isoformat(),
            "period_end": today.isoformat(),
            "knowledge_count": {
                "total": knowledge_total,
                **knowledge,
            },
            "learning_velocity": learning_velocity,
            "mission_growth": mission_growth,
            "repository_understanding": source["repository"],
            "world_awareness": world_awareness,
            "confidence_trends": confidence_trends,
            "repair_success": repair_success,
            "verification_success": verification_success,
            "learning_timeline": learning_timeline,
            "evolution_graph": evolution_graph,
        }

    @staticmethod
    def _confidence_trend(points: list[dict[str, Any]]) -> str:
        recent_start = (datetime.now(UTC).date() - timedelta(days=6)).isoformat()
        previous_start = (datetime.now(UTC).date() - timedelta(days=13)).isoformat()
        recent = [item["average"] for item in points if item["date"] >= recent_start]
        previous = [
            item["average"] for item in points
            if previous_start <= item["date"] < recent_start
        ]
        if not recent or not previous:
            return "insufficient_data"
        recent_average = sum(recent) / len(recent)
        previous_average = sum(previous) / len(previous)
        if recent_average > previous_average:
            return "improving"
        if recent_average < previous_average:
            return "declining"
        return "steady"

    def report(self, user_id: str, period: str = "weekly") -> dict[str, Any]:
        if period not in {"weekly", "monthly"}:
            raise ValueError("period must be weekly or monthly")
        end = datetime.now(UTC)
        start = end - timedelta(days=7 if period == "weekly" else 30)
        source = self._database.evolution_sources(user_id, start.isoformat(), end.isoformat())
        plans = self._outcomes(source["plans"], "state", {
            "success": {"COMPLETED", "completed", "SUCCESS"},
            "failure": {"FAILED", "failed", "REPLAN_REQUIRED"},
        })
        repairs = self._outcomes(source["repairs"], "outcome", {
            "success": {"SUCCESS", "success"},
            "failure": {"FAILED", "failed"},
        })
        workflows = self._outcomes(source["workflows"], "outcome", {
            "success": {"COMPLETED", "SUCCESS", "completed"},
            "failure": {"FAILED", "failed"},
        })
        return {
            "period": period,
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "plans": plans,
            "repairs": repairs,
            "workflows": workflows,
            "repository_patterns": self._patterns(source["repository"]),
            "mission_outcomes": self._mission_outcomes(source["missions"]),
            "evidence_count": len(source["evidence"]),
            "learning": self._learning(plans, repairs, workflows),
        }

    def project_report(self, user_id: str, project_id: str | None = None) -> dict[str, Any]:
        source = self._database.project_intelligence_sources(user_id, project_id)
        return {
            "project_id": project_id,
            "projects": source["projects"],
            "repository_patterns": self._patterns(source["repository"]),
            "plans": self._outcomes(source["plans"], "state", {
                "success": {"COMPLETED", "completed"},
                "failure": {"FAILED", "failed"},
            }),
            "repairs": self._outcomes(source["repairs"], "outcome", {
                "success": {"SUCCESS", "success"},
                "failure": {"FAILED", "failed"},
            }),
            "evidence_count": len(source["repository"]),
        }

    def confidence_report(self, user_id: str) -> dict[str, Any]:
        rows = self._database.confidence_sources(user_id)
        values = [float(row["confidence"]) for row in rows if row["confidence"] is not None]
        midpoint = len(values) // 2
        earlier = values[midpoint:] if midpoint else []
        recent = values[:midpoint] if midpoint else values
        average = lambda items: round(sum(items) / len(items), 3) if items else None
        recent_average = average(recent)
        earlier_average = average(earlier)
        return {
            "sample_count": len(values),
            "average_confidence": average(values),
            "recent_average": recent_average,
            "previous_average": earlier_average,
            "improvement": (
                round(recent_average - earlier_average, 3)
                if recent_average is not None and earlier_average is not None else None
            ),
            "trend": (
                "improving" if recent_average is not None and earlier_average is not None
                and recent_average > earlier_average else
                "declining" if recent_average is not None and earlier_average is not None
                and recent_average < earlier_average else "insufficient_data"
            ),
            "sources": rows[:100],
        }

    @staticmethod
    def _outcomes(rows: list[dict], field: str, categories: dict[str, set[str]]) -> dict[str, Any]:
        counts = Counter()
        for row in rows:
            value = str(row.get(field, ""))
            bucket = next((name for name, values in categories.items() if value in values), "other")
            counts[bucket] += 1
        total = sum(counts.values())
        return {
            "total": total,
            "successful": counts["success"],
            "failed": counts["failure"],
            "other": counts["other"],
            "success_rate": round(counts["success"] / total, 3) if total else None,
            "records": rows[:100],
        }

    @staticmethod
    def _patterns(rows: list[dict]) -> list[dict[str, Any]]:
        counts = Counter(str(row.get("kind") or row.get("framework") or "unknown") for row in rows)
        return [{"pattern": key, "occurrences": value} for key, value in counts.most_common()]

    @staticmethod
    def _mission_outcomes(rows: list[dict]) -> dict[str, Any]:
        completed = sum(str(row.get("status", "")).lower() == "completed" for row in rows)
        return {"total": len(rows), "completed": completed, "active": len(rows) - completed,
                "records": rows[:100]}

    @staticmethod
    def _learning(plans, repairs, workflows) -> list[str]:
        learning = []
        if plans["success_rate"] is not None:
            learning.append(f"Plans succeeded at {plans['success_rate']:.0%}.")
        if repairs["success_rate"] is not None:
            learning.append(f"Repairs succeeded at {repairs['success_rate']:.0%}.")
        if workflows["success_rate"] is not None:
            learning.append(f"Workflows succeeded at {workflows['success_rate']:.0%}.")
        if not learning:
            learning.append("Insufficient execution history to derive a reliable learning.")
        return learning
