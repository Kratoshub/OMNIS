from dataclasses import dataclass

from app.config import Settings


@dataclass(frozen=True)
class ModelRoute:
    model: str
    reason: str


class DeterministicModelRouter:
    def __init__(self, settings: Settings):
        self._settings = settings

    def route(self, intent: str) -> ModelRoute:
        normalized = intent.lower()
        if any(word in normalized for word in (
            "verify", "verification", "reflect", "reflection", "impact",
            "repair", "recover", "what breaks",
        )):
            return ModelRoute(self._settings.default_verification_model, "verification intent")
        if any(word in normalized for word in (
            "embedding", "embed", "retrieve", "knowledge graph",
        )):
            return ModelRoute(self._settings.embedding_model, "memory retrieval intent")
        if any(word in normalized for word in (
            "mission", "planning", "consciousness", "what have we learned",
        )):
            return ModelRoute(self._settings.default_reasoning_model, "reasoning intent")
        if any(word in normalized for word in (
            "repository analysis", "architecture reasoning", "codebase analysis",
        )):
            return ModelRoute(self._settings.default_coding_model_large, "large coding intent")
        if any(word in normalized for word in ("code", "debug", "program", "repository")):
            return ModelRoute(self._settings.default_coding_model, "coding intent")
        if any(word in normalized for word in ("summarize", "summary", "condense")):
            return ModelRoute(self._settings.default_summary_model, "summarization intent")
        return ModelRoute(self._settings.default_general_model, "general intent")
