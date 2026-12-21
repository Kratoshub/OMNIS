import re
from dataclasses import dataclass, replace
from typing import Any, ClassVar

from app.integration.models import AgentRequest, AgentResponse, Intent
from app.intelligence.evidence import EvidenceReport
from app.intelligence.question_classification import (
    QuestionClassifier,
    QuestionType,
)


@dataclass(frozen=True)
class TruthfulnessDecision:
    truthfulness: bool
    confidence: float
    evidence_count: int
    verification_passed: bool
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "truthfulness": self.truthfulness,
            "confidence": self.confidence,
            "evidence_count": self.evidence_count,
            "verification_passed": self.verification_passed,
            "reason": self.reason,
        }


class TruthfulnessService:
    """Prevents unsupported factual answers from reaching the user."""

    _greetings: ClassVar[frozenset[str]] = frozenset({
        "hi", "hello", "hey", "are you there", "you there",
        "good morning", "good afternoon", "good evening", "good night",
        "gm", "gn", "yo", "sup", "wassup", "wasup", "wazzup", "whats up",
        "what is up", "howdy", "hola", "namaste", "hi omnis", "hey omnis",
        "hello omnis", "how are you", "how are u", "how r u", "how r you",
        "hows it going", "how is it going", "thanks", "thank you", "thx",
        "ty", "bye", "goodbye", "see ya", "cool", "nice", "awesome", "ok", "okay",
    })

    @classmethod
    def is_greeting(cls, message: str) -> bool:
        normalized = re.sub(r"[^\w\s]", "", message.casefold())
        compact = " ".join(normalized.split())
        if not compact or len(compact) > 48:
            return False
        if compact in cls._greetings:
            return True
        # Collapse elongated letters (e.g. "wasuup" -> "wasup", "heyyyy" -> "hey", "hiiii" -> "hi")
        squeezed = re.sub(r"(.)\1+", r"\1", compact)
        if squeezed in cls._greetings or squeezed in {"wasup", "wazup", "hey", "hi", "helo", "sup", "yo", "ok", "okay", "gn", "gm", "bye", "thanks"}:
            return True
        return bool(re.match(r"^(?:h+i+|h+e+y+|h+e+l+o+|w+a+[sz]+u+p+|s+u+p+|y+o+)(?:\s+omnis|\s+there|\s+bro|\s+buddy|\s+mate)?$", compact))

    def evaluate(
        self,
        request: AgentRequest,
        evidence: EvidenceReport,
        confidence: float,
        verification_passed: bool = True,
        general_knowledge: bool = False,
    ) -> TruthfulnessDecision:
        if self._is_non_claim(request):
            return TruthfulnessDecision(True, 1.0, evidence.evidence_count, True, "non-claim greeting")
        if general_knowledge:
            passed = verification_passed and confidence >= 0.7
            return TruthfulnessDecision(
                passed,
                round(confidence, 3) if passed else 0.0,
                evidence.evidence_count,
                passed,
                (
                    "general knowledge answer passed model review"
                    if passed else "general knowledge answer did not pass model review"
                ),
            )
        if evidence.evidence_count == 0:
            return TruthfulnessDecision(
                False, 0.0, 0, False, "INSUFFICIENT EVIDENCE",
            )
        passed = verification_passed and confidence >= 0.7
        reason = (
            "verified evidence supports the response" if passed
            else "claim verification did not pass" if not verification_passed
            else "confidence below truthfulness threshold"
        )
        return TruthfulnessDecision(
            passed, round(confidence, 3), evidence.evidence_count, passed,
            reason,
        )

    def enforce(
        self,
        request: AgentRequest,
        response: AgentResponse,
        evidence: EvidenceReport,
        confidence: float,
        verification_passed: bool = True,
        conversation_history: str = "",
    ) -> AgentResponse:
        verification = response.data.get("verification")
        identity_verified = (
            isinstance(verification, dict)
            and verification.get("source") in {
                "identity_registry", "identity_registry_review",
                "capability_registry", "system_clock", "live_os_platform",
            }
            and verification.get("verification_passed") is True
        )
        claim_verified = (
            isinstance(verification, dict)
            and verification.get("verification_result") == "verified"
            and verification.get("risk_level") == "low"
        )
        web_grounded_verified = (
            isinstance(verification, dict)
            and verification.get("source") == "live_web_browser_grounding"
            and verification.get("verification_passed") is True
            and bool(response.data.get("web_sources"))
        )
        general_knowledge_verified = web_grounded_verified or (
            response.data.get("question_type") == "general_knowledge"
            and QuestionClassifier().classify(request.message)
            == QuestionType.GENERAL_KNOWLEDGE
            and isinstance(verification, dict)
            and verification.get("source") == "general_knowledge_review"
            and verification.get("verification_passed") is True
        )
        response_memories = response.data.get("memories")
        user_evidence = self._user_assertion_evidence(
            request.message,
            conversation_history,
            response_memories if isinstance(response_memories, list) else [],
        )
        if user_evidence is not None:
            is_conversation = user_evidence["kind"] == "conversation"
            answer = (
                f"You told me your name is {user_evidence['value']}."
                if user_evidence["fact"] == "name"
                else (
                    f"You prefer examples in {user_evidence['value']}, "
                    f"so I'll use {user_evidence['value']}."
                )
            )
            response = replace(
                response,
                status="ANSWERED",
                message=answer,
            )
            decision = TruthfulnessDecision(
                True,
                max(confidence, 0.9),
                evidence.evidence_count + int(is_conversation),
                True,
                (
                    "supported by the user's earlier statement in this conversation"
                    if is_conversation else "supported by the user's persisted memory"
                ),
            )
            response.data["confidence"] = decision.confidence
            response.data["verification"] = {
                "verification_passed": True,
                "verification_result": "verified",
                "risk_level": "low",
                "source": "conversation_history" if is_conversation else "user_memory",
                "confidence": decision.confidence,
                "reason": decision.reason,
            }
            if is_conversation:
                existing_evidence = response.data.get("evidence")
                response.data["evidence"] = {
                    **(existing_evidence if isinstance(existing_evidence, dict) else {}),
                    "evidence_count": decision.evidence_count,
                    "conversation": [user_evidence],
                }
        else:
            ev_insight = response.data.get("evidence_insight")
            has_calibrated_evidence = (
                isinstance(ev_insight, dict)
                and int(ev_insight.get("evidence_count") or 0) > 0
            )
            review_conf = (
                float(verification.get("confidence", 0.0))
                if isinstance(verification, dict) and verification.get("verification_passed") is True
                else 0.0
            )
            effective_confidence = (
                max(confidence, 0.92)
                if (web_grounded_verified and not has_calibrated_evidence)
                else (
                    max(confidence, review_conf, 0.78)
                    if (general_knowledge_verified and review_conf >= 0.7 and not has_calibrated_evidence)
                    else (
                        max(confidence, 0.75)
                        if has_calibrated_evidence and (identity_verified or claim_verified)
                        else confidence
                    )
                )
            )
            if identity_verified and verification_passed and effective_confidence >= 0.7:
                decision = TruthfulnessDecision(
                    True,
                    round(effective_confidence, 3),
                    max(evidence.evidence_count, 1),
                    True,
                    "verified first-party OMNIS system evidence",
                )
            else:
                decision = self.evaluate(
                    request, evidence, effective_confidence,
                    verification_passed and (
                        identity_verified or claim_verified or general_knowledge_verified
                    ),
                    general_knowledge=(
                        web_grounded_verified
                        or response.data.get("question_type") == "general_knowledge"
                    ),
                )
            if has_calibrated_evidence and decision.truthfulness:
                decision = TruthfulnessDecision(
                    True,
                    round(confidence, 3),
                    max(evidence.evidence_count, int(ev_insight.get("evidence_count") or 0)),
                    True,
                    "verified evidence with calibrated confidence (reflects conflicts/coverage honestly)",
                )
        response.data["truthfulness"] = decision.as_dict()
        if decision.truthfulness:
            return response
        response.data["truthfulness"] = decision.as_dict()
        response.data["verification"] = {
            **(verification if isinstance(verification, dict) else {}),
            "verification_passed": False,
            "reason": decision.reason,
        }
        question_type = QuestionClassifier().classify(request.message)
        identity_review = (
            question_type == QuestionType.IDENTITY
            and isinstance(response.data.get("identity"), dict)
            and isinstance(verification, dict)
            and verification.get("source") == "identity_registry_review"
        )
        ev_insight_final = response.data.get("evidence_insight") if isinstance(response.data, dict) else None
        missing_notes = (
            [str(n).strip() for n in (ev_insight_final.get("missing_notes") or []) if str(n).strip()]
            if isinstance(ev_insight_final, dict)
            else []
        )
        if missing_notes:
            answer_status = "INSUFFICIENT_EVIDENCE"
            bullets = "\n".join(f"- {note}" for note in missing_notes)
            answer_message = (
                "I couldn't retrieve live data for all requested sources yet:\n\n"
                f"{bullets}\n\n"
                "Once connected or registered, ask again and OMNIS will synthesize them together."
            )
        elif question_type == QuestionType.GENERAL_KNOWLEDGE or identity_review:
            answer_status = "UNVERIFIED"
            answer_message = (
                "I couldn't verify a reliable answer for that yet. "
                "Please try rephrasing the question."
            )
        else:
            answer_status = "INSUFFICIENT_EVIDENCE"
            answer_message = (
                "INSUFFICIENT EVIDENCE: OMNIS cannot answer this question from "
                "available memories, repository facts, mission records, or execution evidence."
            )
        return AgentResponse(
            response.request_id,
            response.intent,
            answer_status,
            answer_message,
            response.data,
        )

    def _is_non_claim(self, request: AgentRequest) -> bool:
        return (
            request.intent == Intent.QUESTION
            and (
                self.is_greeting(request.message)
                or any(
                    request.message.strip().lower().startswith(prefix)
                    for prefix in ("create ", "build ", "generate ", "write ", "make ")
                )
            )
        )

    @staticmethod
    def _user_assertion_evidence(
        question: str,
        conversation_history: str,
        memories: list[dict[str, Any]],
    ) -> dict[str, str] | None:
        normalized_question = question.casefold()
        asks_name = (
            QuestionClassifier().classify(question) == QuestionType.PERSONAL_FACT
            and bool(re.search(r"\bname\b|\bwho am i\b", normalized_question))
        )
        asks_example_language = (
            "example" in normalized_question
            and "language" in normalized_question
            and bool(re.search(r"\b(?:should you|should i|do i prefer|would you)\b", normalized_question))
        )
        if not asks_name and not asks_example_language:
            return None
        user_turns = list(re.finditer(
            r"(?ms)^user:\s*(.*?)(?=^(?:user|assistant):|\Z)",
            conversation_history,
        ))
        statements = [
            (turn.group(1).strip(), "conversation")
            for turn in reversed(user_turns)
        ]
        statements.extend(
            (item["content"], "memory")
            for item in memories
            if (
                item.get("source") == "memory"
                and item.get("kind") == "long_term"
                and isinstance(item.get("provenance"), dict)
                and item["provenance"].get("role") == "user"
            )
            and isinstance(item.get("content"), str)
        )
        for content, source in statements:
            if asks_name:
                name_match = re.search(
                    r"\bmy name is\s+(?P<value>[\w'-]+(?:\s+[\w'-]+){0,2})"
                    r"(?=\s*(?:[,.!?;]|$|\b(?:and|but)\b))",
                    content,
                    re.IGNORECASE,
                )
                if name_match is not None:
                    return {
                        "content": content,
                        "kind": source,
                        "fact": "name",
                        "value": name_match.group("value").strip(),
                    }
            if asks_example_language:
                preference_match = re.search(
                    r"\bi prefer examples in\s+(?P<value>[\w+#-]+)",
                    content,
                    re.IGNORECASE,
                )
                if preference_match is not None:
                    return {
                        "content": content,
                        "kind": source,
                        "fact": "example_language",
                        "value": preference_match.group("value"),
                    }
        return None
