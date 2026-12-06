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
