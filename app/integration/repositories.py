class SQLiteRequestRepository:
    def __init__(self, database):
        self._database = database

    def create(self, request):
        self._database.insert_agent_request(request)
        return request

    def get(self, request_id, user_id):
        return self._database.get_agent_request(request_id, user_id)

    def update(self, request_id, user_id, status, response=None, runtime_id=None):
        return self._database.update_agent_request(
            request_id, user_id, status, response, runtime_id,
        )
