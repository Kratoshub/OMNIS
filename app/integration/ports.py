from typing import Protocol

from app.integration.models import AgentRequest, Intent


class RequestRepository(Protocol):
    def create(self, request: AgentRequest) -> AgentRequest: ...
    def get(self, request_id: str, user_id: str) -> AgentRequest | None: ...
    def update(self, request_id: str, user_id: str, status: str,
               response: dict | None = None, runtime_id: str | None = None) -> AgentRequest: ...


class IntentClassifier(Protocol):
    def classify(self, message: str) -> Intent: ...
