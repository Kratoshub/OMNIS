class IntelligenceTelemetryService:
    def __init__(self, database):
        self._database = database

    def metrics(self, user_id: str) -> dict:
        return self._database.intelligence_metrics(user_id)

    def evidence(self, user_id: str) -> dict:
        return self.metrics(user_id)["evidence"]

    def reflection(self, user_id: str) -> dict:
        return self.metrics(user_id)["reflection"]

    def models(self, user_id: str) -> dict:
        return self.metrics(user_id)["models"]

    def verification(self, user_id: str) -> dict:
        return self.metrics(user_id)["verification"]
