from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class TaskCategory(StrEnum):
    GENERAL_CONVERSATION = "general_conversation"
    CODING = "coding"
    ARCHITECTURE = "architecture"
    PLANNING = "planning"
    REPOSITORY_ANALYSIS = "repository_analysis"
    MEMORY_CLASSIFICATION = "memory_classification"
    TOOL_GENERATION = "tool_generation"
    CODE_REFACTORING = "code_refactoring"
    EXECUTION_SUMMARY = "execution_summary"
    VERIFICATION = "verification"
    CONSCIOUSNESS_SUMMARY = "consciousness_summary"
    REFLECTION = "reflection"
    IMPACT_ANALYSIS = "impact_analysis"
    REPAIR_REASONING = "repair_reasoning"
    EMBEDDINGS = "embeddings"
    RETRIEVAL = "retrieval"
    KNOWLEDGE_GRAPH_SEARCH = "knowledge_graph_search"


@dataclass(frozen=True)
class ModelDefinition:
    name: str
    specialties: tuple[TaskCategory, ...]
    enabled: bool = True
    estimated_cost_per_1k_tokens: float = 0.0
    capabilities: tuple[str, ...] = ()


@dataclass(frozen=True)
class RoutingDecision:
    task: TaskCategory
    primary_model: str
    fallback_models: tuple[str, ...]
    reason: str
    confidence: float


@dataclass(frozen=True)
class InferenceResult:
    text: str
    model: str
    task: TaskCategory
    confidence: float
    latency_ms: float
    estimated_cost: float
    fallback_used: bool = False
    compared_models: tuple[str, ...] = ()
    evaluation: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ModelHealth:
    model: str
    available: bool
    latency_ms: float | None
    error: str | None = None
    capabilities: tuple[str, ...] = ()
    checked_at: float | None = None
