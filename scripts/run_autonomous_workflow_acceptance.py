from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STAGES = (
    "Mission created",
    "Project created",
    "Context prepared",
    "Files generated",
    "Knowledge updated",
    "Verification performed",
    "Approval requested",
    "Failure recovery handled",
)
SCENARIOS = (
    "portfolio",
    "todo",
    "blog",
    "dashboard",
    "rest-api",
    "repository-analysis",
    "mission-creation",
    "world-awareness",
)


def _read_results(path: Path) -> dict:
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"started_at": None, "stages": list(STAGES), "scenarios": []}


def _complete_results(results: dict) -> list[dict]:
    scenarios = {item["name"]: item for item in results.get("scenarios", [])}
    complete = []
    for name in SCENARIOS:
        current = scenarios.get(name, {"name": name, "stages": {}})
        current_stages = current.get("stages", {})
        current["stages"] = {
            stage: current_stages.get(stage, {
                "status": "FAIL",
                "applicable": True,
                "detail": "Acceptance test did not report this stage.",
            })
            for stage in results.get("stages", [])
        }
        complete.append(current)
    return complete


def _report_markdown(
    scenarios: list[dict], exit_code: int, started_at: str | None,
) -> str:
    generated = datetime.now().astimezone().isoformat(timespec="seconds")
    failures = [
        (scenario["name"], stage, result)
        for scenario in scenarios
        for stage, result in scenario["stages"].items()
        if result["status"] != "PASS"
    ]
    passed = sum(
        result["status"] == "PASS"
        for scenario in scenarios for result in scenario["stages"].values()
    )
    total = sum(len(scenario["stages"]) for scenario in scenarios)
    overall = "PASS" if exit_code == 0 and not failures else "FAIL"
    suite_description = (
        "The suite uses an isolated SQLite database and temporary project roots. "
        "Generated fixtures are deterministic and constrained to standard-library "
        "acceptance checks; no live-model output is executed. Build workflows are "
        "approved only inside this disposable test environment. Read-only scenarios "
        "mark file generation and approval as N/A (recorded as PASS with an explanation)."
    )
    lines = [
        "# Autonomous Workflow Acceptance Report",
        "",
        f"**Generated:** {generated}",
        f"**Target:** `{ROOT}`",
        f"**Run started:** {started_at or 'not recorded'}",
        f"**Pytest exit code:** {exit_code}",
        "",
        "## Summary",
        "",
        "| Measure | Result |",
        "|---|---:|",
        f"| Scenarios | {len(scenarios)} |",
        f"| Stages passed | {passed}/{total} |",
        f"| Failed stages | {len(failures)} |",
        f"| Overall | **{overall}** |",
        "",
        suite_description,
        "",
        "## Stage results",
        "",
        "| Scenario | Stage | Result | Evidence |",
        "|---|---|---|---|",
    ]
    for scenario in scenarios:
        for stage, result in scenario["stages"].items():
            status = result["status"]
            if status == "PASS" and not result.get("applicable", True):
                status = "PASS (N/A)"
            detail = str(result.get("detail", "")).replace("|", "\\|").replace("\n", " ")
            lines.append(f"| {scenario['name']} | {stage} | {status} | {detail} |")
    lines.extend([
        "",
        "## Validation boundaries",
        "",
        ("- Project/mission persistence, runtime preparation, approval queue records, generated "
         "files, execution results, and knowledge-graph projections are checked through the "
         "FastAPI test client and isolated SQLite data."),
        ("- Authentication is required in the test app; each user-facing workflow includes "
         "an unauthenticated request that must be rejected."),
        ("- Build workflows inject one transient generation failure, verify a non-sensitive "
         "failure response, then retry and complete through explicit approvals."),
        "- The repository-analysis flow injects a transient analyzer failure and retries.",
        ("- World awareness uses a deterministic, pre-verified fixture event; this does not "
         "validate external feed ingestion or live source verification."),
        ("- Browser rendering, native screen-reader behavior, desktop performance, live Ollama "
         "generation quality, and real external world feeds are outside this run."),
        "",
        "## Automatic failure logging",
        "",
        (f"Failed stages are appended to [`OMNIS_FAILURE_LOG.md`](./OMNIS_FAILURE_LOG.md) "
         f"with stable `AWA-*` IDs. {len(failures)} failures were found in this run."),
        "",
    ])
    return "\n".join(lines)


def _append_failures(log_path: Path, scenarios: list[dict]) -> int:
    findings = []
    for scenario in scenarios:
        for stage, result in scenario["stages"].items():
            if result["status"] == "PASS":
                continue
            fingerprint = hashlib.sha256(
                f"{scenario['name']}|{stage}|{result.get('detail', '')}".encode(),
            ).hexdigest()[:10].upper()
            issue_id = f"AWA-{fingerprint}"
            findings.append((issue_id, scenario["name"], stage, result.get("detail", "")))

    content = log_path.read_text(encoding="utf-8")
    missing = [item for item in findings if f"**ID:** {item[0]}" not in content]
    if not missing:
        return 0

    sections = [
        "",
        "## Autonomous Workflow Acceptance Failures",
        "",
        (f"Automatically recorded by `scripts/run_autonomous_workflow_acceptance.py` "
         f"on {datetime.now().astimezone().date().isoformat()}."),
        "",
    ]
    for issue_id, scenario, stage, detail in missing:
        safe_detail = str(detail).replace("\n", " ").strip()
        sections.extend([
            f"### {issue_id} — {scenario}: {stage} failed",
            "",
            f"- **ID:** {issue_id}",
            "- **Component:** Autonomous Workflow Acceptance",
            "- **Category:** Reliability / Workflow Completion",
            f"- **Description:** Acceptance gate `{stage}` failed for scenario `{scenario}`.",
            "- **Severity:** High",
            "- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.",
            f"- **Expected Behavior:** The `{stage}` gate passes for the `{scenario}` workflow.",
            f"- **Actual Behavior:** {safe_detail or 'The acceptance stage failed.'}",
            "- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.",
            "- **Fix:** Pending investigation.",
            "- **Verification:** Not yet verified; rerun the acceptance suite after remediation.",
            "- **Closed Date:** —",
            "- **Status:** OPEN",
            "",
        ])
    with log_path.open("a", encoding="utf-8", newline="\n") as log:
        log.write("\n".join(sections))
    return len(missing)


def _close_resolved_failures(log_path: Path, scenarios: list[dict]) -> int:
    passed = {
        (scenario["name"], stage)
        for scenario in scenarios
        for stage, result in scenario["stages"].items()
        if result["status"] == "PASS"
    }
    content = log_path.read_text(encoding="utf-8")
    normalized_content = content.replace("### AWA-### AWA-", "### AWA-")
    sections = normalized_content.split("### AWA-")
    closed = 0
    for index in range(1, len(sections)):
        section = "### AWA-" + sections[index]
        heading = section.splitlines()[0]
        if " — " in heading:
            description = heading.split(" — ", 1)[1]
        elif " \ufffd " in heading:
            description = heading.split(" \ufffd ", 1)[1]
        else:
            continue
        scenario, separator, failed_stage = description.partition(": ")
        if not separator or not failed_stage.endswith(" failed"):
            continue
        stage = failed_stage.removesuffix(" failed")
        if (scenario, stage) not in passed:
            continue
        if "- **Status:** OPEN" not in section:
            continue
        today = datetime.now().astimezone().date().isoformat()
        lines = section.splitlines()
        for line_index, line in enumerate(lines):
            if line.startswith("- **Verification:**"):
                lines[line_index] = (
                    "- **Verification:** Closed after a subsequent autonomous "
                    "acceptance run passed this exact scenario/stage gate."
                )
            elif line.startswith("- **Closed Date:**"):
                lines[line_index] = f"- **Closed Date:** {today}"
            elif line == "- **Status:** OPEN":
                lines[line_index] = "- **Status:** CLOSED"
        section = "\n".join(lines)
        if sections[index].endswith("\n"):
            section += "\n"
        sections[index] = section[len("### AWA-"):]
        closed += 1
    if closed or normalized_content != content:
        log_path.write_text(
            sections[0] + "".join(f"### AWA-{item}" for item in sections[1:]),
            encoding="utf-8",
        )
    return closed


def main() -> int:
    sys.path.insert(0, str(ROOT))
    results_fd, results_name = tempfile.mkstemp(
        prefix="omnis-autonomous-acceptance-", suffix=".json",
    )
    os.close(results_fd)
    results_path = Path(results_name)
    previous_results_path = os.environ.get("OMNIS_ACCEPTANCE_RESULTS_PATH")
    os.environ["OMNIS_ACCEPTANCE_RESULTS_PATH"] = str(results_path)
    try:
        pytest_exit = pytest.main([
            "-q",
            str(ROOT / "tests" / "test_autonomous_acceptance_builds.py"),
            str(ROOT / "tests" / "test_autonomous_acceptance_repository.py"),
            str(ROOT / "tests" / "test_autonomous_acceptance_mission_world.py"),
        ])
        exit_code = int(pytest_exit)
        results = _read_results(results_path)
        scenarios = _complete_results(results)
        reports_dir = ROOT / "docs" / "archive"
        reports_dir.mkdir(parents=True, exist_ok=True)
        report_path = reports_dir / "AUTONOMOUS_WORKFLOW_ACCEPTANCE_REPORT.md"
        report_path.write_text(
            _report_markdown(scenarios, exit_code, results.get("started_at")),
            encoding="utf-8",
        )
        failure_log_path = reports_dir / "OMNIS_FAILURE_LOG.md"
        logged = _append_failures(failure_log_path, scenarios)
        closed = _close_resolved_failures(failure_log_path, scenarios)
        print(f"Acceptance report: {report_path}")
        print(f"Failure log entries added: {logged}")
        print(f"Previously logged acceptance failures closed: {closed}")
        return 0 if exit_code == 0 and all(
            result["status"] == "PASS"
            for scenario in scenarios for result in scenario["stages"].values()
        ) else 1
    finally:
        if previous_results_path is None:
            os.environ.pop("OMNIS_ACCEPTANCE_RESULTS_PATH", None)
        else:
            os.environ["OMNIS_ACCEPTANCE_RESULTS_PATH"] = previous_results_path
        results_path.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
