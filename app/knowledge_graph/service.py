import json
from datetime import UTC, datetime
from typing import Any, ClassVar


class KnowledgeGraphService:
    ENTITY_TYPES: ClassVar[frozenset[str]] = frozenset({
        "mission", "goal", "milestone", "project", "task", "memory",
        "insight", "pattern", "file", "service", "route", "database",
        "test", "user_preference", "world_event", "world_topic",
        "research_paper", "model_release", "open_source_project",
        "identity", "creator",
    })

    def __init__(self, database, identity=None):
        self._database = database
        self._identity = identity

    def rebuild(self, user_id: str) -> dict[str, int]:
        rows = self._database.knowledge_graph_sources(user_id)
        entities: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        def add_entity(kind: str, entity_id: str, label: str, source: str,
                       confidence: float = 1.0, **metadata: Any) -> None:
            if kind not in self.ENTITY_TYPES:
                return
            entities.append({
                "id": f"{kind}:{entity_id}", "entity_type": kind, "entity_id": entity_id,
                "label": label, "confidence": confidence, "source": source,
                "timestamp": datetime.now(UTC).isoformat(), "metadata": metadata,
            })

        def add_edge(source_type: str, source_id: str, target_type: str, target_id: str,
                     relation: str, confidence: float, source: str) -> None:
            edges.append({
                "id": f"{source_type}:{source_id}:{relation}:{target_type}:{target_id}",
                "source_type": source_type, "source_id": source_id,
                "target_type": target_type, "target_id": target_id,
                "relation": relation, "confidence": confidence, "source": source,
                "timestamp": datetime.now(UTC).isoformat(),
            })

        def related_ids(value: Any) -> list[str]:
            records = json.loads(value) if isinstance(value, str) else value
            if not isinstance(records, list):
                return []
            return [
                str(record["id"]) if isinstance(record, dict) and record.get("id")
                else str(record) for record in records
                if (isinstance(record, dict) and record.get("id"))
                or isinstance(record, str)
            ]

        if self._identity:
            identity = self._identity.get()
            add_entity("identity", "omnis", "OMNIS", "identity_registry", 1.0,
                       creator=identity["creator"], mission=identity["project_mission"],
                       project_name=identity["project_name"])
            add_entity("creator", "siva-balaji", identity["creator"]["name"],
                       "identity_registry", 1.0, role=identity["creator"]["role"])
            for field, label in (
                ("project_origin", "Origin"), ("project_meaning", "Meaning"),
                ("project_vision", "Vision"), ("project_mission", "Mission"),
            ):
                add_entity("identity", field, label, "identity_registry", 1.0,
                           content=identity[field])
            add_edge("creator", "siva-balaji", "identity", "omnis",
                     "created", 1.0, "identity_registry")
            for field, relation in (
                ("project_origin", "has_origin"), ("project_meaning", "means"),
                ("project_vision", "has_vision"), ("project_mission", "has_mission"),
            ):
                add_edge("identity", "omnis", "identity", field, relation,
                         1.0, "identity_registry")

        for mission in rows["missions"]:
            add_entity("mission", mission["id"], mission["title"], "missions", 1.0,
                       purpose=mission["purpose"], status=mission["status"])
        for goal in rows["goals"]:
            add_entity("goal", goal["id"], goal["title"], "goals", 1.0,
                       status=goal["status"])
            add_edge("mission", goal["mission_id"], "goal", goal["id"], "contains", 1.0, "goals")
        for milestone in rows["milestones"]:
            add_entity("milestone", milestone["id"], milestone["title"], "milestones", 1.0,
                       status=milestone["status"])
            add_edge("goal", milestone["goal_id"], "milestone", milestone["id"], "contains", 1.0, "milestones")
        for project in rows["projects"]:
            add_entity("project", project["id"], project["name"], "projects", 1.0,
                       root_path=project["root_path"])
        for task in rows["tasks"]:
            add_entity("task", task["id"], task["title"], "tasks", 1.0, status=task["status"])
        for memory in rows["memories"]:
            add_entity("memory", memory["id"], memory["content"][:120], "memories",
                       memory["confidence"], project_id=memory["project_id"])
        for insight in rows["insights"]:
            add_entity("insight", insight["id"], insight["title"], insight["source"],
                       insight["confidence"], content=insight["content"])
        for pattern in rows["patterns"]:
            add_entity("pattern", pattern["id"], pattern["pattern_key"], "consciousness",
                       pattern["confidence"], description=pattern["description"])
        for preference in rows["preferences"]:
            add_entity("user_preference", preference["id"], preference["preference_key"],
                       preference["source"], preference["confidence"], value=preference["value"])
        world_item_ids = {str(item["id"]) for item in rows.get("world_items", [])}
        mission_ids = {str(item["id"]) for item in rows["missions"]}
        goal_ids = {str(item["id"]) for item in rows["goals"]}
        project_ids = {str(item["id"]) for item in rows["projects"]}
        for item in rows.get("world_items", []):
            add_entity("world_event", item["id"], item["title"], item["source"],
                       item["confidence"], topic=item["topic"], link=item["link"],
                       summary=item["summary"], relevance=item["relevance"])
            add_entity("world_topic", item["topic"], item["topic"], "world_awareness",
                       1.0)
            add_edge("world_event", item["id"], "world_topic", item["topic"],
                     "relates_to", item["confidence"], "world_awareness")
        for item in rows.get("world_insights", []):
            insight_id = f"world:{item['id']}"
            add_entity("insight", insight_id, item["insight"],
                       "world_awareness", item["confidence"],
                       recommendation=item["recommendation"])
            if str(item["event_id"]) in world_item_ids:
                add_edge("world_event", item["event_id"], "insight",
                         insight_id, "informs", item["confidence"],
                         "world_awareness")
            for mission_id in related_ids(item.get("affected_missions", "[]")):
                if mission_id in mission_ids:
                    add_edge("insight", insight_id, "mission", mission_id,
                             "affects", item["confidence"], "world_awareness")
            for project_id in related_ids(item.get("affected_projects", "[]")):
                if project_id in project_ids:
                    add_edge("insight", insight_id, "project", project_id,
                             "affects", item["confidence"], "world_awareness")
            for goal_id in related_ids(item.get("affected_goals", "[]")):
                if goal_id in goal_ids:
                    add_edge("insight", insight_id, "goal", goal_id,
                             "affects", item["confidence"], "world_awareness")
        for item in rows["files"]:
            entity_id = f"{item['project_id']}:{item['path']}"
            add_entity("file", entity_id, item["path"], "repository_intelligence", 1.0,
                       project_id=item["project_id"], file_kind=item["kind"])
            if item["is_test"]:
                add_entity("test", entity_id, item["path"], "repository_intelligence", 1.0,
                           project_id=item["project_id"])
                add_edge("test", entity_id, "file", entity_id, "tests", 1.0, "file convention")
        for item in rows["symbols"]:
            entity_id = f"{item['project_id']}:{item['file_path']}:{item['name']}"
            kind = "route" if item["kind"] == "route" else "service" if item["kind"] in {
                "class", "function",
            } else None
            if kind:
                add_entity(kind, entity_id, item["name"], "repository_intelligence", 0.9,
                           project_id=item["project_id"], file_path=item["file_path"],
                           symbol_kind=item["kind"])
                add_edge("file", f"{item['project_id']}:{item['file_path']}",
                         kind, entity_id, "declares", 0.9, "project_symbols")
        for item in rows["semantic_edges"]:
            target_id = f"{item['project_id']}:{item['target_file']}:{item['target_symbol']}"
            source_id = f"{item['project_id']}:{item['source_file']}"
            if any(entity["id"] == f"service:{target_id}" for entity in entities):
                add_edge(
                    "file", source_id, "service", target_id, item["kind"],
                    item["confidence"], "project_semantic_edges",
                )
        for item in rows["dependencies"]:
            dependency_id = f"{item['project_id']}:{item['name']}"
            add_entity(
                "database", dependency_id, item["name"], "project_dependencies",
                0.7, project_id=item["project_id"], version=item["version"],
            )
            add_edge(
                "project", item["project_id"], "database", dependency_id,
                "depends_on", 0.7, "project_dependencies",
            )

        for link in rows["mission_projects"]:
            add_edge("goal", link["goal_id"], "project", link["project_id"],
                     "includes", 1.0, "mission_projects")
        for link in rows["goal_tasks"]:
            add_edge("goal", link["goal_id"], "task", link["task_id"],
                     "tracks", 1.0, "goal_tasks")
        for memory in rows["memories"]:
            if memory["project_id"]:
                add_edge("project", memory["project_id"], "memory", memory["id"],
                         "informs", memory["confidence"], "memories")
        for relation in rows["relationships"]:
            add_edge(relation["source_type"], relation["source_id"],
                     relation["target_type"], relation["target_id"],
                     relation["relation"], relation["confidence"], "knowledge_relationships")
        self._database.replace_knowledge_graph(user_id, entities, edges)
        return {"entities": len(entities), "relationships": len(edges)}

    def graph(self, user_id: str, refresh: bool = True) -> dict[str, Any]:
        if refresh:
            self.rebuild(user_id)
        return self._database.knowledge_graph(user_id)

    def related(self, user_id: str, entity_type: str, entity_id: str) -> dict[str, Any]:
        self.graph(user_id)
        return self._database.knowledge_graph_related(user_id, entity_type, entity_id)

    def supports(self, user_id: str, entity_type: str, entity_id: str) -> dict[str, Any]:
        related = self.related(user_id, entity_type, entity_id)
        return {
            "entity": related["entity"],
            "supporting": [
                edge for edge in related["relationships"]
                if edge["target_type"] == entity_type and edge["target_id"] == entity_id
            ],
        }

    def mission(self, user_id: str, mission_id: str) -> dict[str, Any]:
        graph = self.graph(user_id)
        frontier = {("mission", mission_id)}
        visited = set(frontier)
        relationships = []
        changed = True
        while changed:
            changed = False
            for edge in graph["relationships"]:
                source = (edge["source_type"], edge["source_id"])
                target = (edge["target_type"], edge["target_id"])
                if source in frontier or target in frontier:
                    if edge not in relationships:
                        relationships.append(edge)
                    for item in (source, target):
                        if item not in visited:
                            visited.add(item)
                            frontier.add(item)
                            changed = True
        entity_ids = {(kind, identifier) for kind, identifier in visited}
        return {
            "entity": next(
                (item for item in graph["entities"]
                 if (item["entity_type"], item["entity_id"]) == ("mission", mission_id)),
                None,
            ),
            "entities": [
                item for item in graph["entities"]
                if (item["entity_type"], item["entity_id"]) in entity_ids
            ],
            "relationships": relationships,
        }

    def learned(self, user_id: str, topic: str) -> dict[str, Any]:
        self.graph(user_id)
        return self._database.knowledge_graph_search(user_id, topic)
