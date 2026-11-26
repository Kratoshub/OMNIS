from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

from app.benchmarks.tasks import BenchmarkTask, score_task
from app.domain.ports import ModelProvider, ModelRequest


@dataclass
class TaskResult:
    task_id: str
    category: str
    score: float
    latency_ms: float
    failures: list[str] = field(default_factory=list)
    error: str | None = None
    output_preview: str = ""


@dataclass
class BenchmarkReport:
    model: str
    started_at: str
    results: list[TaskResult]

    @property
    def overall(self) -> float:
        return sum(r.score for r in self.results) / len(self.results) if self.results else 0.0

    def by_category(self) -> dict[str, float]:
        buckets: dict[str, list[float]] = defaultdict(list)
        for result in self.results:
            buckets[result.category].append(result.score)
        return {name: sum(scores) / len(scores) for name, scores in sorted(buckets.items())}

    @property
    def median_latency_ms(self) -> float:
        values = sorted(r.latency_ms for r in self.results)
        return values[len(values) // 2] if values else 0.0

    def to_dict(self) -> dict:
        return {
            "model": self.model, "started_at": self.started_at,
            "overall": round(self.overall, 4),
            "by_category": {k: round(v, 4) for k, v in self.by_category().items()},
            "median_latency_ms": round(self.median_latency_ms, 1),
            "results": [asdict(r) for r in self.results],
        }

    def to_markdown(self) -> str:
        lines = [
            f"# OMNIS benchmark: `{self.model}`", "",
            f"- Run: {self.started_at}",
            f"- Overall: **{self.overall:.0%}**   Median latency: {self.median_latency_ms:.0f} ms", "",
            "| Category | Score |", "|---|---|",
            *[f"| {name} | {score:.0%} |" for name, score in self.by_category().items()],
            "", "| Task | Score | Latency | Failed checks |", "|---|---|---|---|",
        ]
        for r in self.results:
            note = r.error or "; ".join(r.failures) or "-"
            lines.append(f"| {r.task_id} | {r.score:.0%} | {r.latency_ms:.0f} ms | {note} |")
        return "\n".join(lines) + "\n"


async def run_benchmark(
    provider: ModelProvider, model: str, tasks: Sequence[BenchmarkTask],
    max_output_tokens: int = 512, clock: Callable[[], float] = time.perf_counter,
) -> BenchmarkReport:
    """Run tasks sequentially. A provider failure scores 0 for that task but never aborts the run."""
    results: list[TaskResult] = []
    for task in tasks:
        started = clock()
        try:
            response = await provider.generate(ModelRequest(
                prompt=task.prompt, model=model, system=task.system,
                max_output_tokens=max_output_tokens,
            ))
        except Exception as exc:  # noqa: BLE001 - benchmark must survive any provider failure
            results.append(TaskResult(
                task.id, task.category, 0.0, (clock() - started) * 1000,
                error=f"{type(exc).__name__}: {exc}",
            ))
            continue
        latency = (clock() - started) * 1000
        score, failures = score_task(task, response.text)
        results.append(TaskResult(
            task.id, task.category, score, latency, failures,
            output_preview=response.text.strip().replace("\n", " ")[:120],
        ))
    return BenchmarkReport(model=model, started_at=datetime.now(UTC).isoformat(timespec="seconds"),
                           results=results)
