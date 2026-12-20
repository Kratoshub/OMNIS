from datetime import UTC, datetime
from typing import Any, cast

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import router
from app.consciousness.service import ConsciousnessService
from app.identity.service import IdentityService
from app.infrastructure.sqlite import SQLiteDatabase
from app.integration.models import AgentContext, AgentRequest, Intent
from app.integration.services import RequestPipeline
from app.intelligence.models import InferenceResult
from app.intelligence.services import TaskClassifier
from app.knowledge_graph.service import KnowledgeGraphService
from app.missions.service import MissionService
from app.verification import VerificationAgent
from app.world_awareness.service import WorldAwarenessService


def create_database(tmp_path):
    database = SQLiteDatabase(tmp_path / "identity.db")
    database.initialize()
    return database


def test_identity_registry_is_seeded_and_stable(tmp_path):
    database = create_database(tmp_path)
    try:
        identity = IdentityService(database)
        assert identity.get()["creator"]["name"] == "Siva Balaji"
        assert identity.get()["project_name"] == "OMNIS"
        assert "Sarvajna" in identity.get()["project_meaning"]
        database.ensure_identity({
            "project_name": "Changed",
            "creator": {"name": "Changed", "role": "Changed"},
            "project_origin": "Changed",
            "project_meaning": "Changed",
            "project_vision": "Changed",
            "project_mission": "Changed",
        })
        assert identity.get()["creator"]["name"] == "Siva Balaji"
    finally:
        database.close()


def test_identity_api_endpoints_return_verified_registry(tmp_path):
    database = create_database(tmp_path)
    try:
        application = FastAPI()
        application.include_router(router)
        application.state.identity_service = IdentityService(database)
        with TestClient(application) as client:
            identity = client.get("/identity")
            creator = client.get("/identity/creator")
            mission = client.get("/identity/mission")
            origin = client.get("/identity/origin")
        assert identity.status_code == creator.status_code == 200
        assert mission.status_code == origin.status_code == 200
        assert identity.json()["verified"] is True
        assert creator.json()["name"] == "Siva Balaji"
        assert "local intelligence platform" in mission.json()["mission"]
        assert "local-first intelligence operating system" in origin.json()["origin"]
    finally:
        database.close()


def test_identity_questions_answer_from_verified_registry(tmp_path):
    database = create_database(tmp_path)
    try:
        identity = IdentityService(database)
        class FakeIntelligence:
            def __init__(self):
                self.prompts = []

            def infer(self, prompt, task, system=None, **_options):
                self.prompts.append(prompt)
                if prompt.startswith("Review whether this natural-language answer"):
                    text = (
                        '{"verdict":"supported","confidence":0.95,'
                        '"reason":"Consistent with the identity registry."}'
                    )
                elif "Who created u?" in prompt:
                    text = (
                        "Siva Balaji created OMNIS. It's a local-first intelligence "
                        "platform focused on helping with projects and learning."
                    )
                else:
                    text = (
                        "I'm OMNIS, a local-first intelligence platform created by "
                        "Siva Balaji. I can help you learn and work on projects."
                    )
                return InferenceResult(
                    text=text, model="test-model", task=task, confidence=0.92,
                    latency_ms=10, estimated_cost=0,
                )

        intelligence = FakeIntelligence()
        pipeline = RequestPipeline(
            None, None, None, None, None, None, None, None,
            intelligence=intelligence,
            task_classifier=TaskClassifier(),
            verification_agent=VerificationAgent(intelligence),
            identity=identity,
        )
        questions = {
            "Who are you?": "I'm OMNIS",
            "What is your name?": "I'm OMNIS",
            "Who created u?": "Siva Balaji",
            "What are u?": "I'm OMNIS",
        }
        for index, (question, expected) in enumerate(questions.items()):
            request = AgentRequest(
                f"request-{index}", "user", question, None, Intent.QUESTION,
                "RECEIVED", None, None, datetime.now(UTC),
            )
            response = pipeline._answer_question(
                request, AgentContext([], None, []),
            )
            assert expected.lower() in response.message.lower()
            assert response.data["verification"]["source"] in {"identity_registry", "identity_registry_review"}
            assert response.data["identity"]["creator"]["name"] == "Siva Balaji"
            assert "natural-language answer" in intelligence.prompts[-1]
    finally:
        database.close()


def test_identity_question_skips_memory_and_evidence_retrieval(tmp_path):
    database = create_database(tmp_path)
    try:
        class UnexpectedRetrieval:
            def assemble(self, *args, **kwargs):
                raise AssertionError("identity answers should not retrieve memory context")

        class UnexpectedEvidenceRetrieval:
            def retrieve(self, *args, **kwargs):
                raise AssertionError("identity answers should not search evidence")

        class FakeIntelligence:
            def infer(self, prompt, task, system=None, **_options):
                if prompt.startswith("Review whether this natural-language answer"):
                    text = (
                        '{"verdict":"supported","confidence":0.95,'
                        '"reason":"Matches the identity registry."}'
                    )
                else:
                    assert "Creator: Siva Balaji" in prompt
                    text = "I'm OMNIS, created by Siva Balaji."
                return InferenceResult(
                    text=text, model="test-model", task=task, confidence=0.9,
                    latency_ms=5, estimated_cost=0,
                )

        intelligence = FakeIntelligence()
        pipeline = RequestPipeline(
            None, UnexpectedRetrieval(), None, None, None, None, None, None,
            intelligence=intelligence,
            task_classifier=TaskClassifier(),
            verification_agent=VerificationAgent(intelligence),
            identity=IdentityService(database),
            evidence_retrieval=cast(Any, UnexpectedEvidenceRetrieval()),
        )
        request = AgentRequest(
            "identity-fast-path", "user", "Who are you?", None, Intent.QUESTION,
            "RECEIVED", None, None, datetime.now(UTC),
        )

        response = pipeline.process(request)

        assert response.data["verification"]["source"] in {"identity_registry", "identity_registry_review"}
        assert response.data["identity"]["creator"]["name"] == "Siva Balaji"
    finally:
        database.close()


def test_identity_is_projected_into_consciousness_world_mission_and_graph(tmp_path):
    database = create_database(tmp_path)
    try:
        identity = IdentityService(database)
        consciousness = ConsciousnessService(database, identity).awareness("user")
        assert consciousness["identity"]["creator"]["name"] == "Siva Balaji"
        assert any(node["type"] == "identity" for node in consciousness["knowledge_graph"]["nodes"])

        dashboard = WorldAwarenessService(database, None, identity).dashboard("user")
        assert dashboard["identity"]["project_name"] == "OMNIS"

        mission_service = MissionService(database, identity)
        mission = mission_service.create("user", "Build OMNIS", "Deliver the platform")
        assert mission_service.snapshot(mission.id, "user")["identity"]["creator"]["name"] == "Siva Balaji"

        graph = KnowledgeGraphService(database, identity)
        graph.rebuild("user")
        graph_rows = database._db().execute(
            "SELECT entity_type,entity_id FROM knowledge_graph_entities WHERE user_id='user'"
        ).fetchall()
        assert ("creator", "siva-balaji") in {
            (row["entity_type"], row["entity_id"]) for row in graph_rows
        }
    finally:
        database.close()
