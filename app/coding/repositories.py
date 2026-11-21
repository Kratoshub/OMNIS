

class SQLiteCodingRepository:
    def __init__(self, database):
        self._database = database

    def create_session(self, session):
        self._database.insert_coding_session(session)
        return session

    def get_session(self, session_id, user_id):
        return self._database.get_coding_session(session_id, user_id)

    def update_session(self, session_id, user_id, state, plan_id=None,
                       analysis=None, summary=None, failure_reason=None):
        return self._database.update_coding_session(
            session_id, user_id, state.value, plan_id, analysis, summary, failure_reason,
        )

    def create_action(self, action):
        self._database.insert_coding_action(action)
        return action

    def get_action(self, action_id, user_id):
        return self._database.get_coding_action(action_id, user_id)

    def list_actions(self, session_id, user_id):
        return self._database.list_coding_actions(session_id, user_id)

    def set_action_state(self, action_id, user_id, state, result=None):
        return self._database.set_coding_action_state(
            action_id, user_id, state.value, result,
        )
