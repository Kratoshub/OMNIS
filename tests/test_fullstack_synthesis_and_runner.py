"""End-to-end tests for Full-Stack Multi-Page Synthesis, Model Prioritization & Live App Runner."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.cognition.project_synthesis import OmnisProjectSynthesisEngine
from app.config import get_settings
from app.main import app


def test_model_prioritization_prefers_14b_over_7b_and_scales_token_budget() -> None:
    installed = [
        "mxbai-embed-large:latest",
        "qwen2.5-coder:7b",
        "codestral:latest",
        "qwen2.5-coder:14b",
        "deepseek-r1:14b",
    ]
    ranked_coder = OmnisProjectSynthesisEngine.rank_coding_models(
        installed, role="coder", allow_14b=True, allow_32b=False,
    )
    assert ranked_coder[0] == "qwen2.5-coder:14b"
    assert ranked_coder.index("qwen2.5-coder:14b") < ranked_coder.index("qwen2.5-coder:7b")
    assert "mxbai-embed-large:latest" not in ranked_coder

    ranked_arch = OmnisProjectSynthesisEngine.rank_coding_models(
        installed, role="architect", allow_14b=True, allow_32b=False,
    )
    assert ranked_arch[0] == "qwen2.5-coder:14b"

    # Low-RAM hardware automatically demotes 14B in favor of 7B
    ranked_low_ram = OmnisProjectSynthesisEngine.rank_coding_models(
        installed, role="coder", allow_14b=False, allow_32b=False,
    )
    assert ranked_low_ram[0] in {"codestral:latest", "qwen2.5-coder:7b"}

    assert OmnisProjectSynthesisEngine.get_synthesis_token_budget("qwen2.5-coder:14b", "coder") == 6144
    assert OmnisProjectSynthesisEngine.get_synthesis_token_budget("qwen2.5-coder:7b", "coder") == 4096


def test_fullstack_expense_dashboard_synthesis_live_runner_and_cross_page_sync(
    tmp_path: Path, monkeypatch,
) -> None:
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "fullstack.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_REQUIRE_AUTHENTICATION", "false")
    monkeypatch.setenv("OMNIS_SYNTHESIS_MODE", "ollama")
    get_settings.cache_clear()

    seed_json = json.dumps({
        "items": [
            {"title": "Rent", "category": "Housing", "amount": 1500.0, "date": "2026-12-01", "notes": "Dec"},
            {"title": "Groceries", "category": "Food", "amount": 180.0, "date": "2026-12-02", "notes": "Market"},
        ],
    })

    with TestClient(app) as client:
        synth = app.state.autonomous_engine._synthesis
        with (
            patch.object(synth, "available_models", return_value=["qwen2.5-coder:7b", "qwen2.5-coder:14b"]),
            patch.object(synth, "_hardware_allows_large_models", return_value=(True, False)),
            patch.object(synth, "_call_ollama", return_value=seed_json),
        ):
            synth._last_ollama_reachable = True
            wf_resp = client.post(
                "/system/workflows/start",
                json={
                    "user_id": "fs-owner",
                    "objective": "Build a personal expense analytics dashboard",
                    "run_async": False,
                    "synthesis_mode": "ollama",
                },
            )
            assert wf_resp.status_code == 200
            wf = wf_resp.json()
            assert wf["state"] == "COMPLETED"
            assert wf["generation_mode"] == "ai_synthesis"
            assert wf["ai_synthesis_active"] is True
            assert wf["generation_type"] == "Full Stack Application"
            assert wf["architecture_summary"] == "Frontend + Backend + Database"
            assert wf["model_used"] == "qwen2.5-coder:14b"
            assert wf["is_fullstack"] is True
            assert len(wf["pages"]) == 3
            assert len(wf["endpoints"]) >= 5

            project_id = wf["project_id"]
            proj = app.state.project_service.get(project_id, "fs-owner")
            root = Path(proj.root_path)
            for rel in (
                "requirements.txt",
                "backend/models.py",
                "backend/database.py",
                "backend/server.py",
                "frontend/api.js",
                "frontend/pages/dashboard.html",
                "frontend/pages/transactions.html",
                "frontend/pages/reports.html",
                "tests/test_api.py",
            ):
                assert (root / rel).is_file(), f"Missing expected full-stack artifact: {rel}"

            api_js = (root / "frontend" / "api.js").read_text(encoding="utf-8")
            assert "fetch(" in api_js and "/api/expenses" in api_js

            # Launch generated FastAPI app via Managed Live App Runner on dynamic localhost port
            run_resp = client.post(f"/system/projects/{project_id}/run", json={"user_id": "fs-owner"})
            assert run_resp.status_code == 200
            runner = run_resp.json()
            assert runner["running"] is True
            live_url = runner["url"]
            assert live_url and live_url.startswith("http://127.0.0.1:")

            try:
                # Hit REAL running generated FastAPI server (API + Multi-page HTML)
                h = httpx.get(f"{live_url}/health", timeout=3.0)
                assert h.status_code == 200 and h.json()["status"] == "ok"

                created = httpx.post(
                    f"{live_url}/api/expenses",
                    json={"title": "Coffee", "category": "Food", "amount": 6.5, "date": "2026-12-07", "notes": "Latte"},
                    timeout=3.0,
                )
                assert created.status_code == 201
                listed = httpx.get(f"{live_url}/api/expenses", timeout=3.0).json()
                assert any(item["title"] == "Coffee" for item in listed)

                page_html = httpx.get(f"{live_url}/pages/dashboard.html", timeout=3.0)
                assert page_html.status_code == 200
                assert "qwen2.5-coder:14b" in page_html.text

                # Verify cross-page synchronization: BOTH /projects AND /system/workflows reflect exact live URL & model
                projects = client.get("/projects", params={"user_id": "fs-owner"}).json()
                synced_proj = next(p for p in projects if p["id"] == project_id)
                assert synced_proj["is_fullstack"] is True
                assert synced_proj["model_used"] == "qwen2.5-coder:14b"
                assert synced_proj["live_app_running"] is True
                assert synced_proj["live_app_url"] == live_url

                workflows = client.get("/system/workflows", params={"user_id": "fs-owner"}).json()
                synced_wf = next(w for w in workflows if w["id"] == wf["id"])
                assert synced_wf["live_app_running"] is True
                assert synced_wf["live_app_url"] == live_url
            finally:
                stop_resp = client.post(f"/system/projects/{project_id}/stop")
                assert stop_resp.status_code == 200
                assert stop_resp.json()["running"] is False

            # After stop: zero stale URLs across /projects and /system/workflows
            projects_after = client.get("/projects", params={"user_id": "fs-owner"}).json()
            synced_after = next(p for p in projects_after if p["id"] == project_id)
            assert synced_after["live_app_running"] is False
            assert synced_after["live_app_url"] is None
