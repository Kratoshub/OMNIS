"""Phase 7 Truthfulness Tests: Capability detection, silent SaaS fallback removal, and domain scaffolds."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.cognition.offline_scaffolds import (
    detect_offline_domain,
    write_offline_domain_scaffold,
)
from app.cognition.project_synthesis import OmnisProjectSynthesisEngine
from app.config import get_settings
from app.main import app


def _make_engine_with_models(models: list[str], reachable: bool = True) -> OmnisProjectSynthesisEngine:
    engine = OmnisProjectSynthesisEngine(ollama_base_url="http://127.0.0.1:19999")
    engine._cached_models = list(models)
    engine._last_ollama_reachable = reachable
    return engine


def test_no_coding_model_installed() -> None:
    engine = _make_engine_with_models([], reachable=True)
    assert engine.has_coding_model(force_refresh=False) is False
    assert engine.has_reasoning_model(force_refresh=False) is False
    assert engine.has_embedding_model(force_refresh=False) is False
    assert engine.has_vision_model(force_refresh=False) is False
    caps = engine.capabilities(force_refresh=False)
    assert caps["mode"] == "offline_scaffold"
    assert "No local coding model" in caps["reason"]


def test_embedding_only_models_are_not_synthesis_capable() -> None:
    engine = _make_engine_with_models(["mxbai-embed-large:latest", "nomic-embed-text:latest"], reachable=True)
    assert engine.has_embedding_model(force_refresh=False) is True
    assert engine.has_coding_model(force_refresh=False) is False
    assert engine.has_reasoning_model(force_refresh=False) is False
    assert engine.has_vision_model(force_refresh=False) is False
    caps = engine.capabilities(force_refresh=False)
    assert caps["mode"] == "offline_scaffold"
    assert "embedding" in caps["reason"].lower()


def test_coding_and_vision_models_detected_accurately() -> None:
    engine = _make_engine_with_models(
        ["qwen2.5-coder:7b", "deepseek-coder:latest", "codestral:latest", "llava:7b", "mxbai-embed-large"],
        reachable=True,
    )
    assert engine.has_coding_model(force_refresh=False) is True
    assert engine.has_reasoning_model(force_refresh=False) is True
    assert engine.has_embedding_model(force_refresh=False) is True
    assert engine.has_vision_model(force_refresh=False) is True
    caps = engine.capabilities(force_refresh=False)
    assert caps["mode"] == "ai_synthesis"
    assert "qwen2.5-coder:7b" in caps["coding_models"]
    assert "llava:7b" in caps["vision_models"]
    assert "mxbai-embed-large" not in caps["coding_models"]


def _assert_no_saas_leakage(html: str) -> None:
    low = html.lower()
    for forbidden in ("transparent pricing", "start free trial", "annual billing", "request instant access", "starter"):
        assert forbidden not in low, f"Unexpected SaaS copy {forbidden!r} leaked into non-SaaS scaffold"
    assert "offline scaffold mode" in low


def test_expense_tracker_offline_scaffold(tmp_path: Path) -> None:
    assert detect_offline_domain("Build a personal expense tracker") == "expense_tracker"
    files, domain = write_offline_domain_scaffold(
        tmp_path, "Personal Expense Tracker", "Build a personal expense tracker", inject_initial_defect=False,
    )
    assert domain == "expense_tracker"
    assert "domain_engine.py" in files
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    for sec in ('id="dashboard"', 'id="transactions"', 'id="categories"', 'id="reports"'):
        assert sec in html
    _assert_no_saas_leakage(html)


def test_portfolio_offline_scaffold(tmp_path: Path) -> None:
    assert detect_offline_domain("Build a developer portfolio website") == "portfolio"
    _files, domain = write_offline_domain_scaffold(
        tmp_path, "Developer Portfolio", "Build a developer portfolio website", inject_initial_defect=False,
    )
    assert domain == "portfolio"
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    for sec in ('id="hero"', 'id="about"', 'id="projects"', 'id="contact"'):
        assert sec in html
    _assert_no_saas_leakage(html)


def test_blog_offline_scaffold(tmp_path: Path) -> None:
    assert detect_offline_domain("Build a technical blog platform") == "blog"
    _files, domain = write_offline_domain_scaffold(
        tmp_path, "Tech Blog", "Build a technical blog platform", inject_initial_defect=False,
    )
    assert domain == "blog"
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    for sec in ('id="posts"', 'id="search"', 'id="categories"'):
        assert sec in html
    _assert_no_saas_leakage(html)


def test_inventory_offline_scaffold(tmp_path: Path) -> None:
    assert detect_offline_domain("Build a warehouse inventory manager") == "inventory"
    _files, domain = write_offline_domain_scaffold(
        tmp_path, "Warehouse Inventory", "Build a warehouse inventory manager", inject_initial_defect=False,
    )
    assert domain == "inventory"
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    for sec in ('id="inventory"', 'id="products"', 'id="reports"'):
        assert sec in html
    _assert_no_saas_leakage(html)


def test_offline_workflow_api_and_capabilities_endpoint(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "truthful.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_REQUIRE_AUTHENTICATION", "false")
    monkeypatch.setenv("OMNIS_SYNTHESIS_MODE", "deterministic")
    get_settings.cache_clear()

    with TestClient(app) as client:
        with patch.object(
            app.state.autonomous_engine._synthesis,
            "available_models",
            return_value=["mxbai-embed-large"],
        ):
            app.state.autonomous_engine._synthesis._last_ollama_reachable = True
            cap_resp = client.get("/system/workflows/capabilities")
            assert cap_resp.status_code == 200
            caps = cap_resp.json()
            assert caps["has_embedding_model"] is True
            assert caps["has_coding_model"] is False
            assert caps["mode"] == "offline_scaffold"
            assert caps["recommended_coding_model"]
            assert caps["recommended_coding_size_gb"] > 0

        wf_resp = client.post(
            "/system/workflows/start",
            json={
                "user_id": "truthful-user",
                "objective": "Build a personal expense tracker",
                "run_async": False,
                "synthesis_mode": "deterministic",
            },
        )
        assert wf_resp.status_code == 200
        wf = wf_resp.json()
        assert wf["state"] == "COMPLETED"
        assert wf["generation_mode"] == "offline_scaffold"
        assert wf["ai_synthesis_active"] is False
        assert wf["scaffold_domain"] == "expense_tracker"

        proj = app.state.project_service.get(wf["project_id"], "truthful-user")
        arch = json.loads((Path(proj.root_path) / "architecture.json").read_text(encoding="utf-8"))
        assert arch["domain"] == "expense_tracker"
        assert arch["generation_mode"] == "offline_scaffold"
        assert arch["ai_synthesis_active"] is False
        html = (Path(proj.root_path) / "index.html").read_text(encoding="utf-8")
        _assert_no_saas_leakage(html)


def test_reconcile_residual_test_failures_preserves_immutable_acceptance_tests(tmp_path: Path) -> None:
    """Phase 1 Trust Principle: failing acceptance tests must NEVER be deleted or replaced with smoke tests."""
    (tmp_path / "domain_engine.py").write_text(
        "class SnakeEngine:\n    def __init__(self):\n        self.score = 0\n",
        encoding="utf-8",
    )
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    test_file = tests_dir / "test_domain.py"
    original_test_src = (
        "import unittest\nfrom domain_engine import SnakeEngine\n\n"
        "class TestSnake(unittest.TestCase):\n"
        "    def test_broken_expectation(self):\n"
        "        self.assertEqual(SnakeEngine().score, 999)\n"
    )
    test_file.write_text(original_test_src, encoding="utf-8")

    passed = OmnisProjectSynthesisEngine._reconcile_residual_test_failures(
        tmp_path, test_file, allow_smoke_fallback=True,
    )
    assert passed is False
    # Acceptance test file must remain byte-for-byte intact
    assert test_file.read_text(encoding="utf-8") == original_test_src


def test_resume_workflow_preserves_ai_synthesized_workspace(tmp_path: Path) -> None:
    """Approving/resuming an AWAITING_APPROVAL AI workflow must NEVER overwrite it with an offline scaffold."""
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from app.cognition.autonomous_engine import AutonomousExecutionEngine

    proj_root = tmp_path / "3d-snake-game"
    proj_root.mkdir()
    original_html = "<!doctype html><html><body><canvas id='snake-canvas'></canvas><h1>3D Snake</h1></body></html>"
    (proj_root / "index.html").write_text(original_html, encoding="utf-8")
    (proj_root / "domain_engine.py").write_text("SCORE_STEP = 10\n", encoding="utf-8")
    (proj_root / "tests").mkdir()
    (proj_root / "tests" / "test_domain.py").write_text(
        "import unittest\nclass T(unittest.TestCase):\n    def test_fail(self):\n        self.assertEqual(1, 2)\n",
        encoding="utf-8",
    )

    wf_record = {
        "id": "wf-snake-1",
        "user_id": "u1",
        "project_id": "p-snake-1",
        "objective": "build a 3d snake game",
        "state": "AWAITING_APPROVAL",
        "generation_mode": "ai_synthesis",
        "model_used": "qwen2.5-coder:14b",
        "started_at": "2026-12-07T17:00:00+00:00",
        "eta_at": "2026-12-07T17:03:00+00:00",
        "initial_eta_seconds": 180.0,
        "remaining_seconds": 30.0,
        "subtasks": [{"stage": "Verification", "title": "Verify", "status": "pending"}],
        "stages": [{"name": "Verification", "status": "pending"}],
        "validation_runs": [],
        "proactive_updates": [],
    }
    db = MagicMock()
    db.get_autonomous_workflow.return_value = wf_record
    db.upsert_autonomous_workflow.side_effect = lambda w: w

    proj_svc = MagicMock()
    proj_svc.get.return_value = SimpleNamespace(id="p-snake-1", name="3d Snake Game", root_path=str(proj_root))

    engine = AutonomousExecutionEngine(
        database=db,
        projects=proj_svc,
        missions=MagicMock(),
        tasks=MagicMock(),
        memory=MagicMock(),
        planning=MagicMock(),
        projects_root=tmp_path,
        notifications=None,
    )
    result = engine.resume_workflow("wf-snake-1", "u1")

    assert result["state"] == "COMPLETED"
    assert result["generation_mode"] == "ai_synthesis"
    assert (proj_root / "index.html").read_text(encoding="utf-8") == original_html
    assert "Offline Scaffold Mode" not in (proj_root / "index.html").read_text(encoding="utf-8")


def test_pause_and_resume_never_falls_back_to_offline_scaffold_when_ai_enabled(tmp_path: Path) -> None:
    """Pausing & resuming an AI workflow (manually or via Stabilization) must resume AI synthesis, never offline scaffold."""
    import threading
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from app.cognition.autonomous_engine import AutonomousExecutionEngine

    proj_root = tmp_path / "paused-ai-app"
    proj_root.mkdir()  # Empty workspace: paused during Architecture before files were written

    wf_record = {
        "id": "wf-paused-ai-1",
        "user_id": "u1",
        "project_id": "p-ai-1",
        "objective": "build a hospital management platform",
        "state": "PAUSED",
        "generation_mode": "ai_synthesis",
        "ai_synthesis_active": True,
        "current_stage": "Architecture",
        "progress_percent": 20,
        "started_at": "2026-12-14T18:00:00+00:00",
        "eta_at": "2026-12-14T18:04:00+00:00",
        "initial_eta_seconds": 240.0,
        "remaining_seconds": 180.0,
        "subtasks": [{"stage": "Architecture", "title": "Architect", "status": "in_progress"}],
        "stages": [{"name": "Architecture", "status": "in_progress"}],
        "validation_runs": [],
        "proactive_updates": [],
    }
    db = MagicMock()
    db.get_autonomous_workflow.return_value = wf_record
    db.upsert_autonomous_workflow.side_effect = lambda w: w

    proj_svc = MagicMock()
    proj_svc.get.return_value = SimpleNamespace(id="p-ai-1", name="Hospital Platform", root_path=str(proj_root))

    engine = AutonomousExecutionEngine(
        database=db,
        projects=proj_svc,
        missions=MagicMock(),
        tasks=MagicMock(),
        memory=MagicMock(),
        planning=MagicMock(),
        projects_root=tmp_path,
        notifications=None,
    )

    # Case A: Live worker waiting at pause gate wakes cleanly without touching offline scaffolds
    pause_ev = threading.Event()
    resumed_signal = threading.Event()
    engine._control_flags["wf-paused-ai-1"] = "PAUSE"
    engine._pause_events["wf-paused-ai-1"] = pause_ev

    def _mock_worker() -> None:
        if not engine._check_interrupted(wf_record):
            resumed_signal.set()

    worker = threading.Thread(target=_mock_worker, daemon=True)
    engine._active_workers["wf-paused-ai-1"] = worker
    worker.start()

    res = engine.resume_workflow("wf-paused-ai-1", "u1")
    assert res["state"] == "RUNNING"
    assert res["generation_mode"] == "ai_synthesis"
    assert resumed_signal.wait(timeout=2.0), "Paused worker thread should wake up cleanly on Resume"
    worker.join(timeout=2.0)
    assert not (proj_root / "index.html").exists(), "Must NOT dump an offline scaffold on live resume!"

    # Case B: No live worker thread & workspace empty -> re-launches AI synthesis (not offline scaffold)
    wf_record["state"] = "PAUSED"
    launched_ai = threading.Event()
    engine._active_workers.clear()
    engine._pause_events.clear()
    engine._run_loop_safe = lambda w, demo, cb, use_live: (launched_ai.set() if use_live else None) or w  # type: ignore[method-assign]

    res2 = engine.resume_workflow("wf-paused-ai-1", "u1")
    assert res2["state"] == "RUNNING"
    assert res2["generation_mode"] == "ai_synthesis"
    assert launched_ai.wait(timeout=2.0), "Should re-launch live AI synthesis instead of completing in offline scaffold!"
