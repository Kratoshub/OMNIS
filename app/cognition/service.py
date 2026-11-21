from typing import Any, ClassVar

from app.cognition.models import (
    CognitiveExchange,
    CognitiveLayer,
    EvidenceExchange,
    SharedContext,
)
from app.intelligence.models import TaskCategory


class CognitiveArchitecture:
    """Coordinates the O-M-N-I-S layers without creating a second agent runtime."""

    _model_assignments: ClassVar[dict[CognitiveLayer | str, str]] = {
        CognitiveLayer.AWARENESS: "llama3.1:8b",
        CognitiveLayer.INTELLIGENCE: "deepseek-r1:14b",
        CognitiveLayer.CONTROL: "action_dispatcher/execution_engine",
        CognitiveLayer.WILL: "mission_engine",
        CognitiveLayer.KNOWLEDGE: "memory_engine/knowledge_graph/embedding_engine",
        "coding": "qwen2.5-coder:14b",
    }

    _layer_tasks: ClassVar[dict[CognitiveLayer, frozenset[TaskCategory]]] = {
        CognitiveLayer.AWARENESS: frozenset({
            TaskCategory.CONSCIOUSNESS_SUMMARY,
            TaskCategory.GENERAL_CONVERSATION,
        }),
        CognitiveLayer.INTELLIGENCE: frozenset({
            TaskCategory.ARCHITECTURE, TaskCategory.VERIFICATION,
            TaskCategory.REFLECTION, TaskCategory.IMPACT_ANALYSIS,
        }),
        CognitiveLayer.WILL: frozenset({TaskCategory.PLANNING}),
        CognitiveLayer.KNOWLEDGE: frozenset({
            TaskCategory.MEMORY_CLASSIFICATION, TaskCategory.RETRIEVAL,
            TaskCategory.KNOWLEDGE_GRAPH_SEARCH, TaskCategory.EMBEDDINGS,
        }),
        CognitiveLayer.CONTROL: frozenset(),
    }

    def __init__(self, missions=None, model_assignments: dict[str, str] | None = None):
        self._missions = missions
        self._model_assignments = {
            **type(self)._model_assignments,
            **(model_assignments or {}),
        }

    def layers_for(self, task: TaskCategory) -> tuple[CognitiveLayer, ...]:
        layers = [
            layer for layer, tasks in self._layer_tasks.items()
            if task in tasks
        ]
        if task in {TaskCategory.CODING, TaskCategory.CODE_REFACTORING,
                    TaskCategory.REPOSITORY_ANALYSIS, TaskCategory.TOOL_GENERATION}:
            layers.extend((CognitiveLayer.INTELLIGENCE, CognitiveLayer.CONTROL))
        if not layers:
            layers = [CognitiveLayer.AWARENESS, CognitiveLayer.KNOWLEDGE]
        return tuple(dict.fromkeys(layers))

    def prepare(
        self,
        request: str,
        task: TaskCategory,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> CognitiveExchange:
        context = context or {}
        memories = tuple(context.get("memories", ()))
        evidence = tuple(context.get("evidence", ()))
        mission = context.get("mission")
        shared = SharedContext(
            request=request,
            user_id=user_id,
            project_id=project_id,
            memories=memories,
            mission=mission,
            evidence=evidence,
        )
        exchanges = tuple(
            EvidenceExchange(
                source=CognitiveLayer.KNOWLEDGE,
                kind="context",
                content=item,
                confidence=float(item.get("score", 1.0)),
            )
            for item in evidence
        )
        return CognitiveExchange(
            layers=self.layers_for(task),
            shared_context=shared,
            evidence=exchanges,
            structured_output={
                "task": task.value,
                "model_assignments": self.assignments(),
                "handoff_order": [layer.value for layer in self.layers_for(task)],
                "requires_verification": task in {
                    TaskCategory.CODING, TaskCategory.CODE_REFACTORING,
                    TaskCategory.REPOSITORY_ANALYSIS, TaskCategory.EXECUTION_SUMMARY,
                },
            },
        )

    def assignments(self) -> dict[str, str]:
        return {
            key.value if isinstance(key, CognitiveLayer) else key: value
            for key, value in self._model_assignments.items()
        }

    def status(self) -> dict[str, Any]:
        return {
            "name": "OMNIS Cognitive Architecture",
            "layers": [layer.value for layer in CognitiveLayer],
            "model_assignments": self.assignments(),
            "communication": [
                "shared_context", "structured_output", "evidence_exchange",
                "reflection_exchange", "verification_exchange",
            ],
        }
