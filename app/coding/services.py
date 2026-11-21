from datetime import UTC, datetime
from uuid import uuid4

from app.coding.models import (
    CodingAction,
    CodingActionKind,
    CodingActionState,
    CodingSession,
    CodingSessionState,
)
from app.coding.ports import CodingRepository
from app.domain.services import AuthorizationService
from app.planning.service import PlanningService
from app.projects.service import ProjectService


class CodingSessionNotFoundError(LookupError):
    pass


class CodingWorkflowError(ValueError):
    pass


class CodeAnalyzer:
    def __init__(self, projects: ProjectService, memory):
        self._projects = projects
        self._memory = memory

    def analyze(self, project_id: str, user_id: str, goal: str) -> dict:
        analysis = self._projects.analyze(project_id, user_id)
        context = self._projects.context(project_id, user_id, goal, limit=10)
        return {
            "summary": analysis.summary(),
            "repository_root": analysis.repository_root,
            "languages": analysis.languages,
            "frameworks": analysis.frameworks,
            "package_managers": analysis.package_managers,
            "entry_points": analysis.entry_points,
            "configuration_files": analysis.configuration_files,
            "files": [file.path for file in analysis.files],
            "dependencies": [
                {"name": item.name, "version": item.version, "source": item.source_file}
                for item in analysis.dependencies
            ],
            "memory_context": [
                {"id": item.id, "content": item.content} for item in context
            ],
        }


class FeatureBuilder:
    def build_file_change(self, session: CodingSession, path: str,
                          content: str, mutation_service) -> CodingAction:
        changeset = mutation_service.create_file(
            session.project_id, session.user_id, path, content,
        )
        return self._action(
            session, CodingActionKind.FILE_CHANGE, f"Create or update {path}",
            changeset_id=changeset.id,
        )

    def build_file_edit(self, session: CodingSession, path: str,
                        content: str, mutation_service) -> CodingAction:
        changeset = mutation_service.edit_file(
            session.project_id, session.user_id, path, content,
        )
        return self._action(
            session, CodingActionKind.FILE_CHANGE, f"Edit {path}",
            changeset_id=changeset.id,
        )

    def build_generated_file(self, session: CodingSession, path: str,
                             content: str, mutation_service) -> CodingAction:
        changeset = mutation_service.preview_generated_file(
            session.project_id, session.user_id, path, content,
        )
        return self._action(
            session, CodingActionKind.FILE_CHANGE, f"Generate {path}",
            changeset_id=changeset.id,
        )

    @staticmethod
    def _action(session, kind, description, changeset_id=None, terminal_execution_id=None):
        now = datetime.now(UTC)
        return CodingAction(
            id=str(uuid4()), session_id=session.id, project_id=session.project_id,
            user_id=session.user_id, kind=kind, state=CodingActionState.PROPOSED,
            description=description, changeset_id=changeset_id,
            terminal_execution_id=terminal_execution_id, result=None,
            created_at=now, updated_at=now,
        )


class RefactorEngine(FeatureBuilder):
    def build_replacement(self, session: CodingSession, path: str, old_text: str,
                          new_text: str, mutation_service) -> CodingAction:
        changeset = mutation_service.replace_text(
            session.project_id, session.user_id, path, old_text, new_text,
        )
        return self._action(
            session, CodingActionKind.FILE_CHANGE, f"Refactor {path}",
            changeset_id=changeset.id,
        )


class BugFixEngine(RefactorEngine):
    """Bug fixes use the same preview, approval, and rollback path as refactors."""


class VerificationEngine:
    def propose(self, session: CodingSession, command: list[str], terminal_service) -> CodingAction:
        execution = terminal_service.preview(
            session.project_id, session.user_id, command,
        )
        return FeatureBuilder._action(
            session, CodingActionKind.VERIFICATION,
            f"Verify with {' '.join(command)}",
            terminal_execution_id=execution.id,
        )


class CodingAgent:
    def __init__(self, repository: CodingRepository, projects: ProjectService,
                 planning: PlanningService, mutation_service, terminal_service,
                 memory, authorization: AuthorizationService):
        self._repository = repository
        self._projects = projects
        self._planning = planning
        self._mutations = mutation_service
        self._terminal = terminal_service
        self._authorization = authorization
        self._analyzer = CodeAnalyzer(projects, memory)
        self._builder = FeatureBuilder()
        self._refactor = RefactorEngine()
        self._verification = VerificationEngine()

    def create(self, project_id: str, user_id: str, goal: str) -> CodingSession:
        self._authorize(user_id)
        if not goal.strip():
            raise CodingWorkflowError("goal must not be empty")
        self._projects.get(project_id, user_id)
        now = datetime.now(UTC)
        session = CodingSession(
            id=str(uuid4()), project_id=project_id, user_id=user_id, goal=goal.strip(),
            state=CodingSessionState.DRAFT, plan_id=None, analysis=None, summary=None,
            failure_reason=None, created_at=now, updated_at=now,
        )
        return self._repository.create_session(session)

    def get(self, session_id: str, user_id: str) -> CodingSession:
        session = self._repository.get_session(session_id, user_id)
        if session is None:
            raise CodingSessionNotFoundError(session_id)
        return session

    def analyze(self, session_id: str, user_id: str) -> CodingSession:
        session = self.get(session_id, user_id)
        self._require_state(session, CodingSessionState.DRAFT)
        result = self._analyzer.analyze(session.project_id, user_id, session.goal)
        action = FeatureBuilder._action(session, CodingActionKind.ANALYSIS, "Analyze project")
        self._repository.create_action(
            CodingAction(**{**action.__dict__, "state": CodingActionState.EXECUTED,
                            "result": result})
        )
        return self._repository.update_session(
            session.id, user_id, CodingSessionState.ANALYZING, analysis=result,
        )

    def plan(self, session_id: str, user_id: str) -> CodingSession:
        session = self.get(session_id, user_id)
        if session.state not in {CodingSessionState.ANALYZING, CodingSessionState.PLANNED}:
            raise CodingWorkflowError("analyze the project before planning")
        plan = self._planning.create(session.project_id, user_id, session.goal)
        action = FeatureBuilder._action(session, CodingActionKind.PLAN, "Create implementation plan")
        self._repository.create_action(
            CodingAction(**{**action.__dict__, "state": CodingActionState.EXECUTED,
                            "result": {"plan_id": plan.id}})
        )
        return self._repository.update_session(
            session.id, user_id, CodingSessionState.PLANNED, plan_id=plan.id,
        )

    def submit(self, session_id: str, user_id: str) -> CodingSession:
        session = self.get(session_id, user_id)
        if not session.plan_id or session.state != CodingSessionState.PLANNED:
            raise CodingWorkflowError("a planned coding session is required")
        self._planning.submit(session.plan_id, user_id)
        return self._repository.update_session(
            session.id, user_id, CodingSessionState.AWAITING_APPROVAL,
        )

    def approve(self, session_id: str, user_id: str) -> CodingSession:
        session = self.get(session_id, user_id)
        if session.state != CodingSessionState.AWAITING_APPROVAL:
            raise CodingWorkflowError("only sessions awaiting approval can be approved")
        if session.plan_id is None:
            raise CodingWorkflowError("approval requires an active plan")
        self._planning.approve(session.plan_id, user_id)
        return self._repository.update_session(
            session.id, user_id, CodingSessionState.APPROVED,
        )

    def propose_file_change(self, session_id: str, user_id: str,
                            path: str, content: str) -> CodingAction:
        session = self._approved_session(session_id, user_id)
        action = self._builder.build_file_change(session, path, content, self._mutations)
        return self._repository.create_action(action)

    def propose_prepared_file_change(self, session_id: str, user_id: str,
                                     path: str, content: str) -> CodingAction:
        session = self.get(session_id, user_id)
        if session.state != CodingSessionState.AWAITING_APPROVAL:
            raise CodingWorkflowError("generated files can only be proposed for a pending plan")
        action = self._builder.build_generated_file(session, path, content, self._mutations)
        return self._repository.create_action(action)

    def propose_prepared_verification(self, session_id: str, user_id: str,
                                      command: list[str]) -> CodingAction:
        session = self.get(session_id, user_id)
        if session.state != CodingSessionState.AWAITING_APPROVAL:
            raise CodingWorkflowError("verification can only be proposed for a pending plan")
        action = self._verification.propose(session, command, self._terminal)
        return self._repository.create_action(action)

    def propose_refactor(self, session_id: str, user_id: str, path: str,
                         old_text: str, new_text: str) -> CodingAction:
        session = self._approved_session(session_id, user_id)
        action = self._refactor.build_replacement(
            session, path, old_text, new_text, self._mutations,
        )
        return self._repository.create_action(action)

    def propose_edit(self, session_id: str, user_id: str,
                     path: str, content: str) -> CodingAction:
        session = self._approved_session(session_id, user_id)
        action = self._builder.build_file_edit(
            session, path, content, self._mutations,
        )
        return self._repository.create_action(action)

    def propose_verification(self, session_id: str, user_id: str,
                             command: list[str]) -> CodingAction:
        session = self._approved_session(session_id, user_id)
        action = self._verification.propose(session, command, self._terminal)
        return self._repository.create_action(action)

    def approve_action(self, action_id: str, user_id: str) -> CodingAction:
        action = self._get_action(action_id, user_id)
        if action.state != CodingActionState.PROPOSED:
            raise CodingWorkflowError("only proposed actions can be approved")
        session = self.get(action.session_id, user_id)
        if session.state != CodingSessionState.APPROVED:
            raise CodingWorkflowError("approve the coding plan before approving its actions")
        if action.changeset_id:
            self._mutations.approve(action.changeset_id, user_id)
        if action.terminal_execution_id:
            self._terminal.approve(action.terminal_execution_id, user_id)
        return self._repository.set_action_state(action.id, user_id, CodingActionState.APPROVED)

    def reject_action(self, action_id: str, user_id: str) -> CodingAction:
        action = self._get_action(action_id, user_id)
        if action.state != CodingActionState.PROPOSED:
            raise CodingWorkflowError("only proposed actions can be rejected")
        session = self.get(action.session_id, user_id)
        if session.state != CodingSessionState.APPROVED:
            raise CodingWorkflowError("approve the coding plan before rejecting its actions")
        if action.changeset_id:
            self._mutations.reject(action.changeset_id, user_id)
        if action.terminal_execution_id:
            self._terminal.reject(action.terminal_execution_id, user_id)
        return self._repository.set_action_state(action.id, user_id, CodingActionState.REJECTED)

    def execute(self, session_id: str, user_id: str) -> CodingSession:
        session = self._approved_session(session_id, user_id)
        actions = self._repository.list_actions(session.id, user_id)
        pending = [item for item in actions if item.kind in {
            CodingActionKind.FILE_CHANGE, CodingActionKind.VERIFICATION,
        } and item.state != CodingActionState.APPROVED]
        if pending:
            raise CodingWorkflowError("all file changes and verification actions require approval")
        self._repository.update_session(session.id, user_id, CodingSessionState.GENERATING)
        try:
            for action in actions:
                if action.state != CodingActionState.APPROVED:
                    continue
                if action.changeset_id:
                    result = self._mutations.execute(action.changeset_id, user_id)
                elif action.terminal_execution_id:
                    result = self._terminal.execute(action.terminal_execution_id, user_id)
                    if result.state.value != "COMPLETED":
                        raise CodingWorkflowError("verification command failed")
                else:
                    continue
                self._repository.set_action_state(
                    action.id, user_id, CodingActionState.EXECUTED,
                    {"status": "executed", "id": result.id},
                )
            summary = f"Completed coding workflow for '{session.goal}'."
            return self._repository.update_session(
                session.id, user_id, CodingSessionState.COMPLETED, summary=summary,
            )
        except Exception as exc:
            self._repository.update_session(
                session.id, user_id, CodingSessionState.FAILED, failure_reason=str(exc),
            )
            raise

    def rollback(self, session_id: str, user_id: str) -> CodingSession:
        session = self.get(session_id, user_id)
        if session.state not in {CodingSessionState.COMPLETED, CodingSessionState.FAILED}:
            raise CodingWorkflowError("only completed or failed sessions can be rolled back")
        for action in self._repository.list_actions(session.id, user_id):
            if action.changeset_id and action.state == CodingActionState.EXECUTED:
                self._mutations.rollback(action.changeset_id, user_id)
        return self._repository.update_session(
            session.id, user_id, CodingSessionState.REJECTED,
            summary=f"Rolled back coding workflow for '{session.goal}'.",
        )

    def actions(self, session_id: str, user_id: str) -> list[CodingAction]:
        self.get(session_id, user_id)
        return self._repository.list_actions(session_id, user_id)

    def _approved_session(self, session_id: str, user_id: str) -> CodingSession:
        session = self.get(session_id, user_id)
        if session.state != CodingSessionState.APPROVED:
            raise CodingWorkflowError("coding session must be approved first")
        return session

    def _get_action(self, action_id: str, user_id: str) -> CodingAction:
        action = self._repository.get_action(action_id, user_id)
        if action is None:
            raise CodingWorkflowError("coding action not found")
        return action

    @staticmethod
    def _require_state(session, expected):
        if session.state != expected:
            raise CodingWorkflowError(f"session must be in {expected.value}")

    def _authorize(self, user_id):
        decision = self._authorization.authorize("project.write", user_id)
        if not decision.allowed:
            raise PermissionError(decision.reason)
