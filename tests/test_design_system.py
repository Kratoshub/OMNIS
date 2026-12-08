"""Tests for OMNIS Universal SaaS Design System, Domain UI Intelligence & Aesthetic Critic."""
from __future__ import annotations

from pathlib import Path

from app.cognition.design_system import evaluate_design_quality
from app.cognition.fullstack_synthesis import (
    run_fullstack_validation_suite,
    synthesize_fullstack_workspace,
)


def test_ecommerce_gets_premium_design_system_cards_charts_and_high_critic_score(tmp_path: Path) -> None:
    root = tmp_path / "ecommerce-design"
    files, arch = synthesize_fullstack_workspace(
        root,
        "Build an E-Commerce Store",
        "Nova Commerce",
        model_used="qwen2.5-coder:14b",
    )

    # Phase 1: Modular CSS design system + offline Chart.js
    for rel in (
        "frontend/design-tokens.css",
        "frontend/layout.css",
        "frontend/components.css",
        "frontend/styles.css",
        "frontend/vendor/chart.umd.js",
    ):
        assert (root / rel).is_file(), f"Missing design system file: {rel}"

    tokens = files["frontend/design-tokens.css"]
    assert "--space-2: 8px;" in tokens
    assert "--radius-md: 12px;" in tokens
    assert '[data-theme="light"]' in tokens

    # Phase 4 & 5: Hero Dashboard + Chart.js canvases + activity feed
    dash = files["frontend/pages/dashboard.html"]
    assert "/vendor/chart.umd.js" in dash
    assert 'id="bar-chart"' in dash
    assert 'id="doughnut-chart"' in dash
    assert "ds-hero" in dash and "ds-kpi-grid" in dash

    # Phase 2 & 6: Domain-aware UI intelligence (Products -> cards, Orders -> table)
    view_modes = {e["table"]: e["view_mode"] for e in arch["entities"]}
    assert view_modes["products"] == "cards"
    assert view_modes["orders"] == "table"

    # Phase 8 & 9: Accessible modal, search, skeleton, toast, theme toggle
    products_html = files["frontend/pages/products.html"]
    assert 'id="create-modal"' in products_html
    assert 'id="search-input"' in products_html
    assert 'id="ds-theme-toggle"' in products_html
    assert "ds-skeleton" in products_html

    # Phase 10: Aesthetic Critic score >= 95/100
    assert arch["design_system_version"] == "2.0"
    assert arch["design_score"] >= 95.0
    assert all(r["passed"] for r in arch["design_review"].values())

    val = run_fullstack_validation_suite(root)
    assert val["all_passed"] is True, val["failures"]


def test_university_app_uses_cards_and_kanban_board(tmp_path: Path) -> None:
    root = tmp_path / "uni-design"
    _, arch = synthesize_fullstack_workspace(
        root,
        "Build a University Study App",
        "Campus Hub",
        model_used="qwen2.5-coder:14b",
    )
    view_modes = {e["table"]: e["view_mode"] for e in arch["entities"]}
    assert view_modes["subjects"] == "cards"
    assert view_modes["materials"] == "cards"
    assert view_modes["assignments"] == "kanban"
    assert arch["design_score"] >= 95.0


def test_aesthetic_critic_flags_dark_on_dark_and_unstyled_pages() -> None:
    broken_html = (
        '<html data-theme="dark"><head><style>body { background: #ffffff; color: #111; }</style></head>'
        "<body><div>Raw unstyled page</div></body></html>"
    )
    review = evaluate_design_quality(broken_html, is_dashboard=False)
    assert review["passed"] is False
    assert review["score"] < 50
    assert any("Contrast hazard" in issue for issue in review["issues"])
