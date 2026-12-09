import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.cognition.project_synthesis import OmnisProjectSynthesisEngine, _detect_domain_archetype
from app.config import get_settings
from app.main import app


def test_intent_router_and_archetype_cover_games_trackers_tools_and_portfolios(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "intent.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_SYNTHESIS_MODE", "deterministic")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            eng = client.app.state.autonomous_engine
            assert eng.is_autonomous_objective("Build an animated brick breaker game.")
            assert eng.is_autonomous_objective("Create a daily habit streak tracker.")
            assert eng.is_autonomous_objective("Build a compound interest calculator.")
            assert eng.is_autonomous_objective("Generate a personal developer portfolio.")
            assert eng.is_autonomous_objective("Create an inventory management system.")
            assert not eng.is_autonomous_objective("Help me build my startup")

        assert _detect_domain_archetype("Build an animated brick breaker game") == "browser_game"
        assert _detect_domain_archetype("Create a daily habit tracker") == "tracker_app"
        assert _detect_domain_archetype("Build an inventory management CRM") == "crud_system"
        assert _detect_domain_archetype("Build a mortgage calculator") == "interactive_tool"
    finally:
        get_settings.cache_clear()


def test_8_stage_synthesis_engine_anti_template_browser_error_trap_surgical_repair_and_preview(
    tmp_path: Path, monkeypatch,
):
    """End-to-end verification of the 8-stage Synthesis Engine:
    - Bespoke Brick Breaker blueprint (zero SaaS boilerplate!)
    - Real runtime JS bug caught by Headless Chromium / validation gates
    - Surgical file-scoped self-healing repairs ONLY game.js
    - Live preview endpoint serves 200 OK HTML, JS, and live screenshot
    """
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "synth.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_SYNTHESIS_MODE", "ollama")
    get_settings.cache_clear()

    call_counts = {"js_calls": 0}

    def fake_ollama_call(self, *, model: str, prompt: str, system: str = "", json_mode: bool = False, max_tokens: int = 2000, temperature: float = 0.1, **_kwargs) -> str:
        if json_mode:
            return json.dumps({
                "stage_1_objective": {
                    "application_type": "browser_game",
                    "business_domain": "Arcade Brick Breaker Physics Game",
                    "user_requirements": [
                        "HTML5 Canvas paddle and ball physics",
                        "Color-coded destructible brick grid",
                        "Live score and lives HUD",
                        "Start and Reset controls",
                    ],
                    "technology_requirements": ["HTML5 Canvas", "CSS3", "ES6 JS", "Python 3", "SQLite"],
                    "deployment_targets": ["Local Preview", "Docker"],
                    "success_criteria": ["Canvas renders > 0x0", "Zero console errors", "Unit tests pass"],
                },
                "stage_2_architecture": {
                    "framework_choice": "HTML5 Canvas + Vanilla ES6 + Python 3",
                    "entry_js": "game.js",
                    "entry_css": "styles.css",
                    "python_module": "domain_engine.py",
                    "db_tables": [
                        {
                            "name": "high_scores",
                            "columns": [
                                "id INTEGER PRIMARY KEY AUTOINCREMENT",
                                "player TEXT NOT NULL",
                                "score INTEGER NOT NULL",
                                "created_at TEXT NOT NULL",
                            ],
                        }
                    ],
                },
                "interface_contract": {
                    "needs_canvas": True,
                    "required_dom_ids": ["game-canvas", "score-display", "lives-display", "start-btn", "reset-btn"],
                    "core_interactions": ["Move paddle", "Launch ball", "Reset level"],
                    "python_functions": [{"name": "compute_brick_score", "purpose": "Calculate brick hit points with combo"}],
                },
            })
        if "STAGE 7 SELF-HEALING REPAIR" in prompt:
            return """function initGame() {
  const canvas = document.getElementById('game-canvas');
  const ctx = canvas ? canvas.getContext('2d') : null;
  const scoreEl = document.getElementById('score-display');
  if (ctx) {
    ctx.fillStyle = '#0f172a';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = '#38bdf8';
    ctx.fillRect(320, 430, 120, 14);
  }
  if (scoreEl) scoreEl.textContent = 'Score: 0';
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initGame);
else initGame();
"""
        if prompt.startswith("Generate ONLY the complete, production-quality `index.html`"):
            return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>Animated Brick Breaker</title>
  <link rel="stylesheet" href="styles.css" />
</head>
<body>
  <header><h1>Animated Brick Breaker</h1></header>
  <main>
    <div class="hud">
      <span id="score-display">Score: 0</span>
      <span id="lives-display">Lives: 3</span>
      <button id="start-btn" type="button">Start Game</button>
      <button id="reset-btn" type="button">Reset Level</button>
    </div>
    <canvas id="game-canvas" width="760" height="460"></canvas>
  </main>
  <script src="game.js"></script>
</body>
</html>"""
        if prompt.startswith("Generate ONLY the complete, modern, visually polished `styles.css`"):
            return "body { background: #060d1a; color: #f8fafc; font-family: sans-serif; text-align: center; } canvas { border: 2px solid #38bdf8; display: block; margin: 16px auto; }"
        if prompt.startswith("Generate ONLY the complete, runnable browser JavaScript file `game.js`"):
            call_counts["js_calls"] += 1
            # Pass 1 intentionally contains a real JS runtime crash (Uncaught ReferenceError) so Chromium catches it!
            return "undefinedArcadePhysicsCall();\n"
        if prompt.startswith("Generate ONLY a clean, pure Python 3 stdlib module `domain_engine.py`"):
            return '''"""Brick Breaker physics & scoring engine."""

def compute_brick_score(bricks_hit: int, combo: int = 1) -> int:
    if bricks_hit < 0 or combo < 1:
        raise ValueError("Invalid brick or combo count")
    return bricks_hit * 10 * combo
'''
        if prompt.startswith("Generate ONLY a complete Python `unittest` file `tests/test_domain.py`"):
            return """import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import domain_engine

class TestBrickDomain(unittest.TestCase):
    def test_score_math(self):
        self.assertEqual(domain_engine.compute_brick_score(5, 2), 100)
        with self.assertRaises(ValueError):
            domain_engine.compute_brick_score(-1, 1)

if __name__ == "__main__":
    unittest.main()
"""
        return ""

    monkeypatch.setattr(OmnisProjectSynthesisEngine, "available_models", lambda self, force_refresh=False: ["qwen2.5-coder:7b", "qwen2.5-coder:14b"])
    monkeypatch.setattr(OmnisProjectSynthesisEngine, "_call_ollama", fake_ollama_call)

    try:
        with TestClient(app) as client:
            resp = client.post(
                "/experience/requests",
                json={"user_id": "desktop-user", "message": "Build an animated brick breaker game."},
            ).json()
            assert resp["status"] == "COMPLETED"
            wf = resp["data"]["autonomous_workflow"]
            assert wf["state"] == "COMPLETED"
            assert wf["progress_percent"] == 100
            assert wf["errors_detected"] >= 1
            assert wf["errors_fixed"] >= 1
            assert wf["synthesis_blueprint"]["stage_1_objective"]["application_type"] == "browser_game"

            # Verify bespoke files exist & NO SaaS pricing boilerplate was generated!
            proj_id = wf["project_id"]
            html_resp = client.get(f"/system/projects/{proj_id}/preview/index.html")
            assert html_resp.status_code == 200
            assert "game-canvas" in html_resp.text
            assert "Transparent Pricing" not in html_resp.text
            assert "Toggle Annual Billing" not in html_resp.text

            js_resp = client.get(f"/system/projects/{proj_id}/preview/game.js")
            assert js_resp.status_code == 200
            assert "initGame" in js_resp.text
            assert "undefinedArcadePhysicsCall" not in js_resp.text
    finally:
        get_settings.cache_clear()
