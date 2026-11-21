from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AgentStep:
    agent: str
    task: str
    model: str
    output: str
    confidence: float
    latency_ms: float
    evidence: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class OrchestrationResult:
    request_id: str
    response: str
    confidence: float
    steps: tuple[AgentStep, ...]
    evidence: tuple[dict[str, Any], ...]
    reflections: tuple[dict[str, Any], ...]
    verifications: tuple[dict[str, Any], ...]
    duration_ms: float
    telemetry_id: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "response": self.response,
            "confidence": self.confidence,
            "duration_ms": self.duration_ms,
            "telemetry_id": self.telemetry_id,
            "history": [
                {
                    "agent": step.agent,
                    "task": step.task,
                    "model": step.model,
                    "output": step.output,
                    "confidence": step.confidence,
                    "latency_ms": step.latency_ms,
                    "evidence": list(step.evidence),
                }
                for step in self.steps
            ],
            "evidence": list(self.evidence),
            "reflections": list(self.reflections),
            "verifications": list(self.verifications),
        }
