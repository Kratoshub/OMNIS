from datetime import UTC, datetime
from pathlib import Path

from app.evolution import EvolutionService
from app.infrastructure.sqlite import SQLiteDatabase


def test_growth_report_uses_persisted_records_and_keeps_unobserved_metrics_unknown(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "growth.db")
    database.initialize()
    now = datetime.now(UTC).isoformat()
    try:
        with database._lock, database._db():
            connection = database._db()
            connection.execute(
                """INSERT INTO memories
                   (id,user_id,project_id,conversation_id,memory_type,content,source,
                    memory_timestamp,confidence,importance,scope,provenance,created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                ("mem1", "u1", None, None, "long_term", "Learning record", "test",
                 now, 0.8, 0.5, "user", "{}", now),
            )
            connection.execute(
                """INSERT INTO consciousness_insights
                   (id,user_id,kind,title,content,confidence,source,project_id,created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                ("ins1", "u1", "learning", "Observed pattern", "Evidence-backed insight",
                 0.9, "test", None, now),
            )
            connection.execute(
                """INSERT INTO knowledge_graph_entities
                   (id,user_id,entity_type,entity_id,label,confidence,source,timestamp,metadata)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                ("entity1", "u1", "project", "p1", "Demo", 0.9, "test", now, "{}"),
            )
            connection.execute(
                """INSERT INTO missions
                   (id,user_id,title,purpose,status,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?)""",
                ("mission1", "u1", "Build OMNIS", "Create a local-first assistant",
                 "active", now, now),
            )
            connection.execute(
                """INSERT INTO goals
                   (id,mission_id,user_id,title,description,status,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                ("goal1", "mission1", "u1", "Ship Growth Engine", "", "completed", now, now),
            )
            connection.execute(
                """INSERT INTO mission_events
                   (mission_id,user_id,event_type,details,created_at)
                   VALUES (?,?,?,?,?)""",
                ("mission1", "u1", "goal.completed", "{}", now),
            )
            connection.execute(
                """INSERT INTO reasoning_records
                   (id,user_id,request_id,summary,evidence_count,confidence,created_at)
                   VALUES (?,?,?,?,?,?,?)""",
                ("reason1", "u1", "reason1", "Grounded response", 1, 0.85, now),
            )
            connection.execute(
                """INSERT INTO agent_requests
                   (id,user_id,message,project_id,intent,status,response,runtime_id,created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                ("request1", "u1", "Question", None, "GENERAL", "COMPLETED",
                 '{"data":{"verification":{"verification_passed":true}}}', None, now),
            )
        report = EvolutionService(database).growth_report("u1")
        assert report["knowledge_count"] == {
            "total": 3, "memories": 1, "insights": 1, "graph_entities": 1,
        }
        assert report["learning_velocity"]["recent"] == 3
        assert report["mission_growth"]["missions"] == 1
        assert report["mission_growth"]["progress"] == 100
        assert report["world_awareness"]["events"] == 0
        assert report["confidence_trends"]["sample_count"] == 2
        assert report["repair_success"]["rate"] is None
        assert report["verification_success"]["rate"] == 1
        assert any(item["kind"] == "memory" for item in report["learning_timeline"])
        assert len(report["evolution_graph"]) == 30
    finally:
        database.close()


def test_growth_report_leaves_unobserved_rates_unassessed(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "empty-growth.db")
    database.initialize()
    try:
        report = EvolutionService(database).growth_report("u1")
        assert report["learning_velocity"]["trend"] == "insufficient_data"
        assert report["mission_growth"]["progress"] is None
        assert report["world_awareness"]["verified_rate"] is None
        assert report["confidence_trends"]["average"] is None
        assert report["repair_success"]["rate"] is None
        assert report["verification_success"]["rate"] is None
        assert report["learning_timeline"] == []
        assert all(point["knowledge"] == 0 for point in report["evolution_graph"])
    finally:
        database.close()


def test_evolution_reports_are_backed_by_persisted_outcomes(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "evolution.db")
    database.initialize()
    now = datetime.now(UTC).isoformat()
    try:
        with database._lock, database._db():
            database._db().execute(
                """INSERT INTO projects
                   (id,user_id,name,root_path,repository_root,languages,frameworks,
                    package_managers,is_git_repository,summary,is_active,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                ("p1", "u1", "Demo", str(tmp_path), str(tmp_path), "[]", "[]", "[]",
                 0, None, 1, now, now),
            )
            database._db().execute(
                """INSERT INTO plans
                   (id,project_id,user_id,goal,state,summary,checkpoint_step_id,
                    failure_reason,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                ("plan1", "p1", "u1", "Ship", "COMPLETED", None, None, None,
                     now, now),
            )
            database._db().execute(
                """INSERT INTO repair_history
                   (id,project_id,user_id,execution_id,error,category,repair,outcome,
                    confidence,created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                ("r1", "p1", "u1", None, "test failed", "TEST", "rerun test",
                     "SUCCESS", 0.9, now),
            )
        report = EvolutionService(database).report("u1")
        assert report["plans"]["successful"] == 1
        assert report["repairs"]["successful"] == 1
        assert report["learning"]
    finally:
        database.close()
