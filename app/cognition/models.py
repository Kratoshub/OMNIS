from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class CognitiveLayer(StrEnum):
    AWARENESS = "awareness"
    INTELLIGENCE = "intelligence"
    CONTROL = "control"
    WILL = "will"
    KNOWLEDGE = "knowledge"


@dataclass(frozen=True)
class SharedContext:
    request: str
    user_id: str | None = None
    project_id: str | None = None
    memories: tuple[dict[str, Any], ...] = ()
    mission: dict[str, Any] | None = None
    evidence: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class EvidenceExchange:
    source: CognitiveLayer
    kind: str
    content: dict[str, Any]
    confidence: float = 1.0


@dataclass(frozen=True)
class CognitiveExchange:
    layers: tuple[CognitiveLayer, ...]
    shared_context: SharedContext
    evidence: tuple[EvidenceExchange, ...] = ()
    reflections: tuple[dict[str, Any], ...] = ()
    verifications: tuple[dict[str, Any], ...] = ()
    structured_output: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "layers": [layer.value for layer in self.layers],
            "shared_context": {
                "request": self.shared_context.request,
                "user_id": self.shared_context.user_id,
                "project_id": self.shared_context.project_id,
                "memories": list(self.shared_context.memories),
                "mission": self.shared_context.mission,
                "evidence": list(self.shared_context.evidence),
            },
            "evidence": [
                {
                    "source": item.source.value,
                    "kind": item.kind,
                    "content": item.content,
                    "confidence": item.confidence,
                }
                for item in self.evidence
            ],
            "reflections": list(self.reflections),
            "verifications": list(self.verifications),
            "structured_output": self.structured_output,
        }
