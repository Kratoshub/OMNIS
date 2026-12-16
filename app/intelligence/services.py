from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable

import httpx

from app.domain.ports import ModelRequest
from app.intelligence.models import (
    InferenceResult,
    ModelDefinition,
    ModelHealth,
    RoutingDecision,
    TaskCategory,
)

logger = logging.getLogger("omnis.intelligence")


class StaticModelRegistry:
    def __init__(self, models: list[ModelDefinition]):
        merged: dict[str, ModelDefinition] = {}
        for model in models:
            existing = merged.get(model.name)
            if existing is None:
                merged[model.name] = model
            else:
                merged[model.name] = ModelDefinition(
                    name=model.name,
                    specialties=tuple(dict.fromkeys(existing.specialties + model.specialties)),
                    enabled=existing.enabled or model.enabled,
                    estimated_cost_per_1k_tokens=max(
                        existing.estimated_cost_per_1k_tokens,
                        model.estimated_cost_per_1k_tokens,
                    ),
                    capabilities=tuple(dict.fromkeys(existing.capabilities + model.capabilities)),
                )
        self._models = merged
        self._availability = {name: True for name in self._models}

    def get(self, model: str) -> ModelDefinition:
        return self._models[model]

    def list(self) -> list[ModelDefinition]:
        return list(self._models.values())

    def enabled(self) -> list[ModelDefinition]:
        return [model for model in self._models.values() if model.enabled]

    def set_availability(self, available: set[str]) -> None:
        self._availability = {
            name: name in available for name in self._models
        }

    def is_available(self, model: str) -> bool:
        return self._availability.get(model, False)

    def availability(self) -> dict[str, bool]:
        return dict(self._availability)


class TaskClassifier:
    def classify(self, intent: str, prompt: str = "") -> TaskCategory:
        text = f"{intent} {prompt}".lower()
        if any(word in text for word in ("refactor", "restructure", "cleanup code")):
            return TaskCategory.CODE_REFACTORING
        if any(word in text for word in ("repository", "analyze project", "dependency", "codebase")):
            return TaskCategory.REPOSITORY_ANALYSIS
        if any(word in text for word in ("architecture", "architectural", "design system")):
            return TaskCategory.ARCHITECTURE
        if any(word in text for word in ("plan", "planning", "decompose", "roadmap")):
            return TaskCategory.PLANNING
        if any(word in text for word in ("verify", "verification", "validate", "test result")):
            return TaskCategory.VERIFICATION
        if any(word in text for word in ("reflect", "reflection", "hallucination")):
            return TaskCategory.REFLECTION
        if any(word in text for word in ("impact", "what breaks", "depends on")):
            return TaskCategory.IMPACT_ANALYSIS
        if any(word in text for word in ("repair", "fix failure", "recover")):
            return TaskCategory.REPAIR_REASONING
        if any(word in text for word in ("consciousness", "what have we learned")):
            return TaskCategory.CONSCIOUSNESS_SUMMARY
        if any(word in text for word in ("embedding", "embed")):
            return TaskCategory.EMBEDDINGS
        if any(word in text for word in ("knowledge graph", "graph search", "retrieve")):
            return TaskCategory.KNOWLEDGE_GRAPH_SEARCH
        if any(word in text for word in ("summary", "summarize", "execution result")):
            return TaskCategory.EXECUTION_SUMMARY
        if any(word in text for word in ("memory", "classify memory")):
            return TaskCategory.MEMORY_CLASSIFICATION
        if any(word in text for word in ("tool", "function schema", "tool generation")):
            return TaskCategory.TOOL_GENERATION
        if any(word in text for word in ("code", "coding", "implement", "debug", "html", "python")):
            return TaskCategory.CODING
        return TaskCategory.GENERAL_CONVERSATION


class ConfidenceScorer:
    def score(self, text: str, task: TaskCategory, prompt: str) -> float:
        if not text.strip():
            return 0.0
        score = 0.65
        if len(text.strip()) >= 40:
            score += 0.1
        if task.value.replace("_", " ") in text.lower():
            score += 0.05
        if "i don't know" in text.lower() or "cannot answer" in text.lower():
            score -= 0.3
        return max(0.0, min(1.0, score))


class ContextOptimizer:
    def __init__(self, max_prompt_chars: int = 24000):
        self._max_prompt_chars = max_prompt_chars

    def optimize(self, prompt: str) -> str:
        if len(prompt) <= self._max_prompt_chars:
            return prompt
        return prompt[:self._max_prompt_chars] + "\n[context truncated]"


class RoutingPolicyService:
    def __init__(self, registry: StaticModelRegistry):
        self._registry = registry
        self._routes = {}
        for model in registry.enabled():
            for specialty in model.specialties:
                self._routes.setdefault(specialty, model.name)

    def decide(self, task: TaskCategory) -> RoutingDecision:
        primary = self._routes[task]
        available = self._registry.availability()
        if not available.get(primary, True):
            replacement = next(
                (model.name for model in self._registry.enabled()
                 if available.get(model.name, True) and task in model.specialties),
                primary,
            )
            primary = replacement
        is_embedding_task = task == TaskCategory.EMBEDDINGS
        fallback = tuple(
            model.name for model in self._registry.enabled()
            if model.name != primary
            and available.get(model.name, True)
            and (is_embedding_task or TaskCategory.EMBEDDINGS not in model.specialties)
        )
        if not fallback:
            fallback = tuple(
                model.name for model in self._registry.enabled()
                if model.name != primary
                and (is_embedding_task or TaskCategory.EMBEDDINGS not in model.specialties)
            )
        decision = RoutingDecision(task, primary, fallback, f"policy route for {task.value}", 0.9)
        logger.info("model route task=%s primary=%s fallback=%s", task.value, primary, fallback)
        return decision


class ResponseEvaluator:
    def evaluate(self, text: str, prompt: str, task: TaskCategory) -> dict[str, float | str]:
        confidence = ConfidenceScorer().score(text, task, prompt)
        return {"confidence": confidence, "length": len(text), "task": task.value,
                "usable": bool(text.strip())}


class ModelHealthService:
    def __init__(self, provider, registry: StaticModelRegistry):
        self._provider = provider
        self._registry = registry

    async def check_async(self) -> list[ModelHealth]:
        models = self._registry.enabled()
        try:
            started = time.perf_counter()
            available_names = await self._provider.available_models()
            normalized_names = {
                name.removesuffix(":latest") for name in available_names
            }
            latency = (time.perf_counter() - started) * 1000
            results = [
                ModelHealth(
                    model.name, (
                        model.name in available_names
                        or model.name.removesuffix(":latest") in normalized_names
                    ), latency,
                    None if (
                        model.name in available_names
                        or model.name.removesuffix(":latest") in normalized_names
                    ) else "model is not installed",
                    model.capabilities, time.time(),
                )
                for model in models
            ]
        except (OSError, RuntimeError, TimeoutError, ValueError, httpx.HTTPError) as exc:
            results = [
                ModelHealth(model.name, False, None, str(exc), model.capabilities, time.time())
                for model in models
            ]
        self._registry.set_availability({item.model for item in results if item.available})
        return results

    def check(self) -> list[ModelHealth]:
        return asyncio.run(self.check_async())

    def registry(self) -> list[dict[str, object]]:
        availability = self._registry.availability()
        return [
            {
                "model": model.name,
                "enabled": model.enabled,
                "available": availability.get(model.name, False),
                "capabilities": list(model.capabilities),
                "specialties": [task.value for task in model.specialties],
            }
            for model in self._registry.list()
        ]


class InferenceManager:
    def __init__(self, provider, registry: StaticModelRegistry, policy: RoutingPolicyService,
                 repository, optimizer: ContextOptimizer | None = None, cascade=None,
                 omniroute_engine=None):
        self._provider = provider
        self._registry = registry
        self._policy = policy
        self._repository = repository
        self._optimizer = optimizer or ContextOptimizer()
        self._evaluator = ResponseEvaluator()
        self._cascade = cascade
        self._omniroute_engine = omniroute_engine
        self._last_availability_probe = 0.0

    def _refresh_availability_if_needed(self, candidates: list[str]) -> dict[str, bool]:
        available = self._registry.availability()
        if any(available.get(candidate, False) for candidate in candidates):
            return available
        probe_fn = getattr(self._provider, "available_models", None)
        if probe_fn is None:
            return available
        now = time.monotonic()
        if now - self._last_availability_probe < 5.0:
            return available
        self._last_availability_probe = now
        try:
            available_names = asyncio.run(probe_fn())
            normalized_names = {
                name.removesuffix(":latest") for name in available_names
            }
            matched = {
                model.name
                for model in self._registry.enabled()
                if model.name in available_names
                or model.name.removesuffix(":latest") in normalized_names
            }
            if matched:
                self._registry.set_availability(matched)
                logger.info(
                    "refreshed live Ollama model availability count=%d",
                    len(matched),
                )
        except Exception as exc:  # noqa: BLE001
            logger.debug("live Ollama availability refresh skipped: %s", exc)
        return self._registry.availability()

    def set_omniroute_engine(self, engine) -> None:
        self._omniroute_engine = engine

    def _offline_fallback(self, prompt: str, task: TaskCategory, model: str) -> InferenceResult:
        fallback_text = (
            "Offline fallback: no Ollama model is currently available, so this response is "
            "generated locally without live model inference. Use this output only as a "
            "deterministic placeholder while the model layer is unavailable."
        )
        evaluation = self._evaluator.evaluate(fallback_text, prompt, task)
        result = InferenceResult(
            text=fallback_text,
            model=model,
            task=task,
            confidence=float(evaluation["confidence"]),
            latency_ms=0.0,
            estimated_cost=0.0,
            fallback_used=True,
            compared_models=(model,),
            evaluation=evaluation,
        )
        self._repository.record(result)
        return result

    def route(self, task: TaskCategory) -> RoutingDecision:
        return self._policy.decide(task)

    def performance(self, limit: int = 100) -> list[dict]:
        return self._repository.list(limit)

    async def _generate(
        self,
        model: str,
        prompt: str,
        system: str | None,
        max_output_tokens: int,
        images: tuple[str, ...] = (),
    ):
        return await self._provider.generate(
            ModelRequest(prompt, model, system, max_output_tokens, images),
        )

    def infer_stream(
        self,
        prompt: str,
        task: TaskCategory,
        system: str | None,
        on_token: Callable[[str], None],
        *,
        model_override: str | None = None,
        max_output_tokens: int = 4096,
        images: tuple[str, ...] = (),
    ) -> InferenceResult:
        stream = getattr(self._provider, "generate_stream", None)
        if stream is None:
            raise RuntimeError("the configured model provider does not support streaming")
        decision = self._policy.decide(task)
        prompt = self._optimizer.optimize(prompt)
        available = self._registry.availability()
        configured_override = next(
            (
                model.name for model in self._registry.enabled()
                if model.name == model_override and available.get(model.name, False)
            ),
            None,
        )
        primary_model = configured_override or decision.primary_model
        fallback_models = list(decision.fallback_models)
        if configured_override:
            fallback_models = [
                model for model in (decision.primary_model, *fallback_models)
                if model != primary_model
            ]
        started = time.perf_counter()
        if (
            self._omniroute_engine is not None
            and not images
            and self._omniroute_engine.is_inference_ready()
        ):
            try:
                role = "coding" if task in {
                    TaskCategory.CODING,
                    TaskCategory.ARCHITECTURE,
                    TaskCategory.CODE_REFACTORING,
                    TaskCategory.REPOSITORY_ANALYSIS,
                } else "general"
                gw = self._omniroute_engine.complete_via_gateway(
                    prompt=prompt,
                    system=system,
                    role=role,
                    max_tokens=max_output_tokens,
                    on_token=on_token,
                )
                text = str(gw.get("text") or "").strip()
                if text:
                    used_model = str(gw.get("model") or "omniroute-gateway")
                    evaluation = self._evaluator.evaluate(text, prompt, task)
                    result = InferenceResult(
                        text=text,
                        model=used_model,
                        task=task,
                        confidence=float(evaluation["confidence"]),
                        latency_ms=(time.perf_counter() - started) * 1000,
                        estimated_cost=0.0,
                        fallback_used=False,
                        compared_models=(used_model,),
                        evaluation=evaluation,
                    )
                    self._repository.record(result)
                    return result
            except Exception as exc:  # noqa: BLE001
                self._omniroute_engine.record_gateway_fallback(exc, local_model_name=primary_model)
        failed = 0
        available = self._refresh_availability_if_needed([primary_model, *fallback_models])
        if not any(available.get(candidate, False) for candidate in [primary_model, *fallback_models]):
            return self._offline_fallback(prompt, task, primary_model)
        for model in [primary_model, *fallback_models]:
            chunks: list[str] = []
            try:
                async def consume(
                    selected_model: str, selected_chunks: list[str],
                ) -> None:
                    async for token in stream(
                        ModelRequest(
                            prompt, selected_model, system, max_output_tokens, images,
                        ),
                    ):
                        if token:
                            selected_chunks.append(token)
                            on_token(token)

                asyncio.run(consume(model, chunks))
            except (OSError, RuntimeError, TimeoutError, ValueError, httpx.HTTPError):
                failed += 1
                if chunks:
                    raise
                continue
            text = "".join(chunks).strip()
            if not text:
                failed += 1
                continue
            evaluation = self._evaluator.evaluate(text, prompt, task)
            result = InferenceResult(
                text=text,
                model=model,
                task=task,
                confidence=float(evaluation["confidence"]),
                latency_ms=(time.perf_counter() - started) * 1000,
                estimated_cost=len(prompt + text) / 4000
                * self._registry.get(model).estimated_cost_per_1k_tokens,
                fallback_used=model != primary_model or failed > 0,
                compared_models=(model,),
                evaluation=evaluation,
            )
            self._repository.record(result)
            logger.info(
                "streaming inference completed task=%s model=%s latency_ms=%.1f "
                "fallback=%s",
                task.value, model, result.latency_ms, result.fallback_used,
            )
            return result
        raise RuntimeError(f"all models unavailable for task {task.value}")

    def infer(self, prompt: str, task: TaskCategory, system: str | None = None,
              debate: bool = False, *, model_override: str | None = None,
              max_output_tokens: int = 4096,
              images: tuple[str, ...] = ()) -> InferenceResult:
        decision = self._policy.decide(task)
        prompt = self._optimizer.optimize(prompt)
        available = self._registry.availability()
        configured_override = next(
            (
                model.name for model in self._registry.enabled()
                if model.name == model_override and available.get(model.name, False)
            ),
            None,
        )
        primary_model = (
            configured_override or decision.primary_model
        )
        fallback_models = list(decision.fallback_models)
        if configured_override:
            fallback_models = [
                model for model in (decision.primary_model, *fallback_models)
                if model != primary_model
            ]
        logger.info(
            "inference route selected task=%s primary=%s fallback=%s",
            task.value, primary_model, tuple(fallback_models),
        )
        if (
            self._omniroute_engine is not None
            and not images
            and not debate
            and self._omniroute_engine.is_inference_ready()
        ):
            gw_started = time.perf_counter()
            try:
                role = "coding" if task in {
                    TaskCategory.CODING,
                    TaskCategory.ARCHITECTURE,
                    TaskCategory.CODE_REFACTORING,
                    TaskCategory.REPOSITORY_ANALYSIS,
                } else "general"
                gw = self._omniroute_engine.complete_via_gateway(
                    prompt=prompt,
                    system=system,
                    role=role,
                    max_tokens=max_output_tokens,
                )
                text = str(gw.get("text") or "").strip()
                if text:
                    used_model = str(gw.get("model") or "omniroute-gateway")
                    evaluation = self._evaluator.evaluate(text, prompt, task)
                    result = InferenceResult(
                        text=text,
                        model=used_model,
                        task=task,
                        confidence=float(evaluation["confidence"]),
                        latency_ms=(time.perf_counter() - gw_started) * 1000,
                        estimated_cost=0.0,
                        fallback_used=False,
                        compared_models=(used_model,),
                        evaluation=evaluation,
                    )
                    self._repository.record(result)
                    return result
            except Exception as exc:  # noqa: BLE001
                self._omniroute_engine.record_gateway_fallback(exc, local_model_name=primary_model)
        available = self._refresh_availability_if_needed([primary_model, *fallback_models])
        if not any(available.get(candidate, False) for candidate in [primary_model, *fallback_models]):
            return self._offline_fallback(prompt, task, primary_model)
        candidates = [primary_model]
        if debate:
            candidates.append(
                fallback_models[0] if fallback_models else primary_model
            )
        started = time.perf_counter()
        responses = []
        failed = 0
        for model in candidates:
            try:
                responses.append((model, asyncio.run(self._generate(
                    model, prompt, system, max_output_tokens, images,
                ))))
            except (OSError, RuntimeError, TimeoutError, ValueError, httpx.HTTPError):
                failed += 1
        if not responses and not debate:
            for model in fallback_models:
                try:
                    responses.append((model, asyncio.run(self._generate(
                        model, prompt, system, max_output_tokens, images,
                    ))))
                    break
                except (OSError, RuntimeError, TimeoutError, ValueError, httpx.HTTPError):
                    failed += 1
        if not responses:
            raise RuntimeError(f"all models unavailable for task {task.value}")
        model, response = max(
            responses,
            key=lambda item: self._evaluator.evaluate(item[1].text, prompt, task)["confidence"],
        )
        escalated = False
        if self._cascade and not debate:
            current = float(self._evaluator.evaluate(response.text, prompt, task)["confidence"])
            if self._cascade.should_escalate(
                prompt=prompt, confidence=current, primary_model=model, available=available,
            ):
                try:
                    stronger = asyncio.run(self._generate(
                        self._cascade.escalation_model, prompt, system, max_output_tokens, images,
                    ))
                except (OSError, RuntimeError, TimeoutError, ValueError, httpx.HTTPError):
                    stronger = None  # keep the small model's answer
                if stronger is not None and stronger.text.strip():
                    responses.append((self._cascade.escalation_model, stronger))
                    escalated = True
                    model, response = max(
                        responses,
                        key=lambda item: self._evaluator.evaluate(
                            item[1].text, prompt, task,
                        )["confidence"],
                    )
                    logger.info("cascade escalated task=%s from=%s to=%s",
                                task.value, primary_model, self._cascade.escalation_model)
        evaluation = self._evaluator.evaluate(response.text, prompt, task)
        result = InferenceResult(
            text=response.text.strip(), model=model, task=task,
            confidence=float(evaluation["confidence"]),
            latency_ms=(time.perf_counter() - started) * 1000,
            estimated_cost=len(prompt + response.text) / 4000
            * self._registry.get(model).estimated_cost_per_1k_tokens,
            fallback_used=model != primary_model or failed > 0 or escalated,
            compared_models=tuple(item[0] for item in responses),
            evaluation=evaluation,
        )
        self._repository.record(result)
        logger.info(
            "inference completed task=%s model=%s confidence=%.2f latency_ms=%.1f "
            "fallback=%s debate=%s",
            task.value, model, result.confidence, result.latency_ms,
            result.fallback_used, debate,
        )
        return result
