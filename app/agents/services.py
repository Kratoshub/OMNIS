import logging
import re
import time
from typing import ClassVar

from app.agents.models import AgentName, AgentOpinion, CollaborationResult
from app.cognition.models import CognitiveLayer, EvidenceExchange
from app.intelligence.models import TaskCategory

logger = logging.getLogger("omnis.agents")


class SpecialistAgent:
    name = "specialist"
    task = TaskCategory.GENERAL_CONVERSATION

    def __init__(self, intelligence):
        self._intelligence = intelligence

    def execute(self, prompt: str, context: str = "") -> AgentOpinion:
        result = self._intelligence.infer(
            f"You are the {self.name} specialist.\n"
            f"Produce your independent contribution for this request. "
            f"Do not claim execution; provide actionable reasoning.\n\n"
            f"Context:\n{context}\n\nRequest:\n{prompt}",
            self.task,
            system=(
                f"You are OMNIS {self.name} agent. Stay within your assignment. "
                "Be concise, explicit about uncertainty, and never invent tool results."
            ),
        )
        return AgentOpinion(self.name, self.task, result)


class ArchitectAgent(SpecialistAgent):
    name = AgentName.ARCHITECT
    task = TaskCategory.ARCHITECTURE


class CodingAgent(SpecialistAgent):
    name = AgentName.CODING
    task = TaskCategory.CODING


class ReviewAgent(SpecialistAgent):
    name = AgentName.REVIEW
    task = TaskCategory.VERIFICATION


class PlannerAgent(SpecialistAgent):
    name = AgentName.PLANNER
    task = TaskCategory.PLANNING


class MemoryAgent(SpecialistAgent):
    name = AgentName.MEMORY
    task = TaskCategory.MEMORY_CLASSIFICATION


class AgentSelector:
    _assignments: ClassVar[dict[TaskCategory, tuple[str, ...]]] = {
        TaskCategory.ARCHITECTURE: (AgentName.ARCHITECT, AgentName.REVIEW),
        TaskCategory.PLANNING: (AgentName.PLANNER, AgentName.ARCHITECT),
        TaskCategory.CODING: (AgentName.CODING, AgentName.REVIEW),
        TaskCategory.CODE_REFACTORING: (AgentName.CODING, AgentName.REVIEW),
        TaskCategory.REPOSITORY_ANALYSIS: (AgentName.ARCHITECT, AgentName.CODING, AgentName.REVIEW),
        TaskCategory.TOOL_GENERATION: (AgentName.CODING, AgentName.REVIEW),
        TaskCategory.VERIFICATION: (AgentName.REVIEW, AgentName.CODING),
        TaskCategory.EXECUTION_SUMMARY: (AgentName.MEMORY, AgentName.REVIEW),
        TaskCategory.MEMORY_CLASSIFICATION: (AgentName.MEMORY,),
        TaskCategory.GENERAL_CONVERSATION: (AgentName.MEMORY,),
    }

    def select(self, task: TaskCategory) -> tuple[str, ...]:
        return self._assignments.get(task, (AgentName.MEMORY,))


class DisagreementDetector:
    def detect(self, opinions: list[AgentOpinion]) -> bool:
        if len(opinions) < 2:
            return False
        token_sets = [
            set(re.findall(r"[a-z0-9]+", opinion.response.text.lower()))
            for opinion in opinions
        ]
        similarities = []
        for index, tokens in enumerate(token_sets):
            for other in token_sets[index + 1:]:
                union = tokens | other
                similarities.append(len(tokens & other) / len(union) if union else 1.0)
        return bool(similarities) and sum(similarities) / len(similarities) < 0.18


class ConsensusEngine:
    def __init__(self, intelligence):
        self._intelligence = intelligence

    def generate(self, prompt: str, opinions: list[AgentOpinion],
                 task: TaskCategory) -> tuple[str, str | None, float]:
        if len(opinions) == 1:
            opinion = opinions[0]
            return opinion.response.text, opinion.response.model, opinion.response.confidence
        evidence = "\n\n".join(
            f"[{opinion.agent} confidence={opinion.response.confidence:.2f}]\n"
            f"{opinion.response.text}"
            for opinion in opinions
        )
        result = self._intelligence.infer(
            f"Produce one consensus response to the original request.\n"
            f"Original request:\n{prompt}\n\nAgent opinions:\n{evidence}\n\n"
            "Resolve contradictions explicitly, keep only supported claims, and provide "
            "the safest actionable answer. Do not claim execution.",
            TaskCategory.ARCHITECTURE if task in {
                TaskCategory.ARCHITECTURE, TaskCategory.PLANNING,
                TaskCategory.REPOSITORY_ANALYSIS,
            } else task,
        )
        return result.text, result.model, result.confidence


class AgentOrchestrator:
    def __init__(self, intelligence, repository, agents: dict[str, SpecialistAgent] | None = None):
        self._intelligence = intelligence
        self._repository = repository
        self._agents = agents or {
            AgentName.ARCHITECT: ArchitectAgent(intelligence),
            AgentName.CODING: CodingAgent(intelligence),
            AgentName.REVIEW: ReviewAgent(intelligence),
            AgentName.PLANNER: PlannerAgent(intelligence),
            AgentName.MEMORY: MemoryAgent(intelligence),
        }
        self._selector = AgentSelector()
        self._disagreement = DisagreementDetector()
        self._consensus = ConsensusEngine(intelligence)
        self._cognitive = None
        self._verification = None

    def set_cognitive_architecture(self, cognitive) -> None:
        self._cognitive = cognitive

    def set_verification_agent(self, verification) -> None:
        self._verification = verification

    def collaborate(self, prompt: str, task: TaskCategory, context: str = "") -> CollaborationResult:
        started = time.perf_counter()
        selected = self._selector.select(task)
        opinions = [self._agents[name].execute(prompt, context) for name in selected]
        disagreement = self._disagreement.detect(opinions)
        response, consensus_model, confidence = self._consensus.generate(prompt, opinions, task)
        result = CollaborationResult(
            task=task, response=response, confidence=confidence,
            selected_agents=selected, opinions=tuple(opinions),
            disagreement=disagreement, consensus_model=consensus_model,
            metadata={"duration_ms": (time.perf_counter() - started) * 1000},
        )
        if self._cognitive is not None:
            exchange = self._cognitive.prepare(prompt, task, context={"evidence": []})
            evidence = tuple(
                EvidenceExchange(
                    source=CognitiveLayer.INTELLIGENCE,
                    kind="agent_opinion",
                    content={
                        "agent": opinion.agent,
                        "model": opinion.response.model,
                        "text": opinion.response.text,
                    },
                    confidence=opinion.response.confidence,
                )
                for opinion in opinions
            )
            exchange = type(exchange)(
                layers=exchange.layers,
                shared_context=exchange.shared_context,
                evidence=evidence,
                reflections=(
                    ({"kind": "disagreement", "detected": True},)
                    if disagreement else ()
                ),
                verifications=(
                    ({"kind": "agent_consensus", "verified": not disagreement},)
                    if task in {TaskCategory.VERIFICATION, TaskCategory.CODING,
                                TaskCategory.CODE_REFACTORING}
                    else ()
                ),
                structured_output=exchange.structured_output,
            )
            result = CollaborationResult(
                **{**result.__dict__, "metadata": {
                    **result.metadata, "cognitive_exchange": exchange.as_dict(),
                }},
            )
        if self._verification is not None:
            report = self._verification.verify(
                result.response,
                evidence=[
                    {
                        "kind": "agent_opinion",
                        "agent": opinion.agent,
                        "model": opinion.response.model,
                        "confidence": opinion.response.confidence,
                    }
                    for opinion in opinions
                ],
                subject="agent collaboration",
                operation="response_review",
            )
            result = CollaborationResult(
                **{**result.__dict__, "metadata": {
                    **result.metadata, "verification": report.as_dict(),
                }},
            )
        telemetry_id = self._repository.record(result, result.metadata["duration_ms"])
        result = CollaborationResult(**{**result.__dict__, "telemetry_id": telemetry_id})
        logger.info(
            "agent collaboration task=%s agents=%s disagreement=%s confidence=%.2f",
            task.value, selected, disagreement, confidence,
        )
        return result

    def benchmark(self, prompts: list[str], task: TaskCategory) -> list[CollaborationResult]:
        return [self.collaborate(prompt, task) for prompt in prompts]

    def telemetry(self, limit: int = 100) -> list[dict]:
        return self._repository.list(limit)
