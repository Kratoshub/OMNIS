from dataclasses import dataclass, field
from typing import Any

from app.intelligence.models import InferenceResult, TaskCategory


class AgentName:
    ARCHITECT = "architect"
    CODING = "coding"
    REVIEW = "review"
    PLANNER = "planner"
    MEMORY = "memory"


@dataclass(frozen=True)
class AgentOpinion:
    agent: str
    task: TaskCategory
    response: InferenceResult


@dataclass(frozen=True)
class CollaborationResult:
    task: TaskCategory
    response: str
    confidence: float
    selected_agents: tuple[str, ...]
    opinions: tuple[AgentOpinion, ...]
    disagreement: bool
    consensus_model: str | None
    telemetry_id: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
