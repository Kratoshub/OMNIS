import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.omnis_ui import provision_omnis_ui


def test_iterative_intent_routing_has_zero_collision_with_normal_chat_commands(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "iter_intent.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_SYNTHESIS_MODE", "deterministic")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            eng = client.app.state.autonomous_engine
            assert eng.is_iterative_modification("Update my habit tracker to add CSV export.")
            assert eng.is_iterative_modification("Modify the current app to include a dark sound toggle.")
            assert eng.is_iterative_modification("Add a weekly streak reset button to my Pomodoro timer.")
            assert eng.is_autonomous_objective("Enhance this dashboard with priority filters.")

            # Must NOT collide with non-app OS chat commands
            assert not eng.is_iterative_modification("Add a task to review pull requests")
            assert not eng.is_iterative_modification("Add a memory that I prefer dark mode")
            assert not eng.is_iterative_modification("Add a calendar event tomorrow at 9am")
            assert not eng.is_autonomous_objective("Help me build my startup")
    finally:
        get_settings.cache_clear()


def test_multi_turn_build_then_iterative_edit_reuses_project_diffs_files_and_increments_git_commits(
    tmp_path: Path, monkeypatch,
):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "iter_flow.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_SYNTHESIS_MODE", "deterministic")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            # Turn 1: Build initial app
            wf1 = client.post(
                "/system/workflows/start",
                json={
                    "user_id": "iter-user",
                    "objective": "Build a habit tracker.",
                    "run_async": False,
                    "inject_self_healing_demo": False,
                },
            ).json()
            assert wf1["state"] == "COMPLETED"
            proj_id = wf1["project_id"]

            # Turn 2: Iterative follow-up modification on the active project
            wf2 = client.post(
                "/system/workflows/start",
                json={
                    "user_id": "iter-user",
                    "objective": "Add CSV export analytics to my habit tracker.",
                    "run_async": False,
                    "inject_self_healing_demo": False,
                },
            ).json()
            assert wf2["state"] == "COMPLETED"
            assert wf2["project_id"] == proj_id  # Same project updated in place!

            projects = client.get("/projects", params={"user_id": "iter-user"}).json()
            assert len(projects) == 1

            execs = wf2["plugin_executions"]
            edit_calls = [e for e in execs if e["plugin_id"] == "filesystem" and e["action_name"] == "apply_workspace_edits"]
            assert len(edit_calls) == 1
            assert edit_calls[0]["outputs"]["files_changed"] >= 2

            git_calls = [e for e in execs if e["plugin_id"] == "git" and e["action_name"] == "init_and_commit"]
            assert len(git_calls) == 1
            assert git_calls[0]["outputs"]["commit_count"] >= 2

            arch = json.loads((Path(projects[0]["root_path"]) / "architecture.json").read_text(encoding="utf-8"))
            assert len(arch.get("modification_history", [])) == 1
            assert "CSV export" in arch["modification_history"][0]["objective"]
    finally:
        get_settings.cache_clear()


def test_interactive_playwright_qa_catches_broken_click_handler_and_passes_once_repaired(
    tmp_path: Path, monkeypatch,
):
    projects_root = tmp_path / "projects"
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "qa.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(projects_root))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()
    try:
        ws = projects_root / "click-qa-app"
        ws.mkdir(parents=True, exist_ok=True)
        provision_omnis_ui(ws)

        html = """<!DOCTYPE html>
<html lang="en" data-omnis-theme="modern-dark">
<head>
  <meta charset="UTF-8" />
  <title>Click QA App</title>
  <link rel="stylesheet" href="omnis_ui/omnis-ui.css" />
  <link rel="stylesheet" href="styles.css" />
</head>
<body>
  <header class="ui-navbar"><h1>Click QA App</h1></header>
  <main class="ui-container">
    <input id="item-input" type="text" placeholder="Enter item" />
    <button id="action-btn" type="button">Add Item</button>
    <p id="result-text">Idle</p>
  </main>
  <script src="omnis_ui/gsap.min.js"></script>
  <script src="omnis_ui/lucide.min.js"></script>
  <script src="omnis_ui/chart.umd.js"></script>
  <script src="omnis_ui/theme-engine.js"></script>
  <script src="omnis_ui/animation-engine.js"></script>
  <script src="omnis_ui/omnis-components.js"></script>
  <script src="app.js"></script>
</body>
</html>"""
        (ws / "index.html").write_text(html, encoding="utf-8")
        (ws / "styles.css").write_text(".ui-container { padding: 24px; }\n", encoding="utf-8")

        # 1. Broken click handler: page loads with 0 errors, ONLY clicking throws ReferenceError!
        (ws / "app.js").write_text(
            "document.getElementById('action-btn').addEventListener('click', function () {\n"
            "  nonExistentClickFunction();\n"
            "});\n",
            encoding="utf-8",
        )

        with TestClient(app) as client:
            fail_res = client.post(
                "/system/plugins/browser_verifier/invoke",
                json={
                    "user_id": "qa-user",
                    "action": "interactive_qa",
                    "arguments": {"workspace": str(ws)},
                },
            ).json()
            assert fail_res["status"] == "FAILED"
            assert any("nonExistentClickFunction" in d for d in fail_res["diagnostics"])

            # 2. Repair the click handler and verify interactive_qa fills input, switches theme, and clicks cleanly!
            (ws / "app.js").write_text(
                "document.getElementById('action-btn').addEventListener('click', function () {\n"
                "  var val = document.getElementById('item-input').value;\n"
                "  document.getElementById('result-text').textContent = 'Added: ' + val;\n"
                "});\n",
                encoding="utf-8",
            )
            pass_res = client.post(
                "/system/plugins/browser_verifier/invoke",
                json={
                    "user_id": "qa-user",
                    "action": "interactive_qa",
                    "arguments": {"workspace": str(ws)},
                },
            ).json()
            assert pass_res["status"] == "SUCCESS"
            interactions = pass_res["outputs"]["headless_metrics"]["interactions"]
            assert interactions["inputsFilled"] >= 1
            assert interactions["buttonsClicked"] >= 1
            assert interactions["themeSwitchTested"] is True
    finally:
        get_settings.cache_clear()
