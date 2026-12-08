"""Tests for OMNIS Chief Domain Expertise Engine (Phases 1-9 + Lifecycles + Computed KPIs)."""
from __future__ import annotations

import json
from pathlib import Path

import httpx

from app.cognition.domain_expertise import run_domain_purity_and_contamination_audit
from app.cognition.fullstack_synthesis import (
    run_fullstack_validation_suite,
    synthesize_fullstack_workspace,
)
from app.runtime.live_app_runner import LiveAppRunner


def test_rpg_campaign_studio_domain_expertise_lifecycles_and_computed_kpis(tmp_path: Path) -> None:
    """RPG app must feel built by a Dungeon Master: Quest lifecycles, live PUT transitions, computed KPIs, 0 contamination."""
    root = tmp_path / "realmforge-rpg"
    files, arch = synthesize_fullstack_workspace(
        root,
        "An RPG campaign studio for dungeon masters to manage campaigns, factions, characters, quests, and world events.",
        "RealmForge",
        model_used="qwen2.5-coder:14b",
    )

    # Phase 1 & 3 artifacts
    assert (root / "domain_expert_profile.json").is_file()
    assert (root / "domain_components.json").is_file()
    expert = json.loads((root / "domain_expert_profile.json").read_text(encoding="utf-8"))
    assert "Dungeon Master" in expert["expert_role"]
    assert expert["lifecycles"]["quests"] == ["Available", "Active", "Blocked", "Completed"]

    # Phase 2 & 5: Domain-native language & interactive lifecycle transitions
    dash = files["frontend/pages/dashboard.html"]
    assert "Active records" not in dash
    assert "Entity Volume Overview" not in dash
    assert "World Events Chronicle" in dash
    assert "ds-progress-fill" in dash

    quests_html = files["frontend/pages/quests.html"]
    assert "transitionStage" in quests_html
    assert "Available" in quests_html and "Completed" in quests_html

    # Phases 7, 8, 9: Purity, Contamination, Authenticity Score
    assert arch["domain_purity_passed"] is True
    assert arch["contamination_free"] is True
    assert arch["domain_authenticity_score"] >= 95

    val = run_fullstack_validation_suite(root)
    assert val["all_passed"] is True, val["failures"]

    # Live runner: verify computed SQLAlchemy KPIs & live lifecycle PUT transition
    runner = LiveAppRunner()
    try:
        info = runner.start("rpg-1", root)
        url = info["url"]
        stats = httpx.get(f"{url}/api/stats", timeout=5.0).json()
        assert "status_breakdown" in stats and "quests" in stats["status_breakdown"]
        assert "averages" in stats and "factions" in stats["averages"]
        assert "sums" in stats and "quests" in stats["sums"]

        # Advance quest #1 to Completed and verify completion_pct increases
        before_pct = stats["status_breakdown"]["quests"]["completion_pct"]
        upd = httpx.put(f"{url}/api/quests/1", json={"status": "Completed"}, timeout=5.0)
        assert upd.status_code == 200
        assert upd.json()["status"] == "Completed"
        after_stats = httpx.get(f"{url}/api/stats", timeout=5.0).json()
        assert after_stats["status_breakdown"]["quests"]["completion_pct"] > before_pct
    finally:
        runner.stop("rpg-1")


def test_hospital_startup_university_domain_expertise_purity(tmp_path: Path) -> None:
    cases = [
        ("MedFlow", "A hospital clinic platform for doctors, patients, and appointments."),
        ("FoundryOS", "A startup operating system for founders managing teams, projects, investors, funding rounds, and milestones."),
        ("CampusHub", "A university study platform for students, subjects, assignments, materials, and announcements."),
    ]
    for name, brief in cases:
        root = tmp_path / name.lower()
        _, arch = synthesize_fullstack_workspace(root, brief, name, model_used="qwen2.5-coder:14b")
        assert arch["domain_purity_passed"] is True, name
        assert arch["contamination_free"] is True, name
        assert arch["domain_authenticity_score"] >= 95, name
        val = run_fullstack_validation_suite(root)
        assert val["all_passed"] is True, (name, val["failures"])


def test_contamination_detector_catches_press_space_to_play_in_rpg_dashboard() -> None:
    audit = run_domain_purity_and_contamination_audit(
        project_name="RealmForge",
        project_brief="RPG campaign studio",
        expert_profile={"domain": "RPG", "terminology": {}},
        schema={"entities": [{"table": "quests"}], "relationship_count": 1},
        files={
            "frontend/pages/dashboard.html": "<html><body><h1>RealmForge</h1><p>Press Space To Play</p></body></html>",
        },
    )
    assert audit["contamination_free"] is False
    assert any("Game canvas prompt" in c for c in audit["contaminations"])
