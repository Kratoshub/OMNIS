from app.intelligence.models import InferenceResult


class SQLitePerformanceRepository:
    def __init__(self, database):
        self._database = database

    def record(self, result: InferenceResult) -> None:
        self._database.record_model_performance(result)

    def list(self, limit: int = 100) -> list[dict]:
        return self._database.list_model_performance(limit)
