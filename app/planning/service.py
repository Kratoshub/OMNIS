from __future__ import annotations

from app.domain.services import AuthorizationService
from app.planning.models import Plan, PlanState, StepState
from app.planning.planner import (
    ExecutionPlanner,
    PlanCheckpointService,
    PlanReviewService,
    PlanValidator,
    TaskPlanner,
)
from app.planning.ports import PlanExecutor, PlanRepository
from app.projects.service import ProjectService


class PlanNotFoundError(LookupError):
    pass


class PlanStateError(ValueError):
    pass


class PlanningService:
    def __init__(self, repository: PlanRepository, projects: ProjectService,
                 authorization: AuthorizationService):
        self._repository = repository
        self._projects = projects
        self._authorization = authorization
        self._task_planner = TaskPlanner()
        self._validator = PlanValidator()
        self._review = PlanReviewService()
        self._checkpoint = PlanCheckpointService()

    def create(self, project_id: str, user_id: str, goal: str) -> Plan:
        self._authorize(user_id, "project.write")
        self._projects.get(project_id, user_id)
        plan = self._task_planner.plan_goal(project_id, user_id, goal)
        self._validator.validate(plan)
        return self._repository.create(plan)

    def get(self, plan_id: str, user_id: str) -> Plan:
        plan = self._repository.get(plan_id, user_id)
        if plan is None:
            raise PlanNotFoundError(plan_id)
        return plan

    def list(self, project_id: str, user_id: str) -> list[Plan]:
        self._projects.get(project_id, user_id)
        return self._repository.list(project_id, user_id)

    def review(self, plan_id: str, user_id: str) -> list[str]:
        return self._review.review(self.get(plan_id, user_id))

    def submit(self, plan_id: str, user_id: str) -> Plan:
        plan = self.get(plan_id, user_id)
        self._validator.validate(plan)
        if plan.state not in {PlanState.DRAFT, PlanState.EXPIRED}:
            raise PlanStateError("only draft or expired plans can be submitted")
        return self._repository.set_state(plan_id, user_id, PlanState.AWAITING_APPROVAL)

    def approve(self, plan_id: str, user_id: str) -> Plan:
        plan = self.get(plan_id, user_id)
        if plan.state not in {PlanState.AWAITING_APPROVAL, PlanState.REPLANNING}:
            raise PlanStateError("only plans awaiting approval or replanning can be approved")
        self._authorize(user_id, "project.write")
        return self._repository.set_state(plan_id, user_id, PlanState.APPROVED)

    def replan(self, plan_id: str, user_id: str, reason: str) -> Plan:
        plan = self.get(plan_id, user_id)
        if plan.state not in {PlanState.FAILED, PlanState.REPLANNING}:
            raise PlanStateError("only failed plans can be replanned")
        for step in plan.steps:
            if step.state == StepState.FAILED:
                self._repository.update_step(
                    plan_id, user_id, step.id, StepState.PENDING, error=None,
                )
        updated = self._repository.set_state(plan_id, user_id, PlanState.REPLANNING, reason)
        return updated

    def resume_failed(self, plan_id: str, user_id: str) -> Plan:
        plan = self.get(plan_id, user_id)
        if plan.state != PlanState.FAILED:
            raise PlanStateError("only failed plans can be resumed")
        for step in plan.steps:
            if step.state == StepState.FAILED:
                self._repository.update_step(
                    plan_id, user_id, step.id, StepState.PENDING, error=None,
                )
        return self._repository.set_state(plan_id, user_id, PlanState.APPROVED)

    def checkpoint(self, plan_id: str, user_id: str, step_id: str) -> Plan:
        plan = self.get(plan_id, user_id)
        checkpointed = self._checkpoint.checkpoint(plan, step_id)
        self._repository.checkpoint(plan_id, user_id, step_id)
        return checkpointed

    def execute(self, plan_id: str, user_id: str, executor: PlanExecutor) -> Plan:
        plan = self.get(plan_id, user_id)
        if plan.state not in {PlanState.APPROVED, PlanState.REPLANNING}:
            raise PlanStateError("only approved or replanning plans can run")
        self._repository.set_state(plan_id, user_id, PlanState.RUNNING)
        current = self.get(plan_id, user_id)
        try:
            while True:
                ready = ExecutionPlanner().ready_steps(current)
                if not ready:
                    if all(step.state == StepState.COMPLETED for step in current.steps):
                        summary = (
                            f"Completed {len(current.steps)} steps for goal "
                            f"'{current.goal}'."
                        )
                        return self._repository.set_state(
                            plan_id, user_id, PlanState.COMPLETED, summary=summary,
                        )
                    raise PlanStateError("plan is blocked by unfinished dependencies")
                step = ready[0]
                self._repository.update_step(plan_id, user_id, step.id, StepState.RUNNING)
                try:
                    result = executor.execute_step(current, step)
                except Exception as exc:  # noqa: BLE001 - executor failures fail the plan explicitly
                    self._repository.update_step(
                        plan_id, user_id, step.id, StepState.FAILED, error=str(exc),
                    )
                    return self._repository.set_state(plan_id, user_id, PlanState.FAILED, str(exc))
                self._repository.update_step(plan_id, user_id, step.id, StepState.COMPLETED, result=result)
                current = self.get(plan_id, user_id)
                self._repository.checkpoint(plan_id, user_id, step.id)
        except Exception as exc:  # noqa: BLE001 - persist unexpected planning failures as failed
            return self._repository.set_state(plan_id, user_id, PlanState.FAILED, str(exc))

    def _authorize(self, user_id: str, action: str) -> None:
        decision = self._authorization.authorize(action, user_id)
        if not decision.allowed:
            raise PermissionError(decision.reason)


class PlanExecutionService:
    def __init__(self, planning: PlanningService, terminal_service=None, mutation_service=None):
        self._planning = planning
        self._terminal = terminal_service
        self._mutation = mutation_service

    def execute(self, plan_id: str, user_id: str) -> Plan:
        return self._planning.execute(plan_id, user_id, self)

    def execute_step(self, plan: Plan, step) -> dict:
        if step.action_type == "checkpoint":
            return {"status": "checkpoint_complete", "step_id": step.id}
        if step.action_type == "terminal":
            if self._terminal is None or "execution_id" not in step.action_payload:
                raise PlanStateError("terminal executor is not configured for this step")
            result = self._terminal.execute(step.action_payload["execution_id"], plan.user_id)
            if result.state.value != "COMPLETED":
                raise PlanStateError(f"terminal execution failed: {result.id}")
            return {"execution_id": result.id, "exit_code": result.exit_code}
        if step.action_type == "mutation":
            if self._mutation is None or "changeset_id" not in step.action_payload:
                raise PlanStateError("mutation executor is not configured for this step")
            result = self._mutation.execute(step.action_payload["changeset_id"], plan.user_id)
            return {"changeset_id": result.id, "state": result.approval_state.value}
        raise PlanStateError(f"unsupported action type: {step.action_type}")
