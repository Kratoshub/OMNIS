import json
import re

from app.intelligence.models import TaskCategory
from app.verification.models import VerificationReport


class VerificationAgent:
    """Validates claims and proposals using evidence-aware and general-knowledge checks."""

    MODEL_TASK = TaskCategory.VERIFICATION

    def __init__(self, intelligence, general_knowledge_model: str | None = None):
        self._intelligence = intelligence
        self._general_knowledge_model = general_knowledge_model

    @staticmethod
    def _parse_review(text: str) -> dict:
        cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
        decoder = json.JSONDecoder()
        for index, character in enumerate(cleaned):
            if character != "{":
                continue
            try:
                value, _ = decoder.raw_decode(cleaned[index:])
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                return value
        return {}

    def verify(
        self,
        claim: str,
        *,
        evidence: list[dict] | tuple[dict, ...] = (),
        subject: str = "claim",
        operation: str = "validate",
    ) -> VerificationReport:
        if not claim.strip():
            raise ValueError("claim must not be empty")
        normalized = tuple(item for item in evidence if isinstance(item, dict))
        checks = self._checks(claim, normalized, subject, operation)
        evidence_count = len(normalized)
        deterministic_risk = self._risk(checks, evidence_count)
        model_text = ""
        model = None
        latency = None
        confidence = min(0.35, self._confidence(evidence_count, checks))
        if deterministic_risk == "high":
            model_text = "Skipped: deterministic checks found insufficient claim support."
        else:
            prompt = (
                f"Verify this {subject} for OMNIS.\nClaim or proposal:\n{claim}\n\n"
                f"Evidence:\n{normalized[:20]}\n\n"
                "Assess only what the evidence supports. Identify contradictions, missing "
                "evidence, and unsafe assumptions. Return a concise verification assessment."
            )
            try:
                result = self._intelligence.infer(prompt, self.MODEL_TASK)
                model_text = result.text
                confidence = min(result.confidence, self._confidence(evidence_count, checks))
                model = result.model
                latency = result.latency_ms
            except (RuntimeError, ValueError, OSError, TimeoutError) as exc:
                model_text = ""
                confidence = min(0.35, self._confidence(evidence_count, checks))
                model = None
                latency = None
                checks = (*checks, {
                    "name": "verification_model",
                    "passed": False,
                    "detail": str(exc),
                })
                deterministic_risk = "high"
        if deterministic_risk == "high":
            verification_result = "insufficient_evidence"
            recommendation = "Gather the missing evidence before presenting this as verified."
        elif deterministic_risk == "medium":
            verification_result = "verified_with_risk"
            recommendation = "Present the result with its uncertainty and review the flagged risks."
        else:
            verification_result = "verified"
            recommendation = "Proceed; retain the cited evidence with the result."
        return VerificationReport(
            confidence=round(max(0.0, min(1.0, confidence)), 3),
            evidence=normalized,
            verification_result=verification_result,
            risk_level=deterministic_risk,
            recommended_action=recommendation,
            model=model,
            latency_ms=latency,
            checks=checks,
            metadata={"subject": subject, "operation": operation, "model_assessment": model_text},
        )

    def validate_repository_claim(self, claim: str, evidence=()):
        return self.verify(claim, evidence=evidence, subject="repository claim",
                            operation="repository_analysis")

    def validate_coding_plan(self, claim: str, evidence=()):
        return self.verify(claim, evidence=evidence, subject="coding plan",
                            operation="plan_review")

    def validate_patch(self, claim: str, evidence=()):
        return self.verify(claim, evidence=evidence, subject="patch",
                            operation="patch_review")

    def validate_repair(self, claim: str, evidence=()):
        return self.verify(claim, evidence=evidence, subject="repair suggestion",
                            operation="repair_review")

    def validate_impact(self, claim: str, evidence=()):
        return self.verify(claim, evidence=evidence, subject="impact analysis",
                            operation="impact_review")

    def verify_general_knowledge(
        self,
        question: str,
        answer: str,
        conversation_history: str = "",
    ) -> dict:
        if not question.strip() or not answer.strip():
            raise ValueError("question and answer must not be empty")
        history_block = (
            f"Recent Conversation Context:\n{conversation_history.strip()[-1200:]}\n\n"
            if conversation_history and conversation_history.strip()
            else ""
        )
        prompt = (
            "Review this educational answer using general domain knowledge only "
            "(plus the provided recent conversation context if present). "
            "Do not require repository, user-memory, or mission evidence. Check for "
            "clear factual errors, unsupported certainty, and misleading omissions. "
            "Approve helpful conversational, follow-up (using the conversation context), "
            "concise, and educational answers with verdict 'supported' and confidence >= 0.85 "
            "unless there is a clear factual error or fabrication. "
            "If uncertain due to a clear factual contradiction, return verdict 'uncertain'. "
            "Return exactly one JSON object with keys "
            "verdict (supported, unsupported, or uncertain), confidence (0 to 1), "
            "and reason (short string).\n\n"
            f"{history_block}Question:\n{question}\n\nAnswer:\n{answer}"
        )
        try:
            if self._general_knowledge_model:
                result = self._intelligence.infer(
                    prompt,
                    self.MODEL_TASK,
                    model_override=self._general_knowledge_model,
                )
            else:
                result = self._intelligence.infer(prompt, self.MODEL_TASK)
            assessment = self._parse_review(result.text)
        except (RuntimeError, ValueError, OSError, TimeoutError) as exc:
            return {
                "verification_passed": False,
                "verification_result": "unverified",
                "risk_level": "high",
                "source": "general_knowledge_review",
                "confidence": 0.0,
                "recommended_action": "Retry after the verification model is available.",
                "metadata": {"reason": f"Review failed: {type(exc).__name__}."},
            }
        if not isinstance(assessment, dict):
            assessment = {}
        verdict = assessment.get("verdict")
        review_confidence = assessment.get("confidence")
        verified = (
            verdict == "supported"
            and isinstance(review_confidence, (int, float))
            and not isinstance(review_confidence, bool)
            and review_confidence >= 0.75
            and result.confidence >= 0.7
        )
        return {
            "verification_passed": verified,
            "verification_result": "verified" if verified else "unverified",
            "risk_level": "low" if verified else "high",
            "source": "general_knowledge_review",
            "confidence": round(min(
                result.confidence,
                float(review_confidence) if isinstance(review_confidence, (int, float))
                and not isinstance(review_confidence, bool) else 0.0,
            ), 3),
            "recommended_action": (
                "Present as general knowledge."
                if verified else
                "Revise or qualify the answer; the review did not establish sufficient confidence."
            ),
            "metadata": {
                "reason": assessment.get("reason", "The review response was not valid JSON."),
                "model": result.model,
                "latency_ms": result.latency_ms,
            },
        }

    def verify_identity(self, question: str, answer: str, identity: dict) -> dict:
        if not question.strip() or not answer.strip():
            raise ValueError("question and answer must not be empty")
        prompt = (
            "Review whether this natural-language answer is faithful to the supplied "
            "verified OMNIS identity registry. The registry is the sole authority for "
            "OMNIS creator, project identity, origin, meaning, vision, and mission. "
            "Reject contradictions, invented identity facts, or unsupported specifics. "
            "Return exactly one JSON object with verdict (supported, unsupported, or "
            "uncertain), confidence (0 to 1), and reason (short string).\n\n"
            f"Question:\n{question}\n\nAnswer:\n{answer}\n\n"
            f"Verified identity registry:\n{json.dumps(identity, ensure_ascii=False)}"
        )
        try:
            if self._general_knowledge_model:
                result = self._intelligence.infer(
                    prompt,
                    self.MODEL_TASK,
                    model_override=self._general_knowledge_model,
                )
            else:
                result = self._intelligence.infer(prompt, self.MODEL_TASK)
            assessment = self._parse_review(result.text)
        except (RuntimeError, ValueError, OSError, TimeoutError) as exc:
            return {
                "verification_passed": False,
                "verification_result": "unverified",
                "risk_level": "high",
                "source": "identity_registry_review",
                "confidence": 0.0,
                "recommended_action": "Retry after the identity review model is available.",
                "metadata": {"reason": f"Review failed: {type(exc).__name__}."},
            }
        if not isinstance(assessment, dict):
            assessment = {}
        confidence = assessment.get("confidence")
        verified = (
            assessment.get("verdict") == "supported"
            and isinstance(confidence, (int, float))
            and not isinstance(confidence, bool)
            and 0.75 <= confidence <= 1.0
            and result.confidence >= 0.7
        )
        return {
            "verification_passed": verified,
            "verification_result": "verified" if verified else "unverified",
            "risk_level": "low" if verified else "high",
            "source": "identity_registry_review",
            "confidence": round(min(
                result.confidence,
                float(confidence) if isinstance(confidence, (int, float))
                and not isinstance(confidence, bool) else 0.0,
            ), 3),
            "recommended_action": (
                "Answer is consistent with the verified identity registry."
                if verified else
                "Revise or qualify the answer; it was not verified against the identity registry."
            ),
            "metadata": {
                "reason": assessment.get(
                    "reason", "The review response was not valid JSON.",
                ),
                "model": result.model,
                "latency_ms": result.latency_ms,
            },
        }

    @staticmethod
    def _checks(claim: str, evidence: tuple[dict, ...], subject: str,
                operation: str) -> tuple[dict, ...]:
        text = claim.lower()
        claims = tuple(line.strip() for line in claim.splitlines() if line.strip())
        supported_claims = {
            item["claim"].strip().casefold()
            for item in evidence
            if isinstance(item.get("claim"), str)
        }
        checks = [
            {
                "name": "claim_present",
                "passed": bool(claim.strip()),
                "detail": "The proposed claim is non-empty.",
            },
            {
                "name": "evidence_attached",
                "passed": bool(evidence),
                "detail": f"{len(evidence)} evidence item(s) attached.",
            },
            {
                "name": "claim_support",
                "passed": bool(claims) and all(
                    item.casefold() in supported_claims for item in claims
                ),
                "detail": "Evidence explicitly identifies every claim it supports.",
            },
        ]
        if subject in {"patch", "coding plan", "repair suggestion"}:
            checks.append({
                "name": "change_scope_identified",
                "passed": any(token in text for token in ("file", "test", "command", "patch")),
                "detail": "The proposal identifies an actionable scope.",
            })
        if operation in {"repository_analysis", "impact_review"}:
            checks.append({
                "name": "repository_artifacts_present",
                "passed": any(item.get("kind") in {"file", "symbol", "route", "repository_file"}
                              for item in evidence),
                "detail": "Repository artifacts support the analysis.",
            })
        return tuple(checks)

    @staticmethod
    def _risk(checks: tuple[dict, ...], evidence_count: int) -> str:
        if any(
            item["name"] == "claim_support" and not item["passed"]
            for item in checks
        ):
            return "high"
        failed = sum(not bool(item["passed"]) for item in checks)
        if evidence_count == 0 or failed >= 2:
            return "high"
        if failed:
            return "medium"
        return "low"

    @staticmethod
    def _confidence(evidence_count: int, checks: tuple[dict, ...]) -> float:
        passed = sum(bool(item["passed"]) for item in checks)
        claim_supported = any(
            item["name"] == "claim_support" and item["passed"]
            for item in checks
        )
        if claim_supported:
            return min(0.95, 0.72 + min(evidence_count, 5) * 0.03 + passed * 0.03)
        return min(0.95, 0.35 + min(evidence_count, 10) * 0.04 + passed * 0.08)
