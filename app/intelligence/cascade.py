"""Model cascade: answer with the primary (small) model, escalate only when it looks necessary.

Escalation costs latency, so it triggers only when BOTH hold:
  * the primary answer's confidence is below ``threshold``, and
  * the request looks complex enough (``min_complexity``) to benefit from a bigger model.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_REASONING_WORDS = (
    "why", "how", "compare", "trade-off", "tradeoff", "explain", "design", "architecture",
    "step by step", "analyze", "analyse", "debug", "optimi", "refactor", "migrate",
)


class ComplexityEstimator:
    """Cheap, deterministic 0..1 estimate of how hard a request is for a small model."""

    def estimate(self, prompt: str) -> float:
        text = prompt.lower()
        score = 0.0
        score += min(len(prompt) / 4000, 0.35)                       # long prompts
        score += min(sum(w in text for w in _REASONING_WORDS) * 0.12, 0.36)
        score += 0.15 if "```" in prompt or re.search(r"\bdef |\bclass |=>|function\b", prompt) else 0
        score += min(len(re.findall(r"\?|\band then\b|\bafter that\b|\b\d+[.)]\s", text)) * 0.05, 0.14)
        return round(min(score, 1.0), 3)


@dataclass(frozen=True)
class CascadePolicy:
    escalation_model: str | None
    threshold: float = 0.7
    min_complexity: float = 0.3
    estimator: ComplexityEstimator = ComplexityEstimator()  # noqa: RUF009 - stateless

    def should_escalate(
        self, *, prompt: str, confidence: float, primary_model: str, available: dict[str, bool],
    ) -> bool:
        target = self.escalation_model
        if not target or target == primary_model or not available.get(target, False):
            return False
        return (
            confidence < self.threshold
            and self.estimator.estimate(prompt) >= self.min_complexity
        )
