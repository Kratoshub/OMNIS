from datetime import UTC, datetime
from uuid import uuid4

import httpx

from app.coding.generation import CodeGenerationService, GeneratedProject
from app.coding.models import CodingSessionState
from app.coding.services import CodingAgent
from app.domain.services import AuthorizationService
from app.intelligence.models import TaskCategory
from app.projects.service import ProjectService
from app.runtime.models import RuntimeEvent, RuntimeSession, RuntimeState
from app.runtime.ports import RuntimeRepository


class RuntimeNotFoundError(LookupError):
    pass


class RuntimeStateError(ValueError):
    pass


class RuntimeAuditService:
    def __init__(self, repository: RuntimeRepository):
        self._repository = repository

    def record(self, session: RuntimeSession, event_type: str, details: dict) -> RuntimeEvent:
        event = RuntimeEvent(
            id=str(uuid4()), runtime_id=session.id, user_id=session.user_id,
            event_type=event_type, details=details,
            created_at=datetime.now(UTC),
        )
        return self._repository.add_event(event)


class ContextManager:
    def __init__(self, projects: ProjectService, memory):
        self._projects = projects
        self._memory = memory

    def build(self, project_id: str, user_id: str, goal: str) -> dict:
        analysis = self._projects.analyze(project_id, user_id)
        memories = self._projects.context(project_id, user_id, goal, limit=10)
        return {
            "summary": analysis.summary(),
            "languages": analysis.languages,
            "frameworks": analysis.frameworks,
            "package_managers": analysis.package_managers,
            "entry_points": analysis.entry_points,
            "configuration_files": analysis.configuration_files,
            "memory_ids": [memory.id for memory in memories],
        }


class SessionManager:
    def __init__(self, repository: RuntimeRepository):
        self._repository = repository

    def get(self, runtime_id: str, user_id: str) -> RuntimeSession:
        session = self._repository.get(runtime_id, user_id)
        if session is None:
            raise RuntimeNotFoundError(runtime_id)
        return session

    def transition(self, session: RuntimeSession, state: RuntimeState, **kwargs):
        return self._repository.update(session.id, session.user_id, state, **kwargs)


class GoalManager:
    def __init__(self, repository: RuntimeRepository, projects: ProjectService,
                 coding: CodingAgent, context: ContextManager,
                 authorization: AuthorizationService, audit: RuntimeAuditService):
        self._repository = repository
        self._projects = projects
        self._coding = coding
        self._context = context
        self._authorization = authorization
        self._audit = audit
        self._generator: CodeGenerationService | None = None

    def set_generator(self, generator: CodeGenerationService) -> None:
        self._generator = generator

    def create(self, project_id: str, user_id: str, goal: str,
               max_repair_attempts: int = 1) -> RuntimeSession:
        self._authorize(user_id)
        if not goal.strip():
            raise RuntimeStateError("goal must not be empty")
        if not 0 <= max_repair_attempts <= 3:
            raise RuntimeStateError("max_repair_attempts must be between 0 and 3")
        self._projects.get(project_id, user_id)
        now = datetime.now(UTC)
        session = RuntimeSession(
            id=str(uuid4()), project_id=project_id, user_id=user_id, goal=goal.strip(),
            state=RuntimeState.CREATED, coding_session_id=None, context=None,
            summary=None, failure_reason=None, repair_attempts=0,
            max_repair_attempts=max_repair_attempts, created_at=now, updated_at=now,
        )
        return self._repository.create(session)

    def prepare(self, runtime_id: str, user_id: str) -> RuntimeSession:
        session = self._get(runtime_id, user_id)
        if session.state != RuntimeState.CREATED:
            raise RuntimeStateError("only new runtime sessions can be prepared")
        context = self._context.build(session.project_id, user_id, session.goal)
        generated: GeneratedProject | None = None
        if self._generator and self._generator.is_build_request(session.goal):
            generated = self._generator.generate(session.goal, context)
        coding = self._coding.create(session.project_id, user_id, session.goal)
        self._coding.analyze(coding.id, user_id)
        self._coding.plan(coding.id, user_id)
        self._coding.submit(coding.id, user_id)
        if generated is not None:
            for item in generated.files:
                self._coding.propose_prepared_file_change(
                    coding.id, user_id, item["path"], item["content"],
                )
            test_command = ["python", generated.test_path]
            self._coding.propose_prepared_verification(
                coding.id, user_id, test_command,
            )
            context["generated_artifacts"] = {
                "files": [item["path"] for item in generated.files],
                "test_path": generated.test_path,
                "test_command": test_command,
                "model": generated.model,
                "approval_required": True,
            }
        result = self._repository.update(
            runtime_id, user_id, RuntimeState.AWAITING_APPROVAL,
            coding_session_id=coding.id, context=context,
        )
        self._audit.record(result, "RUNTIME_PREPARED", {"coding_session_id": coding.id})
        return result

    def approve(self, runtime_id: str, user_id: str) -> RuntimeSession:
        session = self._get(runtime_id, user_id)
        if session.state != RuntimeState.AWAITING_APPROVAL or not session.coding_session_id:
            raise RuntimeStateError("runtime session is not awaiting approval")
        self._coding.approve(session.coding_session_id, user_id)
        result = self._repository.update(runtime_id, user_id, RuntimeState.RUNNING)
        self._audit.record(result, "RUNTIME_APPROVED", {})
        return result

    def _get(self, runtime_id, user_id):
        session = self._repository.get(runtime_id, user_id)
        if session is None:
            raise RuntimeNotFoundError(runtime_id)
        return session

    def _authorize(self, user_id):
        decision = self._authorization.authorize("project.write", user_id)
        if not decision.allowed:
            raise PermissionError(decision.reason)


class VerificationEngine:
    def __init__(self, coding: CodingAgent):
        self._coding = coding

    def verify(self, session: RuntimeSession) -> dict:
        if not session.coding_session_id:
            return {"passed": False, "reason": "coding session is missing"}
        actions = self._coding.actions(session.coding_session_id, session.user_id)
        failed = [action.id for action in actions if action.state.value == "FAILED"]
        return {"passed": not failed, "failed_actions": failed, "action_count": len(actions)}


class AutoRepairEngine:
    def __init__(self, repository: RuntimeRepository, coding: CodingAgent):
        self._repository = repository
        self._coding = coding

    def repair(self, session: RuntimeSession, reason: str) -> RuntimeSession:
        if session.repair_attempts >= session.max_repair_attempts:
            return self._repository.update(
                session.id, session.user_id, RuntimeState.FAILED,
                failure_reason=reason,
            )
        return self._repository.update(
            session.id, session.user_id, RuntimeState.REPAIR_REQUIRED,
            failure_reason=reason, repair_attempts=session.repair_attempts + 1,
        )


class ExecutionSupervisor:
    def __init__(self, repository: RuntimeRepository, coding: CodingAgent,
                 verification: VerificationEngine, repair: AutoRepairEngine,
                 intelligence=None, orchestrator=None):
        self._repository = repository
        self._coding = coding
        self._verification = verification
        self._repair = repair
        self._intelligence = intelligence
        self._orchestrator = orchestrator

    def execute(self, runtime_id: str, user_id: str) -> RuntimeSession:
        session = self._get(runtime_id, user_id)
        if session.state != RuntimeState.RUNNING or not session.coding_session_id:
            raise RuntimeStateError("runtime session must be approved before execution")
        try:
            coding = self._coding.execute(session.coding_session_id, user_id)
            verifying = self._repository.update(
                runtime_id, user_id, RuntimeState.VERIFYING,
            )
            result = self._verification.verify(verifying)
            if not result["passed"] or coding.state != CodingSessionState.COMPLETED:
                return self._repair.repair(
                    verifying, "coding workflow verification failed",
                )
            summary = f"Completed runtime goal '{session.goal}'."
            try:
                if self._orchestrator is not None:
                    collaboration = self._orchestrator.collaborate(
                        f"Summarize this completed runtime goal and verification result in one concise paragraph.\n"
                        f"Goal: {session.goal}\nVerification: {result}",
                        TaskCategory.EXECUTION_SUMMARY,
                    )
                    summary = collaboration.response
                elif self._intelligence is not None:
                    inference = self._intelligence.infer(
                        f"Summarize this completed runtime goal and verification result in one concise paragraph.\n"
                        f"Goal: {session.goal}\nVerification: {result}",
                        TaskCategory.EXECUTION_SUMMARY,
                    )
                    summary = inference.text
            except (httpx.HTTPError, RuntimeError):
                pass
            return self._repository.update(
                runtime_id, user_id, RuntimeState.COMPLETED, summary=summary,
            )
        except Exception as exc:  # noqa: BLE001 - route runtime failures through repair handling
            return self._repair.repair(session, str(exc))

    def _get(self, runtime_id, user_id):
        session = self._repository.get(runtime_id, user_id)
        if session is None:
            raise RuntimeNotFoundError(runtime_id)
        return session


class AgentLoop:
    """Single bounded runtime tick; callers schedule repeated ticks externally."""

    def __init__(self, runtime: "OmnisRuntime"):
        self._runtime = runtime

    def tick(self, runtime_id: str, user_id: str) -> RuntimeSession:
        session = self._runtime.get(runtime_id, user_id)
        if session.state == RuntimeState.CREATED:
            return self._runtime.prepare(runtime_id, user_id)
        if session.state == RuntimeState.RUNNING:
            return self._runtime.execute(runtime_id, user_id)
        return session


class OmnisRuntime:
    def __init__(self, repository: RuntimeRepository, goal_manager: GoalManager,
                 supervisor: ExecutionSupervisor, context: ContextManager,
                 memory, audit_repository: RuntimeRepository,
                 audit: RuntimeAuditService):
        self._repository = repository
        self._goals = goal_manager
        self._supervisor = supervisor
        self._context = context
        self._memory = memory
        self._audit_repository = audit_repository
        self._audit = audit

    def start(self, project_id: str, user_id: str, goal: str,
              max_repair_attempts: int = 1) -> RuntimeSession:
        return self._goals.create(project_id, user_id, goal, max_repair_attempts)

    def prepare(self, runtime_id: str, user_id: str) -> RuntimeSession:
        return self._goals.prepare(runtime_id, user_id)

    def approve(self, runtime_id: str, user_id: str) -> RuntimeSession:
        return self._goals.approve(runtime_id, user_id)

    def execute(self, runtime_id: str, user_id: str) -> RuntimeSession:
        session = self.get(runtime_id, user_id)
        if session.state != RuntimeState.RUNNING:
            raise RuntimeStateError(
                "runtime execution requires a current, unexpired approval",
            )
        self._audit.record(session, "RUNTIME_EXECUTION_STARTED", {})
        result = self._supervisor.execute(runtime_id, user_id)
        if result.state == RuntimeState.COMPLETED:
            self._memory.store(
                content=result.summary or "Runtime completed",
                user_id=user_id, type="project", source="omnis_runtime",
                confidence=1.0, importance=0.7, scope="project",
                provenance={"runtime_id": result.id, "goal": result.goal},
                project_id=result.project_id,
            )
            self._audit.record(result, "RUNTIME_COMPLETED", {"summary": result.summary})
        elif result.state == RuntimeState.REPAIR_REQUIRED:
            self._audit.record(result, "RUNTIME_REPAIR_REQUIRED", {
                "reason": result.failure_reason,
            })
        else:
            self._audit.record(result, "RUNTIME_FAILED", {
                "reason": result.failure_reason,
            })
        return result

    def get(self, runtime_id: str, user_id: str) -> RuntimeSession:
        return self._goals._get(runtime_id, user_id)

    def list_for_user(self, user_id: str) -> list[RuntimeSession]:
        return self._repository.list_for_user(user_id)

    def events(self, runtime_id: str, user_id: str) -> list[RuntimeEvent]:
        self.get(runtime_id, user_id)
        return self._audit_repository.events(runtime_id, user_id)
