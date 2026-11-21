from __future__ import annotations

import json
import re
from typing import Any

_STOP_WORDS = {
    "and", "are", "for", "from", "has", "have", "into", "its", "may", "not",
    "that", "the", "their", "this", "was", "were", "with", "you", "your",
}
_RISK_TERMS = {
    "breach", "critical", "deprecated", "deprecation", "error", "exposure",
    "failed", "failure", "incident", "outage", "security", "unsupported",
    "vulnerability", "vulnerable",
}
_OPPORTUNITY_TERMS = {
    "accelerate", "adopt", "capability", "enhance", "improve", "improvement",
    "new", "optimize", "optimization", "release", "reduce", "support", "upgrade",
}


class StrategicIntelligenceService:
    """Builds traceable assessments from stored facts and linked local context."""

    def __init__(self, database):
        self._database = database

    def assess(
        self,
        *,
        user_id: str,
        kind: str,
        title: str,
        content: str,
        source: str,
        confidence: float | None,
        importance: float = 0.5,
        project_id: str | None = None,
        mission_id: str | None = None,
        record_id: str | None = None,
        url: str | None = None,
        timestamp: str | None = None,
        context: dict[str, list[dict[str, Any]]] | None = None,
    ) -> dict[str, Any]:
        context = context if context is not None else self._database.world_context(user_id)
        text = f"{title} {content}"
        tokens = self._tokens(text)
        projects = [
            item for item in context.get("projects", [])
            if item.get("id") == project_id or self._matches(item, tokens)
            or self._matches_project_stack(item, tokens)
        ]
        goals = [
            item for item in context.get("goals", [])
            if item.get("mission_id") == mission_id or self._matches(item, tokens)
        ]
        linked_mission_ids = {item.get("mission_id") for item in goals if item.get("mission_id")}
        missions = [
            item for item in context.get("missions", [])
            if item.get("id") == mission_id or self._matches(item, tokens)
            or item.get("id") in linked_mission_ids
        ]
        if project_id and not any(item.get("id") == project_id for item in projects):
            projects.extend(
                item for item in context.get("projects", [])
                if item.get("id") == project_id
            )

        bounded_confidence = self._bounded(confidence)
        bounded_importance = self._bounded(importance) or 0.0
        relevance = min(
            1.0,
            0.45 * bool(missions) + 0.3 * bool(goals) + 0.25 * bool(projects),
        )
        risk = self._risk(text, missions, projects, goals)
        opportunity = self._opportunity(text, projects)
        priority_score = None
        priority_level = "Unrated"
        if bounded_confidence is not None:
            priority_score = round(
                0.4 * bounded_importance + 0.35 * relevance
                + 0.25 * bounded_confidence,
                3,
            )
            priority_level = (
                "High" if priority_score >= 0.7
                else "Medium" if priority_score >= 0.4
                else "Low"
            )
            if risk["level"] == "Elevated":
                priority_score = min(1.0, round(priority_score + 0.1, 3))
                priority_level = (
                    "High" if priority_score >= 0.7
                    else "Medium" if priority_score >= 0.4
                    else "Low"
                )

        repositories = [
            {
                "project_id": item.get("id"),
                "project": item.get("name"),
                "path": item.get("root_path"),
            }
            for item in projects if item.get("root_path")
        ]
        if kind == "repository_fact" and project_id and not repositories:
            repositories.append({"project_id": project_id, "project": None, "path": None})

        recommendation = self._recommendation(
            kind, priority_level, bool(missions or goals or projects), risk["level"],
        )
        evidence = [{
            "kind": kind,
            "record_id": record_id,
            "source": source,
            "url": url,
            "timestamp": timestamp,
        }]
        if projects:
            evidence.extend({
                "kind": "project_context",
                "record_id": item.get("id"),
                "source": "registered_project",
                "name": item.get("name"),
                "path": item.get("root_path"),
            } for item in projects)
        if missions:
            evidence.extend({
                "kind": "mission_context",
                "record_id": item.get("id"),
                "source": "mission_registry",
                "name": item.get("title"),
            } for item in missions)
        if goals:
            evidence.extend({
                "kind": "goal_context",
                "record_id": item.get("id"),
                "source": "mission_goal",
                "name": item.get("title"),
            } for item in goals)

        return {
            "kind": kind,
            "why_this_matters": self._why(kind, title, source, bool(missions or goals or projects)),
            "mission_impact": {
                "items": [{"id": item.get("id"), "title": item.get("title")} for item in missions],
                "assessment": self._impact_summary("mission", missions),
            },
            "project_impact": {
                "items": [{"id": item.get("id"), "name": item.get("name")} for item in projects],
                "assessment": self._impact_summary("project", projects),
            },
            "repository_impact": {
                "items": repositories,
                "assessment": (
                    "This fact is recorded against the linked repository."
                    if kind == "repository_fact" and repositories
                    else self._impact_summary("repository", repositories)
                ),
            },
            "risk": risk,
            "opportunity": opportunity,
            "recommendation": recommendation,
            "priority": {
                "level": priority_level,
                "score": priority_score,
                "basis": "Stored importance, source confidence, linked mission/project context, and explicit risk signals.",
            },
            "confidence": {
                "value": bounded_confidence,
                "basis": (
                    f"Confidence recorded by {source}."
                    if bounded_confidence is not None
                    else "No source confidence was recorded."
                ),
            },
            "evidence": evidence,
        }

    def assess_world_item(
        self, user_id: str, item: dict[str, Any],
        context: dict[str, list[dict[str, Any]]] | None = None,
    ) -> dict[str, Any]:
        context = context if context is not None else self._database.world_context(user_id)
        assessment = self.assess(
            user_id=user_id,
            kind="event",
            title=str(item.get("title", "World event")),
            content=str(item.get("summary", "")),
            source=str(item.get("source", "world source")),
            confidence=self._bounded(item.get("confidence")),
            importance=float(item.get("importance") or 0.5),
            record_id=str(item.get("id")) if item.get("id") is not None else None,
            url=item.get("url") or item.get("link"),
            timestamp=item.get("timestamp"),
            context=context,
        )
        technology = self._technology_relevance(item, context)
        assessment["technology_relevance"] = technology
        stored_impact = self._bounded(item.get("impact"))
        linked_mission_count = len(assessment["mission_impact"]["items"])
        linked_project_count = len(assessment["project_impact"]["items"])
        linked_goal_count = sum(
            evidence.get("kind") == "goal_context"
            for evidence in assessment["evidence"]
        )
        context_impact = min(
            1.0,
            0.45 * bool(linked_mission_count)
            + 0.35 * bool(linked_goal_count)
            + 0.2 * bool(linked_project_count)
            + (0.15 if str(item.get("topic", "")).lower() in {"ai", "cybersecurity"} else 0),
        )
        impact_score = max(stored_impact or 0, context_impact)
        assessment["potential_impact"] = {
            "level": (
                "High" if impact_score is not None and impact_score >= 0.7
                else "Moderate" if impact_score is not None and impact_score >= 0.35
                else "Low" if impact_score is not None
                else "Not assessed"
            ),
            "score": impact_score,
            "basis": (
                "Heuristic based on verified mission, goal, and project links, with a topic signal for AI or cybersecurity; it is not a forecast."
            ),
        }
        linked_missions = assessment["mission_impact"]["items"]
        linked_projects = assessment["project_impact"]["items"]
        mission_names = [
            str(row.get("title")) for row in linked_missions
            if row.get("title")
        ]
        project_names = [
            str(row.get("name")) for row in linked_projects
            if row.get("name")
        ]
        if mission_names or project_names:
            links = []
            if mission_names:
                links.append(f"mission(s): {', '.join(mission_names)}")
            if project_names:
                links.append(f"project(s): {', '.join(project_names)}")
            assessment["why_this_matters"] = (
                f"This verified event may matter to OMNIS because it is linked to "
                f"{' and '.join(links)}. {technology['assessment']}"
            )
        else:
            assessment["why_this_matters"] = (
                "This verified event is available to monitor, but no direct mission "
                "or project connection has been established. "
                f"{technology['assessment']}"
            )
        prior_missions = item.get("affected_missions") or []
        prior_projects = item.get("affected_projects") or []
        if prior_missions:
            assessment["mission_impact"] = {
                "items": [{"id": row.get("id"), "title": row.get("title")} for row in prior_missions],
                "assessment": self._impact_summary("mission", prior_missions),
            }
        if prior_projects:
            assessment["project_impact"] = {
                "items": [{"id": row.get("id"), "name": row.get("name")} for row in prior_projects],
                "assessment": self._impact_summary("project", prior_projects),
            }
        if item.get("affected_repositories"):
            assessment["repository_impact"] = {
                "items": [{"path": path} for path in item["affected_repositories"]],
                "assessment": "The event is linked to these repositories by the stored project-impact analysis.",
            }
        if item.get("risk_assessment"):
            assessment["risk"] = {
                "level": "Elevated" if item.get("topic") == "cybersecurity" else "Review",
                "assessment": str(item["risk_assessment"]),
            }
        if item.get("opportunity_assessment"):
            assessment["opportunity"] = {
                "level": "Signal",
                "assessment": str(item["opportunity_assessment"]),
            }
        if item.get("recommendation"):
            assessment["recommendation"] = {
                "action": str(item["recommendation"]),
                "reason": str(item.get("recommendation_reason") or "Review the cited event and its established links."),
            }
        if item.get("priority") is not None:
            priority_score = self._bounded(item.get("priority"))
            assessment["priority"]["score"] = priority_score
            assessment["priority"]["level"] = (
                "High" if priority_score is not None and priority_score >= 0.7
                else "Medium" if priority_score is not None and priority_score >= 0.4
                else "Low" if priority_score is not None
                else "Unrated"
            )
            assessment["priority"]["basis"] = (
                "Stored world-event priority derived from event impact and verification confidence."
            )
        if item.get("confidence") is not None:
            assessment["confidence"] = {
                "value": self._bounded(item.get("confidence")),
                "basis": "Confidence recorded by the world-event verification pipeline.",
            }
        return assessment

    @classmethod
    def _technology_relevance(
        cls, item: dict[str, Any], context: dict[str, list[dict[str, Any]]],
    ) -> dict[str, Any]:
        text = f"{item.get('title', '')} {item.get('summary', '')}"
        event_tokens = cls._tokens(text)
        matches: list[dict[str, str]] = []
        for project in context.get("projects", []):
            for field in ("languages", "frameworks", "package_managers"):
                technologies = project.get(field, [])
                if isinstance(technologies, str):
                    try:
                        technologies = json.loads(technologies)
                    except (TypeError, ValueError):
                        technologies = [technologies]
                if not isinstance(technologies, (list, tuple, set)):
                    continue
                for technology in technologies:
                    name = str(technology).strip()
                    technology_tokens = cls._tokens(name)
                    if technology_tokens and technology_tokens.issubset(event_tokens):
                        matches.append({
                            "technology": name,
                            "project": str(project.get("name") or project.get("id") or "Registered project"),
                        })
        if matches:
            assessment = (
                "The event explicitly mentions technology recorded in a registered project: "
                + ", ".join(sorted({entry["technology"] for entry in matches}))
                + ". This is a stack match, not proof that the project is affected."
            )
            level = "Relevant"
        elif str(item.get("topic", "")).lower() in {
            "ai", "technology", "programming", "open_source", "cybersecurity",
        }:
            assessment = (
                "The event is in a technology-related topic, but it does not explicitly "
                "match the recorded languages, frameworks, or package managers of a project."
            )
            level = "Potential"
        else:
            assessment = "No technology connection is established by the event text and recorded project stacks."
            level = "Not established"
        return {
            "level": level,
            "assessment": assessment,
            "matches": matches,
        }

    @staticmethod
    def _tokens(value: str) -> set[str]:
        return {
            token for token in re.findall(r"[a-z0-9][a-z0-9._+-]{2,}", value.lower())
            if token not in _STOP_WORDS
        }

    @classmethod
    def _matches(cls, entity: dict[str, Any], tokens: set[str]) -> bool:
        context_tokens = cls._tokens(" ".join(
            str(entity.get(key, "")) for key in ("title", "purpose", "name", "root_path", "description")
        ))
        return len(context_tokens & tokens) >= 1

    @classmethod
    def _matches_project_stack(cls, project: dict[str, Any], tokens: set[str]) -> bool:
        for field in ("languages", "frameworks", "package_managers"):
            values = project.get(field, [])
            if isinstance(values, str):
                try:
                    values = json.loads(values)
                except (TypeError, ValueError):
                    values = [values]
            if isinstance(values, (list, tuple, set)) and any(
                cls._tokens(str(value)) & tokens for value in values
            ):
                return True
        return False

    @staticmethod
    def _bounded(value: Any) -> float | None:
        try:
            result = float(value)
        except (TypeError, ValueError):
            return None
        return min(1.0, max(0.0, result))

    @staticmethod
    def _impact_summary(label: str, items: list[dict[str, Any]]) -> str:
        if items:
            return f"Linked to {len(items)} {label} record(s) in stored OMNIS context."
        return f"No direct {label} impact is established by the available evidence."

    @staticmethod
    def _why(kind: str, title: str, source: str, linked: bool) -> str:
        subject = title.strip() or "This information"
        provenance = f" It is recorded from {source}." if source else ""
        link = " It has a link to existing mission or project context." if linked else (
            " No mission or project connection has been established."
        )
        if kind == "event":
            return f"{subject} is a cited world event; its relevance depends on verified links to OMNIS work.{provenance}{link}"
        if kind == "memory":
            return f"{subject} is retained context that can inform later decisions when it matches active work.{provenance}{link}"
        if kind == "repository_fact":
            return f"{subject} is an indexed repository fact; it matters when it affects project structure or a stated goal.{provenance}{link}"
        return f"{subject} is a recorded mission update that helps track direction and decisions.{provenance}{link}"

    @staticmethod
    def _risk(text: str, missions: list[dict], projects: list[dict], goals: list[dict]) -> dict[str, str]:
        tokens = StrategicIntelligenceService._tokens(text)
        matched = sorted(tokens & _RISK_TERMS)
        if matched:
            return {
                "level": "Elevated",
                "assessment": f"Explicit risk signal(s) in the source: {', '.join(matched)}.",
            }
        if missions or projects or goals:
            return {
                "level": "Review",
                "assessment": "The information is linked to active work; review for unintended effects before acting.",
            }
        return {
            "level": "Not established",
            "assessment": "Available source text contains no explicit risk signal; absence of a signal is not proof of no risk.",
        }

    @staticmethod
    def _opportunity(text: str, projects: list[dict]) -> dict[str, str]:
        tokens = StrategicIntelligenceService._tokens(text)
        matched = sorted(tokens & _OPPORTUNITY_TERMS)
        if matched:
            return {
                "level": "Signal",
                "assessment": f"Potential opportunity signal(s) in the source: {', '.join(matched)}; validate before adoption.",
            }
        if projects:
            return {
                "level": "Unassessed",
                "assessment": "Project context is linked, but the available source does not establish a specific opportunity.",
            }
        return {
            "level": "Not established",
            "assessment": "No specific opportunity is established by the available source and project context.",
        }

    @staticmethod
    def _recommendation(kind: str, priority: str, linked: bool, risk: str) -> dict[str, str]:
        if risk == "Elevated":
            return {"action": "Review", "reason": "The source contains an explicit risk signal that warrants human assessment."}
        if priority == "High" and linked:
            return {"action": "Assess impact", "reason": "High priority is supported by stored importance, source confidence, and linked work."}
        if linked:
            return {"action": "Monitor", "reason": "A verified connection to mission or project context exists, but impact is not yet decisive."}
        return {"action": "Connect context", "reason": f"Link this {kind.replace('_', ' ')} to a mission or project before prioritizing action."}
