import asyncio
from datetime import UTC, datetime

import pytest

from app.config import Settings
from app.domain.ports import ModelResponse
from app.hardware import (
    TIER_PROFILES, HardwareInfo, ModelTier, models_to_pull, select_tier,
)
from app.intelligence.cascade import CascadePolicy, ComplexityEstimator
from app.intelligence.models import ModelDefinition, TaskCategory
from app.intelligence.services import (
    ContextOptimizer, InferenceManager, RoutingPolicyService, StaticModelRegistry,
)


# ---- hardware tiers -------------------------------------------------------------
@pytest.mark.parametrize(("ram", "vram", "tier"), [
    (8, 0, ModelTier.LITE), (12, 4, ModelTier.LITE), (16, 0, ModelTier.STANDARD),
    (8, 8, ModelTier.STANDARD), (32, 0, ModelTier.PLUS), (16, 16, ModelTier.PLUS),
])
def test_select_tier(ram, vram, tier):
    assert select_tier(HardwareInfo(ram_gb=ram, vram_gb=vram, cpu_count=8)) == tier


def test_every_tier_profile_overrides_the_same_settings_fields():
    fields = [set(profile) for profile in TIER_PROFILES.values()]
    assert fields[0] == fields[1] == fields[2]
    assert fields[0] <= set(Settings.model_fields)


def test_standard_tier_keeps_shipped_defaults():
    assert TIER_PROFILES[ModelTier.STANDARD]["default_general_model"] == \
        Settings(_env_file=None, model_tier="standard").default_general_model


def test_lite_tier_applies_small_models_but_explicit_choice_wins():
    lite = Settings(_env_file=None, model_tier="lite")
    assert lite.default_general_model == "llama3.2:3b"
    explicit = Settings(_env_file=None, model_tier="lite", default_general_model="my-model:1b")
    assert explicit.default_general_model == "my-model:1b"
    assert explicit.default_coding_model == "qwen2.5-coder:1.5b"


def test_models_to_pull_lists_only_missing_models():
    missing = models_to_pull(ModelTier.LITE, {"llama3.2:3b", "mxbai-embed-large:latest"},
                             "mxbai-embed-large")
    assert "llama3.2:3b" not in missing and "mxbai-embed-large" not in missing
    assert "qwen2.5-coder:1.5b" in missing


# ---- cascade ---------------------------------------------------------------------
def test_complexity_orders_simple_below_hard():
    estimator = ComplexityEstimator()
    simple = estimator.estimate("hi")
    hard = estimator.estimate(
        "Explain why this design has a trade-off, then compare two options step by step "
        "and debug the migration? ```def f(): pass```",
    )
    assert simple < 0.3 <= hard


def test_cascade_only_escalates_when_weak_complex_and_target_available():
    policy = CascadePolicy("big")
    hard = "Explain why and compare the trade-off, then debug the architecture step by step?"
    up = {"big": True}
    assert policy.should_escalate(prompt=hard, confidence=0.4, primary_model="small", available=up)
    assert not policy.should_escalate(prompt=hard, confidence=0.9, primary_model="small", available=up)
    assert not policy.should_escalate(prompt="hi", confidence=0.4, primary_model="small", available=up)
    assert not policy.should_escalate(prompt=hard, confidence=0.4, primary_model="small",
                                      available={"big": False})
    assert not policy.should_escalate(prompt=hard, confidence=0.4, primary_model="big", available=up)


class ScriptedProvider:
    def __init__(self, replies):
        self.replies, self.calls = replies, []

    async def generate(self, request):
        self.calls.append(request.model)
        reply = self.replies[request.model]
        if isinstance(reply, Exception):
            raise reply
        return ModelResponse(text=reply, model=request.model)


class Repo:
    def __init__(self):
        self.recorded = []

    def record(self, result):
        self.recorded.append(result)

    def list(self, limit):
        return []


def build(provider, cascade):
    registry = StaticModelRegistry([
        ModelDefinition("small", (TaskCategory.GENERAL_CONVERSATION,)),
        ModelDefinition("big", ()),
    ])
    registry.set_availability({"small", "big"})
    repo = Repo()
    manager = InferenceManager(provider, registry, RoutingPolicyService(registry), repo,
                               ContextOptimizer(), cascade=cascade)
    return manager, repo


HARD_PROMPT = "Explain why and compare the trade-off, then debug the architecture step by step?"
GOOD = "A detailed and well-reasoned answer that clearly explains the trade-offs involved here."


def test_weak_small_answer_escalates_to_big_model_and_keeps_better_answer():
    provider = ScriptedProvider({"small": "ok", "big": GOOD})
    manager, repo = build(provider, CascadePolicy("big"))
    result = manager.infer(HARD_PROMPT, TaskCategory.GENERAL_CONVERSATION)
    assert provider.calls == ["small", "big"]
    assert result.model == "big" and result.text == GOOD
    assert result.fallback_used and result.compared_models == ("small", "big")


def test_good_small_answer_is_not_escalated():
    provider = ScriptedProvider({"small": GOOD, "big": "unused"})
    manager, _ = build(provider, CascadePolicy("big"))
    result = manager.infer(HARD_PROMPT, TaskCategory.GENERAL_CONVERSATION)
    assert provider.calls == ["small"] and result.model == "small"


def test_escalation_failure_keeps_small_answer():
    provider = ScriptedProvider({"small": "ok", "big": ConnectionError("down")})
    manager, _ = build(provider, CascadePolicy("big"))
    result = manager.infer(HARD_PROMPT, TaskCategory.GENERAL_CONVERSATION)
    assert result.model == "small" and result.text == "ok"


def test_no_cascade_means_old_behaviour():
    provider = ScriptedProvider({"small": "ok", "big": GOOD})
    manager, _ = build(provider, None)
    result = manager.infer(HARD_PROMPT, TaskCategory.GENERAL_CONVERSATION)
    assert provider.calls == ["small"] and result.model == "small"
