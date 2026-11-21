

class SQLiteExecutionRepository:
    def __init__(self, database):
        self._database = database

    def create_run(self, run):
        self._database.insert_execution_run(run)
        return run

    def get_run(self, run_id, user_id):
        return self._database.get_execution_run(run_id, user_id)

    def get_active_run(self, plan_id, user_id):
        return self._database.get_active_execution_run(plan_id, user_id)

    def set_run_state(self, run_id, user_id, state, summary=None, failure_reason=None):
        return self._database.set_execution_run_state(
            run_id, user_id, state.value, summary, failure_reason,
        )

    def increment_attempt(self, run_id, user_id):
        return self._database.increment_execution_attempt(run_id, user_id)

    def add_event(self, event):
        self._database.insert_execution_event(event)
        return event

    def list_events(self, run_id, user_id):
        return self._database.list_execution_events(run_id, user_id)
