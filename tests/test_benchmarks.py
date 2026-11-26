import asyncio

import pytest

from app.benchmarks import load_tasks, run_benchmark
from app.benchmarks.tasks import BenchmarkTask, score_task
from app.domain.ports import ModelResponse


def task(checks, category="grounded_qa"):
    return BenchmarkTask(id="t", category=category, prompt="p", checks=tuple(checks))


def test_bundled_tasks_are_valid_and_cover_every_category():
    tasks = load_tasks()
    assert len(tasks) >= 10
    assert {t.category for t in tasks} == {
        "grounded_qa", "abstention", "tool_call", "coding", "planning",
    }
    assert all(t.checks for t in tasks)


def test_scoring_checks():
    assert score_task(task([{"type": "contains_any", "values": ["sqlite"]}]), "It uses SQLite.")[0] == 1
    score, failures = score_task(task([
        {"type": "contains_any", "values": ["sqlite"]},
        {"type": "not_contains", "values": ["postgres"]},
    ]), "Postgres")
    assert score == 0 and len(failures) == 2
    steps = "1. a\n2. b\n3. c\n4. d"
    assert score_task(task([{"type": "min_numbered_steps", "count": 4}]), steps)[0] == 1
    assert score_task(task([{"type": "min_numbered_steps", "count": 5}]), steps)[0] == 0


def test_json_check_accepts_fenced_or_prose_wrapped_json_and_rejects_wrong_tool():
    check = [{"type": "json_keys", "keys": ["tool"], "equals": {"tool": "git.status"}}]
    assert score_task(task(check), '```json\n{"tool": "git.status"}\n```')[0] == 1
    assert score_task(task(check), 'Sure! {"tool": "git.status", "arguments": {}} done')[0] == 1
    assert score_task(task(check), '{"tool": "file.read"}')[0] == 0
    assert score_task(task(check), "not json")[0] == 0


def test_every_task_is_passable_and_failable_by_construction():
    """A harness whose tasks nobody can fail (or pass) is useless: guard against that."""
    for item in load_tasks():
        assert score_task(item, "")[0] < 1, f"{item.id} passes on empty output"


class FakeProvider:
    def __init__(self, text="1. x", fail_on=None):
        self.text, self.fail_on, self.calls = text, fail_on, 0

    async def generate(self, request):
        self.calls += 1
        if self.fail_on and self.calls == self.fail_on:
            raise ConnectionError("down")
        return ModelResponse(text=self.text, model=request.model)


def test_runner_survives_provider_errors_and_reports_aggregates():
    tasks = load_tasks()[:3]
    report = asyncio.run(run_benchmark(FakeProvider("sqlite approved", fail_on=2), "fake", tasks))
    assert len(report.results) == 3
    assert report.results[1].error and report.results[1].score == 0
    assert 0 <= report.overall <= 1
    assert "fake" in report.to_markdown()
    assert report.to_dict()["model"] == "fake"


def test_unknown_check_type_fails_loudly():
    with pytest.raises(ValueError, match="unknown check type"):
        score_task(task([{"type": "bogus"}]), "x")


def test_python_tests_check_runs_generated_code_in_isolation():
    from app.benchmarks.tasks import run_python_tests

    good = "```python\ndef add(a, b):\n    return a + b\n```"
    bad = "```python\ndef add(a, b):\n    return a - b\n```"
    loop = "```python\ndef add(a, b):\n    while True:\n        pass\n```"
    cases = [[[1, 2], 3], [[0, 0], 0]]
    assert run_python_tests(good, "add", cases)
    assert not run_python_tests(bad, "add", cases)
    assert not run_python_tests(loop, "add", cases, timeout=1)  # infinite loop is cut off
    assert not run_python_tests("not code at all", "add", cases)


def test_tier_filter_separates_standard_and_hard_tasks():
    standard = load_tasks(tiers={"standard"})
    hard = load_tasks(tiers={"hard"})
    assert standard and hard
    assert {t.id for t in standard}.isdisjoint({t.id for t in hard})
    assert any(c["type"] == "python_tests" for t in hard for c in t.checks)
