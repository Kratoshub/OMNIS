from pathlib import Path
from types import SimpleNamespace

import pytest

from app.actions.models import ActionOutcome, ActionResult
from app.actions.router import IntentRouter
from app.domain.services import AuthorizationService
from app.identity import IdentityService
from app.infrastructure.sqlite import SQLiteDatabase
from app.integration.models import Intent
from app.integration.repositories import SQLiteRequestRepository
from app.integration.services import (
    AgentCoordinator,
    ContextAssembler,
    HeuristicIntentClassifier,
    IntegrationRequestError,
    OmnisAgent,
    RequestPipeline,
    ResponseGenerator,
    ToolSelector,
    response_token_budget,
)
from app.intelligence.evidence_retrieval import EvidenceRetrievalResult
from app.intelligence.models import InferenceResult, TaskCategory
from app.intelligence.services import TaskClassifier
from app.verification import VerificationAgent
from app.workflow_readiness_service import (
    WorkflowReadinessError,
    WorkflowReadinessService,
)


class FakeMemory:
    def search(self, **kwargs):
        return []

    def store(self, **kwargs):
        return None


class FakeProjects:
    def list(self, user_id):
        return []

    def get(self, project_id, user_id):
        return type("Project", (), {
            "id": project_id, "name": "demo", "root_path": "C:\\demo",
            "languages": ["Python"], "frameworks": ["FastAPI"],
        })()

    def analyze(self, project_id, user_id):
        return type("Analysis", (), {
            "summary": lambda self: "demo project",
            "languages": ["Python"], "frameworks": ["FastAPI"],
            "package_managers": ["pip"], "entry_points": [], "configuration_files": [],
            "__dict__": {"summary": "demo project"},
        })()

    def context(self, project_id, user_id, query, limit=10):
        return []


class FakePlanning:
    def create(self, project_id, user_id, goal):
        return type("Plan", (), {"id": "plan-1", "steps": [1, 2]})()


class FakeRuntime:
    last_project_id = None
    last_goal = None

    def start(self, project_id, user_id, goal):
        FakeRuntime.last_project_id = project_id
        FakeRuntime.last_goal = goal
        return type("Runtime", (), {"id": "runtime-1"})()

    def prepare(self, runtime_id, user_id):
        return type("Runtime", (), {
            "id": runtime_id, "coding_session_id": "coding-1",
        })()

    def get(self, runtime_id, user_id):
        return type("Runtime", (), {
            "id": runtime_id, "state": type("State", (), {"value": "COMPLETED"})(),
            "summary": "done", "failure_reason": None,
        })()

    def execute(self, runtime_id, user_id):
        return self.get(runtime_id, user_id)


class FakeTools:
    def execute(self, name, user_id, data):
        return {"ok": True, "input": data}


class FakeModel:
    last_prompt = ""

    async def generate(self, request):
        FakeModel.last_prompt = request.prompt
        return type("Response", (), {"text": f"Generated answer for: {request.prompt.split('User request:')[-1].strip()}", "model": request.model})()


class FakeReadinessProjects:
    def __init__(self, root: Path):
        self.root = root
        self.projects = []

    def list(self, user_id):
        return list(self.projects)

    def create_named(self, user_id, name, projects_root):
        (projects_root / name).mkdir(parents=True, exist_ok=True)
        project = SimpleNamespace(
            id="prepared-project", name=name,
            root_path=str(projects_root / name), is_active=False,
        )
        self.projects.append(project)
        return project

    def set_active(self, project_id, user_id):
        self.projects = [
            SimpleNamespace(**{**item.__dict__, "is_active": item.id == project_id})
            for item in self.projects
        ]
        return next(item for item in self.projects if item.id == project_id)


class FakeReadinessMissions:
    def __init__(self):
        self.items = []
        self.goals_by_mission = {}

    def list(self, user_id):
        return list(self.items)

    def create(self, user_id, title, purpose):
        mission = SimpleNamespace(id="prepared-mission", status="active")
        self.items.append(mission)
        return mission

    def goals(self, mission_id, user_id):
        return self.goals_by_mission.get(mission_id, [])

    def create_goal(self, mission_id, user_id, title, description):
        goal = SimpleNamespace(id="prepared-goal", title=title)
        self.goals_by_mission.setdefault(mission_id, []).append(goal)
        return goal

    def link_project(self, mission_id, goal_id, project_id, user_id):
        return None


class FakeActionDispatcher:
    def __init__(self):
        self.command = None

    def dispatch(self, command):
        self.command = command
        return ActionResult(
            ActionOutcome.PARTIAL, command.action,
            "Command validated and awaiting explicit approval.",
            {"execution_id": "execution-1"},
        )


def build_agent(
    tmp_path: Path, *, with_identity: bool = False, workflow_readiness=None,
    intelligence=None, task_classifier=None, verification_agent=None,
    evidence_retrieval=None,
    general_knowledge_model=None,
):
    database = SQLiteDatabase(tmp_path / "omnis.db")
    database.initialize()
    context = ContextAssembler(FakeMemory(), FakeProjects())
    identity = IdentityService(database) if with_identity else None
    pipeline = RequestPipeline(
        HeuristicIntentClassifier(), context, ToolSelector(), FakeTools(),
        FakeProjects(), FakePlanning(), FakeRuntime(), FakeMemory(),
        FakeModel(), "test-model",
        intelligence=intelligence,
        task_classifier=task_classifier,
        verification_agent=verification_agent,
        identity=identity,
        workflow_readiness=workflow_readiness,
        evidence_retrieval=evidence_retrieval,
        general_knowledge_model=general_knowledge_model,
    )
    agent = OmnisAgent(
        AgentCoordinator(SQLiteRequestRepository(database), pipeline, ResponseGenerator()),
        AuthorizationService(),
    )
    return agent, database


def test_intent_classifier_covers_unified_requests():
    classifier = HeuristicIntentClassifier()
    assert classifier.classify("hi") == Intent.QUESTION
    assert classifier.classify("answer") == Intent.QUESTION
    assert classifier.classify("question answered") == Intent.QUESTION
    assert classifier.classify("How does this work?") == Intent.QUESTION
    assert classifier.classify("analyze project") == Intent.ANALYZE_PROJECT
    assert classifier.classify("create plan for auth") == Intent.CREATE_PLAN
    assert classifier.classify("fix the login bug") == Intent.CODE_CHANGE
    assert classifier.classify(
        'Create a project called "web page" and build a website.'
    ) == Intent.CODE_CHANGE
    assert classifier.classify("Create a dashboard") == Intent.CODE_CHANGE
    assert classifier.classify("Generate a project") == Intent.CODE_CHANGE
    assert classifier.classify("Analyze this repository") == Intent.ANALYZE_PROJECT
    assert classifier.classify("continue previous work") == Intent.CONTINUE_WORK


def test_agent_answers_with_context_and_persists_request(tmp_path):
    agent, database = build_agent(tmp_path)
    try:
        response = agent.handle("user-1", "How does this work?")
        assert response.status == "UNVERIFIED"
        stored = agent.get_request(response.request_id, "user-1")
        assert stored.status == "UNVERIFIED"
        assert stored.intent == Intent.QUESTION
    finally:
        database.close()


def test_agent_generates_distinct_model_answer(tmp_path):
    agent, database = build_agent(tmp_path)
    try:
        response = agent.handle("user-1", "What is your name?")
        assert response.status == "INSUFFICIENT_EVIDENCE"
        assert response.message.startswith("INSUFFICIENT EVIDENCE")
        assert response.data["truthfulness"]["verification_passed"] is False
        assert response.data["model"] == "test-model"
    finally:
        database.close()


def test_agent_answers_capability_question_with_registry_evidence(tmp_path):
    agent, database = build_agent(tmp_path)
    try:
        FakeModel.last_prompt = ""
        response = agent.handle("user-1", "what tasks can you perform")

        assert response.status == "ANSWERED"
        assert "inspect a selected project" in response.message
        assert "approval" in response.message.lower()
        assert "undefined" not in response.message.lower()
        assert response.data["truthfulness"]["truthfulness"] is True
        assert response.data["verification"]["source"] == "capability_registry"
        assert response.data["evidence"]["evidence_count"] > 0
        assert FakeModel.last_prompt == ""
    finally:
        database.close()


def test_agent_answers_punctuated_greeting_without_model_inference(tmp_path):
    agent, database = build_agent(tmp_path)
    try:
        FakeModel.last_prompt = ""
        response = agent.handle("user-1", "hello?")

        assert response.status == "ANSWERED"
        assert response.message.startswith("Hello!")
        assert FakeModel.last_prompt == ""
        assert response.data["reflection"]["hallucination_risk"] == "not_applicable"
        assert response.data["truthfulness"]["truthfulness"] is True
    finally:
        database.close()


def test_verified_identity_answer_survives_truthfulness_gate(tmp_path):
    class NaturalIntelligence:
        def infer(self, prompt, task, system=None, **_kwargs):
            if prompt.startswith("Review whether this natural-language answer"):
                text = (
                    '{"verdict":"supported","confidence":0.95,'
                    '"reason":"Consistent with the identity registry."}'
                )
            else:
                assert "Creator: Siva Balaji" in prompt
                text = (
                    "Siva Balaji created OMNIS. It’s a local-first intelligence "
                    "project built to connect knowledge, missions, and learning."
                )
            return InferenceResult(
                text=text, model="test-model", task=task, confidence=0.9,
                latency_ms=5, estimated_cost=0,
            )

    intelligence = NaturalIntelligence()
    agent, database = build_agent(
        tmp_path, with_identity=True, intelligence=intelligence,
        task_classifier=TaskClassifier(),
        verification_agent=VerificationAgent(intelligence),
    )
    try:
        response = agent.handle("user-1", "Who created u?")
        assert response.status == "ANSWERED"
        assert "Siva Balaji" in response.message
        assert "project built to connect" in response.message
        assert response.data["verification"]["source"] == "identity_registry_review"
        assert response.data["truthfulness"]["verification_passed"] is True
    finally:
        database.close()


def test_dbms_question_passes_general_knowledge_review_without_repository_evidence(tmp_path):
    class NaturalIntelligence:
        def infer(self, prompt, task, system=None, **_kwargs):
            if "Review this educational answer using general domain knowledge only" in prompt:
                text = (
                    '<think>Definition is standard.</think>'
                    '{"verdict":"supported","confidence":0.91,'
                    '"reason":"Accurate concise definition."}'
                )
            else:
                assert "repository evidence is not required" in prompt
                text = (
                    "A DBMS (database management system) is software for defining, "
                    "storing, querying, and managing data. For example, PostgreSQL "
                    "lets an application save records and retrieve them with SQL."
                )
            return InferenceResult(
                text=text, model="test-model", task=task, confidence=0.9,
                latency_ms=5, estimated_cost=0,
            )

    intelligence = NaturalIntelligence()
    agent, database = build_agent(
        tmp_path, intelligence=intelligence, task_classifier=TaskClassifier(),
        verification_agent=VerificationAgent(intelligence),
    )
    try:
        response = agent.handle("user-1", "What is DBMS?")

        assert response.status == "ANSWERED"
        assert "database management system" in response.message
        assert response.data["question_type"] == "general_knowledge"
        assert response.data["verification"]["source"] == "general_knowledge_review"
        assert response.data["truthfulness"]["truthfulness"] is True
        assert response.data["evidence"]["evidence_count"] == 0
        assert response.data["reflection"]["hallucination_risk"] == "low"
        assert response.data["reflection"]["assumptions"] == []
        assert response.data["reflection"]["missing_evidence"] == []
    finally:
        database.close()


def test_standalone_html_request_uses_direct_generation_prompt(tmp_path):
    agent, database = build_agent(tmp_path)
    try:
        response = agent.handle("user-1", "Create a single HTML landing page")
        assert response.status == "ANSWERED"
        assert "Generate a complete self-contained answer now" in FakeModel.last_prompt
    finally:
        database.close()


def test_plan_and_code_requests_preserve_approval_boundary(tmp_path):
    agent, database = build_agent(tmp_path)
    try:
        plan = agent.handle("user-1", "create plan for auth", "project-1")
        assert plan.status == "AWAITING_APPROVAL"
        coding = agent.handle("user-1", "implement auth", "project-1")
        assert coding.status == "AWAITING_APPROVAL"
        assert coding.data["runtime_id"] == "runtime-1"
    finally:
        database.close()


def test_missing_project_is_prepared_before_execution_and_still_requires_approval(tmp_path):
    readiness = WorkflowReadinessService(
        FakeReadinessProjects(tmp_path),
        FakeReadinessMissions(),
        tmp_path / "projects",
    )
    agent, database = build_agent(tmp_path, workflow_readiness=readiness)
    try:
        response = agent.handle(
            "user-1", 'Create a project called "web page" and build a website.',
        )
        assert response.status == "AWAITING_APPROVAL"
        assert FakeRuntime.last_project_id == "prepared-project"
        assert isinstance(FakeRuntime.last_goal, str)
        assert FakeRuntime.last_goal.startswith("build a website")
        assert "Implementation assumptions:" in FakeRuntime.last_goal
        assert response.data["readiness"]["project_created"] is True
        assert response.data["readiness"]["approval_state"] == "approval_required"
        assert response.data["initiative"]["execution_ready"] is True
        assert "Assumptions:" in response.message
        assert "Confidence:" in response.message
        assert "waiting for your approval" in response.message
    finally:
        database.close()


def test_portfolio_request_proceeds_with_assumptions_and_approval_boundary(tmp_path):
    readiness = WorkflowReadinessService(
        FakeReadinessProjects(tmp_path), FakeReadinessMissions(),
        tmp_path / "projects",
    )
    agent, database = build_agent(tmp_path, workflow_readiness=readiness)
    try:
        response = agent.handle("user-1", "Build me a portfolio")

        assert response.status == "AWAITING_APPROVAL"
        assert response.data["initiative"]["execution_ready"] is True
        assert response.data["initiative"]["confidence"] >= 0.7
        assert "personal portfolio website" in response.message
        assert "About, Projects, and Contact sections" in response.message
        assert "Action: Proceeding automatically" in response.message
        assert "waiting for your approval" in response.message
        assert isinstance(FakeRuntime.last_goal, str)
        assert "Implementation assumptions:" in FakeRuntime.last_goal
    finally:
        database.close()


def test_missing_core_goal_asks_before_creating_workspace_or_runtime(tmp_path):
    readiness = WorkflowReadinessService(
        FakeReadinessProjects(tmp_path), FakeReadinessMissions(),
        tmp_path / "projects",
    )
    agent, database = build_agent(tmp_path, workflow_readiness=readiness)
    FakeRuntime.last_project_id = None
    try:
        response = agent.handle("user-1", "Build it")

        assert response.status == "NEEDS_CLARIFICATION"
        assert "What would you like me to build or change?" in response.message
        assert response.data["initiative"]["execution_ready"] is False
        assert response.data["initiative"]["blockers"]
        assert FakeRuntime.last_project_id is None
        assert not list((tmp_path / "projects").glob("*"))
    finally:
        database.close()


def test_repository_analysis_requests_selection_when_no_active_project_exists(tmp_path):
    agent, database = build_agent(tmp_path)
    try:
        response = agent.handle("user-1", "Analyze this repository")

        assert response.status == "NEEDS_CLARIFICATION"
        assert "Select or register the repository" in response.message
        assert response.data["initiative"]["execution_ready"] is False
    finally:
        database.close()


def test_repository_analysis_uses_active_project_and_discloses_scope(tmp_path):
    agent, database = build_agent(tmp_path)
    agent._coordinator._pipeline._projects.list = lambda user_id: [
        SimpleNamespace(id="active-project", is_active=True),
    ]
    try:
        response = agent.handle("user-1", "Analyze this repository")

        assert response.status == "COMPLETED"
        assert "Assumptions:" in response.message
        assert "indexed files, symbols, and dependencies" in response.message
        assert response.data["initiative"]["execution_ready"] is True
        assert response.data["analysis"]["summary"] == "demo project"
    finally:
        database.close()


def test_dashboard_request_is_classified_and_proceeds_with_defaults(tmp_path):
    agent, database = build_agent(tmp_path)
    try:
        response = agent.handle("user-1", "Create a dashboard")

        assert response.status == "AWAITING_APPROVAL"
        assert response.data["initiative"]["execution_ready"] is True
        assert "sample data" in response.message
        assert "Action: Proceeding automatically" in response.message
    finally:
        database.close()


def test_readiness_errors_are_actionable_and_do_not_leak_internal_details(tmp_path):
    class FailedReadiness:
        def prepare(self, user_id, goal, project_id):
            raise WorkflowReadinessError(
                "No active project found. I can create one and continue."
            )

    agent, database = build_agent(tmp_path, workflow_readiness=FailedReadiness())
    try:
        response = agent.handle("user-1", "Build a website")
        assert response.status == "NEEDS_CLARIFICATION"
        assert response.message == "No active project found. I can create one and continue."
        assert "project_id" not in response.message
        assert "Traceback" not in response.message
    finally:
        database.close()


def test_command_action_prepares_workspace_before_dispatch(tmp_path):
    readiness = WorkflowReadinessService(
        FakeReadinessProjects(tmp_path),
        FakeReadinessMissions(),
        tmp_path / "projects",
    )
    agent, database = build_agent(tmp_path, workflow_readiness=readiness)
    dispatcher = FakeActionDispatcher()
    agent._coordinator._pipeline._action_router = IntentRouter()
    agent._coordinator._pipeline._action_dispatcher = dispatcher
    try:
        response = agent.handle("user-1", "run pytest")
        assert response.status == ActionOutcome.PARTIAL
        assert dispatcher.command is not None
        assert dispatcher.command.project_id == "prepared-project"
        assert response.data["readiness"]["project_created"] is True
    finally:
        database.close()


def test_response_adjustment_cannot_repeat_an_action_request(tmp_path):
    agent, database = build_agent(tmp_path)
    agent._coordinator._action_router = IntentRouter()
    FakeRuntime.last_goal = None
    try:
        response = agent.handle(
            "user-1", "run pytest", response_instruction="regenerate",
        )

        assert response.status != "AWAITING_APPROVAL"
        assert FakeRuntime.last_goal is None
        assert "Response adjustment" in FakeModel.last_prompt
    finally:
        database.close()


def test_command_action_failure_hides_internal_dispatch_error(tmp_path):
    class FailedDispatcher:
        def dispatch(self, command):
            return ActionResult(
                ActionOutcome.FAILED, command.action,
                "Action failed: project_id is required",
                error="sqlite3.IntegrityError: private schema detail",
            )

    readiness = WorkflowReadinessService(
        FakeReadinessProjects(tmp_path),
        FakeReadinessMissions(),
        tmp_path / "projects",
    )
    agent, database = build_agent(tmp_path, workflow_readiness=readiness)
    agent._coordinator._pipeline._action_router = IntentRouter()
    agent._coordinator._pipeline._action_dispatcher = FailedDispatcher()
    try:
        response = agent.handle("user-1", "run pytest")
        assert response.status == ActionOutcome.FAILED
        assert "project_id" not in response.message
        assert "sqlite3" not in str(response.data)
    finally:
        database.close()


def test_retrieved_claim_is_verified_before_a_factual_answer_is_returned(tmp_path):
    claim = "A saved note says: I planned a garden yesterday."

    class Retrieval:
        def retrieve(self, user_id, query, project_id, *, sources):
            assert "memory" in sources
            return EvidenceRetrievalResult(
                evidence=[{
                    "kind": "memory", "id": "m1", "content": claim,
                    "claim": claim, "source": "saved_note", "score": 1.0,
                }],
                telemetry={
                    "sequence": [
                        "knowledge_graph", "memory", "mission", "repository",
                        "world_awareness",
                    ],
                    "source_metrics": {},
                    "candidate_count": 1,
                    "selected_count": 1,
                    "evidence_coverage": 0.2,
                    "evidence_recall": 1.0,
                    "evidence_precision": 1.0,
                    "failed_retrievals": [],
                    "retrieval_errors": 0,
                },
            )

    class Intelligence:
        def infer(self, prompt, task, system=None, **_kwargs):
            assert claim in prompt
            return InferenceResult(
                text=claim, model="test-model", task=task, confidence=0.9,
                latency_ms=1, estimated_cost=0,
            )

    class Classifier:
        def classify(self, intent, message):
            return TaskCategory.GENERAL_CONVERSATION

    agent, database = build_agent(
        tmp_path,
        intelligence=Intelligence(),
        task_classifier=Classifier(),
        verification_agent=VerificationAgent(Intelligence()),
        evidence_retrieval=Retrieval(),
    )
    try:
        response = agent.handle("user-1", "What did I plan yesterday?")
        assert response.status == "ANSWERED"
        assert response.message == claim
        assert response.data["verification"]["verification_result"] == "verified"
        assert response.data["truthfulness"]["verification_passed"] is True
        assert response.data["retrieval"]["evidence_recall"] == 1.0
    finally:
        database.close()


def test_general_knowledge_uses_model_review_without_evidence_retrieval(tmp_path):
    class GeneralKnowledgeReviewer:
        def verify_general_knowledge(self, question, answer):
            assert question == "What is DBMS?"
            assert answer
            return {
                "verification_passed": True,
                "verification_result": "verified",
                "risk_level": "low",
                "source": "general_knowledge_review",
                "confidence": 0.88,
            }

    class UnexpectedRetrieval:
        def retrieve(self, *args, **kwargs):
            raise AssertionError("general knowledge must not search repository evidence")

    agent, database = build_agent(
        tmp_path,
        verification_agent=GeneralKnowledgeReviewer(),
        evidence_retrieval=UnexpectedRetrieval(),
    )
    try:
        response = agent.handle("user-1", "What is DBMS?")

        assert response.status == "ANSWERED"
        assert response.data["question_type"] == "general_knowledge"
        assert response.data["evidence"]["evidence_count"] == 0
        assert response.data["verification"]["source"] == "general_knowledge_review"
        assert response.data["truthfulness"]["truthfulness"] is True
    finally:
        database.close()


def test_general_knowledge_answer_uses_the_configured_fast_model(tmp_path):
    class FastModelIntelligence:
        def infer(
            self, prompt, task, system=None, *, model_override=None,
            max_output_tokens=4096,
        ):
            assert model_override == "fast-general-model"
            return InferenceResult(
                text="The Sun is a star, not a planet.",
                model=model_override,
                task=task,
                confidence=0.9,
                latency_ms=1,
                estimated_cost=0,
            )

    class GeneralKnowledgeReviewer:
        def verify_general_knowledge(self, question, answer):
            return {
                "verification_passed": True,
                "verification_result": "verified",
                "risk_level": "low",
                "source": "general_knowledge_review",
                "confidence": 0.9,
            }

    agent, database = build_agent(
        tmp_path,
        intelligence=FastModelIntelligence(),
        task_classifier=TaskClassifier(),
        verification_agent=GeneralKnowledgeReviewer(),
        general_knowledge_model="fast-general-model",
    )
    try:
        response = agent.handle("user-1", "Is the Sun a planet?")

        assert response.status == "ANSWERED"
        assert response.data["model"] == "fast-general-model"
        assert response.data["verification"]["verification_result"] == "verified"
    finally:
        database.close()


def test_short_verified_general_answer_uses_review_confidence(tmp_path):
    class ShortAnswerIntelligence:
        def infer(self, prompt, task, system=None, **_kwargs):
            assert task == TaskCategory.CODING
            return InferenceResult(
                text="Yes, sets are mutable.",
                model="test-model",
                task=task,
                confidence=0.65,
                latency_ms=1,
                estimated_cost=0,
            )

    class GeneralKnowledgeReviewer:
        def verify_general_knowledge(self, question, answer):
            return {
                "verification_passed": True,
                "verification_result": "verified",
                "risk_level": "low",
                "source": "general_knowledge_review",
                "confidence": 0.9,
            }

    agent, database = build_agent(
        tmp_path,
        intelligence=ShortAnswerIntelligence(),
        task_classifier=TaskClassifier(),
        verification_agent=GeneralKnowledgeReviewer(),
    )
    try:
        response = agent.handle("user-1", "Are Python sets mutable?")

        assert response.status == "ANSWERED"
        assert response.message == "Yes, sets are mutable."
        assert response.data["confidence"] == 0.9
        assert response.data["truthfulness"]["truthfulness"] is True
    finally:
        database.close()


def test_general_knowledge_prompt_avoids_process_narration_and_repetition(tmp_path):
    class CapturingIntelligence:
        prompt = ""
        system = ""

        def infer(self, prompt, task, system=None, **_kwargs):
            self.prompt = prompt
            self.system = system or ""
            return InferenceResult(
                text='A dictionary stores key-value pairs.\n\nExample: {"name": "Ada"}',
                model="test-model", task=task, confidence=0.9,
                latency_ms=1, estimated_cost=0,
            )

    class GeneralKnowledgeReviewer:
        def verify_general_knowledge(self, question, answer):
            return {
                "verification_passed": True,
                "verification_result": "verified",
                "risk_level": "low",
                "source": "general_knowledge_review",
                "confidence": 0.9,
            }

    class Classifier:
        def classify(self, intent, message):
            return TaskCategory.GENERAL_CONVERSATION

    intelligence = CapturingIntelligence()
    agent, database = build_agent(
        tmp_path,
        intelligence=intelligence,
        task_classifier=Classifier(),
        verification_agent=GeneralKnowledgeReviewer(),
    )
    try:
        response = agent.handle(
            "user-1",
            "Explain what a Python dictionary is and give one short example.",
        )

        assert response.status == "ANSWERED"
        assert "Start with the answer itself" in intelligence.prompt
        assert "one short sentence of 20 words or fewer" in intelligence.prompt
        assert "Follow explicit length limits" in intelligence.prompt
        assert "do not narrate your process" in intelligence.prompt
        assert "Avoid repeating a point or paragraph" in intelligence.prompt
        assert "without process narration or repeated paragraphs" in intelligence.system
        assert "sole authority" not in intelligence.system
        assert "identity registry" not in intelligence.system
    finally:
        database.close()


def test_long_form_general_knowledge_prompt_uses_requested_length(tmp_path):
    class CapturingIntelligence:
        def __init__(self):
            self.prompts = []
            self.systems = []
            self.output_budgets = []
            self.responses = ["initial " * 1100, "additional " * 300]

        def infer(self, prompt, task, system=None, max_output_tokens=4096, **_kwargs):
            self.prompts.append(prompt)
            self.systems.append(system or "")
            self.output_budgets.append(max_output_tokens)
            return InferenceResult(
                text=self.responses.pop(0),
                model="test-model", task=task, confidence=0.9,
                latency_ms=1, estimated_cost=0,
            )

        def infer_stream(self, prompt, task, system=None, on_token=None, **kwargs):
            result = self.infer(prompt, task, system, **kwargs)
            if on_token is not None:
                on_token(result.text)
            return result

    class GeneralKnowledgeReviewer:
        def verify_general_knowledge(self, question, answer):
            return {
                "verification_passed": True,
                "verification_result": "verified",
                "risk_level": "low",
                "source": "general_knowledge_review",
                "confidence": 0.9,
            }

    class Classifier:
        def classify(self, intent, message):
            return TaskCategory.GENERAL_CONVERSATION

    intelligence = CapturingIntelligence()
    agent, database = build_agent(
        tmp_path,
        intelligence=intelligence,
        task_classifier=Classifier(),
        verification_agent=GeneralKnowledgeReviewer(),
    )
    try:
        response = agent.handle(
            "user-1",
            "Write a detailed 1500-word essay about local-first software design.",
            on_token=lambda _token: None,
        )

        assert response.data["max_output_tokens"] == 2956
        assert len(response.message.split()) == 1400
        assert "aiming for approximately 1500 words" in intelligence.prompts[0]
        assert "Do not replace a long-form writing request" in intelligence.prompts[0]
        assert "one short sentence of 20 words or fewer" not in intelligence.prompts[0]
        assert "short responses" not in intelligence.systems[0]
        assert "Add approximately 400 words" in intelligence.prompts[1]
        assert intelligence.output_budgets[1] < intelligence.output_budgets[0]
    finally:
        database.close()


@pytest.mark.parametrize(
    ("question", "expected_sources"),
    [
        ("What calls VerificationService?", ("knowledge_graph", "repository")),
        ("What is my goal?", ("mission",)),
        ("What happened in AI today?", ("world_awareness",)),
    ],
)
def test_specialized_questions_only_query_their_classified_sources(
    tmp_path, question, expected_sources,
):
    class Retrieval:
        def __init__(self):
            self.sources = None

        def retrieve(self, user_id, query, project_id, *, sources):
            self.sources = sources
            return EvidenceRetrievalResult([], {"sequence": list(sources)})

    retrieval = Retrieval()
    agent, database = build_agent(tmp_path, evidence_retrieval=retrieval)
    try:
        agent.handle("user-1", question)
        assert retrieval.sources == expected_sources
    finally:
        database.close()


def test_read_tool_requires_explicit_input(tmp_path):
    agent, database = build_agent(tmp_path)
    try:
        response = agent.handle("user-1", "git status")
        assert response.status == "AWAITING_INPUT"
        result = agent.handle(
            "user-1", "git status",
            tool_input={"tool_name": "git.status", "path": str(tmp_path)},
        )
        assert result.status == "COMPLETED"
    finally:
        database.close()


def test_empty_request_is_rejected(tmp_path):
    agent, database = build_agent(tmp_path)
    try:
        with pytest.raises(IntegrationRequestError):
            agent.handle("user-1", " ")
    finally:
        database.close()


def test_continue_previous_work_uses_runtime_id(tmp_path):
    agent, database = build_agent(tmp_path)
    try:
        response = agent.handle(
            "user-1", "continue previous work", runtime_id="runtime-1",
        )
        assert response.intent == Intent.CONTINUE_WORK
        assert response.status == "COMPLETED"
    finally:
        database.close()


def test_requested_long_answer_receives_a_larger_output_budget():
    assert response_token_budget("Write a detailed 1500-word essay") == 2956
    assert response_token_budget("Explain this briefly") == 2048
    assert response_token_budget("Give me a comprehensive overview") == 4096


def test_personal_question_prompt_includes_persisted_conversation_history():
    from app.intelligence.question_classification import QuestionClassifier

    pipeline = RequestPipeline.__new__(RequestPipeline)
    pipeline._identity = None
    pipeline._question_classifier = QuestionClassifier()
    request = SimpleNamespace(message="What is my name?")
    context = SimpleNamespace(memories=[], project=None)

    prompt = pipeline._build_question_prompt_with_history(
        request, context, "user: My name is John",
    )

    assert "earlier user statements" in prompt
    assert "user: My name is John" in prompt


def test_identity_registry_is_only_added_to_identity_questions():
    from app.intelligence.question_classification import QuestionClassifier

    class Identity:
        def prompt_context(self):
            return "Verified OMNIS mission: build local-first intelligence."

    pipeline = RequestPipeline.__new__(RequestPipeline)
    pipeline._identity = Identity()
    pipeline._question_classifier = QuestionClassifier()
    context = SimpleNamespace(memories=[], project=None)

    general_prompt = pipeline._build_question_prompt_with_history(
        SimpleNamespace(message="Write an essay about local-first software"),
        context, "",
    )
    identity_prompt = pipeline._build_question_prompt_with_history(
        SimpleNamespace(message="What is OMNIS?"), context, "",
    )

    assert "Verified OMNIS mission" not in general_prompt
    assert "Verified OMNIS mission" in identity_prompt
