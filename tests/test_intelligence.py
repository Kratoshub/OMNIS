from pathlib import Path

import pytest

from app.config import Settings
from app.domain.ports import ModelResponse
from app.infrastructure.sqlite import SQLiteDatabase
from app.intelligence.models import ModelDefinition, TaskCategory
from app.intelligence.repositories import SQLitePerformanceRepository
from app.intelligence.services import (
    ConfidenceScorer,
    ContextOptimizer,
    InferenceManager,
    ModelHealthService,
    RoutingPolicyService,
    StaticModelRegistry,
    TaskClassifier,
)
from app.main import build_model_registry


class FakeProvider:
    def __init__(self, failures=None):
        self.failures = set(failures or ())
        self.calls = []

    async def generate(self, request):
        self.calls.append(request.model)
        if request.model in self.failures:
            raise RuntimeError("model unavailable")
        return ModelResponse(f"{request.model} response", request.model)

    async def generate_stream(self, request):
        self.calls.append(request.model)
        if request.model in self.failures:
            raise RuntimeError("model unavailable")
        yield "streamed "
        yield f"{request.model}"

    async def available_models(self):
        return {"mistral:7b", "qwen2.5-coder:7b", "llama3:8b"}


def build_manager(tmp_path: Path, provider: FakeProvider):
    database = SQLiteDatabase(tmp_path / "intelligence.db")
    database.initialize()
    registry = StaticModelRegistry([
        ModelDefinition("mistral:7b", (TaskCategory.GENERAL_CONVERSATION,)),
        ModelDefinition("qwen2.5-coder:7b", (TaskCategory.CODING,)),
        ModelDefinition("llama3:8b", (TaskCategory.ARCHITECTURE,)),
    ])
    manager = InferenceManager(
        provider, registry, RoutingPolicyService(registry),
        SQLitePerformanceRepository(database), ContextOptimizer(1000),
    )
    return manager, database


def test_task_classifier_and_policy_follow_requested_routes():
    classifier = TaskClassifier()
    assert classifier.classify("QUESTION", "hello") == TaskCategory.GENERAL_CONVERSATION
    assert classifier.classify("QUESTION", "refactor this code") == TaskCategory.CODE_REFACTORING
    registry = StaticModelRegistry([
        ModelDefinition("mistral:7b", (TaskCategory.GENERAL_CONVERSATION,)),
        ModelDefinition("qwen2.5-coder:7b", (TaskCategory.CODE_REFACTORING,)),
    ])
    assert RoutingPolicyService(registry).decide(
        TaskCategory.CODE_REFACTORING,
    ).primary_model == "qwen2.5-coder:7b"


def test_application_registry_routes_general_conversation_to_configured_general_model():
    settings = Settings(
        default_general_model="general-model",
        default_summary_model="summary-model",
        default_reasoning_model="reasoning-model",
        default_coding_model="coding-model",
        legacy_coding_model="legacy-coding-model",
        default_coding_model_large="large-coding-model",
        default_verification_model="verification-model",
        embedding_model="embedding-model",
    )
    registry = build_model_registry(settings)

    decision = RoutingPolicyService(registry).decide(TaskCategory.GENERAL_CONVERSATION)
    coding_decision = RoutingPolicyService(registry).decide(TaskCategory.CODING)
    repository_decision = RoutingPolicyService(registry).decide(
        TaskCategory.REPOSITORY_ANALYSIS,
    )

    assert decision.primary_model == settings.default_general_model
    assert coding_decision.primary_model == settings.default_coding_model
    assert repository_decision.primary_model == settings.default_coding_model_large


def test_inference_records_confidence_latency_and_cost(tmp_path):
    manager, database = build_manager(tmp_path, FakeProvider())
    try:
        result = manager.infer("Explain this", TaskCategory.GENERAL_CONVERSATION)
        assert result.model == "mistral:7b"
        assert result.confidence > 0
        assert result.latency_ms >= 0
        assert manager.performance(10)[0]["model"] == "mistral:7b"
    finally:
        database.close()


def test_inference_falls_back_when_primary_fails(tmp_path):
    provider = FakeProvider({"mistral:7b"})
    manager, database = build_manager(tmp_path, provider)
    try:
        result = manager.infer("Explain this", TaskCategory.GENERAL_CONVERSATION)
        assert result.fallback_used is True
        assert result.model in {"qwen2.5-coder:7b", "llama3:8b"}
    finally:
        database.close()


def test_streaming_inference_emits_incremental_tokens_and_records_result(tmp_path):
    manager, database = build_manager(tmp_path, FakeProvider())
    tokens = []
    try:
        result = manager.infer_stream(
            "Explain this", TaskCategory.GENERAL_CONVERSATION, None, tokens.append,
        )
        assert tokens == ["streamed ", "mistral:7b"]
        assert result.text == "streamed mistral:7b"
        assert manager.performance(10)[0]["model"] == "mistral:7b"
    finally:
        database.close()


def test_streaming_inference_falls_back_only_before_emitting_tokens(tmp_path):
    provider = FakeProvider({"mistral:7b"})
    manager, database = build_manager(tmp_path, provider)
    tokens = []
    try:
        result = manager.infer_stream(
            "Explain this", TaskCategory.GENERAL_CONVERSATION, None, tokens.append,
        )
        assert result.model == "qwen2.5-coder:7b"
        assert tokens == ["streamed ", "qwen2.5-coder:7b"]
    finally:
        database.close()


def test_inference_uses_fast_model_override_for_a_verified_general_answer(tmp_path):
    provider = FakeProvider()
    manager, database = build_manager(tmp_path, provider)
    try:
        result = manager.infer(
            "Review a general fact",
            TaskCategory.GENERAL_CONVERSATION,
            model_override="qwen2.5-coder:7b",
        )

        assert result.model == "qwen2.5-coder:7b"
        assert result.fallback_used is False
        assert provider.calls == ["qwen2.5-coder:7b"]
    finally:
        database.close()


def test_inference_uses_policy_route_when_fast_model_is_unavailable(tmp_path):
    provider = FakeProvider()
    manager, database = build_manager(tmp_path, provider)
    manager._registry.set_availability({"mistral:7b", "llama3:8b"})
    try:
        result = manager.infer(
            "Review a general fact",
            TaskCategory.GENERAL_CONVERSATION,
            model_override="qwen2.5-coder:7b",
        )

        assert result.model == "mistral:7b"
        assert provider.calls == ["mistral:7b"]
    finally:
        database.close()


def test_inference_ignores_unknown_model_override(tmp_path):
    provider = FakeProvider()
    manager, database = build_manager(tmp_path, provider)
    try:
        result = manager.infer(
            "Review a general fact",
            TaskCategory.GENERAL_CONVERSATION,
            model_override="unregistered-model",
        )

        assert result.model == "mistral:7b"
        assert provider.calls == ["mistral:7b"]
    finally:
        database.close()


def test_context_optimizer_bounds_prompt():
    assert ContextOptimizer(10).optimize("0123456789abcdef").endswith("[context truncated]")


def test_model_registry_exposes_capabilities_and_availability():
    registry = StaticModelRegistry([
        ModelDefinition(
            "llama3.1:8b", (TaskCategory.PLANNING,),
            capabilities=("mission reasoning", "planning"),
        ),
    ])
    health = ModelHealthService(FakeProvider(), registry)
    result = health.check()
    assert result[0].available is False
    assert registry.availability()["llama3.1:8b"] is False
    assert health.registry()[0]["capabilities"] == ["mission reasoning", "planning"]


def test_router_keeps_fallbacks_when_health_check_is_unavailable():
    registry = StaticModelRegistry([
        ModelDefinition("primary", (TaskCategory.CODING,)),
        ModelDefinition("fallback", (TaskCategory.GENERAL_CONVERSATION,)),
    ])
    registry.set_availability(set())
    decision = RoutingPolicyService(registry).decide(TaskCategory.CODING)
    assert decision.primary_model == "primary"
    assert decision.fallback_models == ("fallback",)


@pytest.mark.parametrize(
    ("prompt", "expected"),
    [
        ("analyze project dependencies", TaskCategory.REPOSITORY_ANALYSIS),
        ("design system architecture", TaskCategory.ARCHITECTURE),
        ("verify validation results", TaskCategory.VERIFICATION),
        ("reflect on hallucination", TaskCategory.REFLECTION),
        ("what breaks when this depends on another service", TaskCategory.IMPACT_ANALYSIS),
        ("repair and recover the failure", TaskCategory.REPAIR_REASONING),
        ("summarize what we learned about consciousness", TaskCategory.CONSCIOUSNESS_SUMMARY),
        ("create an embedding", TaskCategory.EMBEDDINGS),
        ("search the knowledge graph", TaskCategory.KNOWLEDGE_GRAPH_SEARCH),
        ("summarize the execution result", TaskCategory.EXECUTION_SUMMARY),
        ("classify memory", TaskCategory.MEMORY_CLASSIFICATION),
        ("generate a function schema tool", TaskCategory.TOOL_GENERATION),
    ],
)
def test_task_classifier_routes_specialized_categories(prompt, expected):
    assert TaskClassifier().classify("question", prompt) == expected


def test_confidence_scorer_handles_empty_and_uncertain_responses():
    scorer = ConfidenceScorer()
    assert scorer.score("  ", TaskCategory.GENERAL_CONVERSATION, "question") == 0.0
    assert scorer.score(
        "I don't know the answer", TaskCategory.GENERAL_CONVERSATION, "question",
    ) < scorer.score("Here is a useful answer", TaskCategory.GENERAL_CONVERSATION, "question")


class ScenarioProvider:
    def __init__(self, streams=None, failures=None):
        self.streams = streams or {}
        self.failures = set(failures or ())
        self.calls = []

    async def generate(self, request):
        self.calls.append(request.model)
        if request.model in self.failures:
            raise TimeoutError("provider timed out")
        return ModelResponse(f"{request.model} response", request.model)

    async def generate_stream(self, request):
        self.calls.append(request.model)
        if request.model in self.failures:
            raise TimeoutError("provider timed out")
        for item in self.streams.get(request.model, ["streamed response"]):
            if isinstance(item, BaseException):
                raise item
            yield item


def test_streaming_inference_handles_unsupported_offline_and_unavailable_models(tmp_path):
    class NonStreamingProvider:
        async def generate(self, request):
            return ModelResponse("response", request.model)

    manager, database = build_manager(tmp_path, NonStreamingProvider())
    try:
        with pytest.raises(RuntimeError, match="does not support streaming"):
            manager.infer_stream(
                "Explain", TaskCategory.GENERAL_CONVERSATION, None, lambda _token: None,
            )
    finally:
        database.close()

    manager, database = build_manager(tmp_path, ScenarioProvider())
    manager._registry.set_availability(set())
    try:
        result = manager.infer_stream(
            "Explain", TaskCategory.GENERAL_CONVERSATION, None, lambda _token: None,
        )
        assert result.fallback_used is True
        assert result.text.startswith("Offline fallback:")
    finally:
        database.close()


def test_streaming_inference_covers_override_empty_tokens_and_timeout_after_output(tmp_path):
    provider = ScenarioProvider(
        streams={
            "qwen2.5-coder:7b": ["", "answer from override"],
        },
    )
    manager, database = build_manager(tmp_path, provider)
    tokens = []
    try:
        result = manager.infer_stream(
            "Review", TaskCategory.GENERAL_CONVERSATION, None, tokens.append,
            model_override="qwen2.5-coder:7b",
        )
        assert result.model == "qwen2.5-coder:7b"
        assert tokens == ["answer from override"]
    finally:
        database.close()

    provider = ScenarioProvider(
        streams={"mistral:7b": ["partial output", TimeoutError("stream timed out")]},
    )
    manager, database = build_manager(tmp_path, provider)
    try:
        with pytest.raises(TimeoutError, match="stream timed out"):
            manager.infer_stream(
                "Explain", TaskCategory.GENERAL_CONVERSATION, None, lambda _token: None,
            )
        assert provider.calls == ["mistral:7b"]
    finally:
        database.close()


def test_streaming_inference_retries_after_empty_primary_and_fails_after_all_models(tmp_path):
    provider = ScenarioProvider(streams={"mistral:7b": ["", "  "]})
    manager, database = build_manager(tmp_path, provider)
    try:
        result = manager.infer_stream(
            "Explain", TaskCategory.GENERAL_CONVERSATION, None, lambda _token: None,
        )
        assert result.model == "qwen2.5-coder:7b"
        assert result.fallback_used is True
    finally:
        database.close()

    models = {"mistral:7b", "qwen2.5-coder:7b", "llama3:8b"}
    provider = ScenarioProvider(failures=models)
    manager, database = build_manager(tmp_path, provider)
    try:
        with pytest.raises(RuntimeError, match="all models unavailable"):
            manager.infer_stream(
                "Explain", TaskCategory.GENERAL_CONVERSATION, None, lambda _token: None,
            )
        assert set(provider.calls) == models
    finally:
        database.close()


def test_inference_covers_debate_and_rejects_all_failed_candidates(tmp_path):
    provider = ScenarioProvider()
    manager, database = build_manager(tmp_path, provider)
    try:
        result = manager.infer(
            "Explain", TaskCategory.GENERAL_CONVERSATION, debate=True,
        )
        assert len(result.compared_models) == 2
        assert len(provider.calls) == 2
    finally:
        database.close()

    provider = ScenarioProvider(
        failures={"mistral:7b", "qwen2.5-coder:7b", "llama3:8b"},
    )
    manager, database = build_manager(tmp_path, provider)
    try:
        with pytest.raises(RuntimeError, match="all models unavailable"):
            manager.infer(
                "Explain", TaskCategory.GENERAL_CONVERSATION, debate=True,
            )
    finally:
        database.close()


def test_inference_uses_offline_fallback_when_no_models_are_available(tmp_path):
    manager, database = build_manager(tmp_path, ScenarioProvider())
    manager._registry.set_availability(set())
    try:
        result = manager.infer("Explain", TaskCategory.GENERAL_CONVERSATION)
        assert result.fallback_used is True
        assert result.estimated_cost == 0.0
        assert result.text.startswith("Offline fallback:")
    finally:
        database.close()
