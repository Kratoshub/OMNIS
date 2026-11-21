from uuid import uuid4

from app.planning.models import Plan, PlanState, PlanStep, StepState, utc_now


class TaskPlanner:
    def plan_goal(self, project_id: str, user_id: str, goal: str) -> Plan:
        normalized = goal.strip()
        if not normalized:
            raise ValueError("goal must not be empty")
        titles = self._goal_steps(normalized)
        plan_id = str(uuid4())
        steps: list[PlanStep] = []
        for index, title in enumerate(titles):
            steps.append(
                PlanStep(
                    id=str(uuid4()), plan_id=plan_id, sequence=index,
                    title=title, description=f"Complete: {title.lower()}",
                    action_type="checkpoint", action_payload={},
                    dependencies=[steps[index - 1].id] if index else [],
                    requires_approval=index > 0,
                )
            )
        return Plan(
            id=plan_id, project_id=project_id, user_id=user_id, goal=normalized,
            state=PlanState.DRAFT, summary=None, created_at=utc_now(), updated_at=utc_now(),
            steps=steps,
        )

    @staticmethod
    def _goal_steps(goal: str) -> list[str]:
        lowered = goal.lower()
        if "jwt" in lowered or "authentication" in lowered:
            return [
                "Analyze project", "Create user model", "Create JWT service",
                "Create middleware", "Create routes", "Run tests", "Generate summary",
            ]
        if "test" in lowered:
            return ["Analyze project", "Prepare test plan", "Run tests", "Generate summary"]
        return ["Analyze project", "Plan implementation", "Implement approved changes",
                "Validate result", "Generate summary"]


class ExecutionPlanner:
    def validate_dependencies(self, plan: Plan) -> None:
        ids = {step.id for step in plan.steps}
        for step in plan.steps:
            if step.id in step.dependencies or any(dep not in ids for dep in step.dependencies):
                raise ValueError(f"invalid dependencies for step {step.id}")
        if len({step.sequence for step in plan.steps}) != len(plan.steps):
            raise ValueError("step sequences must be unique")

    def ready_steps(self, plan: Plan) -> list[PlanStep]:
        completed = {step.id for step in plan.steps if step.state == StepState.COMPLETED}
        return [
            step for step in sorted(plan.steps, key=lambda item: item.sequence)
            if step.state == StepState.PENDING and set(step.dependencies) <= completed
        ]


class PlanValidator:
    def validate(self, plan: Plan) -> None:
        if not plan.goal.strip() or not plan.steps:
            raise ValueError("plan must contain a goal and at least one step")
        ExecutionPlanner().validate_dependencies(plan)


class PlanReviewService:
    def review(self, plan: Plan) -> list[str]:
        findings: list[str] = []
        if any(step.action_type not in {"checkpoint", "terminal", "mutation"} for step in plan.steps):
            findings.append("plan contains unsupported action types")
        if any(step.requires_approval for step in plan.steps):
            findings.append("plan contains approval checkpoints")
        return findings


class PlanCheckpointService:
    def checkpoint(self, plan: Plan, step_id: str) -> Plan:
        if not any(step.id == step_id for step in plan.steps):
            raise ValueError("checkpoint step does not exist")
        return Plan(
            id=plan.id, project_id=plan.project_id, user_id=plan.user_id, goal=plan.goal,
            state=plan.state, summary=plan.summary, created_at=plan.created_at,
            updated_at=utc_now(), steps=plan.steps, checkpoint_step_id=step_id,
            failure_reason=plan.failure_reason,
        )
