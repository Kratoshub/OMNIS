"""OMNIS benchmark harness: a fixed, deterministic yardstick for model/layer quality.

Every score is computed by plain code (no LLM judge), so results are reproducible and
comparable across hardware tiers, models and OMNIS versions.
"""
from app.benchmarks.runner import BenchmarkReport, TaskResult, run_benchmark
from app.benchmarks.tasks import BenchmarkTask, load_tasks

__all__ = ["BenchmarkReport", "BenchmarkTask", "TaskResult", "load_tasks", "run_benchmark"]
