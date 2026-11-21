from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class VerificationReport:
    confidence: float
    evidence: tuple[dict[str, Any], ...]
    verification_result: str
    risk_level: str
    recommended_action: str
    model: str | None = None
    latency_ms: float | None = None
    checks: tuple[dict[str, Any], ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "confidence": self.confidence,
            "evidence": list(self.evidence),
            "verification_result": self.verification_result,
            "risk_level": self.risk_level,
            "recommended_action": self.recommended_action,
            "model": self.model,
            "latency_ms": self.latency_ms,
            "checks": list(self.checks),
            "metadata": self.metadata,
        }
