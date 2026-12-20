import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.actions.dispatcher import ActionDispatcher
from app.actions.events import EventBus
from app.actions.router import IntentRouter
from app.agents.repositories import SQLiteAgentTelemetryRepository
from app.agents.services import AgentOrchestrator
from app.api.routes import router
from app.api.system import router as system_router
from app.approvals.expiry import ApprovalExpiryService
from app.coding.generation import CodeGenerationService
from app.coding.repositories import SQLiteCodingRepository
from app.coding.services import CodingAgent
from app.coding.verified import VerifiedCodingWorkflow
from app.cognition import CognitiveArchitecture
from app.cognition.autonomous_engine import AutonomousExecutionEngine
from app.cognition.conversation_brain import ConversationBrain
from app.cognition.notifications import OmnisNotificationService
from app.cognition.proactive import PersonalProfileService, ProactiveNudgeService
from app.cognition.proactive_partner import ProactiveIntelligenceEngine
from app.cognition.unified_orchestrator import LiveContextInspector, UnifiedWorkspaceOrchestrator
from app.config import Settings, get_settings
from app.consciousness import ConsciousnessService
from app.context_engine import ContextEngine
from app.domain.services import AuthorizationService, TaskService
from app.evolution import EvolutionService
from app.execution.repositories import SQLiteExecutionRepository
from app.execution.services import (
    ExecutionAuditService,
    ExecutionCoordinator,
    ExecutionEngine,
    PlanRunner,
    RecoveryEngine,
    StepRunnerService,
)
from app.experience.models import StreamingResponseSystem
from app.experience.services import (
    AgentExperienceService,
    ContextWindowManager,
    ConversationManager,
    InteractiveApprovalConsole,
    OmnisCLI,
    RuntimeSessionController,
)
from app.identity import IdentityService
from app.infrastructure.log_redaction import install_log_redaction
from app.infrastructure.logging_config import configure_logging
from app.infrastructure.memory import EmbeddingVectorStore, InMemoryVectorStore
from app.infrastructure.ollama import OllamaModelProvider
from app.infrastructure.sqlite import SQLiteDatabase
from app.initiative_service import InitiativeService
from app.integration.repositories import SQLiteRequestRepository
from app.integration.services import (
    AgentCoordinator,
    ContextAssembler,
    HeuristicIntentClassifier,
    OmnisAgent,
    RequestPipeline,
    ResponseGenerator,
    ToolSelector,
)
from app.integrations.google_suite import (
    GoogleWorkspaceIntelligenceService,
    register_google_mcp_server,
)
from app.intelligence.cascade import CascadePolicy
from app.intelligence.evidence_retrieval import EvidenceRetrievalService
from app.intelligence.hybrid import HybridOnlineService
from app.intelligence.models import ModelDefinition, TaskCategory
from app.intelligence.repositories import SQLitePerformanceRepository
from app.intelligence.services import (
    ContextOptimizer,
    InferenceManager,
    ModelHealthService,
    RoutingPolicyService,
    StaticModelRegistry,
    TaskClassifier,
)
from app.intelligence.strategic import StrategicIntelligenceService
from app.intelligence.telemetry import IntelligenceTelemetryService
from app.jobs import DurableJobService
from app.knowledge_graph import KnowledgeGraphService
from app.memory.repositories import SQLiteMemoryRepository
from app.memory.service import MemoryService
from app.missions import MissionService
from app.mutations.repositories import SQLiteChangeSetRepository
from app.mutations.service import FileMutationService
from app.onboarding import OllamaModelInstaller, OnboardingService
from app.orchestration import MultiAgentOrchestrationService
from app.planning.repositories import SQLitePlanRepository
from app.planning.service import PlanExecutionService, PlanningService
from app.plugins import build_core_plugin_registry
from app.projects.analyzer import FilesystemProjectAnalyzer
from app.projects.repositories import SQLiteProjectRepository
from app.projects.service import ProjectService
from app.projects.watcher import BackgroundProjectWatcher
from app.repair import SelfRepairEngine
from app.runtime.live_app_runner import LiveAppRunner
from app.runtime.repositories import SQLiteRuntimeRepository
from app.runtime.services import (
    AgentLoop,
    AutoRepairEngine,
    ContextManager,
    ExecutionSupervisor,
    GoalManager,
    OmnisRuntime,
    RuntimeAuditService,
    VerificationEngine,
)
from app.terminal.repositories import SQLiteTerminalExecutionRepository
from app.terminal.service import TerminalExecutionService
from app.tools.contracts import ToolContract
from app.tools.mcp import MCPBridgeService, register_default_automation_server
from app.tools.read_only import (
    file_discovery,
    file_read,
    file_search,
    folder_discovery,
    git_status,
    project_discovery,
    repository_structure,
    system_diagnostics,
)
from app.tools.registry import ToolRegistry
from app.tools.service import ToolExecutionService
from app.verification import VerificationAgent
from app.workflow_readiness_service import WorkflowReadinessService
from app.world_awareness import WorldAwarenessService

logger = logging.getLogger("omnis.startup")
install_log_redaction()


def build_model_registry(settings: Settings) -> StaticModelRegistry:
    return StaticModelRegistry([
        ModelDefinition(
            settings.default_summary_model,
            (TaskCategory.MEMORY_CLASSIFICATION, TaskCategory.EXECUTION_SUMMARY),
            capabilities=("summaries", "memory classification"),
        ),
        ModelDefinition(
            settings.default_coding_model,
            (TaskCategory.CODING, TaskCategory.TOOL_GENERATION),
            capabilities=("coding", "tool generation"),
        ),
        ModelDefinition(
            settings.legacy_coding_model,
            (),
            capabilities=("legacy coding", "code completion", "fallback coding"),
        ),
        ModelDefinition(
            settings.default_general_model,
            (TaskCategory.GENERAL_CONVERSATION,),
            capabilities=("general conversation",),
        ),
        ModelDefinition(
            settings.default_reasoning_model,
            (TaskCategory.PLANNING, TaskCategory.CONSCIOUSNESS_SUMMARY),
            capabilities=("mission reasoning", "planning", "consciousness summaries"),
        ),
        ModelDefinition(
            settings.default_coding_model_large,
            (TaskCategory.REPOSITORY_ANALYSIS, TaskCategory.ARCHITECTURE,
             TaskCategory.CODE_REFACTORING),
            capabilities=("repository analysis", "architecture reasoning", "large code refactoring"),
        ),
        ModelDefinition(
            settings.default_verification_model,
            (TaskCategory.VERIFICATION, TaskCategory.REFLECTION,
             TaskCategory.IMPACT_ANALYSIS, TaskCategory.REPAIR_REASONING),
            capabilities=("verification", "reflection", "impact analysis", "repair reasoning"),
        ),
        ModelDefinition(
            settings.embedding_model,
            (TaskCategory.EMBEDDINGS, TaskCategory.RETRIEVAL,
             TaskCategory.KNOWLEDGE_GRAPH_SEARCH),
            capabilities=("embeddings", "memory", "retrieval", "knowledge graph search"),
        ),
    ])


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    database = SQLiteDatabase(settings.database_path)
    database.initialize()
    database.recover_interrupted_work()
    app.state.database = database
    app.state.identity_service = IdentityService(database)
    app.state.strategic_intelligence = StrategicIntelligenceService(database)
    app.state.mission_service = MissionService(database, app.state.identity_service)
    app.state.knowledge_graph = KnowledgeGraphService(database, app.state.identity_service)
    app.state.cognitive_architecture = CognitiveArchitecture(
        app.state.mission_service,
        {
            "awareness": settings.default_reasoning_model,
            "intelligence": settings.default_verification_model,
            "coding": settings.default_coding_model_large,
        },
    )
    app.state.consciousness_service = ConsciousnessService(
        database, app.state.identity_service, app.state.strategic_intelligence,
    )
    app.state.evolution_service = EvolutionService(database)
    app.state.intelligence_telemetry = IntelligenceTelemetryService(database)
    app.state.jobs = DurableJobService(database)
    app.state.api_token = settings.api_token
    model_provider = OllamaModelProvider(
        settings.ollama_base_url, settings.ollama_timeout_seconds,
    )
    if settings.memory_vector_backend == "semantic":
        vector_store = EmbeddingVectorStore(model_provider, settings.embedding_model)
    elif settings.memory_vector_backend == "in_memory":
        vector_store = InMemoryVectorStore()
    else:
        raise ValueError(f"unsupported memory vector backend: {settings.memory_vector_backend}")
    app.state.memory_service = MemoryService(SQLiteMemoryRepository(database), vector_store)
    app.state.personal_profile = PersonalProfileService(app.state.memory_service)
    app.state.onboarding_service = OnboardingService(
        database=database,
        installer=OllamaModelInstaller(database, settings.ollama_base_url),
        personal_profile=app.state.personal_profile,
        memory_service=app.state.memory_service,
        embedding_model=settings.embedding_model,
    )
    app.state.proactive_nudges = ProactiveNudgeService(database, app.state.mission_service)
    app.state.hybrid_online = HybridOnlineService()
    app.state.project_service = ProjectService(
        SQLiteProjectRepository(database), FilesystemProjectAnalyzer(),
        app.state.memory_service, background_indexing=False, jobs=app.state.jobs,
    )
    app.state.project_service.register_job_handler()
    app.state.workflow_readiness = WorkflowReadinessService(
        app.state.project_service, app.state.mission_service, settings.projects_root,
    )
    app.state.event_bus = EventBus()
    app.state.project_watcher = BackgroundProjectWatcher(
        database=database,
        project_service=app.state.project_service,
        jobs=app.state.jobs,
        event_bus=app.state.event_bus,
    )
    app.state.project_watcher.start()
    app.state.approval_expiry = ApprovalExpiryService(
        database, app.state.event_bus, settings.approval_timeout_seconds,
    )
    app.state.approval_expiry.start()
    app.state.action_router = IntentRouter()
    app.state.mutation_service = FileMutationService(
        SQLiteChangeSetRepository(database), app.state.project_service,
        AuthorizationService(), database,
    )
    app.state.terminal_service = TerminalExecutionService(
        SQLiteTerminalExecutionRepository(database), app.state.project_service,
        AuthorizationService(), database,
    )
    app.state.repair_engine = SelfRepairEngine(
        database, app.state.terminal_service, app.state.memory_service,
    )
    app.state.action_dispatcher = ActionDispatcher(
        app.state.project_service, app.state.memory_service,
        TaskService(database), app.state.terminal_service, app.state.event_bus,
        settings.projects_root, AuthorizationService(),
    )
    app.state.planning_service = PlanningService(
        SQLitePlanRepository(database), app.state.project_service, AuthorizationService(),
    )
    app.state.plan_execution_service = PlanExecutionService(
        app.state.planning_service, app.state.terminal_service, app.state.mutation_service,
    )
    execution_repository = SQLiteExecutionRepository(database)
    execution_audit = ExecutionAuditService(execution_repository)
    execution_runner = StepRunnerService(app.state.plan_execution_service)
    execution_recovery = RecoveryEngine(
        execution_repository, app.state.planning_service, execution_audit,
    )
    execution_engine = ExecutionEngine(
            execution_repository, app.state.planning_service, execution_runner,
            execution_audit, execution_recovery, app.state.project_service,
    )
    app.state.plan_runner = PlanRunner(execution_engine)
    app.state.execution_coordinator = ExecutionCoordinator(
        execution_engine, execution_repository,
    )
    app.state.coding_agent = CodingAgent(
        SQLiteCodingRepository(database), app.state.project_service,
        app.state.planning_service, app.state.mutation_service,
        app.state.terminal_service, app.state.memory_service, AuthorizationService(),
    )
    app.state.verified_coding = VerifiedCodingWorkflow(
        app.state.coding_agent, app.state.repair_engine,
    )
    model_registry = build_model_registry(settings)
    app.state.model_registry = model_registry
    app.state.model_provider = model_provider
    app.state.model_health = ModelHealthService(model_provider, model_registry)
    try:
        app.state.model_startup_validation = await asyncio.wait_for(
            app.state.model_health.check_async(),
            timeout=min(settings.ollama_timeout_seconds, 5.0),
        )
    except (TimeoutError, OSError, RuntimeError, ConnectionError):
        app.state.model_startup_validation = []
        model_registry.set_availability(set())
        logger.warning(
            "Ollama startup validation timed out or was unavailable; continuing without model preflight.",
        )
    if app.state.model_startup_validation == []:
        model_registry.set_availability(set())
    unavailable_models = [
        item.model for item in app.state.model_startup_validation if not item.available
    ]
    if unavailable_models:
        logger.warning("Ollama models unavailable at startup: %s", ", ".join(unavailable_models))
    app.state.intelligence = InferenceManager(
        model_provider, model_registry, RoutingPolicyService(model_registry),
        SQLitePerformanceRepository(database), ContextOptimizer(),
        cascade=(
            CascadePolicy(settings.default_coding_model_large)
            if settings.cascade_enabled else None
        ),
    )
    app.state.verification_agent = VerificationAgent(
        app.state.intelligence,
        general_knowledge_model=settings.default_coding_model,
    )
    app.state.world_awareness = WorldAwarenessService(
        database, app.state.verification_agent, app.state.identity_service,
        app.state.strategic_intelligence,
    )
    app.state.multi_agent_orchestration = MultiAgentOrchestrationService(
        app.state.intelligence, database,
    )
    app.state.agent_orchestrator = AgentOrchestrator(
        app.state.intelligence, SQLiteAgentTelemetryRepository(database),
    )
    app.state.agent_orchestrator.set_cognitive_architecture(
        app.state.cognitive_architecture,
    )
    app.state.agent_orchestrator.set_verification_agent(
        app.state.verification_agent,
    )
    runtime_repository = SQLiteRuntimeRepository(database)
    runtime_audit = RuntimeAuditService(runtime_repository)
    runtime_context = ContextManager(
        app.state.project_service, app.state.memory_service,
    )
    runtime_goals = GoalManager(
        runtime_repository, app.state.project_service, app.state.coding_agent,
        runtime_context, AuthorizationService(), runtime_audit,
    )
    runtime_goals.set_generator(CodeGenerationService(app.state.intelligence))
    runtime_verification = VerificationEngine(app.state.coding_agent)
    runtime_repair = AutoRepairEngine(runtime_repository, app.state.coding_agent)
    runtime_supervisor = ExecutionSupervisor(
        runtime_repository, app.state.coding_agent,
        runtime_verification, runtime_repair, app.state.intelligence,
        app.state.agent_orchestrator,
    )
    app.state.omnis_runtime = OmnisRuntime(
        runtime_repository, runtime_goals, runtime_supervisor,
        runtime_context, app.state.memory_service, runtime_repository, runtime_audit,
    )
    app.state.agent_loop = AgentLoop(app.state.omnis_runtime)
    registry = ToolRegistry()
    contracts = [
        ("file.discovery", "Discover files matching a pattern without modifying the filesystem.",
         {"type": "object", "properties": {"path": {"type": "string"}, "pattern": {"type": "string"}, "recursive": {"type": "boolean"}}},
         {"type": "object", "properties": {"root": {"type": "string"}, "files": {"type": "array"}, "truncated": {"type": "boolean"}}}, file_discovery),
        ("file.read", "Read a UTF-8 text file with a bounded byte limit.",
         {"type": "object", "required": ["path"], "properties": {"path": {"type": "string"}, "max_bytes": {"type": "integer"}}},
         {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}, "bytes": {"type": "integer"}, "truncated": {"type": "boolean"}}}, file_read),
        ("folder.discovery", "Discover immediate child folders without modifying the filesystem.",
         {"type": "object", "properties": {"path": {"type": "string"}}},
         {"type": "object", "properties": {"root": {"type": "string"}, "folders": {"type": "array"}}}, folder_discovery),
        ("project.discovery", "Detect project markers and repository presence.",
         {"type": "object", "properties": {"path": {"type": "string"}}},
         {"type": "object", "properties": {"path": {"type": "string"}, "repository_root": {"type": "string"}, "name": {"type": "string"}, "languages": {"type": "array"}, "frameworks": {"type": "array"}, "package_managers": {"type": "array"}, "is_git_repository": {"type": "boolean"}}}, project_discovery),
        ("git.status", "Read Git branch and working-tree status.",
         {"type": "object", "properties": {"path": {"type": "string"}}},
         {"type": "object", "properties": {"path": {"type": "string"}, "status": {"type": "array"}, "clean": {"type": "boolean"}}}, git_status),
        ("repository.structure", "Read a bounded repository directory structure.",
         {"type": "object", "properties": {"path": {"type": "string"}, "max_depth": {"type": "integer"}}},
         {"type": "object", "properties": {"root": {"type": "string"}, "max_depth": {"type": "integer"}, "entries": {"type": "array"}, "truncated": {"type": "boolean"}}}, repository_structure),
        ("file.search", "Search UTF-8 text files under an allowed root for a substring query.",
         {"type": "object", "required": ["query"], "properties": {"path": {"type": "string"}, "query": {"type": "string"}, "pattern": {"type": "string"}, "max_matches": {"type": "integer"}}},
         {"type": "object", "properties": {"root": {"type": "string"}, "query": {"type": "string"}, "matches": {"type": "array"}, "truncated": {"type": "boolean"}}}, file_search),
        ("system.diagnostics", "Read local hardware profile and recommended model tier.",
         {"type": "object", "properties": {}},
         {"type": "object", "properties": {"hardware": {"type": "object"}, "recommended_tier": {"type": "string"}}}, system_diagnostics),
    ]
    for name, description, input_schema, output_schema, handler in contracts:
        registry.register(ToolContract(name, description, input_schema, output_schema), handler)
    roots = [Path(root.strip()) for root in settings.tool_allowed_roots.split(";") if root.strip()]
    app.state.tool_registry = registry
    app.state.mcp_bridge = MCPBridgeService(registry)
    register_default_automation_server(app.state.mcp_bridge)
    app.state.google_suite = GoogleWorkspaceIntelligenceService(
        database=database,
        memory_service=app.state.memory_service,
        task_service=TaskService(database),
        event_bus=app.state.event_bus,
    )
    register_google_mcp_server(app.state.mcp_bridge, app.state.google_suite)
    app.state.google_suite.start()
    app.state.tool_service = ToolExecutionService(registry, AuthorizationService(), database, roots)
    app.state.mutation_registry = ToolRegistry(read_only_only=False)
    mutation_contracts = [
        ("file.create", "Preview and approve creation of a project file."),
        ("folder.create", "Preview and approve creation of a project folder."),
        ("file.edit", "Preview and approve replacement of a project file."),
        ("file.append", "Preview and approve appending to a project file."),
        ("file.replace_text", "Preview and approve replacing text in a project file."),
        ("file.update_structured", "Preview and approve updating a JSON project file."),
    ]
    for name, description in mutation_contracts:
        app.state.mutation_registry.register(
            ToolContract(
                name, description,
                {"type": "object"},
                {"type": "object", "properties": {"changeset_id": {"type": "string"}}},
                risk_classification="write_project_file",
            ),
            lambda _: {"requires": "dedicated mutation API"},
        )
    app.state.context_engine = ContextEngine(
        database, app.state.memory_service, app.state.project_service,
    )
    integration_context = ContextAssembler(
        app.state.memory_service, app.state.project_service,
        app.state.context_engine,
    )
    app.state.evidence_retrieval = EvidenceRetrievalService(
        database, app.state.memory_service, app.state.knowledge_graph,
        app.state.mission_service, app.state.project_service,
        app.state.world_awareness,
    )
    integration_pipeline = RequestPipeline(
        HeuristicIntentClassifier(), integration_context, ToolSelector(),
        app.state.tool_service, app.state.project_service,
        app.state.planning_service, app.state.omnis_runtime,
        app.state.memory_service,
        model_provider,
        settings.default_general_model,
        app.state.intelligence,
        TaskClassifier(),
        app.state.agent_orchestrator,
        app.state.action_router,
        app.state.action_dispatcher,
        app.state.verification_agent,
        identity=app.state.identity_service,
        workflow_readiness=app.state.workflow_readiness,
        evidence_retrieval=app.state.evidence_retrieval,
        initiative=InitiativeService(),
        general_knowledge_model=settings.default_coding_model,
    )
    app.state.unified_orchestrator = UnifiedWorkspaceOrchestrator(
        projects=app.state.project_service,
        missions=app.state.mission_service,
        memory=app.state.memory_service,
        tasks=TaskService(database),
        planning=app.state.planning_service,
        database=database,
        projects_root=settings.projects_root,
        personal_profile=app.state.personal_profile,
    )
    app.state.live_context_inspector = LiveContextInspector(
        projects=app.state.project_service,
        missions=app.state.mission_service,
        memory=app.state.memory_service,
        tasks=TaskService(database),
        database=database,
        personal_profile=app.state.personal_profile,
    )
    app.state.proactive_partner = ProactiveIntelligenceEngine(
        database=database,
        projects=app.state.project_service,
        missions=app.state.mission_service,
        tasks=TaskService(database),
        memory=app.state.memory_service,
        personal_profile=app.state.personal_profile,
        google_suite=app.state.google_suite,
    )
    app.state.conversation_brain = ConversationBrain(
        database=database,
        projects=app.state.project_service,
        missions=app.state.mission_service,
        tasks=TaskService(database),
        memory=app.state.memory_service,
        personal_profile=app.state.personal_profile,
        proactive_partner=app.state.proactive_partner,
        google_suite=app.state.google_suite,
        project_watcher=app.state.project_watcher,
        mcp_bridge=app.state.mcp_bridge,
        tool_registry=app.state.tool_registry,
        world_awareness=app.state.world_awareness,
        event_bus=app.state.event_bus,
    )
    app.state.notification_service = OmnisNotificationService(
        database=database,
        event_bus=app.state.event_bus,
        projects=app.state.project_service,
        missions=app.state.mission_service,
        tasks=TaskService(database),
        memory=app.state.memory_service,
        watcher=app.state.project_watcher,
        model_registry=model_registry,
    )
    app.state.plugin_registry = build_core_plugin_registry(
        database=database,
        projects_root=settings.projects_root,
        mcp_bridge=app.state.mcp_bridge,
        notifications=app.state.notification_service,
        google_suite=app.state.google_suite,
        event_bus=app.state.event_bus,
    )
    app.state.conversation_brain._plugins = app.state.plugin_registry
    app.state.live_app_runner = LiveAppRunner(event_bus=app.state.event_bus)
    app.state.autonomous_engine = AutonomousExecutionEngine(
        database=database,
        projects=app.state.project_service,
        missions=app.state.mission_service,
        tasks=TaskService(database),
        memory=app.state.memory_service,
        planning=app.state.planning_service,
        notifications=app.state.notification_service,
        projects_root=settings.projects_root,
        model_registry=model_registry,
        plugin_registry=app.state.plugin_registry,
        event_bus=app.state.event_bus,
        repair_engine=app.state.repair_engine,
        consciousness_service=app.state.consciousness_service,
        knowledge_graph=app.state.knowledge_graph,
        live_app_runner=app.state.live_app_runner,
    )
    from app.analytics.analytic_intelligence import AnalyticIntelligenceService
    from app.cognition.brain_router import BrainIntentRouter
    from app.intelligence.deep_repo import DeepRepoManager
    from app.intelligence.user_profile import UserIntelligenceService
    from app.runtime.notification_alerts import NotificationAlertManager
    from app.runtime.omniroute_engine import OmniRouteEngine
    from app.runtime.stabilizer import IntelligenceStabilizer
    from app.runtime.voice_engine import SignatureVoiceEngine
    from app.security.firewall import OmnisSecurityFirewall

    app.state.security_firewall = OmnisSecurityFirewall(
        audit_log_path=Path(settings.database_path).parent / "security_audit.jsonl",
    )
    app.state.brain_router = BrainIntentRouter(
        identity_service=app.state.identity_service,
    )
    app.state.deep_repo_manager = DeepRepoManager(
        storage_dir=Path(settings.database_path).parent,
    )
    app.state.user_intelligence = UserIntelligenceService(
        storage_path=Path(settings.database_path).parent / "user_intelligence.json",
        project_service=app.state.project_service,
    )
    app.state.notification_alerts = NotificationAlertManager(
        storage_path=Path(settings.database_path).parent / "notification_prefs.json",
        event_bus=app.state.event_bus,
    )
    app.state.omniroute_engine = OmniRouteEngine(
        storage_path=Path(settings.database_path).parent / "omniroute_state.json",
        event_bus=app.state.event_bus,
    )
    app.state.intelligence.set_omniroute_engine(app.state.omniroute_engine)
    app.state.autonomous_engine.set_omniroute_engine(app.state.omniroute_engine)
    app.state.autonomous_engine.set_hybrid_online(app.state.hybrid_online)
    app.state.voice_engine = SignatureVoiceEngine(
        storage_path=Path(settings.database_path).parent / "voice_prefs.json",
    )
    app.state.stabilizer = IntelligenceStabilizer(
        autonomous_engine=app.state.autonomous_engine,
        project_service=app.state.project_service,
        memory_service=app.state.memory_service,
        live_app_runner=app.state.live_app_runner,
        event_bus=app.state.event_bus,
    )
    app.state.analytic_intelligence = AnalyticIntelligenceService(
        storage_path=Path(settings.database_path).parent / "install_meta.json",
        project_service=app.state.project_service,
        memory_service=app.state.memory_service,
        autonomous_engine=app.state.autonomous_engine,
        google_suite=app.state.google_suite,
        omniroute_engine=app.state.omniroute_engine,
        stabilizer=app.state.stabilizer,
        database=database,
    )
    integration_pipeline._brain_router = app.state.brain_router
    integration_pipeline._unified_orchestrator = app.state.unified_orchestrator
    integration_pipeline._proactive_partner = app.state.proactive_partner
    integration_pipeline._google_suite = app.state.google_suite
    integration_pipeline._conversation_brain = app.state.conversation_brain
    integration_pipeline._autonomous_engine = app.state.autonomous_engine
    app.state.omnis_agent = OmnisAgent(
        AgentCoordinator(
            SQLiteRequestRepository(database), integration_pipeline,
            ResponseGenerator(), app.state.action_router, app.state.memory_service,
            database,
        ),
        AuthorizationService(),
    )
    app.state.experience = AgentExperienceService(
        app.state.omnis_agent,
        ConversationManager(database, app.state.memory_service),
        ContextWindowManager(),
        StreamingResponseSystem(),
    )
    app.state.experience_approvals = InteractiveApprovalConsole(
        RuntimeSessionController(app.state.omnis_runtime, app.state.agent_loop),
        app.state.coding_agent, app.state.planning_service,
    )
    app.state.omnis_cli = OmnisCLI(
        app.state.experience, app.state.experience_approvals,
    )
    yield
    app.state.omniroute_engine.stop_omniroute(refresh_status=False)
    app.state.live_app_runner.close()
    app.state.google_suite.close()
    app.state.project_watcher.close()
    app.state.approval_expiry.close()
    app.state.project_service.close()
    app.state.jobs.close()
    database.close()


class APITokenASGIMiddleware:
    """Pure, zero-buffering ASGI authentication middleware.

    Avoids Starlette BaseHTTPMiddleware (@app.middleware('http')) which wraps SSE (/events/stream)
    and NDJSON (/experience/stream) inside anyio memory streams that raise anyio.WouldBlock /
    asyncio.CancelledError on client disconnect, while using constant-time hmac.compare_digest.
    """

    _PUBLIC_PATHS = frozenset({"/health", "/system/google/oauth/callback"})

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            settings = get_settings()
            path = scope.get("path", "")
            if settings.require_authentication and path not in self._PUBLIC_PATHS:
                import hmac

                headers = dict(scope.get("headers") or [])
                supplied_bytes = headers.get(b"x-omnis-token", b"")
                expected_bytes = (settings.api_token or "").encode("utf-8")
                if not expected_bytes or not hmac.compare_digest(supplied_bytes, expected_bytes):
                    response = JSONResponse({"detail": "authentication required"}, status_code=401)
                    await response(scope, receive, send)
                    return
        await self.app(scope, receive, send)


def _authentication_middleware(app: FastAPI) -> None:
    from app.security.firewall import LocalhostOriginFirewallASGIMiddleware

    app.add_middleware(LocalhostOriginFirewallASGIMiddleware)
    app.add_middleware(APITokenASGIMiddleware)


app = FastAPI(title="OMNIS", version="2.0.0", lifespan=lifespan)
_cors_origins = [
    origin.strip()
    for origin in get_settings().cors_allowed_origins.split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-OMNIS-Token"],
)
_authentication_middleware(app)
app.include_router(router)
app.include_router(system_router)


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)
