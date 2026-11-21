from datetime import UTC, datetime
from uuid import uuid4

from app.execution.models import ExecutionAuditEvent, ExecutionRun, RunState
from app.execution.ports import ExecutionRepository
from app.planning.models import Plan, PlanState, PlanStep, StepState
from app.planning.service import PlanExecutionService, PlanningService, PlanStateError
from app.projects.service import ProjectService


class ExecutionAuditService:
    def __init__(self, repository: ExecutionRepository):
        self._repository = repository

    def record(self, run: ExecutionRun, event_type: str, details: dict,
               step_id: str | None = None) -> ExecutionAuditEvent:
        event = ExecutionAuditEvent(
            id=str(uuid4()), run_id=run.id, plan_id=run.plan_id, user_id=run.user_id,
            event_type=event_type, step_id=step_id, details=details,
            created_at=datetime.now(UTC),
        )
        return self._repository.add_event(event)


class StepRunnerService:
    def __init__(self, executor: PlanExecutionService):
        self._executor = executor

    def run(self, plan: Plan, step: PlanStep) -> dict:
        return self._executor.execute_step(plan, step)


class _AuditedStepRunner:
    def __init__(self, runner, audit, run):
        self._runner = runner
        self._audit = audit
        self._run = run

    def execute_step(self, plan, step):
        self._audit.record(self._run, "STEP_STARTED", {}, step.id)
        try:
            result = self._runner.run(plan, step)
        except Exception as exc:
            self._audit.record(self._run, "STEP_FAILED", {"error": str(exc)}, step.id)
            raise
        self._audit.record(self._run, "STEP_COMPLETED", result, step.id)
        return result


class CheckpointRecoveryService:
    def __init__(self, planning: PlanningService):
        self._planning = planning

    def recoverable(self, plan: Plan) -> list[PlanStep]:
        completed = {step.id for step in plan.steps if step.state == StepState.COMPLETED}
        return [
            step for step in sorted(plan.steps, key=lambda item: item.sequence)
            if step.state in {StepState.PENDING, StepState.FAILED}
            and set(step.dependencies) <= completed
        ]


class RecoveryEngine:
    def __init__(self, repository: ExecutionRepository, planning: PlanningService,
                 audit: ExecutionAuditService):
        self._repository = repository
        self._planning = planning
        self._audit = audit

    def recover(self, run: ExecutionRun, reason: str) -> ExecutionRun:
        if run.attempt < run.max_attempts:
            self._planning.resume_failed(run.plan_id, run.user_id)
            recovered = self._repository.set_run_state(
                run.id, run.user_id, RunState.PENDING, failure_reason=reason,
            )
            self._audit.record(recovered, "RECOVERY_RETRY", {"reason": reason})
            return recovered
        failed = self._repository.set_run_state(
            run.id, run.user_id, RunState.REPLANNING, failure_reason=reason,
        )
        self._audit.record(failed, "REPLAN_REQUIRED", {"reason": reason})
        return failed


class ExecutionEngine:
    def __init__(self, repository: ExecutionRepository, planning: PlanningService,
                 runner: StepRunnerService, audit: ExecutionAuditService,
                 recovery: RecoveryEngine, projects: ProjectService):
        self._repository = repository
        self._planning = planning
        self._runner = runner
        self._audit = audit
        self._recovery = recovery
        self._projects = projects

    def start(self, plan_id: str, user_id: str, max_attempts: int = 2) -> ExecutionRun:
        if not 1 <= max_attempts <= 5:
            raise ValueError("max_attempts must be between 1 and 5")
        plan = self._planning.get(plan_id, user_id)
        if plan.state != PlanState.APPROVED:
            raise PlanStateError("only approved plans can start autonomous execution")
        active = self._repository.get_active_run(plan_id, user_id)
        if active is not None:
            raise PlanStateError("plan already has an active execution")
        run = ExecutionRun(
            id=str(uuid4()), plan_id=plan.id, project_id=plan.project_id, user_id=user_id,
            state=RunState.PENDING, attempt=0, max_attempts=max_attempts, summary=None,
            failure_reason=None, created_at=plan.updated_at, updated_at=plan.updated_at,
        )
        self._repository.create_run(run)
        return self.resume(run.id, user_id)

    def resume(self, run_id: str, user_id: str) -> ExecutionRun:
        run = self._repository.get_run(run_id, user_id)
        if run is None:
            raise LookupError(run_id)
        if run.state in {RunState.COMPLETED, RunState.CANCELLED}:
            return run
        plan = self._planning.get(run.plan_id, user_id)
        if plan.state != PlanState.APPROVED:
            raise PlanStateError("plan must remain approved while resuming")
        current = run
        while True:
            current = self._repository.set_run_state(run.id, user_id, RunState.RUNNING)
            self._audit.record(current, "EXECUTION_STARTED", {"attempt": current.attempt + 1})
            try:
                self._repository.increment_attempt(run.id, user_id)
                result = self._planning.execute(
                    run.plan_id, user_id, _AuditedStepRunner(
                        self._runner, self._audit, current,
                    ),
                )
            except Exception as exc:  # noqa: BLE001 - persist arbitrary runner failures for recovery
                failed = self._repository.set_run_state(
                    run.id, user_id, RunState.FAILED, failure_reason=str(exc),
                )
                self._audit.record(failed, "EXECUTION_FAILED", {"error": str(exc)})
                recovered = self._recovery.recover(failed, str(exc))
                if recovered.state == RunState.PENDING:
                    continue
                return recovered
            if result.state == PlanState.COMPLETED:
                finished = self._repository.set_run_state(
                    run.id, user_id, RunState.COMPLETED,
                    summary=result.summary or f"Completed {len(result.steps)} plan steps.",
                )
                self._audit.record(finished, "EXECUTION_COMPLETED",
                                   {"step_count": len(result.steps)})
                return finished
            failed = self._repository.set_run_state(
                run.id, user_id, RunState.FAILED,
                failure_reason=result.failure_reason or "plan execution failed",
            )
            recovered = self._recovery.recover(
                failed, result.failure_reason or "plan execution failed",
            )
            if recovered.state == RunState.PENDING:
                continue
            return recovered


class ExecutionCoordinator:
    def __init__(self, engine: ExecutionEngine, repository: ExecutionRepository):
        self._engine = engine
        self._repository = repository

    def start(self, plan_id: str, user_id: str, max_attempts: int = 2) -> ExecutionRun:
        return self._engine.start(plan_id, user_id, max_attempts)

    def resume(self, run_id: str, user_id: str) -> ExecutionRun:
        return self._engine.resume(run_id, user_id)

    def get(self, run_id: str, user_id: str) -> ExecutionRun:
        run = self._repository.get_run(run_id, user_id)
        if run is None:
            raise LookupError(run_id)
        return run

    def events(self, run_id: str, user_id: str) -> list[ExecutionAuditEvent]:
        self.get(run_id, user_id)
        return self._repository.list_events(run_id, user_id)


class PlanRunner:
    """Application-facing runner for approved plans."""

    def __init__(self, engine: ExecutionEngine):
        self._engine = engine

    def run(self, plan_id: str, user_id: str, max_attempts: int = 2) -> ExecutionRun:
        return self._engine.start(plan_id, user_id, max_attempts)

    def resume(self, run_id: str, user_id: str) -> ExecutionRun:
        return self._engine.resume(run_id, user_id)
