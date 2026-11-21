import time
from uuid import uuid4

from app.intelligence.models import TaskCategory
from app.orchestration.models import AgentStep, OrchestrationResult


class MultiAgentOrchestrationService:
    """Runs a deterministic, auditable handoff chain for one user request."""

    _pipeline = (
        ("mission", TaskCategory.PLANNING, "define mission, goals, constraints, and desired outcome"),
        ("knowledge", TaskCategory.RETRIEVAL, "identify relevant memories, knowledge, and prior decisions"),
        ("repository", TaskCategory.REPOSITORY_ANALYSIS, "identify repository facts, files, symbols, and dependencies"),
        ("coding", TaskCategory.CODING, "propose the implementation or concrete technical change"),
        ("verification", TaskCategory.VERIFICATION, "check correctness, risks, and missing evidence"),
        ("repair", TaskCategory.REPAIR_REASONING, "identify recovery actions for any detected failure or gap"),
        ("reflection", TaskCategory.REFLECTION, "reflect on all evidence, repairs, uncertainty, contradictions, and assumptions"),
    )

    def __init__(self, intelligence, database):
        self._intelligence = intelligence
        self._database = database

    def orchestrate(
        self,
        prompt: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        context: str = "",
    ) -> OrchestrationResult:
        if not prompt.strip():
            raise ValueError("prompt must not be empty")
        started = time.perf_counter()
        request_id = str(uuid4())
        shared = context.strip() or "No additional context was supplied."
        steps: list[AgentStep] = []
        evidence: list[dict] = []
        reflections: list[dict] = []
        verifications: list[dict] = []

        for agent, task, responsibility in self._pipeline:
            handoff = (
                f"Original request:\n{prompt}\n\n"
                f"Shared context:\n{shared[-12000:]}\n\n"
                f"Your responsibility as the {agent} agent:\n{responsibility}\n"
                "Return a concise, evidence-aware contribution. Do not claim that "
                "tools or changes were executed. Mark uncertainty explicitly."
            )
            result = self._intelligence.infer(handoff, task)
            step_evidence = ({
                "agent": agent,
                "task": task.value,
                "model": result.model,
                "confidence": result.confidence,
                "source": "agent_output",
            },)
            step = AgentStep(
                agent=agent, task=task.value, model=result.model,
                output=result.text, confidence=result.confidence,
                latency_ms=result.latency_ms, evidence=step_evidence,
            )
            steps.append(step)
            evidence.extend(step_evidence)
            shared += f"\n\n[{agent} handoff]\n{result.text}"
            if agent == "verification":
                verifications.append({
                    "agent": agent, "status": "reviewed",
                    "confidence": result.confidence, "output": result.text,
                })
            if agent == "reflection":
                reflections.append({
                    "agent": agent, "status": "reflected",
                    "confidence": result.confidence, "output": result.text,
                })

        final = steps[-1]
        confidence = min(step.confidence for step in steps)
        duration_ms = (time.perf_counter() - started) * 1000
        result = OrchestrationResult(
            request_id=request_id, response=final.output, confidence=confidence,
            steps=tuple(steps), evidence=tuple(evidence),
            reflections=tuple(reflections), verifications=tuple(verifications),
            duration_ms=duration_ms,
        )
        telemetry_id = self._database.record_orchestration(result, user_id, project_id)
        return OrchestrationResult(**{**result.__dict__, "telemetry_id": telemetry_id})

    def history(self, limit: int = 100, user_id: str | None = None) -> list[dict]:
        return self._database.list_orchestration_history(limit, user_id)
