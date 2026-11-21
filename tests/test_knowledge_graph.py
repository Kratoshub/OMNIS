from datetime import UTC, datetime
from pathlib import Path

from app.infrastructure.sqlite import SQLiteDatabase
from app.knowledge_graph import KnowledgeGraphService
from app.missions import MissionService
from app.projects.models import (
    ProjectDependency,
    ProjectFile,
    ProjectSemanticEdge,
    ProjectSymbol,
)


def test_knowledge_graph_connects_mission_and_project(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "knowledge.db")
    database.initialize()
    try:
        mission = MissionService(database).create("user-1", "Launch", "Launch the product")
        goal = MissionService(database).create_goal(mission.id, "user-1", "Ship MVP")
        project_id = "project-1"
        with database._lock, database._db():
            database._db().execute(
                """INSERT INTO projects
                   (id,user_id,name,root_path,repository_root,languages,frameworks,
                    package_managers,is_git_repository,summary,is_active,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (project_id, "user-1", "Portfolio", str(tmp_path), str(tmp_path),
                 "[]", "[]", "[]", 0, None, 1, "2026-01-01", "2026-01-01"),
            )
        database.link_goal_project(mission.id, goal.id, project_id, "user-1")
        service = KnowledgeGraphService(database)
        result = service.rebuild("user-1")
        assert result["entities"] >= 2
        graph = service.mission("user-1", mission.id)
        assert any(edge["target_id"] == project_id for edge in graph["relationships"])
    finally:
        database.close()


def test_world_insight_links_only_to_affected_missions_and_projects(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "world-graph.db")
    database.initialize()
    try:
        missions = MissionService(database)
        affected = missions.create("user-1", "AI portfolio", "Build an AI portfolio")
        unrelated = missions.create("user-1", "Garden", "Plan a garden")
        project_id = "project-ai"
        with database._lock, database._db():
            database._db().execute(
                """INSERT INTO projects
                   (id,user_id,name,root_path,repository_root,languages,frameworks,
                    package_managers,is_git_repository,summary,is_active,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (project_id, "user-1", "AI portfolio", str(tmp_path), str(tmp_path),
                 "[]", "[]", "[]", 0, None, 1, "2026-01-01", "2026-01-01"),
            )
        event_id = "world-ai-event"
        database.save_world_item("user-1", {
            "id": event_id, "topic": "ai", "source": "test",
            "link": "https://example.test/ai", "timestamp": "2026-11-05",
            "title": "AI portfolio development", "summary": "New AI tools",
            "confidence": 0.9, "verification": {"verification_result": "verified"},
            "relevance": 0.65,
        })
        database.save_world_insight("user-1", {
            "id": event_id, "topic": "ai",
            "title": "AI portfolio development", "summary": "New AI tools",
            "source": "test", "link": "https://example.test/ai",
            "timestamp": "2026-11-05", "confidence": 0.9,
            "verification_status": "verified", "relevance": 0.65,
            "affected_missions": [{"id": affected.id}],
            "affected_projects": [{"id": project_id}],
            "affected_goals": [], "affected_repositories": [],
            "insight": "This could affect the AI portfolio.",
            "recommendation": "Review the tools.",
            "recommendation_reason": "Portfolio relevance.",
            "impact": 0.65, "priority": 0.75, "risk_assessment": "",
            "opportunity_assessment": "", "personal_relevance": "",
        })

        service = KnowledgeGraphService(database)
        affected_graph = service.mission("user-1", affected.id)
        unrelated_graph = service.mission("user-1", unrelated.id)

        assert any(
            entity["entity_type"] == "world_event" and entity["entity_id"] == event_id
            for entity in affected_graph["entities"]
        )
        assert not any(
            entity["entity_type"] == "world_event" and entity["entity_id"] == event_id
            for entity in unrelated_graph["entities"]
        )
        assert any(
            edge["source_type"] == "insight"
            and edge["target_type"] == "project"
            and edge["target_id"] == project_id
            for edge in affected_graph["relationships"]
        )
    finally:
        database.close()


def test_graph_projects_mission_memory_world_and_repository_relationships(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "complete-graph.db")
    database.initialize()
    user_id = "graph-user"
    now = datetime.now(UTC).isoformat()
    try:
        missions = MissionService(database)
        mission = missions.create(user_id, "Ship OMNIS", "Deliver the assistant")
        goal = missions.create_goal(mission.id, user_id, "Finish repository intelligence")
        milestone = missions.create_milestone(
            mission.id, goal.id, user_id, "Verify callers",
        )
        project_id = "graph-project"
        with database._lock, database._db():
            database._db().execute(
                """INSERT INTO projects
                   (id,user_id,name,root_path,repository_root,languages,frameworks,
                    package_managers,is_git_repository,summary,is_active,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (project_id, user_id, "OMNIS", str(tmp_path), str(tmp_path),
                 '["Python"]', "[]", "[]", 0, None, 1, now, now),
            )
            database._db().execute(
                "INSERT INTO mission_projects(mission_id,goal_id,project_id,user_id) VALUES (?,?,?,?)",
                (mission.id, goal.id, project_id, user_id),
            )
        task_id = "graph-task"
        database.create_task(task_id, user_id, "Test AuthService callers", "pending")
        with database._lock, database._db():
            database._db().execute(
                "INSERT INTO goal_tasks(mission_id,goal_id,task_id,user_id) VALUES (?,?,?,?)",
                (mission.id, goal.id, task_id, user_id),
            )
            database._db().execute(
                """INSERT INTO memories
                   (id,user_id,project_id,conversation_id,memory_type,content,source,
                    memory_timestamp,confidence,importance,scope,provenance,created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                ("graph-memory", user_id, project_id, None, "long_term",
                 "AuthService is used by login routes", "test", now, 0.9, 0.7,
                 "project", "{}", now),
            )
            database._db().execute(
                """INSERT INTO consciousness_insights
                   (id,user_id,kind,title,content,confidence,source,project_id,created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                ("graph-insight", user_id, "learning", "Callers are indexed",
                 "The repository index includes the login caller.", 0.9,
                 "test", project_id, now),
            )
            database._db().execute(
                """INSERT INTO consciousness_preferences
                   (id,user_id,preference_key,value,confidence,source,updated_at)
                   VALUES (?,?,?,?,?,?,?)""",
                ("graph-preference", user_id, "review_style", "evidence first",
                 0.9, "test", now),
            )
            database._db().execute(
                """INSERT INTO knowledge_relationships
                   (id,user_id,source_type,source_id,target_type,target_id,
                    relation,confidence,created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                ("graph-explicit-relation", user_id, "insight", "graph-insight",
                 "task", task_id, "supports", 0.8, now),
            )
        database.upsert_consciousness_pattern(
            user_id, "workflow", "test_before_change", "Runs tests before changes",
            3, 0.85,
        )
        database.replace_project_analysis(
            project_id,
            [
                ProjectFile(project_id, "app/auth.py", "source", "Python", True, False),
                ProjectFile(project_id, "app/routes.py", "source", "Python", False, False),
                ProjectFile(project_id, "tests/test_auth.py", "test", "Python", False, False),
            ],
            [ProjectDependency(project_id, "fastapi", "1.0", "app/main.py", "runtime")],
            [
                ProjectSymbol(project_id, "app/auth.py", "AuthService", "class", 4),
                ProjectSymbol(project_id, "app/routes.py", "login", "function", 10),
            ],
            semantic_edges=[
                ProjectSemanticEdge(
                    project_id, "app/routes.py", "login", "app/auth.py",
                    "AuthService", "calls", 12, 0.95,
                ),
            ],
        )
        event_id = "graph-world-event"
        database.save_world_item(user_id, {
            "id": event_id, "topic": "python", "source": "test",
            "link": "https://example.test/release", "timestamp": now,
            "title": "Python release", "summary": "A relevant release",
            "confidence": 0.9, "verification": {"verification_result": "verified"},
            "relevance": 0.8,
        })
        database.save_world_insight(user_id, {
            "id": event_id, "topic": "python", "title": "Python release",
            "summary": "A relevant release", "source": "test",
            "link": "https://example.test/release", "timestamp": now,
            "confidence": 0.9, "verification_status": "verified", "relevance": 0.8,
            "affected_missions": [{"id": mission.id}],
            "affected_projects": [{"id": project_id}],
            "affected_goals": [{"id": goal.id}], "affected_repositories": [],
            "insight": "Check compatibility.", "recommendation": "Run the suite.",
            "recommendation_reason": "The release may affect indexed dependencies.",
            "impact": 0.8, "priority": 0.7, "risk_assessment": "",
            "opportunity_assessment": "", "personal_relevance": "",
        })

        graph = KnowledgeGraphService(database).graph(user_id)
        entity_keys = {
            (item["entity_type"], item["entity_id"]) for item in graph["entities"]
        }
        edges = {
            (
                item["source_type"], item["source_id"], item["target_type"],
                item["target_id"], item["relation"],
            )
            for item in graph["relationships"]
        }

        expected_edges = {
            ("mission", mission.id, "goal", goal.id, "contains"),
            ("goal", goal.id, "milestone", milestone.id, "contains"),
            ("goal", goal.id, "project", project_id, "includes"),
            ("goal", goal.id, "task", task_id, "tracks"),
            ("project", project_id, "memory", "graph-memory", "informs"),
            ("world_event", event_id, "insight", f"world:{event_id}", "informs"),
            ("insight", f"world:{event_id}", "mission", mission.id, "affects"),
            ("insight", f"world:{event_id}", "project", project_id, "affects"),
            ("insight", f"world:{event_id}", "goal", goal.id, "affects"),
            (
                "file", f"{project_id}:app/routes.py", "service",
                f"{project_id}:app/auth.py:AuthService", "calls",
            ),
            ("project", project_id, "database", f"{project_id}:fastapi", "depends_on"),
            ("insight", "graph-insight", "task", task_id, "supports"),
        }
        assert expected_edges <= edges
        assert {
            ("mission", mission.id),
            ("goal", goal.id),
            ("milestone", milestone.id),
            ("task", task_id),
            ("memory", "graph-memory"),
            ("insight", "graph-insight"),
            ("pattern", f"{user_id}:workflow:test_before_change"),
            ("user_preference", "graph-preference"),
            ("world_event", event_id),
            ("world_topic", "python"),
            ("file", f"{project_id}:tests/test_auth.py"),
            ("test", f"{project_id}:tests/test_auth.py"),
            ("service", f"{project_id}:app/auth.py:AuthService"),
            ("database", f"{project_id}:fastapi"),
        } <= entity_keys
        assert all(
            (edge["source_type"], edge["source_id"]) in entity_keys
            and (edge["target_type"], edge["target_id"]) in entity_keys
            for edge in graph["relationships"]
        )
    finally:
        database.close()
