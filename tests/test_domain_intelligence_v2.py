"""End-to-end tests for Workflow Center V2, Domain Intelligence, Manifest & Domain Quality Audit."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.cognition.fullstack_synthesis import (
    run_fullstack_validation_suite,
    synthesize_fullstack_workspace,
)
from app.config import get_settings
from app.main import app


def test_foundry_os_startup_domain_intelligence_and_zero_prompt_leakage(tmp_path: Path) -> None:
    """Project Name 'FoundryOS' + Startup OS brief must produce founder entities, manifest, and zero prompt leakage."""
    root = tmp_path / "foundry-os"
    brief = (
        "Build a startup operating system that helps founders manage teams, projects, "
        "investors, runway, funding rounds, meetings and milestones."
    )
    files, arch = synthesize_fullstack_workspace(
        root,
        brief,
        "FoundryOS",
        model_used="qwen2.5-coder:14b",
    )

    # Phase 2: domain_intelligence.json
    assert (root / "domain_intelligence.json").is_file()
    intel = json.loads((root / "domain_intelligence.json").read_text(encoding="utf-8"))
    assert intel["project_name"] == "FoundryOS"
    assert intel["tagline"] == "Startup Operations Platform"
    assert "Founders" in intel["users"]

    # Phase 3: Real Startup OS SQLAlchemy entities
    entity_tables = [e["table"] for e in arch["entities"]]
    assert entity_tables == ["teams", "projects", "investors", "funding_rounds", "milestones"]
    assert arch["entity_count"] == 5
    assert arch["relationship_count"] == 3

    # Phase 4: Zero prompt leakage in Dashboard
    dash = files["frontend/pages/dashboard.html"]
    assert "<h1>FoundryOS</h1>" in dash
    assert "Startup Operations Platform" in dash
    assert "Build a startup operating system" not in dash

    # Phase 5: Global project_manifest.json
    assert (root / "project_manifest.json").is_file()
    manifest = json.loads((root / "project_manifest.json").read_text(encoding="utf-8"))
    assert manifest["project_name"] == "FoundryOS"
    assert manifest["tagline"] == "Startup Operations Platform"
    assert manifest["entities"] == entity_tables

    # Phase 8: Domain Quality Audit scores stored in architecture.json
    assert arch["domain_score"] >= 90
    assert arch["workflow_score"] >= 90
    assert arch["design_score"] >= 95
    assert arch["prompt_leakage_detected"] is False

    val = run_fullstack_validation_suite(root)
    assert val["all_passed"] is True, val["failures"]


def test_hospital_medflow_synthesis_and_workflow_v2_api(tmp_path: Path, monkeypatch) -> None:
    """POST /system/workflows/start with project_name + project_brief preserves branding & syncs /projects."""
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "v2.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_REQUIRE_AUTHENTICATION", "false")
    monkeypatch.setenv("OMNIS_SYNTHESIS_MODE", "ollama")
    get_settings.cache_clear()

    with TestClient(app) as client:
        synth = app.state.autonomous_engine._synthesis
        with (
            patch.object(synth, "available_models", return_value=["qwen2.5-coder:14b"]),
            patch.object(synth, "_hardware_allows_large_models", return_value=(True, False)),
            patch.object(synth, "_call_ollama", return_value="{}"),
        ):
            synth._last_ollama_reachable = True
            resp = client.post(
                "/system/workflows/start",
                json={
                    "user_id": "v2-owner",
                    "project_name": "MedFlow",
                    "project_brief": "Build a hospital clinic scheduling system for doctors, patients, and appointments.",
                    "run_async": False,
                    "synthesis_mode": "ollama",
                },
            )
            assert resp.status_code == 200
            wf = resp.json()
            assert wf["state"] == "COMPLETED"
            assert wf["project_id"]

            projects = client.get("/projects", params={"user_id": "v2-owner"}).json()
            proj = next(p for p in projects if p["id"] == wf["project_id"])
            assert proj["name"] == "MedFlow"
            assert proj["tagline"] == "Healthcare Operations & Scheduling Platform"
            assert proj["entity_count"] == 3
            assert proj["domain_score"] >= 90
            assert proj["design_score"] >= 95
