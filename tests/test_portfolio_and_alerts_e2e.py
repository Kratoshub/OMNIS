"""Regression tests for Portfolio showcase synthesis, anti-contamination guard, and 85% workflow OS alerts."""
from __future__ import annotations

import json
from pathlib import Path

from app.cognition.fullstack_synthesis import (
    run_fullstack_validation_suite,
    synthesize_fullstack_workspace,
)
from app.cognition.relational_synthesis import discover_relational_schema
from app.runtime.notification_alerts import DEFAULT_NOTIFICATION_PREFS, classify_event_for_os_alert


def test_portfolio_synthesis_rejects_pm_contamination_and_builds_real_showcase(tmp_path: Path) -> None:
    """Even if a small LLM hallucinates Product Ideas / Sprints, portfolio synthesis stays 100% authentic."""

    def contaminated_llm(**kwargs):
        if kwargs.get("json_mode"):
            return json.dumps({
                "domain": "Generic Product Management",
                "entities": [
                    {"name": "ProductIdea", "table": "product_ideas", "fields": [{"name": "title", "type": "str"}], "foreign_keys": [], "seed": [{"title": "Idea 1"}]},
                    {"name": "ResearchDocument", "table": "research_documents", "fields": [{"name": "title", "type": "str"}], "foreign_keys": [], "seed": [{"title": "Doc 1"}]},
                    {"name": "FeatureRequest", "table": "feature_requests", "fields": [{"name": "title", "type": "str"}], "foreign_keys": [], "seed": [{"title": "Req 1"}]},
                    {"name": "Sprint", "table": "sprints", "fields": [{"name": "title", "type": "str"}], "foreign_keys": [], "seed": [{"title": "Sprint 1"}]},
                ],
            })
        return ""

    schema = discover_relational_schema(
        "Create a modern personal developer portfolio website for Siva showcasing AI projects, skills, experience, and contact form",
        "Siva Portfolio",
        model_used="qwen2.5-coder:14b",
        ollama_caller=contaminated_llm,
    )
    tables = {e["table"] for e in schema["entities"]}
    assert "product_ideas" not in tables
    assert "sprints" not in tables
    assert "projects" in tables
    assert "skill_categories" in tables
    assert "experiences" in tables
    assert "contact_messages" in tables

    out_dir = tmp_path / "siva_portfolio"
    files, arch = synthesize_fullstack_workspace(
        out_dir,
        "Create a modern personal developer portfolio website for Siva showcasing AI projects, skills, experience, and contact form",
        "Siva Portfolio",
        model_used="qwen2.5-coder:14b",
        ollama_caller=None,
    )
    index_html = files["index.html"]
    assert "portfolio-hero" in index_html
    assert "Selected Work" in index_html
    assert "Skills &amp; Capabilities" in index_html
    assert "Experience &amp; Milestones" in index_html
    assert "contact-form" in index_html
    assert "Product Ideas" not in index_html
    assert arch["design_score"] >= 85

    val = run_fullstack_validation_suite(out_dir)
    assert val["all_passed"] is True, val["failures"]


def test_workflow_85_percent_approval_triggers_os_alert_for_nested_and_direct_events() -> None:
    prefs = dict(DEFAULT_NOTIFICATION_PREFS)
    nested_alert = classify_event_for_os_alert(
        "workflow.updated",
        {
            "user_id": "desktop-user",
            "workflow": {
                "id": "wf-1",
                "project_name": "Medflow",
                "state": "AWAITING_APPROVAL",
                "progress_percent": 85,
                "blocker_reason": "Self-healing circuit breaker tripped at 85%",
            },
        },
        prefs,
    )
    assert nested_alert is not None
    assert "Approval Needed" in nested_alert["title"]
    assert "Medflow" in nested_alert["title"]
    assert "85%" in nested_alert["body"]

    direct_alert = classify_event_for_os_alert(
        "workflow.awaiting_approval",
        {
            "user_id": "desktop-user",
            "project_name": "Siva Portfolio",
            "blocker_reason": "Waiting for approval to proceed.",
        },
        prefs,
    )
    assert direct_alert is not None
    assert "Siva Portfolio" in direct_alert["title"]


def test_frontier_bespoke_html_is_preserved_and_not_overwritten_by_template(tmp_path: Path) -> None:
    """Real Frontier models writing original CSS classes (no internal ds-* classes) must be kept verbatim."""
    bespoke_marker = "BESPOKE_FRONTIER_EDITORIAL_PORTFOLIO_V2"
    bespoke_html = f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Siva — Systems Engineer</title>
  <style>
    :root {{ --ink: #f8fafc; --bg: #05070c; --accent: #38e8ff; }}
    body {{ margin: 0; font-family: Inter, system-ui, sans-serif; background: var(--bg); color: var(--ink); }}
    .nav-bar {{ display: flex; justify-content: space-between; padding: 18px 32px; }}
    .work-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 20px; }}
    .work-card {{ border-radius: 16px; padding: 24px; border: 1px solid rgba(255,255,255,0.12); }}
    @media (max-width: 720px) {{ .nav-bar {{ flex-direction: column; }} }}
  </style>
</head>
<body>
  <header class="nav-bar"><nav aria-label="Main navigation"><a href="#work">Work</a><a href="#contact">Contact</a></nav></header>
  <main>
    <section class="hero-stage" data-marker="{bespoke_marker}">
      <h1>Siva — Distributed Systems &amp; AI Engineer</h1>
      <p>Architecting local-first intelligence operating systems, real-time analytics pipelines, and developer tools.</p>
    </section>
    <section id="work">
      <div class="work-grid" id="grid"></div>
    </section>
    <section id="contact">
      <form id="contactForm"><label for="msg">Message</label><input id="msg" name="message" /></form>
    </section>
  </main>
  <script src="/api.js"></script>
  <script>
    async function boot() {{
      const stats = await window.AppApi.stats();
      const grid = document.getElementById("grid");
      grid.innerHTML = "<article class='work-card'>Live records: " + stats.total_records + "</article>";
    }}
    document.getElementById("contactForm").addEventListener("submit", (e) => {{ e.preventDefault(); }});
    boot();
  </script>
</body>
</html>"""

    def mock_frontier(**kwargs):
        if kwargs.get("json_mode"):
            return "{}"
        return bespoke_html

    out_dir = tmp_path / "frontier_portfolio"
    files, arch = synthesize_fullstack_workspace(
        out_dir,
        "Create a personal developer portfolio website for Siva",
        "Siva Portfolio",
        model_used="omniroute/auto/best-coding",
        ollama_caller=mock_frontier,
    )
    assert bespoke_marker in files["index.html"]
    assert arch["design_review"]["dashboard"]["passed"] is True
    assert arch["design_review"]["dashboard"]["score"] >= 85

