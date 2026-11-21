

class SQLiteAgentTelemetryRepository:
    def __init__(self, database):
        self._database = database

    def record(self, result, duration_ms: float) -> int:
        return self._database.record_agent_telemetry(result, duration_ms)

    def list(self, limit: int = 100) -> list[dict]:
        return self._database.list_agent_telemetry(limit)
