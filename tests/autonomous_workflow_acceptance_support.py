from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar, cast

import pytest
from fastapi.testclient import TestClient

from app.coding.generation import CodeGenerationError, CodeGenerationService  # pyright: ignore[reportMissingImports]
from app.config import get_settings  # pyright: ignore[reportMissingImports]
from app.main import app  # pyright: ignore[reportMissingImports]


def _app_state(client: TestClient) -> Any:
    return cast(Any, client.app).state

USER_ID_PREFIX = "autonomous-acceptance"
AUTH_TOKEN = "acceptance-suite-token"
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


class StageLedger:
    def __init__(self) -> None:
        self.started_at = datetime.now().astimezone().isoformat()
        self.scenarios: dict[str, dict[str, Any]] = {}
        self._write()

    def record(
        self,
        scenario: str,
        stage: str,
        passed: bool,
        detail: str,
        *,
        applicable: bool = True,
    ) -> None:
        entry = self.scenarios.setdefault(
            scenario, {"name": scenario, "stages": {}},
        )
        entry["stages"][stage] = {
            "status": "PASS" if passed else "FAIL",
            "applicable": applicable,
            "detail": detail,
        }
        self._write()

    def finish(self, scenario: str) -> None:
        entry = self.scenarios.setdefault(
            scenario, {"name": scenario, "stages": {}},
        )
        for stage in STAGES:
            entry["stages"].setdefault(stage, {
                "status": "FAIL",
                "applicable": True,
                "detail": "Stage was not reached because the workflow stopped early.",
            })
        self._write()
        failures = [
            f"{stage}: {result['detail']}"
            for stage, result in entry["stages"].items()
            if result["status"] != "PASS"
        ]
        assert not failures, f"{scenario} acceptance failed: " + "; ".join(failures)

    def _write(self) -> None:
        path = os.environ.get("OMNIS_ACCEPTANCE_RESULTS_PATH")
        if not path:
            if not hasattr(self, "_temporary_path"):
                with tempfile.NamedTemporaryFile(
                    prefix="omnis-acceptance-", suffix=".json", delete=False,
                ) as handle:
                    self._temporary_path = handle.name
            path = self._temporary_path
        Path(path).write_text(json.dumps({
            "started_at": self.started_at,
            "stages": list(STAGES),
            "scenarios": list(self.scenarios.values()),
        }, indent=2), encoding="utf-8")


class AcceptanceInference:
    _templates: ClassVar[dict[str, tuple[str, ...]]] = {
        "portfolio": (
            "index.html",
            (
                "<!doctype html><main><section>About</section><section>Projects</section>"
                "<section>Contact</section></main>"
            ),
            "Contact",
        ),
        "todo": (
            "index.html",
            (
                "<!doctype html><main><h1>Todo</h1><input id=\"task\">"
                "<script>localStorage.setItem('todos', '[]');</script></main>"
            ),
            "localStorage",
        ),
        "blog": (
            "index.html",
            "<!doctype html><main><article><h1>Blog</h1><p>Sample post</p></article></main>",
            "<article>",
        ),
        "dashboard": (
            "index.html",
            (
                "<!doctype html><main id=\"dashboard\"><h1>Dashboard</h1>"
                "<section>Sample data</section></main>"
            ),
            "dashboard",
        ),
        "rest_api": (
            "app.py",
            (
                "from http.server import BaseHTTPRequestHandler\n"
                "class ApiHandler(BaseHTTPRequestHandler):\n"
                "    def do_GET(self):\n"
                "        if self.path == '/health':\n"
                "            self.send_response(200)\n"
                "            self.end_headers()\n"
                "            self.wfile.write(b'{\"status\":\"ok\"}')\n"
            ),
            "/health",
        ),
    }

    def __init__(self) -> None:
        self.failed_once: set[str] = set()

    @classmethod
    def _scenario_for(cls, prompt: str) -> str:
        lowered = prompt.lower()
        if "rest api" in lowered or "api app" in lowered:
            return "rest_api"
        for scenario in ("portfolio", "todo", "blog", "dashboard"):
            if scenario in lowered:
                return scenario
        raise CodeGenerationError("Acceptance request did not match a known scenario.")

    def infer(self, prompt: str, _task: Any, system: Any | None = None) -> Any:
        del _task, system
        scenario = self._scenario_for(prompt)
        if scenario not in self.failed_once:
            self.failed_once.add(scenario)
            raise CodeGenerationError("Injected one-time acceptance generation failure.")

        artifact_path, artifact_content, assertion = self._templates[scenario]
        test_content = (
            "from pathlib import Path\n"
            "import unittest\n\n"
            "class GeneratedAcceptanceTests(unittest.TestCase):\n"
            "    def test_artifact_contract(self):\n"
            f"        artifact = (Path(__file__).parents[1] / {artifact_path!r})"
            ".read_text(encoding='utf-8')\n"
            f"        self.assertIn({assertion!r}, artifact)\n\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n"
        )
        payload = {"files": [
            {"path": artifact_path, "content": artifact_content},
            {"path": "tests/test_omnis_generated.py", "content": test_content},
        ]}
        return type("Inference", (), {
            "text": json.dumps(payload), "model": "acceptance-fixture",
        })()


class AcceptanceHarness:
    def __init__(self, client: TestClient, ledger: StageLedger):
        self.client = client
        self.ledger = ledger
        self.headers = {"X-OMNIS-Token": AUTH_TOKEN}

    def get(self, path: str, *, authenticated: bool = True):
        return self.client.get(
            path, headers=self.headers if authenticated else {},
        )

    def post(self, path: str, body: dict, *, authenticated: bool = True):
        return self.client.post(
            path, json=body, headers=self.headers if authenticated else {},
        )

    @staticmethod
    def user_id(scenario: str) -> str:
        return f"{USER_ID_PREFIX}-{scenario}"

    def build_workflow(self, scenario: str, prompt: str) -> None:
        user_id = self.user_id(scenario)
        unauthenticated = self.post(
            "/experience/requests",
            {"user_id": user_id, "message": prompt},
            authenticated=False,
        )
        failed_attempt = self.post(
            "/experience/requests", {"user_id": user_id, "message": prompt},
        )
        response = self.post(
            "/experience/requests", {"user_id": user_id, "message": prompt},
        )
        body = response.json() if response.status_code == 200 else {}
        data = body.get("data", {})
        readiness = data.get("readiness", {})
        runtime_id = data.get("runtime_id")
        coding_session_id = data.get("coding_session_id")
        recovered = (
            unauthenticated.status_code == 401
            and failed_attempt.status_code == 200
            and failed_attempt.json().get("status") == "PREPARATION_FAILED"
            and "Traceback" not in failed_attempt.text
            and "Injected one-time" not in failed_attempt.text
            and response.status_code == 200
            and body.get("status") == "AWAITING_APPROVAL"
            and bool(runtime_id)
        )

        try:
            state = _app_state(self.client)
            projects = state.project_service.list(user_id)
            project = next(
                (item for item in projects if item.id == readiness.get("project_id")),
                None,
            )
            mission = next(
                (item for item in state.mission_service.list(user_id)
                 if item.id == readiness.get("mission_id")),
                None,
            )
            self.ledger.record(
                scenario, "Mission created",
                bool(mission and readiness.get("mission_id")),
                (
                    f"Mission {readiness.get('mission_id')} exists and is linked to "
                    "the prepared project."
                    if mission else "Readiness did not persist the requested mission."
                ),
            )
            self.ledger.record(
                scenario, "Project created",
                bool(project and project.is_active and len(projects) == 1),
                (
                    f"Active isolated project {project.name!r} exists."
                    if project else "Readiness did not create an active project."
                ),
            )
            runtime = (
                state.omnis_runtime.get(runtime_id, user_id)
                if runtime_id else None
            )
            self.ledger.record(
                scenario, "Context prepared",
                bool(runtime and runtime.context is not None
                     and readiness.get("checks", {}).get("required_context") == "ready"),
                "Runtime context and readiness context are persisted."
                if runtime and runtime.context is not None
                else "Runtime context is missing.",
            )

            artifacts = data.get("generated_artifacts", {})
            file_paths = artifacts.get("files", [])
            actions_response = self.get(
                f"/coding/sessions/{coding_session_id}/actions?user_id={user_id}",
            ) if coding_session_id else None
            actions = actions_response.json() if actions_response and actions_response.status_code == 200 else []
            proposed_files = [
                action for action in actions
                if action.get("kind") == "FILE_CHANGE"
            ]
            files_unwritten = bool(project) and all(
                not (Path(project.root_path) / item).exists() for item in file_paths
            )
            files_ready = (
                response.status_code == 200
                and len(file_paths) == 2
                and len(proposed_files) == len(file_paths)
                and files_unwritten
            )
            self.ledger.record(
                scenario, "Files generated", files_ready,
                "Two validated file proposals are staged and remain unwritten pending approval."
                if files_ready else
                f"Expected two staged files; got paths={file_paths!r}, actions={len(proposed_files)}.",
            )

            graph_response = self.get(f"/knowledge-graph?user_id={user_id}")
            graph = graph_response.json() if graph_response.status_code == 200 else {}
            graph_entities = graph.get("entities", [])
            graph_edges = graph.get("relationships", [])
            graph_ready = (
                graph_response.status_code == 200
                and any(item.get("entity_type") == "mission"
                        and item.get("entity_id") == readiness.get("mission_id")
                        for item in graph_entities)
                and any(item.get("entity_type") == "project"
                        and item.get("entity_id") == readiness.get("project_id")
                        for item in graph_entities)
                and any(item.get("target_type") == "project"
                        and item.get("target_id") == readiness.get("project_id")
                        for item in graph_edges)
            )

            approvals_response = self.get(f"/approvals?user_id={user_id}")
            approvals = approvals_response.json() if approvals_response.status_code == 200 else []
            runtime_approvals = [
                item for item in approvals if item.get("runtime_id") == runtime_id
            ]
            coding_action_ids = {
                item.get("coding_action_id") for item in runtime_approvals
                if item.get("coding_action_id")
            }
            proposed_actions = [
                item for item in actions
                if item.get("kind") in {"FILE_CHANGE", "VERIFICATION"}
            ]
            expected_action_ids = {item.get("id") for item in proposed_actions}
            approvals_ready = (
                approvals_response.status_code == 200
                and bool(runtime_approvals)
                and coding_action_ids == expected_action_ids
                and any(item.get("kind") == "plan" for item in runtime_approvals)
            )
            self.ledger.record(
                scenario, "Approval requested", approvals_ready,
                f"{len(runtime_approvals)} plan/file/test approval records were queued."
                if approvals_ready else "Approval queue is missing expected plan or file/test actions.",
            )

            approve_response = self.post(
                f"/experience/runtime/{runtime_id}/approve", {"user_id": user_id},
            ) if runtime_id else None
            approved = bool(approve_response and approve_response.status_code == 200)
            action_approvals_ok = approved
            if approved:
                for action in proposed_actions:
                    result = self.post(
                        f"/coding/actions/{action['id']}/approve", {"user_id": user_id},
                    )
                    action_approvals_ok = action_approvals_ok and result.status_code == 200

            execution = self.post(
                f"/runtime/{runtime_id}/execute", {"user_id": user_id},
            ) if action_approvals_ok and runtime_id else None
            execution_body = execution.json() if execution and execution.status_code == 200 else {}
            analyzed = self.post(
                f"/projects/{readiness.get('project_id')}/analyze?user_id={user_id}", {},
            ) if execution_body.get("state") == "COMPLETED" else None
            final_graph_response = self.get(f"/knowledge-graph?user_id={user_id}")
            final_graph = (
                final_graph_response.json()
                if final_graph_response.status_code == 200 else {}
            )
            final_entities = final_graph.get("entities", [])
            file_entities = [
                item for item in final_entities
                if item.get("entity_type") == "file"
                and item.get("metadata", {}).get("project_id") == readiness.get("project_id")
            ]
            indexed_files = {
                Path(item.get("label", "")).as_posix() for item in file_entities
            }
            files_indexed = all(Path(item).as_posix() in indexed_files for item in file_paths)
            graph_updated = (
                graph_ready and analyzed is not None and analyzed.status_code == 200
                and final_graph_response.status_code == 200 and files_indexed
            )
            self.ledger.record(
                scenario, "Knowledge updated", graph_updated,
                "Mission/project links and generated repository files are in the knowledge graph."
                if graph_updated else
                "Mission/project graph links or generated file graph entities were not persisted.",
            )

            verification_actions = [
                item for item in actions if item.get("kind") == "VERIFICATION"
            ]
            terminal_ok = False
            if execution_body.get("state") == "COMPLETED" and verification_actions:
                terminal_id = verification_actions[0].get("terminal_execution_id")
                terminal = state.database.get_terminal_execution(
                    terminal_id, user_id,
                )
                terminal_ok = bool(
                    terminal and terminal.exit_code == 0
                    and terminal.state.value == "COMPLETED"
                )
            self.ledger.record(
                scenario, "Verification performed", terminal_ok,
                "Approved generated acceptance test completed with exit code 0."
                if terminal_ok else
                f"Runtime state={execution_body.get('state')!r}; generated test did not pass.",
            )
            self.ledger.record(
                scenario, "Failure recovery handled", recovered,
                "Unauthenticated access was denied; one transient generator failure was returned "
                "as actionable guidance and the retry reached approval."
                if recovered else
                "Authentication rejection, safe failure response, or retry did not behave as expected.",
            )
        except Exception as exc:  # noqa: BLE001 - record failures for every acceptance stage
            for stage in STAGES:
                if stage not in self.ledger.scenarios.get(scenario, {}).get("stages", {}):
                    self.ledger.record(
                        scenario, stage, False,
                        f"Stage could not be completed: {type(exc).__name__}: {exc}",
                    )
        finally:
            self.ledger.finish(scenario)


@pytest.fixture(scope="session")
def acceptance_ledger():
    return StageLedger()


@pytest.fixture
def acceptance_harness(tmp_path, acceptance_ledger):
    env_names = (
        "OMNIS_DATABASE_PATH",
        "OMNIS_PROJECTS_ROOT",
        "OMNIS_MEMORY_VECTOR_BACKEND",
        "OMNIS_REQUIRE_AUTHENTICATION",
        "OMNIS_API_TOKEN",
    )
    previous = {name: os.environ.get(name) for name in env_names}
    root = tmp_path
    os.environ["OMNIS_DATABASE_PATH"] = str(root / "acceptance.db")
    os.environ["OMNIS_PROJECTS_ROOT"] = str(root / "projects")
    os.environ["OMNIS_MEMORY_VECTOR_BACKEND"] = "in_memory"
    os.environ["OMNIS_REQUIRE_AUTHENTICATION"] = "true"
    os.environ["OMNIS_API_TOKEN"] = AUTH_TOKEN
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            inference = AcceptanceInference()
            state = _app_state(client)
            state.omnis_runtime._goals.set_generator(
                CodeGenerationService(inference),
            )
            # Acceptance harness exercises the approval-gated WorkflowReadiness + OmnisRuntime pipeline
            state.omnis_agent._coordinator._pipeline._autonomous_engine = None
            yield AcceptanceHarness(client, acceptance_ledger)
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        get_settings.cache_clear()


def record_not_applicable(ledger: StageLedger, scenario: str, stage: str, detail: str) -> None:
    ledger.record(scenario, stage, True, f"N/A: {detail}", applicable=False)


def run_world_item_query(harness: AcceptanceHarness, scenario: str, _question: str) -> None:
    del _question
    client = harness.client
    user_id = harness.user_id(scenario)
    project_response = harness.post(
        "/projects", {"user_id": user_id, "name": f"{scenario}-project"},
    )
    project = project_response.json() if project_response.status_code == 201 else {}
    project_id = project.get("id")
    if project_id:
        harness.post(
            f"/projects/{project_id}/active?user_id={user_id}", {},
        )
    mission_response = harness.post(
        "/missions", {
            "user_id": user_id,
            "title": f"{scenario} mission",
            "purpose": "Ground the world-awareness query in a real project goal.",
        },
    )
    mission = mission_response.json() if mission_response.status_code == 201 else {}
    goal = None
    if mission.get("id"):
        goal_response = harness.post(
            f"/missions/{mission['id']}/goals",
            {"user_id": user_id, "title": "Assess relevant AI developments"},
        )
        goal = goal_response.json() if goal_response.status_code == 201 else None
        if goal and project_id:
            harness.post(
                f"/missions/{mission['id']}/links",
                {"user_id": user_id, "goal_id": goal["id"], "project_id": project_id},
            )
    item_id = f"acceptance-world-{scenario}"
    item = {
        "id": item_id,
        "topic": "ai",
        "source": "Acceptance fixture",
        "link": f"https://example.test/{scenario}",
        "timestamp": "2026-11-05T00:00:00+00:00",
        "title": "AI tooling improves local developer workflows",
        "summary": "A verified fixture event about local AI and software development.",
        "confidence": 0.95,
        "verification": {"verification_result": "verified", "risk_level": "low"},
        "verification_status": "verified",
        "relevance": 0.8,
        "affected_missions": [{"id": mission.get("id")}] if mission.get("id") else [],
        "affected_projects": [{"id": project_id}] if project_id else [],
        "affected_goals": [{"id": goal["id"]}] if goal else [],
        "affected_repositories": [],
        "insight": "Local AI tooling may improve development productivity.",
        "recommendation": "Review tools against the active project workflow.",
        "recommendation_reason": "The event matches the project and mission context.",
        "impact": 0.8,
        "priority": 0.8,
        "risk_assessment": "",
        "opportunity_assessment": "Potential productivity improvement.",
        "personal_relevance": "Relevant to the project mission.",
    }
    no_auth = harness.get(
        f"/world-awareness/query?user_id={user_id}&question=AI%20tooling",
        authenticated=False,
    )
    empty = harness.get(
        f"/world-awareness/query?user_id={user_id}&question=AI%20tooling",
    )
    _app_state(client).database.save_world_item(user_id, item)
    _app_state(client).database.save_world_insight(user_id, item)
    result = harness.get(
        f"/world-awareness/query?user_id={user_id}&question=AI%20tooling",
    )
    query = result.json() if result.status_code == 200 else {}

    ledger = harness.ledger
    ledger.record(
        scenario, "Mission created",
        bool(mission.get("id") and goal and project_id),
        "Mission and goal were created and linked to the project."
        if mission.get("id") and goal and project_id else
        "Could not create and link mission, goal, and project.",
    )
    project_record = _app_state(client).project_service.get(project_id, user_id) if project_id else None
    ledger.record(
        scenario, "Project created",
        bool(project_record and project_record.is_active),
        "Dedicated project is active for this query."
        if project_record and project_record.is_active else "Project was not created or activated.",
    )
    ledger.record(
        scenario, "Context prepared",
        bool(goal and mission.get("id") and project_id),
        "Mission goal and project relationship provide query context."
        if goal and mission.get("id") and project_id else "Mission/project context is incomplete.",
    )
    record_not_applicable(
        ledger, scenario, "Files generated",
        "world-awareness queries are read-only and must not generate project code.",
    )
    graph_response = harness.get(f"/knowledge-graph?user_id={user_id}")
    graph = graph_response.json() if graph_response.status_code == 200 else {}
    event_found = any(
        entity.get("entity_type") == "world_event"
        and entity.get("entity_id") == item_id
        for entity in graph.get("entities", [])
    )
    ledger.record(
        scenario, "Knowledge updated", event_found,
        "The verified event and its mission/project links are projected into the knowledge graph."
        if event_found else "World event was not projected into the knowledge graph.",
    )
    ledger.record(
        scenario, "Verification performed",
        bool(query.get("items") and query["items"][0].get("verification_status") == "verified"),
        "Query returned the persisted verified source record."
        if query.get("items") and query["items"][0].get("verification_status") == "verified"
        else "Query did not return a verified source record.",
    )
    record_not_applicable(
        ledger, scenario, "Approval requested",
        "a read-only world-awareness query does not request code or system-action approval.",
    )
    recovered = (
        no_auth.status_code == 401
        and empty.status_code == 200
        and empty.json().get("status") == "UNAVAILABLE"
        and result.status_code == 200
        and query.get("status") == "AVAILABLE"
    )
    ledger.record(
        scenario, "Failure recovery handled", recovered,
        "Unauthorized access was denied; an empty-evidence result stayed unavailable and "
        "a subsequent evidence-backed retry returned the verified event."
        if recovered else "Query did not fail closed and recover after evidence was stored.",
    )
    ledger.finish(scenario)
