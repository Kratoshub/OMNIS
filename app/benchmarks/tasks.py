from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TASKS_FILE = Path(__file__).with_name("tasks.json")
CATEGORIES = ("grounded_qa", "abstention", "tool_call", "coding", "planning")


@dataclass(frozen=True)
class BenchmarkTask:
    id: str
    category: str
    prompt: str
    checks: tuple[dict[str, Any], ...]
    system: str | None = None
    tier: str = "standard"


def load_tasks(
    path: Path = TASKS_FILE, categories: set[str] | None = None, tiers: set[str] | None = None,
) -> list[BenchmarkTask]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    tasks = [
        BenchmarkTask(
            id=item["id"], category=item["category"], prompt=item["prompt"],
            checks=tuple(item["checks"]), system=item.get("system"),
            tier=item.get("tier", "standard"),
        )
        for item in raw
    ]
    unknown = {task.category for task in tasks} - set(CATEGORIES)
    if unknown:
        raise ValueError(f"unknown benchmark categories: {sorted(unknown)}")
    if len({task.id for task in tasks}) != len(tasks):
        raise ValueError("benchmark task ids must be unique")
    return [
        task for task in tasks
        if (categories is None or task.category in categories)
        and (tiers is None or task.tier in tiers)
    ]


_HARNESS = r"""
import json, sys
src, fn, cases = json.load(sys.stdin)
ns = {}
exec(compile(src, "<generated>", "exec"), ns)
f = ns[fn]
bad = 0
for args, expected in cases:
    try:
        if f(*args) != expected:
            bad += 1
    except Exception:
        bad += 1
print(json.dumps({"failed": bad, "total": len(cases)}))
"""


def run_python_tests(output: str, function: str, cases: list[list[Any]], timeout: float = 10.0) -> bool:
    """Execute model-generated code against test cases in an isolated subprocess.

    Isolation is best-effort (separate interpreter, empty cwd, scrubbed env, timeout); this only
    runs during an explicit benchmark invocation, never as part of normal OMNIS operation.
    """
    import subprocess
    import sys
    import tempfile

    fenced = re.search(r"```(?:python)?\s*(.*?)```", output, re.DOTALL)
    source = fenced.group(1) if fenced else output
    try:
        with tempfile.TemporaryDirectory() as workdir:
            completed = subprocess.run(  # noqa: S603
                [sys.executable, "-I", "-c", _HARNESS],
                input=json.dumps([source, function, cases]), capture_output=True, text=True,
                timeout=timeout, cwd=workdir, env={"SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")},
                check=False,
            )
        data = json.loads(completed.stdout.strip().splitlines()[-1])
        return completed.returncode == 0 and data["failed"] == 0 and data["total"] == len(cases)
    except (subprocess.TimeoutExpired, json.JSONDecodeError, IndexError, KeyError, OSError):
        return False


def _extract_json(text: str) -> Any:
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else text
    start, end = candidate.find("{"), candidate.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object found")
    return json.loads(candidate[start:end + 1])


def score_task(task: BenchmarkTask, output: str) -> tuple[float, list[str]]:
    """Return (score in [0,1], failed-check descriptions). Each check is weighted equally."""
    failures: list[str] = []
    lowered = output.lower()
    for check in task.checks:
        kind = check["type"]
        ok = False
        if kind == "contains_any":
            ok = any(value.lower() in lowered for value in check["values"])
        elif kind == "contains_all":
            ok = all(value.lower() in lowered for value in check["values"])
        elif kind == "not_contains":
            ok = not any(value.lower() in lowered for value in check["values"])
        elif kind == "regex":
            ok = re.search(check["pattern"], output, re.IGNORECASE | re.DOTALL) is not None
        elif kind == "min_numbered_steps":
            ok = len(re.findall(r"^\s*(?:\d+[.)]|[-*])\s+\S", output, re.MULTILINE)) >= check["count"]
        elif kind == "python_tests":
            ok = run_python_tests(output, check["function"], check["cases"])
        elif kind == "json_keys":
            try:
                data = _extract_json(output)
                ok = isinstance(data, dict) and all(key in data for key in check["keys"])
                if ok and "equals" in check:
                    ok = all(data.get(key) == value for key, value in check["equals"].items())
            except ValueError:
                ok = False
        else:
            raise ValueError(f"unknown check type: {kind}")
        if not ok:
            failures.append(f"{kind}: {check.get('description', '')}".strip())
    score = (len(task.checks) - len(failures)) / len(task.checks) if task.checks else 0.0
    return score, failures
