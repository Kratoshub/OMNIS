
from app.planning.models import Plan, PlanState, StepState


class SQLitePlanRepository:
    def __init__(self, database):
        self._database = database

    def create(self, plan: Plan) -> Plan:
        self._database.insert_plan(plan)
        return plan

    def get(self, plan_id: str, user_id: str) -> Plan | None:
        return self._database.get_plan(plan_id, user_id)

    def list(self, project_id: str, user_id: str) -> list[Plan]:
        return self._database.list_plans(project_id, user_id)

    def set_state(self, plan_id: str, user_id: str, state: PlanState,
                  failure_reason: str | None = None,
                  summary: str | None = None) -> Plan:
        return self._database.set_plan_state(
            plan_id, user_id, state.value, failure_reason, summary,
        )

    def update_step(self, plan_id: str, user_id: str, step_id: str,
                    state: StepState, result: dict | None = None,
                    error: str | None = None) -> Plan:
        return self._database.update_plan_step(
            plan_id, user_id, step_id, state.value, result, error,
        )

    def checkpoint(self, plan_id: str, user_id: str, step_id: str) -> Plan:
        return self._database.set_plan_checkpoint(plan_id, user_id, step_id)
