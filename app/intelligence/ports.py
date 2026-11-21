from typing import Protocol

from app.domain.ports import ModelRequest, ModelResponse
from app.intelligence.models import InferenceResult, RoutingDecision, TaskCategory


class ModelRegistry(Protocol):
    def get(self, model: str): ...
    def list(self): ...


class RoutingPolicy(Protocol):
    def decide(self, task: TaskCategory) -> RoutingDecision: ...


class InferenceProvider(Protocol):
    async def generate(self, request: ModelRequest) -> ModelResponse: ...


class PerformanceRepository(Protocol):
    def record(self, result: InferenceResult) -> None: ...
    def list(self, limit: int = 100) -> list[dict]: ...


class IntelligenceService(Protocol):
    def infer(self, prompt: str, task: TaskCategory, system: str | None = None,
              debate: bool = False) -> InferenceResult: ...
