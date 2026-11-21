import re
from dataclasses import dataclass
from typing import Any, ClassVar

from app.integration.models import Intent


@dataclass(frozen=True)
class InitiativeAssessment:
    assumptions: tuple[str, ...]
    confidence: float
    execution_ready: bool
    blockers: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "assumptions": list(self.assumptions),
            "confidence": self.confidence,
            "confidence_basis": (
                "Rule-based estimate from request specificity; not calibrated against outcomes."
            ),
            "execution_ready": self.execution_ready,
            "readiness_scope": (
                "The request is specific enough to proceed with defaults; workspace readiness "
                "and human approval are handled separately."
            ),
            "blockers": list(self.blockers),
            "disclosure": self.disclosure,
            "action": (
                "Proceeding automatically."
                if self.execution_ready else "Clarification required."
            ),
        }

    @property
    def disclosure(self) -> str:
        assumptions = "\n".join(f"- {item}" for item in self.assumptions)
        if not assumptions:
            assumptions = "- No assumptions are needed."
        confidence = (
            f"{round(self.confidence * 100)}% "
            "(rule-based estimate; not calibrated against outcomes)"
        )
        if self.execution_ready:
            action = "Proceeding automatically."
        else:
            action = "Clarification needed: " + "; ".join(self.blockers)
        return f"Assumptions:\n{assumptions}\n\nConfidence: {confidence}\n\nAction: {action}"

    def execution_brief(self, goal: str) -> str:
        if not self.assumptions:
            return goal
        assumptions = "\n".join(f"- {item}" for item in self.assumptions)
        return f"{goal}\n\nImplementation assumptions:\n{assumptions}"


class InitiativeService:
    """Turns underspecified but actionable requests into disclosed execution defaults."""

    _leading_action = re.compile(
        r"^\s*(?:please\s+)?(?:build|create|generate|make|develop|implement)\s+"
        r"(?:(?:me|us)\s+)?(?:(?:a|an|the)\s+)?",
        re.IGNORECASE,
    )
    _empty_targets: ClassVar[frozenset[str]] = frozenset({
        "", "it", "this", "that", "something", "a project", "project",
        "an app", "app",
    })

    def assess(
        self,
        message: str,
        intent: Intent,
        *,
        project_available: bool = True,
    ) -> InitiativeAssessment:
        if intent == Intent.ANALYZE_PROJECT:
            if not project_available:
                return InitiativeAssessment(
                    assumptions=(),
                    confidence=0.0,
                    execution_ready=False,
                    blockers=(
                        "Select or register the repository you want me to analyze.",
                    ),
                )
            return InitiativeAssessment(
                assumptions=(
                    "Analyze the selected repository's indexed files, symbols, and dependencies.",
                    "Report findings grounded in the available repository evidence.",
                ),
                confidence=0.94,
                execution_ready=True,
                blockers=(),
            )
        if intent not in {Intent.CODE_CHANGE, Intent.CREATE_PLAN}:
            return InitiativeAssessment((), 1.0, True, ())

        target = self._target(message)
        if target.casefold().strip(" .!?") in self._empty_targets:
            return InitiativeAssessment(
                assumptions=(),
                confidence=0.0,
                execution_ready=False,
                blockers=("What would you like me to build or change?",),
            )

        lowered = target.casefold()
        if "portfolio" in lowered:
            assumptions = (
                "Create a personal portfolio website.",
                "Use a modern, responsive layout.",
                "Include About, Projects, and Contact sections.",
                "Use sensible placeholder content where personal details are missing.",
                "Add or run relevant project checks without bypassing approval.",
            )
            confidence = 0.92
        elif any(term in lowered for term in ("todo", "to-do", "task app")):
            assumptions = (
                "Use a React frontend, following the existing project stack if present.",
                "Persist items in browser local storage unless a backend is already configured.",
                "Support create, view, update, and delete operations.",
                "Make the interface responsive and add or run relevant checks.",
            )
            confidence = 0.9
        elif "dashboard" in lowered:
            assumptions = (
                "Create a responsive dashboard with clear summary cards and useful visual hierarchy.",
                "Use the existing project stack and established design patterns.",
                "Use sample data rather than inventing live integrations or credentials.",
                "Add or run relevant project checks without bypassing approval.",
            )
            confidence = 0.88
        else:
            assumptions = (
                "Preserve the existing project stack and conventions where available.",
                "Make the result responsive and accessible.",
                "Use clearly labeled sample content when required information is unavailable.",
                "Add or run relevant project checks without bypassing approval.",
            )
            confidence = 0.78

        return InitiativeAssessment(
            assumptions=assumptions,
            confidence=confidence,
            execution_ready=True,
            blockers=(),
        )

    @classmethod
    def _target(cls, message: str) -> str:
        target = cls._leading_action.sub("", message)
        target = re.sub(
            r"^project\s+(?:called|named)\s+['\"][^'\"]+['\"]\s+and\s+",
            "",
            target,
            flags=re.IGNORECASE,
        )
        target = re.sub(r"\s+", " ", target)
        return target.strip(" \t\r\n.,!?;:")
