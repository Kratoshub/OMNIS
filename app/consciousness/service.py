from collections import Counter
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any, cast


class ConsciousnessService:
    def __init__(self, database, identity=None, strategic_intelligence=None):
        self._database = database
        self._identity = identity
        self._strategic_intelligence = strategic_intelligence

    def refresh(self, user_id: str) -> dict[str, list[dict]]:
        source = self._database.consciousness_sources(user_id)
        now = datetime.now(UTC)
        failures = Counter(item["category"] for item in source["repairs"] if item["outcome"] == "FAILED")
        successes = Counter(item["category"] for item in source["repairs"] if item["outcome"] == "SUCCESS")
        insights = []
        for category, count in failures.most_common():
            self._database.upsert_consciousness_pattern(
                user_id, "failure", category,
                f"{category} failures recur in execution history.", count,
                min(0.95, 0.55 + count * 0.08),
            )
            if count > 1:
                insights.append(self._upsert(
                    user_id, "repeated_failure", f"Repeated {category} failures",
                    f"{category} failures occurred {count} times and should be treated as a recurring risk.",
                    min(0.95, 0.55 + count * 0.08), "repair_history",
                ))
        for category, count in successes.most_common():
            self._database.upsert_consciousness_pattern(
                user_id, "success", category,
                f"{category} repairs have repeatedly succeeded.", count,
                min(0.95, 0.55 + count * 0.08),
            )
            if count > 1:
                insights.append(self._upsert(
                    user_id, "repeated_success", f"Reliable {category} workflow",
                    f"{category} repairs succeeded {count} times and are a reusable workflow pattern.",
                    min(0.95, 0.55 + count * 0.08), "repair_history",
                ))
        for project in source["projects"]:
            self._database.upsert_consciousness_pattern(
                user_id, "project", project["id"],
                f"{project['name']} repository technology pattern.", 1, 0.8,
            )
            frameworks = ", ".join(project["frameworks"]) or "no detected framework"
            insights.append(self._upsert(
                user_id, "project_pattern", f"{project['name']} technology pattern",
                f"{project['name']} uses {frameworks}. Repository understanding is available for this project.",
                0.8, "repository_intelligence", project["id"],
            ))
        for memory in source["preferences"]:
            insights.append(self._upsert(
                user_id, "observation", f"Preference: {memory['content'][:80]}",
                memory["content"], memory["confidence"], memory["source"],
            ))
        for memory in source["memories"]:
            if memory["project_id"]:
                self._database.upsert_knowledge_relationship(
                    user_id, "project", memory["project_id"], "memory",
                    memory["id"], "informs", memory["confidence"],
                )
        learning = self._database.upsert_learning(
            user_id, now - timedelta(days=7), now,
            self._weekly_summary(source, failures, successes),
            len(source["repairs"]) + len(source["memories"]),
        )
        monthly = self._database.upsert_learning(
            user_id, now.replace(day=1) - timedelta(days=1),
            now, self._monthly_summary(source, failures, successes),
            len(source["repairs"]) + len(source["memories"]) + len(source["projects"]),
        )
        learning["period_type"] = "weekly"
        monthly["period_type"] = "monthly"
        preferences = [
            self._upsert_preference(user_id, item["content"], item["confidence"], item["source"])
            for item in source["preferences"]
        ]
        patterns = self._database.list_consciousness_patterns(user_id)
        mission_timeline = self._database.list_mission_timeline(user_id)
        if self._strategic_intelligence:
            context = self._database.world_context(user_id)
            mission_timeline = [
                {
                    **event,
                    "strategic_context": self._strategic_intelligence.assess(
                        user_id=user_id,
                        kind="mission_update",
                        title=f"{event.get('mission_title', 'Mission')} · {event.get('event_type', 'update')}",
                        content=str(event.get("details", {})),
                        source="OMNIS mission event ledger",
                        confidence=1.0,
                        importance=0.7,
                        record_id=str(event.get("id", "")) or None,
                        mission_id=str(event.get("mission_id", "")) or None,
                        timestamp=event.get("created_at"),
                        context=context,
                    ),
                }
                for event in mission_timeline
            ]
        return {
            "identity": self._identity.get() if self._identity else None,
            "insights": insights,
            "patterns": patterns,
            "learnings": [learning, monthly],
            "preferences": preferences,
            "reasoning": self._database.list_reasoning_records(user_id),
            "relationships": self._database.list_knowledge_relationships(user_id),
            "decisions": self._database.list_decisions(user_id),
            "mission_timeline": mission_timeline,
        }

    def summary(self, user_id: str) -> dict:
        data = self.refresh(user_id)
        return {
            "insight_count": len(data["insights"]),
            "pattern_count": len(data["patterns"]),
            "learning_count": len(data["learnings"]),
            "preference_count": len(data["preferences"]),
            "reasoning_count": len(data["reasoning"]),
            "relationships_count": len(data["relationships"]),
            "decision_count": len(data["decisions"]),
            "mission_event_count": len(data["mission_timeline"]),
            "latest_learning": data["learnings"][0] if data["learnings"] else None,
            "top_insights": data["insights"][:5],
            "identity": data["identity"],
        }

    def awareness(self, user_id: str) -> dict:
        data = self.refresh(user_id)
        relationships = cast(list[dict[str, Any]], data["relationships"])
        nodes = []
        identity = cast(dict[str, Any] | None, data["identity"])
        if identity:
            nodes.append({
                "id": "identity:omnis", "type": "identity", "label": str(identity.get("project_name", "OMNIS")),
                "detail": str(identity.get("project_mission", "")), "creator": identity.get("creator"),
                "verified": bool(identity.get("verified", False)),
            })
        for item in data["insights"]:
            nodes.append({"id": f"insight:{item['id']}", "type": "insight",
                          "label": item["title"], "detail": item["content"]})
        for item in data["patterns"]:
            nodes.append({"id": f"pattern:{item['id']}", "type": "pattern",
                          "label": item["pattern_key"], "detail": item["description"]})
        for item in data["preferences"]:
            nodes.append({"id": f"preference:{item['id']}", "type": "preference",
                          "label": item["key"], "detail": item["value"]})
        edges = [
            {"source": f"{item['source_type']}:{item['source_id']}",
             "target": f"{item['target_type']}:{item['target_id']}",
             "label": item["relation"]}
            for item in relationships
        ]
        return {
            "identity": identity,
            "summary": self.summary(user_id),
            "knowledge_graph": {"nodes": nodes[:200], "edges": edges[:400]},
            "learning_timeline": data["learnings"],
            "decision_timeline": data["decisions"],
            "mission_timeline": data["mission_timeline"],
            "success_patterns": [item for item in data["patterns"] if item["pattern_type"] == "success"],
            "failure_patterns": [item for item in data["patterns"] if item["pattern_type"] == "failure"],
            "preferences": data["preferences"],
        }

    def _upsert(self, user_id, kind, title, content, confidence, source, project_id=None):
        insight_id = sha256(f"{user_id}:{kind}:{title}".encode()).hexdigest()
        return self._database.upsert_consciousness_insight(
            insight_id, user_id, kind, title, content, confidence, source, project_id,
        )

    def _upsert_preference(self, user_id, content, confidence, source):
        key = sha256(content.encode("utf-8")).hexdigest()[:16]
        return self._database.upsert_preference(user_id, key, content, confidence, source)

    @staticmethod
    def _weekly_summary(source, failures, successes) -> str:
        source = cast(dict[str, Any], source)
        parts = [
            f"OMNIS observed {len(source.get('memories', []))} memories and {len(source.get('repairs', []))} repair outcomes this week.",
        ]
        if failures:
            parts.append("Repeated risks: " + ", ".join(f"{key} ({value})" for key, value in failures.most_common(3)) + ".")
        if successes:
            parts.append("Reliable workflows: " + ", ".join(f"{key} ({value})" for key, value in successes.most_common(3)) + ".")
        if source.get("projects"):
            parts.append(f"Project patterns are available for {len(source.get('projects', []))} registered projects.")
        return " ".join(parts)

    @staticmethod
    def _monthly_summary(source, failures, successes) -> str:
        source = cast(dict[str, Any], source)
        parts = [
            (
                f"OMNIS observed {len(source.get('projects', []))} projects, "
                f"{len(source.get('memories', []))} memories, and "
                f"{len(source.get('repairs', []))} repair outcomes this month."
            )
        ]
        if failures:
            parts.append("Persistent failure patterns: " + ", ".join(key for key, _ in failures.most_common(3)) + ".")
        if successes:
            parts.append("Stable success patterns: " + ", ".join(key for key, _ in successes.most_common(3)) + ".")
        return " ".join(parts)
