class SQLiteRuntimeRepository:
    def __init__(self, database):
        self._database = database

    def create(self, session):
        self._database.insert_runtime_session(session)
        return session

    def get(self, runtime_id, user_id):
        return self._database.get_runtime_session(runtime_id, user_id)

    def list_for_user(self, user_id):
        return self._database.list_runtime_sessions_for_user(user_id)

    def update(self, runtime_id, user_id, state, coding_session_id=None,
               context=None, summary=None, failure_reason=None, repair_attempts=None):
        return self._database.update_runtime_session(
            runtime_id, user_id, state.value, coding_session_id, context, summary,
            failure_reason, repair_attempts,
        )

    def add_event(self, event):
        self._database.insert_runtime_event(event)
        return event

    def events(self, runtime_id, user_id):
        return self._database.list_runtime_events(runtime_id, user_id)
