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


def test_forgemind_9_module_brief_is_llm_first_not_startup_template(tmp_path: Path) -> None:
    """Brief mentioning 'startup' must STILL call the LLM and build all 9 explicit ForgeMind modules."""
    root = tmp_path / "forgemind"
    brief = (
        "A product development operating system for startup teams. "
        "Core modules: Product Ideas, Research Documents, Feature Requests, Product Roadmaps, "
        "Sprints, Tasks, Team Members, User Feedback, Releases. "
        "Product roadmaps should use timeline style views. Tasks should default to Kanban boards."
    )

    def fake_14b(*, model: str, prompt: str, json_mode: bool = False, **kwargs) -> str:
        if "Principal Product Strategist" in prompt:
            return json.dumps({
                "domain": "Product Development OS",
                "tagline": "Idea-to-Launch Product Operating System",
                "users": ["Founders", "Designers", "Developers", "Product Managers"],
                "business_goals": ["Track sprint progress", "Accelerate release readiness"],
                "workflows": ["Product Discovery", "Roadmap Planning", "Sprint Execution", "Release Delivery"],
                "dashboard_kpis": ["Product Health", "Sprint Progress", "Team Capacity", "Release Readiness"],
                "preferred_ui": ["Timeline", "Kanban", "Milestone Cards", "Velocity Charts"],
                "primary_chart_title": "Sprint Velocity & Module Volume",
                "secondary_chart_title": "Product Workstream Breakdown",
            })
        return json.dumps({
            "domain": "Product Development OS",
            "entities": [
                {"name": "TeamMember", "table": "team_members", "view_mode": "cards", "fields": [{"name": "full_name", "type": "str", "required": True, "index": True}, {"name": "role", "type": "str", "required": True}], "foreign_keys": [], "seed": [{"full_name": "Elena Vance", "role": "Product Lead"}]},
                {"name": "ProductIdea", "table": "product_ideas", "view_mode": "cards", "fields": [{"name": "title", "type": "str", "required": True, "index": True}, {"name": "impact_score", "type": "int", "required": True, "min": 1}], "foreign_keys": [], "seed": [{"title": "AI Spec Assistant", "impact_score": 9}]},
                {"name": "ResearchDocument", "table": "research_documents", "view_mode": "cards", "fields": [{"name": "title", "type": "str", "required": True, "index": True}, {"name": "summary", "type": "text", "required": True}], "foreign_keys": [{"column": "idea_id", "references": "product_ideas", "on_delete": "CASCADE", "required": True}], "seed": [{"title": "Founder Interviews Q4", "summary": "Top workflow bottlenecks", "idea_id": 1}]},
                {"name": "FeatureRequest", "table": "feature_requests", "view_mode": "cards", "fields": [{"name": "title", "type": "str", "required": True, "index": True}, {"name": "votes", "type": "int", "required": True, "min": 0}], "foreign_keys": [{"column": "idea_id", "references": "product_ideas", "on_delete": "CASCADE", "required": True}], "seed": [{"title": "Roadmap Timeline Export", "votes": 42, "idea_id": 1}]},
                {"name": "ProductRoadmap", "table": "product_roadmaps", "view_mode": "timeline", "fields": [{"name": "title", "type": "str", "required": True, "index": True}, {"name": "quarter", "type": "str", "required": True}], "foreign_keys": [], "seed": [{"title": "Q1 Collaboration Engine", "quarter": "Q1 2027"}]},
                {"name": "Sprint", "table": "sprints", "view_mode": "kanban", "fields": [{"name": "name", "type": "str", "required": True, "index": True}, {"name": "status", "type": "str", "required": True}], "foreign_keys": [{"column": "roadmap_id", "references": "product_roadmaps", "on_delete": "CASCADE", "required": True}], "seed": [{"name": "Sprint 14", "status": "Active", "roadmap_id": 1}]},
                {"name": "Task", "table": "tasks", "view_mode": "kanban", "fields": [{"name": "title", "type": "str", "required": True, "index": True}, {"name": "status", "type": "str", "required": True}], "foreign_keys": [{"column": "sprint_id", "references": "sprints", "on_delete": "CASCADE", "required": True}], "seed": [{"title": "Build Kanban Drag-and-Drop", "status": "In Progress", "sprint_id": 1}]},
                {"name": "UserFeedback", "table": "user_feedback", "view_mode": "cards", "fields": [{"name": "title", "type": "str", "required": True, "index": True}, {"name": "sentiment", "type": "str", "required": True}], "foreign_keys": [], "seed": [{"title": "Love the timeline view", "sentiment": "Positive"}]},
                {"name": "Release", "table": "releases", "view_mode": "cards", "fields": [{"name": "version", "type": "str", "required": True, "index": True}, {"name": "status", "type": "str", "required": True}], "foreign_keys": [{"column": "roadmap_id", "references": "product_roadmaps", "on_delete": "CASCADE", "required": True}], "seed": [{"version": "v1.4.0", "status": "Ready", "roadmap_id": 1}]},
            ],
        })

    files, arch = synthesize_fullstack_workspace(
        root,
        brief,
        "ForgeMind",
        model_used="qwen2.5-coder:14b",
        ollama_caller=fake_14b,
    )

    tables = [e["table"] for e in arch["entities"]]
    assert len(tables) == 9
    assert "investors" not in tables and "funding_rounds" not in tables
    assert {"product_ideas", "research_documents", "feature_requests", "product_roadmaps", "sprints", "tasks", "team_members", "user_feedback", "releases"} == set(tables)

    modes = {e["table"]: e["view_mode"] for e in arch["entities"]}
    assert modes["product_roadmaps"] == "timeline"
    assert modes["tasks"] == "kanban"
    assert modes["releases"] == "cards"
    assert modes["user_feedback"] == "cards"

    dash = files["frontend/pages/dashboard.html"]
    assert "Idea-to-Launch Product Operating System" in dash
    assert "Sprint Velocity & Module Volume" in dash
    assert "ds-timeline" in files["frontend/pages/product-roadmaps.html"]

    val = run_fullstack_validation_suite(root)
    assert val["all_passed"] is True, val["failures"]


def test_workflow_v2_accepts_prd_attachment_and_passes_to_model(tmp_path: Path, monkeypatch) -> None:
    """Attaching a PRD/spec file in Workflow Center extracts its text and feeds it into synthesis."""
    import base64

    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "att.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_REQUIRE_AUTHENTICATION", "false")
    monkeypatch.setenv("OMNIS_SYNTHESIS_MODE", "ollama")
    get_settings.cache_clear()

    seen_prompts: list[str] = []

    def capture_llm(*, model: str, prompt: str, json_mode: bool = False, **kwargs) -> str:
        seen_prompts.append(prompt)
        return "{}"

    prd_text = "# FleetPulse PRD\nEntities: Vehicles, Drivers, MaintenanceLogs.\n"
    prd_b64 = base64.b64encode(prd_text.encode("utf-8")).decode("ascii")

    with TestClient(app) as client:
        synth = app.state.autonomous_engine._synthesis
        with (
            patch.object(synth, "available_models", return_value=["qwen2.5-coder:14b"]),
            patch.object(synth, "_hardware_allows_large_models", return_value=(True, False)),
            patch.object(synth, "_call_ollama", side_effect=capture_llm),
        ):
            synth._last_ollama_reachable = True
            resp = client.post(
                "/system/workflows/start",
                json={
                    "user_id": "att-owner",
                    "project_name": "FleetPulse",
                    "project_brief": "Build a fleet management platform from the attached PRD.",
                    "attachments": [{"name": "fleet_prd.md", "content_base64": prd_b64}],
                    "run_async": False,
                    "synthesis_mode": "ollama",
                },
            )
            assert resp.status_code == 200
            wf = resp.json()
            assert wf["state"] == "COMPLETED"
            assert any("FleetPulse PRD" in p and "MaintenanceLogs" in p for p in seen_prompts)
