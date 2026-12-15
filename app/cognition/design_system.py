"""OMNIS Universal SaaS Design System, Domain UI Intelligence & Aesthetic Critic (Phases 1-10).

Generates Linear / Stripe / Vercel-grade multi-page web applications with:
  - Phase 1: Modular CSS system (design-tokens.css, layout.css, components.css) on an 8px scale
  - Phase 2 & 6: Domain-aware UI intelligence (Cards, Kanban, Data Table, Accent Palettes)
  - Phase 3: Reusable component library (KPIs, Cards, Tables, Search, Filters, Modals, Badges, Toasts)
  - Phase 4 & 5: Hero Dashboard with offline Chart.js (Bar + Doughnut) visualizations
  - Phase 7 & 8: Responsive sidebar/mobile drawer + WCAG AA contrast & keyboard accessibility
  - Phase 9: Skeleton loaders, empty states, smooth hover/modal transitions, Dark/Light toggle
  - Phase 10: Automated Aesthetic Critic (0-100 score) preventing contrast clashes & weak layouts
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Phase 2 & 6: Domain Theme & UI View-Mode Intelligence
# ---------------------------------------------------------------------------

_DOMAIN_PALETTES: dict[str, dict[str, str]] = {
    "ecommerce": {
        "name": "Shopify Emerald",
        "accent": "#6366f1",
        "accent_hover": "#4f46e5",
        "accent_2": "#10b981",
        "accent_soft": "rgba(99, 102, 241, 0.14)",
        "default_theme": "dark",
    },
    "university": {
        "name": "Academic Indigo",
        "accent": "#818cf8",
        "accent_hover": "#6366f1",
        "accent_2": "#38bdf8",
        "accent_soft": "rgba(129, 140, 248, 0.15)",
        "default_theme": "dark",
    },
    "crm": {
        "name": "Linear Cobalt",
        "accent": "#3b82f6",
        "accent_hover": "#2563eb",
        "accent_2": "#f59e0b",
        "accent_soft": "rgba(59, 130, 246, 0.15)",
        "default_theme": "dark",
    },
    "expense": {
        "name": "Stripe Teal",
        "accent": "#14b8a6",
        "accent_hover": "#0d9488",
        "accent_2": "#6366f1",
        "accent_soft": "rgba(20, 184, 166, 0.15)",
        "default_theme": "dark",
    },
    "portfolio": {
        "name": "Vercel Violet",
        "accent": "#a78bfa",
        "accent_hover": "#8b5cf6",
        "accent_2": "#22d3ee",
        "accent_soft": "rgba(167, 139, 250, 0.15)",
        "default_theme": "dark",
    },
    "rpg": {
        "name": "Chronicle Gold",
        "accent": "#f59e0b",
        "accent_hover": "#d97706",
        "accent_2": "#a855f7",
        "accent_soft": "rgba(245, 158, 11, 0.16)",
        "default_theme": "dark",
    },
    "startup": {
        "name": "Foundry Obsidian",
        "accent": "#6366f1",
        "accent_hover": "#4f46e5",
        "accent_2": "#38bdf8",
        "accent_soft": "rgba(99, 102, 241, 0.16)",
        "default_theme": "dark",
    },
    "hospital": {
        "name": "Clinical Teal",
        "accent": "#0ea5e9",
        "accent_hover": "#0284c7",
        "accent_2": "#10b981",
        "accent_soft": "rgba(14, 165, 233, 0.15)",
        "default_theme": "dark",
    },
    "default": {
        "name": "OMNIS Slate",
        "accent": "#6366f1",
        "accent_hover": "#4f46e5",
        "accent_2": "#22d3ee",
        "accent_soft": "rgba(99, 102, 241, 0.15)",
        "default_theme": "dark",
    },
}

_CARD_ENTITIES = {
    "products", "subjects", "courses", "materials", "projects", "recipes",
    "skills", "collections", "doctors", "listings", "properties", "events",
    "teams", "team_members", "investors", "releases", "feedback", "user_feedback",
    "ideas", "product_ideas", "research_documents", "feature_requests",
}
_KANBAN_ENTITIES = {
    "opportunities", "leads", "tasks", "tickets", "assignments", "issues",
    "sprints",
}
_TIMELINE_ENTITIES = {
    "roadmaps", "product_roadmaps", "milestones", "schedules",
}


def select_domain_palette(domain: str, objective: str) -> dict[str, str]:
    low = f"{domain} {objective}".lower()
    if any(k in low for k in ("rpg", "dungeon", "campaign", "quest", "faction", "lore", "guild", "tabletop")):
        return _DOMAIN_PALETTES["rpg"]
    if any(k in low for k in ("startup", "founder", "runway", "investor", "funding", "foundry", "product development", "roadmap", "sprint")):
        return _DOMAIN_PALETTES["startup"]
    if any(k in low for k in ("hospital", "clinic", "patient", "doctor", "medical", "healthcare")):
        return _DOMAIN_PALETTES["hospital"]
    if any(k in low for k in ("commerce", "store", "shop", "retail", "product")):
        return _DOMAIN_PALETTES["ecommerce"]
    if any(k in low for k in ("university", "study", "school", "course", "academic")):
        return _DOMAIN_PALETTES["university"]
    if any(k in low for k in ("crm", "sales", "lead", "pipeline", "deal")):
        return _DOMAIN_PALETTES["crm"]
    if any(k in low for k in ("expense", "budget", "finance", "ledger", "invoice")):
        return _DOMAIN_PALETTES["expense"]
    if any(k in low for k in ("portfolio", "agency", "resume")):
        return _DOMAIN_PALETTES["portfolio"]
    return _DOMAIN_PALETTES["default"]


def select_entity_view_mode(entity: dict[str, Any]) -> str:
    """Phase 6 UI Intelligence: honor LLM view_mode first, else pick timeline/kanban/cards/table."""
    explicit = str(entity.get("view_mode") or "").strip().lower()
    if explicit in {"cards", "kanban", "timeline", "table"}:
        return explicit
    table = entity["table"].lower()
    field_names = {f["name"].lower() for f in entity.get("fields", [])}
    if table in _TIMELINE_ENTITIES or "roadmap" in table:
        return "timeline"
    if table in _KANBAN_ENTITIES or ("status" in field_names and "task" in table):
        return "kanban"
    if table in _CARD_ENTITIES or any(k in table for k in ("idea", "feedback", "release", "doc", "member")):
        return "cards"
    return "table"


def load_offline_chart_js() -> str:
    """Load bundled offline Chart.js from app/omnis_ui/assets/chart.umd.js."""
    chart_path = Path(__file__).resolve().parent.parent / "omnis_ui" / "assets" / "chart.umd.js"
    if chart_path.is_file():
        return chart_path.read_text(encoding="utf-8")
    return "/* Chart.js offline fallback stub */\nwindow.Chart = window.Chart || function () {};\n"


# ---------------------------------------------------------------------------
# Phase 1: Universal Design System CSS (design-tokens.css, layout.css, components.css)
# ---------------------------------------------------------------------------

def generate_design_tokens_css(palette: dict[str, str]) -> str:
    return f"""/* OMNIS Universal Design System — Phase 1: Design Tokens (8px Scale, WCAG AA+) */
:root,
[data-theme="dark"] {{
  --ds-bg: #090d16;
  --ds-bg-subtle: #0f1624;
  --ds-surface: #131c2e;
  --ds-surface-hover: #182338;
  --ds-surface-elevated: #1b2740;
  --ds-border: rgba(148, 163, 184, 0.16);
  --ds-border-strong: rgba(148, 163, 184, 0.28);
  --ds-text: #f1f5f9;
  --ds-text-secondary: #cbd5e1;
  --ds-muted: #94a3b8;
  --ds-input-bg: #0b1220;

  --ds-accent: {palette['accent']};
  --ds-accent-hover: {palette['accent_hover']};
  --ds-accent-2: {palette['accent_2']};
  --ds-accent-soft: {palette['accent_soft']};

  --ds-success: #10b981;
  --ds-success-soft: rgba(16, 185, 129, 0.16);
  --ds-warning: #f59e0b;
  --ds-warning-soft: rgba(245, 158, 11, 0.16);
  --ds-danger: #ef4444;
  --ds-danger-soft: rgba(239, 68, 68, 0.16);
  --ds-info: #38bdf8;
  --ds-info-soft: rgba(56, 189, 248, 0.16);

  /* 8px Spacing System */
  --space-1: 4px;
  --space-2: 8px;
  --space-3: 12px;
  --space-4: 16px;
  --space-5: 24px;
  --space-6: 32px;
  --space-7: 40px;
  --space-8: 48px;

  /* Radii */
  --radius-sm: 8px;
  --radius-md: 12px;
  --radius-lg: 16px;
  --radius-xl: 20px;
  --radius-pill: 999px;

  /* Elevation */
  --shadow-sm: 0 1px 2px rgba(2, 6, 23, 0.45);
  --shadow-md: 0 8px 24px rgba(2, 6, 23, 0.45);
  --shadow-lg: 0 20px 48px rgba(2, 6, 23, 0.65);

  /* Typography */
  --font-sans: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  --font-mono: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace;

  /* Motion */
  --ease: cubic-bezier(0.22, 1, 0.36, 1);
  --dur-fast: 150ms;
  --dur-base: 220ms;
}}

[data-theme="light"] {{
  --ds-bg: #f8fafc;
  --ds-bg-subtle: #f1f5f9;
  --ds-surface: #ffffff;
  --ds-surface-hover: #f8fafc;
  --ds-surface-elevated: #ffffff;
  --ds-border: rgba(15, 23, 42, 0.1);
  --ds-border-strong: rgba(15, 23, 42, 0.2);
  --ds-text: #0f172a;
  --ds-text-secondary: #334155;
  --ds-muted: #64748b;
  --ds-input-bg: #ffffff;
  --shadow-sm: 0 1px 2px rgba(15, 23, 42, 0.06);
  --shadow-md: 0 6px 20px rgba(15, 23, 42, 0.08);
  --shadow-lg: 0 18px 40px rgba(15, 23, 42, 0.14);
}}

*, *::before, *::after {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; min-height: 100vh; }}
body {{
  font-family: var(--font-sans);
  background: var(--ds-bg);
  color: var(--ds-text);
  line-height: 1.55;
  -webkit-font-smoothing: antialiased;
}}
a {{ color: var(--ds-accent); text-decoration: none; }}
:focus-visible {{
  outline: 2px solid var(--ds-accent);
  outline-offset: 2px;
}}
"""


def generate_layout_css() -> str:
    return """/* OMNIS Universal Design System — Phase 7: Responsive SaaS Shell & Layouts */
.ds-app {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  min-height: 100vh;
}

.ds-sidebar {
  background: var(--ds-bg-subtle);
  border-right: 1px solid var(--ds-border);
  padding: var(--space-5) var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
  position: sticky;
  top: 0;
  height: 100vh;
  overflow-y: auto;
}

.ds-brand {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-2);
}

.ds-brand-mark {
  width: 36px;
  height: 36px;
  border-radius: var(--radius-md);
  background: linear-gradient(135deg, var(--ds-accent), var(--ds-accent-2));
  color: #ffffff;
  font-weight: 800;
  font-size: 16px;
  display: grid;
  place-items: center;
  flex-shrink: 0;
  box-shadow: var(--shadow-sm);
}

.ds-brand-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--ds-text);
  line-height: 1.25;
}

.ds-brand-sub {
  font-size: 11px;
  color: var(--ds-muted);
}

.ds-nav {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.ds-nav-section {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--ds-muted);
  padding: var(--space-2) var(--space-3);
  margin-top: var(--space-2);
}

.ds-nav-link {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  padding: 10px var(--space-3);
  border-radius: var(--radius-md);
  color: var(--ds-text-secondary);
  font-size: 14px;
  font-weight: 500;
  transition: background var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease);
}

.ds-nav-link:hover {
  background: var(--ds-surface-hover);
  color: var(--ds-text);
}

.ds-nav-link.active {
  background: var(--ds-accent-soft);
  color: var(--ds-accent);
  font-weight: 600;
}

.ds-sidebar-footer {
  margin-top: auto;
  padding-top: var(--space-4);
  border-top: 1px solid var(--ds-border);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  font-size: 12px;
  color: var(--ds-muted);
}

.ds-main-wrap {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.ds-topbar {
  position: sticky;
  top: 0;
  z-index: 20;
  background: color-mix(in srgb, var(--ds-bg) 86%, transparent);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--ds-border);
  padding: var(--space-3) var(--space-6);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
}

.ds-topbar-left, .ds-topbar-right {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.ds-menu-btn {
  display: none;
}

.ds-content {
  max-width: 1280px;
  width: 100%;
  margin: 0 auto;
  padding: var(--space-6);
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}

.ds-hero {
  background: linear-gradient(135deg, var(--ds-surface), var(--ds-surface-elevated));
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-xl);
  padding: var(--space-6);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  box-shadow: var(--shadow-sm);
}

.ds-hero h1 {
  margin: 0 0 var(--space-1);
  font-size: clamp(1.45rem, 2.4vw, 1.9rem);
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--ds-text);
}

.ds-hero p {
  margin: 0;
  color: var(--ds-muted);
  font-size: 14px;
  max-width: 680px;
}

.ds-kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: var(--space-4);
}

.ds-chart-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(340px, 1fr));
  gap: var(--space-4);
}

.ds-card-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: var(--space-4);
}

.ds-kanban {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: var(--space-4);
  align-items: start;
}

.ds-kanban-col {
  background: var(--ds-bg-subtle);
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-lg);
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.ds-kanban-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
  font-weight: 700;
  color: var(--ds-text);
}

.ds-timeline {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  padding-left: 28px;
}

.ds-timeline::before {
  content: "";
  position: absolute;
  left: 9px;
  top: 6px;
  bottom: 6px;
  width: 2px;
  background: var(--ds-border-strong);
}

.ds-timeline-item {
  position: relative;
}

.ds-timeline-dot {
  position: absolute;
  left: -24px;
  top: 20px;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: var(--ds-accent);
  box-shadow: 0 0 0 4px var(--ds-accent-soft);
}

@media (max-width: 900px) {
  .ds-app {
    grid-template-columns: 1fr;
  }
  .ds-sidebar {
    position: fixed;
    left: 0;
    top: 0;
    bottom: 0;
    width: 260px;
    z-index: 50;
    transform: translateX(-100%);
    transition: transform var(--dur-base) var(--ease);
    box-shadow: var(--shadow-lg);
  }
  .ds-sidebar.open {
    transform: translateX(0);
  }
  .ds-menu-btn {
    display: inline-flex;
  }
  .ds-topbar, .ds-content {
    padding-left: var(--space-4);
    padding-right: var(--space-4);
  }
}
"""


def generate_components_css() -> str:
    return """/* OMNIS Universal Design System — Phase 3 & 9: Reusable SaaS Components & Premium UX */
.ds-panel {
  background: var(--ds-surface);
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-lg);
  padding: var(--space-5);
  box-shadow: var(--shadow-sm);
}

.ds-panel-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  margin-bottom: var(--space-4);
}

.ds-panel-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: var(--ds-text);
}

.ds-panel-sub {
  margin: 2px 0 0;
  font-size: 13px;
  color: var(--ds-muted);
}

.ds-kpi {
  background: var(--ds-surface);
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-lg);
  padding: var(--space-5);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  transition: transform var(--dur-fast) var(--ease), border-color var(--dur-fast) var(--ease);
  box-shadow: var(--shadow-sm);
}

.ds-kpi:hover {
  transform: translateY(-2px);
  border-color: var(--ds-border-strong);
}

.ds-kpi-label {
  font-size: 12px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--ds-muted);
}

.ds-kpi-value {
  font-size: 30px;
  font-weight: 800;
  letter-spacing: -0.02em;
  color: var(--ds-text);
  line-height: 1.1;
}

.ds-kpi-foot {
  font-size: 12px;
  color: var(--ds-muted);
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.ds-card {
  background: var(--ds-surface);
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-lg);
  padding: var(--space-5);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  transition: transform var(--dur-fast) var(--ease), border-color var(--dur-fast) var(--ease), box-shadow var(--dur-fast) var(--ease);
  box-shadow: var(--shadow-sm);
}

.ds-card:hover {
  transform: translateY(-3px);
  border-color: var(--ds-accent);
  box-shadow: var(--shadow-md);
}

.ds-card-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: var(--ds-text);
}

.ds-card-meta {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  align-items: center;
}

.ds-card-body {
  font-size: 13px;
  color: var(--ds-text-secondary);
  display: grid;
  gap: 6px;
}

.ds-card-footer {
  margin-top: auto;
  padding-top: var(--space-3);
  border-top: 1px solid var(--ds-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

/* Badges & Pills */
.ds-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: var(--radius-pill);
  font-size: 12px;
  font-weight: 600;
  background: var(--ds-accent-soft);
  color: var(--ds-accent);
  border: 1px solid transparent;
}

.ds-badge-success { background: var(--ds-success-soft); color: var(--ds-success); }
.ds-badge-warning { background: var(--ds-warning-soft); color: var(--ds-warning); }
.ds-badge-danger { background: var(--ds-danger-soft); color: var(--ds-danger); }
.ds-badge-info { background: var(--ds-info-soft); color: var(--ds-info); }
.ds-badge-neutral { background: var(--ds-bg-subtle); color: var(--ds-text-secondary); border-color: var(--ds-border); }

.ds-status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--ds-success);
  display: inline-block;
}

/* Buttons */
.ds-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  padding: 9px 16px;
  border-radius: var(--radius-md);
  border: 1px solid transparent;
  font-family: inherit;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: background var(--dur-fast) var(--ease), transform var(--dur-fast) var(--ease), border-color var(--dur-fast) var(--ease);
}

.ds-btn-primary {
  background: var(--ds-accent);
  color: #ffffff;
}
.ds-btn-primary:hover { background: var(--ds-accent-hover); transform: translateY(-1px); }

.ds-btn-secondary {
  background: var(--ds-surface-elevated);
  color: var(--ds-text);
  border-color: var(--ds-border-strong);
}
.ds-btn-secondary:hover { background: var(--ds-surface-hover); }

.ds-btn-danger {
  background: var(--ds-danger-soft);
  color: var(--ds-danger);
}
.ds-btn-danger:hover { background: var(--ds-danger); color: #ffffff; }

.ds-btn-sm {
  padding: 6px 12px;
  font-size: 12px;
  border-radius: var(--radius-sm);
}

/* Toolbar & Inputs */
.ds-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.ds-toolbar-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.ds-input, .ds-select, .ds-textarea {
  background: var(--ds-input-bg);
  color: var(--ds-text);
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-md);
  padding: 9px 12px;
  font-family: inherit;
  font-size: 14px;
  transition: border-color var(--dur-fast) var(--ease), box-shadow var(--dur-fast) var(--ease);
}

.ds-input::placeholder, .ds-textarea::placeholder { color: var(--ds-muted); }
.ds-input:focus, .ds-select:focus, .ds-textarea:focus {
  outline: none;
  border-color: var(--ds-accent);
  box-shadow: 0 0 0 3px var(--ds-accent-soft);
}

.ds-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.ds-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--ds-text-secondary);
}

/* Data Table */
.ds-table-wrap {
  width: 100%;
  overflow-x: auto;
  border-radius: var(--radius-md);
  border: 1px solid var(--ds-border);
}

.ds-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
  text-align: left;
}

.ds-table thead {
  background: var(--ds-bg-subtle);
}

.ds-table th {
  padding: 12px 16px;
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--ds-muted);
  border-bottom: 1px solid var(--ds-border);
  white-space: nowrap;
}

.ds-table td {
  padding: 14px 16px;
  border-bottom: 1px solid var(--ds-border);
  color: var(--ds-text);
  vertical-align: middle;
}

.ds-table tbody tr:last-child td { border-bottom: 0; }
.ds-table tbody tr:hover { background: var(--ds-surface-hover); }

/* Progress Bar */
.ds-progress {
  height: 8px;
  border-radius: var(--radius-pill);
  background: var(--ds-bg-subtle);
  overflow: hidden;
}

.ds-progress-fill {
  height: 100%;
  border-radius: var(--radius-pill);
  background: linear-gradient(90deg, var(--ds-accent), var(--ds-accent-2));
}

/* Charts */
.ds-chart-box {
  position: relative;
  height: 260px;
  width: 100%;
}

/* Modal Dialog */
.ds-modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(2, 6, 23, 0.72);
  backdrop-filter: blur(6px);
  display: none;
  place-items: center;
  padding: var(--space-4);
  z-index: 100;
}

.ds-modal-backdrop.open {
  display: grid;
}

.ds-modal {
  width: 100%;
  max-width: 520px;
  background: var(--ds-surface);
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-xl);
  padding: var(--space-6);
  box-shadow: var(--shadow-lg);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  animation: dsFadeUp 180ms var(--ease);
}

.ds-modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.ds-modal-form {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.ds-modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
  margin-top: var(--space-2);
}

/* Skeleton, Empty State & Toast */
.ds-skeleton {
  height: 72px;
  border-radius: var(--radius-md);
  background: linear-gradient(90deg, var(--ds-surface) 25%, var(--ds-surface-elevated) 50%, var(--ds-surface) 75%);
  background-size: 200% 100%;
  animation: dsShimmer 1.3s infinite linear;
}

.ds-empty {
  text-align: center;
  padding: var(--space-8) var(--space-5);
  border: 1px dashed var(--ds-border-strong);
  border-radius: var(--radius-lg);
  color: var(--ds-muted);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-3);
}

.ds-toast-stack {
  position: fixed;
  right: var(--space-5);
  bottom: var(--space-5);
  z-index: 200;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.ds-toast {
  background: var(--ds-surface-elevated);
  color: var(--ds-text);
  border: 1px solid var(--ds-border-strong);
  border-left: 4px solid var(--ds-accent);
  border-radius: var(--radius-md);
  padding: 12px 16px;
  font-size: 13px;
  font-weight: 600;
  box-shadow: var(--shadow-md);
  animation: dsFadeUp 180ms var(--ease);
}

.ds-toast.success { border-left-color: var(--ds-success); }
.ds-toast.error { border-left-color: var(--ds-danger); }

.ds-activity-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.ds-activity-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: 12px var(--space-4);
  border-radius: var(--radius-md);
  background: var(--ds-bg-subtle);
  border: 1px solid var(--ds-border);
}

@keyframes dsShimmer {
  0% { background-position: 200% 0; }
  100% { background-position: -200% 0; }
}

@keyframes dsFadeUp {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}
"""


def generate_styles_bundle_css() -> str:
    """Entrypoint frontend/styles.css importing the 3 modular design system layers."""
    return (
        '/* OMNIS Universal Design System Bundle */\n'
        '@import url("/design-tokens.css");\n'
        '@import url("/layout.css");\n'
        '@import url("/components.css");\n'
    )


# ---------------------------------------------------------------------------
# Shared Shell HTML Helper
# ---------------------------------------------------------------------------

def _render_sidebar_and_shell_open(
    schema: dict[str, Any],
    project_name: str,
    active_slug: str,
    page_title: str,
    *,
    include_chart_js: bool = False,
) -> str:
    initials = "".join(w[0].upper() for w in re.findall(r"[A-Za-z0-9]+", project_name)[:2]) or "OM"
    nav_items = []
    for p in schema["pages"]:
        active_cls = " active" if p["slug"] == active_slug else ""
        aria_curr = ' aria-current="page"' if p["slug"] == active_slug else ""
        nav_items.append(
            f'<a href="/pages/{p["slug"]}.html" class="ds-nav-link{active_cls}"{aria_curr}>'
            f'<span>{p["title"]}</span>'
            f'</a>'
        )
    chart_tag = '  <script src="/vendor/chart.umd.js"></script>\n' if include_chart_js else ""
    return f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{project_name} · {page_title}</title>
  <link rel="stylesheet" href="/design-tokens.css" />
  <link rel="stylesheet" href="/layout.css" />
  <link rel="stylesheet" href="/components.css" />
  <link rel="stylesheet" href="/styles.css" />
{chart_tag}</head>
<body>
  <div class="ds-app">
    <aside class="ds-sidebar" id="ds-sidebar" aria-label="Primary navigation">
      <div class="ds-brand">
        <div class="ds-brand-mark" aria-hidden="true">{initials}</div>
        <div>
          <div class="ds-brand-title">{project_name}</div>
          <div class="ds-brand-sub">{schema["domain"]}</div>
        </div>
      </div>
      <nav class="ds-nav" aria-label="Workspace pages">
        <div class="ds-nav-section">Workspace</div>
        {"".join(nav_items)}
      </nav>
      <div class="ds-sidebar-footer">
        <div><span class="ds-status-dot" aria-hidden="true"></span> SQLite Relational Live</div>
        <div>{schema["entity_count"]} entities · {schema["relationship_count"]} relations</div>
        <div>Model: <code>{schema["model_used"]}</code></div>
      </div>
    </aside>
    <div class="ds-main-wrap">
      <header class="ds-topbar">
        <div class="ds-topbar-left">
          <button type="button" class="ds-btn ds-btn-secondary ds-btn-sm ds-menu-btn" id="ds-menu-toggle" aria-label="Toggle navigation">Menu</button>
          <span class="ds-badge ds-badge-neutral">{page_title}</span>
        </div>
        <div class="ds-topbar-right">
          <button type="button" class="ds-btn ds-btn-secondary ds-btn-sm" id="ds-theme-toggle" aria-label="Toggle color theme">Light / Dark</button>
        </div>
      </header>
      <main class="ds-content">"""


_SHELL_FOOTER_JS = """      </main>
    </div>
  </div>
  <div class="ds-toast-stack" id="ds-toast-stack" aria-live="polite"></div>
  <script src="/api.js"></script>
  <script>
    (function initShell() {
      const savedTheme = localStorage.getItem("omnis-app-theme");
      if (savedTheme === "light" || savedTheme === "dark") {
        document.documentElement.setAttribute("data-theme", savedTheme);
      }
      const themeBtn = document.getElementById("ds-theme-toggle");
      if (themeBtn) {
        themeBtn.addEventListener("click", () => {
          const cur = document.documentElement.getAttribute("data-theme") || "dark";
          const next = cur === "dark" ? "light" : "dark";
          document.documentElement.setAttribute("data-theme", next);
          localStorage.setItem("omnis-app-theme", next);
        });
      }
      const menuBtn = document.getElementById("ds-menu-toggle");
      const sidebar = document.getElementById("ds-sidebar");
      if (menuBtn && sidebar) {
        menuBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
      }
      window.showToast = (message, kind = "success") => {
        const stack = document.getElementById("ds-toast-stack");
        if (!stack) return;
        const el = document.createElement("div");
        el.className = "ds-toast " + kind;
        el.textContent = message;
        stack.appendChild(el);
        setTimeout(() => el.remove(), 3200);
      };
    })();
  </script>"""


# ---------------------------------------------------------------------------
# Phase 4 & 5: Hero Dashboard with Offline Chart.js & Live Activity
# ---------------------------------------------------------------------------

def generate_premium_dashboard_html(
    schema: dict[str, Any],
    project_name: str,
    subtitle: str,
    palette: dict[str, str],
    *,
    domain_intel: dict[str, Any] | None = None,
    expert_profile: dict[str, Any] | None = None,
    domain_components: dict[str, Any] | None = None,
) -> str:
    shell_open = _render_sidebar_and_shell_open(
        schema, project_name, "dashboard", "Dashboard", include_chart_js=True,
    )
    terms = (expert_profile or {}).get("terminology") or {}
    unit_plural = str(terms.get("unit_plural") or "Workspace Entries")
    status_pill = str(terms.get("status_label") or "Live")
    activity_title = str(terms.get("activity_title") or "Live Domain Feed")
    schedule_title = str(terms.get("schedule_title") or "Active Workflow Queue")
    meter_label = str(terms.get("meter_label") or "Workflow Completion")

    quick_actions = "\n          ".join(
        f'<a href="/pages/{e["table"].replace("_", "-")}.html" class="ds-btn ds-btn-secondary ds-btn-sm">+ {e["name"]}</a>'
        for e in schema["entities"][:4]
    )
    personas = (expert_profile or {}).get("users") or (domain_intel or {}).get("users") or []
    persona_pills = ""
    if personas:
        persona_pills = (
            '<div class="ds-toolbar-group" style="margin-top:10px;">'
            + "".join(f'<span class="ds-badge ds-badge-neutral">{u}</span>' for u in personas[:4])
            + "</div>"
        )
    kpi_cards = "\n        ".join(
        f'<a href="/pages/{e["table"].replace("_", "-")}.html" class="ds-kpi">'
        f'<span class="ds-kpi-label">{e["table"].replace("_", " ").title()}</span>'
        f'<strong class="ds-kpi-value" id="kpi-{e["table"]}">—</strong>'
        f'<div class="ds-kpi-foot"><span>{unit_plural}</span><span class="ds-badge ds-badge-success">{status_pill}</span></div>'
        f'</a>'
        for e in schema["entities"]
    )
    widget_badges = "\n        ".join(
        f'<span class="ds-badge ds-badge-neutral">{w}</span>'
        for w in ((domain_components or {}).get("specialized_widgets") or [])[:4]
    ) or '<span class="ds-badge ds-badge-neutral">Relational SQLite Active</span>'

    entities_meta = json.dumps([
        {
            "table": e["table"],
            "name": e["name"],
            "labelField": e["fields"][0]["name"],
            "numericField": next((f["name"] for f in e["fields"] if f["type"] in {"float", "int"}), None),
            "slug": e["table"].replace("_", "-"),
        }
        for e in schema["entities"]
    ])

    intel_primary = domain_intel.get("primary_chart_title") if domain_intel else None
    intel_secondary = domain_intel.get("secondary_chart_title") if domain_intel else None
    primary_chart_title = (
        intel_primary
        if intel_primary and intel_primary != "Workspace Volume Overview"
        else (terms.get("primary_chart") or f"{schema['domain']} Activity")
    )
    secondary_chart_title = (
        intel_secondary
        if intel_secondary and intel_secondary != "Workstream Distribution"
        else (terms.get("secondary_chart") or f"{schema['domain']} Distribution")
    )

    return f"""{shell_open}
        <section class="ds-hero" aria-label="Overview">
          <div>
            <h1>{project_name}</h1>
            <p>{subtitle}</p>
            {persona_pills}
          </div>
          <div class="ds-toolbar-group">
            {quick_actions}
          </div>
        </section>

        <section class="ds-kpi-grid" aria-label="Key metrics">
          {kpi_cards}
        </section>

        <section class="ds-panel" aria-label="Domain health and progress meters">
          <div class="ds-panel-header">
            <div>
              <h2 class="ds-panel-title">{meter_label} &amp; Live Domain Metrics</h2>
              <p class="ds-panel-sub">Computed live from SQLAlchemy aggregates &amp; workflow lifecycles</p>
            </div>
            <div class="ds-toolbar-group">{widget_badges}</div>
          </div>
          <div id="domain-meters" class="ds-kpi-grid">
            <div class="ds-skeleton"></div>
            <div class="ds-skeleton"></div>
          </div>
        </section>

        <section class="ds-chart-grid" aria-label="Analytics visualizations">
          <div class="ds-panel">
            <div class="ds-panel-header">
              <div>
                <h2 class="ds-panel-title">{primary_chart_title}</h2>
                <p class="ds-panel-sub">Live metrics across {schema["domain"]} modules</p>
              </div>
              <span class="ds-badge">Chart.js Live</span>
            </div>
            <div class="ds-chart-box">
              <canvas id="bar-chart" aria-label="Domain metrics bar chart"></canvas>
            </div>
          </div>

          <div class="ds-panel">
            <div class="ds-panel-header">
              <div>
                <h2 class="ds-panel-title">{secondary_chart_title}</h2>
                <p class="ds-panel-sub">Proportional share across active workspace modules</p>
              </div>
              <span class="ds-badge ds-badge-info">Real-Time</span>
            </div>
            <div class="ds-chart-box">
              <canvas id="doughnut-chart" aria-label="Domain share doughnut chart"></canvas>
            </div>
          </div>
        </section>

        <section class="ds-panel" aria-label="{activity_title}">
          <div class="ds-panel-header">
            <div>
              <h2 class="ds-panel-title">{activity_title}</h2>
              <p class="ds-panel-sub">{schedule_title}</p>
            </div>
            <span class="ds-badge ds-badge-success">{status_pill}</span>
          </div>
          <div id="recent-activity" class="ds-activity-list">
            <div class="ds-skeleton"></div>
            <div class="ds-skeleton"></div>
          </div>
        </section>
{_SHELL_FOOTER_JS}
  <script>
    const ENTITIES = {entities_meta};
    const CHART_COLORS = ["{palette['accent']}", "{palette['accent_2']}", "#f59e0b", "#38bdf8", "#ec4899", "#a78bfa"];

    async function loadDashboard() {{
      try {{
        const stats = await window.AppApi.stats();
        const counts = stats.counts || {{}};
        const sums = stats.sums || {{}};
        const averages = stats.averages || {{}};
        const statusBreakdown = stats.status_breakdown || {{}};
        const labels = [];
        const values = [];

        ENTITIES.forEach((ent) => {{
          const val = Number(counts[ent.table] || 0);
          const el = document.getElementById("kpi-" + ent.table);
          if (el) el.textContent = String(val);
          labels.push(ent.table.replace(/_/g, " ").replace(/\\b\\w/g, (c) => c.toUpperCase()));
          values.push(val);
        }});

        // Render computed Domain KPIs & Progress Meters
        const metersEl = document.getElementById("domain-meters");
        const meterCards = [];
        Object.entries(statusBreakdown).forEach(([tbl, info]) => {{
          const pct = Number(info.completion_pct || 0);
          const title = tbl.replace(/_/g, " ").replace(/\\b\\w/g, (c) => c.toUpperCase()) + " Completion";
          meterCards.push(`
            <div class="ds-kpi">
              <span class="ds-kpi-label">${{title}}</span>
              <strong class="ds-kpi-value">${{pct}}%</strong>
              <div class="ds-progress"><div class="ds-progress-fill" style="width:${{Math.min(100, Math.max(4, pct))}}%"></div></div>
            </div>
          `);
        }});
        Object.entries(averages).forEach(([tbl, cols]) => {{
          Object.entries(cols).slice(0, 1).forEach(([col, avgVal]) => {{
            const label = tbl.replace(/_/g, " ").replace(/\\b\\w/g, (c) => c.toUpperCase()) + " · Avg " + col.replace(/_/g, " ");
            const isPct = col.includes("pct") || col.includes("rate") || col.includes("reputation") || col.includes("proficiency");
            const display = isPct ? `${{Math.round(avgVal)}}%` : Number(avgVal).toLocaleString();
            const sumVal = sums[tbl] && sums[tbl][col] !== undefined ? Number(sums[tbl][col]).toLocaleString() : "";
            meterCards.push(`
              <div class="ds-kpi">
                <span class="ds-kpi-label">${{label}}</span>
                <strong class="ds-kpi-value">${{display}}</strong>
                ${{isPct ? `<div class="ds-progress"><div class="ds-progress-fill" style="width:${{Math.min(100, Math.max(4, Number(avgVal)))}}%"></div></div>` : `<div class="ds-kpi-foot"><span>Total: ${{sumVal}}</span></div>`}}
              </div>
            `);
          }});
        }});
        metersEl.innerHTML = meterCards.slice(0, 4).join("") || '<div class="ds-kpi"><span class="ds-kpi-label">Workspace Health</span><strong class="ds-kpi-value">100%</strong><div class="ds-progress"><div class="ds-progress-fill" style="width:100%"></div></div></div>';

        if (typeof window.Chart === "function") {{
          const tickColor = getComputedStyle(document.documentElement).getPropertyValue("--ds-muted").trim() || "#94a3b8";
          const gridColor = "rgba(148, 163, 184, 0.14)";
          new window.Chart(document.getElementById("bar-chart"), {{
            type: "bar",
            data: {{
              labels,
              datasets: [{{
                label: "{unit_plural}",
                data: values,
                backgroundColor: labels.map((_, i) => CHART_COLORS[i % CHART_COLORS.length]),
                borderRadius: 8,
              }}],
            }},
            options: {{
              responsive: true,
              maintainAspectRatio: false,
              plugins: {{ legend: {{ display: false }} }},
              scales: {{
                x: {{ ticks: {{ color: tickColor }}, grid: {{ display: false }} }},
                y: {{ beginAtZero: true, ticks: {{ color: tickColor, precision: 0 }}, grid: {{ color: gridColor }} }},
              }},
            }},
          }});

          new window.Chart(document.getElementById("doughnut-chart"), {{
            type: "doughnut",
            data: {{
              labels,
              datasets: [{{
                data: values.some((v) => v > 0) ? values : [1],
                backgroundColor: labels.map((_, i) => CHART_COLORS[i % CHART_COLORS.length]),
                borderWidth: 0,
              }}],
            }},
            options: {{
              responsive: true,
              maintainAspectRatio: false,
              cutout: "66%",
              plugins: {{
                legend: {{ position: "bottom", labels: {{ color: tickColor, padding: 14 }} }},
              }},
            }},
          }});
        }}

        const activityEl = document.getElementById("recent-activity");
        const feed = [];
        for (const ent of ENTITIES.slice(0, 4)) {{
          const rows = await window.AppApi[ent.table].list();
          rows.slice(0, 2).forEach((r) => {{
            feed.push({{
              entity: ent.name,
              slug: ent.slug,
              title: String(r[ent.labelField] ?? ("#" + r.id)),
              created: r.created_at || "",
              id: r.id,
            }});
          }});
        }}
        if (!feed.length) {{
          activityEl.innerHTML = '<div class="ds-empty"><p>No entries yet. Use the quick actions above to create your first entry.</p></div>';
        }} else {{
          activityEl.innerHTML = feed.slice(0, 6).map((item) => `
            <div class="ds-activity-item">
              <div>
                <strong>${{item.title}}</strong>
                <div style="font-size:12px;color:var(--ds-muted);">ID #${{item.id}} · ${{item.created}}</div>
              </div>
              <a href="/pages/${{item.slug}}.html" class="ds-badge">${{item.entity}}</a>
            </div>
          `).join("");
        }}
      }} catch (err) {{
        window.showToast("Failed to load dashboard: " + err.message, "error");
      }}
    }}
    loadDashboard();
  </script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Phase 2, 3, 6, 8, 9: Premium Entity Page (Cards / Kanban / Table + Modal)
# ---------------------------------------------------------------------------

def generate_premium_entity_html(
    schema: dict[str, Any],
    project_name: str,
    page: dict[str, Any],
    entity: dict[str, Any],
    *,
    lifecycle_stages: list[str] | None = None,
) -> str:
    table = entity["table"]
    ent_name = entity["name"]
    fields = entity["fields"]
    fks = entity.get("foreign_keys", [])
    default_view = select_entity_view_mode(entity)
    stage_field = next((f["name"] for f in fields if f["name"] in {"status", "stage"}), None)
    stages = list(lifecycle_stages or [])
    if stage_field and not stages:
        stages = ["Planned", "Active", "In Review", "Completed"]

    shell_open = _render_sidebar_and_shell_open(
        schema, project_name, page["slug"], page["title"], include_chart_js=False,
    )

    # Accessible labeled modal form fields
    modal_fields: list[str] = []
    for f in fields:
        fid = f"f-{f['name']}"
        label = f["name"].replace("_", " ").title()
        req = " required" if f.get("required", True) and f["type"] != "bool" else ""
        if stage_field and f["name"] == stage_field and stages:
            opts = "".join(f'<option value="{st}">{st}</option>' for st in stages)
            modal_fields.append(
                f'<div class="ds-field"><label class="ds-label" for="{fid}">{label}</label>'
                f'<select id="{fid}" class="ds-select"{req}>{opts}</select></div>'
            )
        elif f["type"] == "text":
            modal_fields.append(
                f'<div class="ds-field"><label class="ds-label" for="{fid}">{label}</label>'
                f'<textarea id="{fid}" class="ds-textarea" rows="3" placeholder="Enter {label.lower()}..."{req}></textarea></div>'
            )
        elif f["type"] == "bool":
            modal_fields.append(
                f'<div class="ds-field"><label class="ds-label" for="{fid}">'
                f'<input id="{fid}" type="checkbox" /> {label}</label></div>'
            )
        else:
            inp_type = "number" if f["type"] in {"int", "float"} else "text"
            step = ' step="0.01"' if f["type"] == "float" else ""
            modal_fields.append(
                f'<div class="ds-field"><label class="ds-label" for="{fid}">{label}</label>'
                f'<input id="{fid}" class="ds-input" type="{inp_type}"{step} placeholder="Enter {label.lower()}..."{req} /></div>'
            )

    for fk in fks:
        fid = f"f-{fk['column']}"
        fk_label = fk["references"].replace("_", " ").title()
        req = " required" if fk.get("required", True) else ""
        modal_fields.append(
            f'<div class="ds-field"><label class="ds-label" for="{fid}">{fk_label}</label>'
            f'<select id="{fid}" class="ds-select"{req}><option value="">Select {fk_label}...</option></select></div>'
        )

    entity_config = json.dumps({
        "table": table,
        "name": ent_name,
        "title": page["title"],
        "defaultView": default_view,
        "stageField": stage_field,
        "lifecycleStages": stages,
        "fields": fields,
        "foreignKeys": [
            {
                "column": fk["column"],
                "references": fk["references"],
                "required": fk.get("required", True),
                "labelField": next(e for e in schema["entities"] if e["table"] == fk["references"])["fields"][0]["name"],
            }
            for fk in fks
        ],
    })

    return f"""{shell_open}
        <section class="ds-hero" aria-label="{page['title']} header">
          <div>
            <h1>{page["title"]}</h1>
            <p>{page["purpose"]}</p>
          </div>
          <div class="ds-toolbar-group">
            <button type="button" class="ds-btn ds-btn-primary" id="open-create-modal">+ New {ent_name}</button>
          </div>
        </section>

        <section class="ds-panel" aria-label="{page['title']} workspace">
          <div class="ds-panel-header">
            <div class="ds-toolbar-group">
              <label for="search-input" class="ds-label" style="position:absolute;width:1px;height:1px;overflow:hidden;">Search {page['title']}</label>
              <input id="search-input" class="ds-input" type="search" placeholder="Search {page['title'].lower()}..." />
              <span class="ds-badge ds-badge-neutral" id="row-count">Loading…</span>
            </div>
            <div class="ds-toolbar-group" role="group" aria-label="View mode">
              <button type="button" class="ds-btn ds-btn-secondary ds-btn-sm" data-view="cards">Cards</button>
              <button type="button" class="ds-btn ds-btn-secondary ds-btn-sm" data-view="table">Table</button>
              <button type="button" class="ds-btn ds-btn-secondary ds-btn-sm" data-view="kanban">Board</button>
              <button type="button" class="ds-btn ds-btn-secondary ds-btn-sm" data-view="timeline">Timeline</button>
            </div>
          </div>

          <div id="entity-view-root">
            <div class="ds-skeleton"></div>
            <div class="ds-skeleton" style="margin-top:12px;"></div>
          </div>
        </section>

        <div class="ds-modal-backdrop" id="create-modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
          <div class="ds-modal">
            <div class="ds-modal-head">
              <h2 class="ds-panel-title" id="modal-title">New {ent_name}</h2>
              <button type="button" class="ds-btn ds-btn-secondary ds-btn-sm" id="close-create-modal" aria-label="Close dialog">Close</button>
            </div>
            <form id="entity-form" class="ds-modal-form">
              {"".join(modal_fields)}
              <div class="ds-modal-actions">
                <button type="button" class="ds-btn ds-btn-secondary" id="cancel-create-modal">Cancel</button>
                <button type="submit" class="ds-btn ds-btn-primary">Save {ent_name}</button>
              </div>
            </form>
          </div>
        </div>
{_SHELL_FOOTER_JS}
  <script>
    const CFG = {entity_config};
    let currentView = CFG.defaultView;
    let allRows = [];
    const parentLookup = {{}};

    function badgeTone(val) {{
      const s = String(val || "").toLowerCase();
      if (["completed", "shipped", "active", "vip", "paid", "closed won"].some(k => s.includes(k))) return "ds-badge-success";
      if (["pending", "progress", "processing", "proposal", "negotiation"].some(k => s.includes(k))) return "ds-badge-warning";
      if (["overdue", "cancel", "failed", "low"].some(k => s.includes(k))) return "ds-badge-danger";
      return "ds-badge-info";
    }}

    function formatValue(field, val) {{
      if (val === null || val === undefined || val === "") return "—";
      if (field.type === "float" && ["price", "amount", "total_amount", "unit_price", "deal_value", "monthly_limit"].includes(field.name)) {{
        return "$" + Number(val).toFixed(2);
      }}
      if (field.name === "status" || field.name === "stage" || field.name === "tier" || field.name === "category") {{
        return `<span class="ds-badge ${{badgeTone(val)}}">${{val}}</span>`;
      }}
      return String(val);
    }}

    function fkDisplay(fk, id) {{
      if (!id) return "—";
      const map = parentLookup[fk.column] || {{}};
      return map[id] ? `${{map[id]}} (#${{id}})` : `#${{id}}`;
    }}

    function stageControl(row) {{
      if (!CFG.stageField || !CFG.lifecycleStages || !CFG.lifecycleStages.length) return "";
      const cur = String(row[CFG.stageField] || CFG.lifecycleStages[0]);
      const idx = CFG.lifecycleStages.findIndex(s => s.toLowerCase() === cur.toLowerCase());
      const next = idx >= 0 && idx < CFG.lifecycleStages.length - 1 ? CFG.lifecycleStages[idx + 1] : null;
      return next
        ? `<button type="button" class="ds-btn ds-btn-secondary ds-btn-sm" onclick="transitionStage(${{row.id}}, '${{next.replace(/'/g, "\\'")}}')">Advance → ${{next}}</button>`
        : `<span class="ds-badge ds-badge-success">${{cur}}</span>`;
    }}

    function renderView() {{
      const root = document.getElementById("entity-view-root");
      const q = (document.getElementById("search-input").value || "").trim().toLowerCase();
      const rows = q
        ? allRows.filter(r => JSON.stringify(r).toLowerCase().includes(q))
        : allRows;

      document.getElementById("row-count").textContent = `${{rows.length}} record${{rows.length === 1 ? "" : "s"}}`;
      document.querySelectorAll("[data-view]").forEach(btn => {{
        btn.classList.toggle("ds-btn-primary", btn.dataset.view === currentView);
        btn.classList.toggle("ds-btn-secondary", btn.dataset.view !== currentView);
      }});

      if (!rows.length) {{
        root.innerHTML = `
          <div class="ds-empty">
            <h3 style="margin:0;color:var(--ds-text);">No ${{CFG.title.toLowerCase()}} found</h3>
            <p style="margin:0;">Create your first ${{CFG.name.toLowerCase()}} to populate this relational workspace.</p>
            <button type="button" class="ds-btn ds-btn-primary" onclick="openModal()">+ New ${{CFG.name}}</button>
          </div>`;
        return;
      }}

      if (currentView === "cards") {{
        const titleField = CFG.fields[0];
        root.innerHTML = `<div class="ds-card-grid">${{rows.map(r => `
          <article class="ds-card">
            <div class="ds-card-meta">
              <span class="ds-badge ds-badge-neutral">#${{r.id}}</span>
              ${{CFG.foreignKeys.map(fk => `<span class="ds-badge">${{fkDisplay(fk, r[fk.column])}}</span>`).join("")}}
            </div>
            <h3 class="ds-card-title">${{r[titleField.name] ?? ("#" + r.id)}}</h3>
            <div class="ds-card-body">
              ${{CFG.fields.slice(1).map(f => `<div><strong style="color:var(--ds-muted);font-size:12px;">${{f.name.replace(/_/g, " ").toUpperCase()}}:</strong> ${{formatValue(f, r[f.name])}}</div>`).join("")}}
            </div>
            <div class="ds-card-footer">
              <span style="font-size:12px;color:var(--ds-muted);">${{r.created_at || ""}}</span>
              <button type="button" class="ds-btn ds-btn-danger ds-btn-sm" onclick="removeItem(${{r.id}})">Delete</button>
            </div>
          </article>
        `).join("")}}</div>`;
        return;
      }}

      if (currentView === "timeline") {{
        const titleField = CFG.fields[0];
        root.innerHTML = `<div class="ds-timeline">${{rows.map(r => `
          <div class="ds-timeline-item">
            <span class="ds-timeline-dot" aria-hidden="true"></span>
            <article class="ds-card">
              <div class="ds-card-meta">
                <span class="ds-badge ds-badge-neutral">#${{r.id}}</span>
                ${{CFG.foreignKeys.map(fk => `<span class="ds-badge">${{fkDisplay(fk, r[fk.column])}}</span>`).join("")}}
              </div>
              <h3 class="ds-card-title">${{r[titleField.name] ?? ("#" + r.id)}}</h3>
              <div class="ds-card-body">
                ${{CFG.fields.slice(1).map(f => `<div><strong style="color:var(--ds-muted);font-size:12px;">${{f.name.replace(/_/g, " ").toUpperCase()}}:</strong> ${{formatValue(f, r[f.name])}}</div>`).join("")}}
              </div>
              <div class="ds-card-footer">
                <span style="font-size:12px;color:var(--ds-muted);">${{r.created_at || ""}}</span>
                <button type="button" class="ds-btn ds-btn-danger ds-btn-sm" onclick="removeItem(${{r.id}})">Delete</button>
              </div>
            </article>
          </div>
        `).join("")}}</div>`;
        return;
      }}

      if (currentView === "kanban") {{
        const groupField = CFG.fields.find(f => ["status", "stage", "category", "tier"].includes(f.name)) || CFG.fields[0];
        const titleField = CFG.fields[0];
        const groups = {{}};
        if (CFG.stageField && groupField.name === CFG.stageField && CFG.lifecycleStages.length) {{
          CFG.lifecycleStages.forEach(st => {{ groups[st] = []; }});
        }}
        rows.forEach(r => {{
          const key = String(r[groupField.name] || "General");
          (groups[key] = groups[key] || []).push(r);
        }});
        root.innerHTML = `<div class="ds-kanban">${{Object.entries(groups).map(([col, items]) => `
          <div class="ds-kanban-col">
            <div class="ds-kanban-head">
              <span>${{col}}</span>
              <span class="ds-badge ds-badge-neutral">${{items.length}}</span>
            </div>
            ${{items.map(r => `
              <article class="ds-card">
                <h3 class="ds-card-title">${{r[titleField.name] ?? ("#" + r.id)}}</h3>
                <div class="ds-card-body">
                  ${{CFG.fields.slice(1).filter(f => f.name !== groupField.name).map(f => `<div><strong style="color:var(--ds-muted);font-size:12px;">${{f.name.replace(/_/g, " ").toUpperCase()}}:</strong> ${{formatValue(f, r[f.name])}}</div>`).join("")}}
                  ${{CFG.foreignKeys.map(fk => `<div><span class="ds-badge">${{fkDisplay(fk, r[fk.column])}}</span></div>`).join("")}}
                </div>
                <div class="ds-card-footer">
                  ${{stageControl(r)}}
                  <button type="button" class="ds-btn ds-btn-danger ds-btn-sm" onclick="removeItem(${{r.id}})">Delete</button>
                </div>
              </article>
            `).join("")}}
          </div>
        `).join("")}}</div>`;
        return;
      }}

      // Default: Polished Stripe-style Data Table
      const headers = [
        "<th>ID</th>",
        ...CFG.fields.map(f => `<th>${{f.name.replace(/_/g, " ")}}</th>`),
        ...CFG.foreignKeys.map(fk => `<th>${{fk.references.replace(/_/g, " ")}}</th>`),
        "<th>Actions</th>",
      ].join("");

      const bodyRows = rows.map(r => `
        <tr>
          <td><span class="ds-badge ds-badge-neutral">#${{r.id}}</span></td>
          ${{CFG.fields.map(f => `<td>${{formatValue(f, r[f.name])}}</td>`).join("")}}
          ${{CFG.foreignKeys.map(fk => `<td><span class="ds-badge">${{fkDisplay(fk, r[fk.column])}}</span></td>`).join("")}}
          <td style="display:flex;gap:8px;align-items:center;">${{stageControl(r)}}<button type="button" class="ds-btn ds-btn-danger ds-btn-sm" onclick="removeItem(${{r.id}})">Delete</button></td>
        </tr>
      `).join("");

      root.innerHTML = `<div class="ds-table-wrap"><table class="ds-table"><thead><tr>${{headers}}</tr></thead><tbody>${{bodyRows}}</tbody></table></div>`;
    }}

    async function loadForeignKeys() {{
      for (const fk of CFG.foreignKeys) {{
        const parents = await window.AppApi[fk.references].list();
        parentLookup[fk.column] = {{}};
        parents.forEach(p => {{
          parentLookup[fk.column][p.id] = String(p[fk.labelField] ?? ("#" + p.id));
        }});
        const sel = document.getElementById("f-" + fk.column);
        if (sel) {{
          sel.innerHTML = `<option value="">Select ${{fk.references.replace(/_/g, " ")}}...</option>` +
            parents.map(p => `<option value="${{p.id}}">${{p[fk.labelField] ?? ("#" + p.id)}} (#${{p.id}})</option>`).join("");
        }}
      }}
    }}

    async function refreshData() {{
      allRows = await window.AppApi[CFG.table].list();
      renderView();
    }}

    const modal = document.getElementById("create-modal");
    window.openModal = () => modal.classList.add("open");
    window.closeModal = () => modal.classList.remove("open");

    document.getElementById("open-create-modal").addEventListener("click", window.openModal);
    document.getElementById("close-create-modal").addEventListener("click", window.closeModal);
    document.getElementById("cancel-create-modal").addEventListener("click", window.closeModal);
    document.addEventListener("keydown", (e) => {{ if (e.key === "Escape") window.closeModal(); }});
    document.getElementById("search-input").addEventListener("input", renderView);
    document.querySelectorAll("[data-view]").forEach(btn => {{
      btn.addEventListener("click", () => {{
        currentView = btn.dataset.view;
        renderView();
      }});
    }});

    window.transitionStage = async (id, nextStage) => {{
      if (!CFG.stageField) return;
      try {{
        await window.AppApi[CFG.table].update(id, {{ [CFG.stageField]: nextStage }});
        window.showToast(`${{CFG.name}} #${{id}} moved to ${{nextStage}}.`, "success");
        await refreshData();
      }} catch (err) {{
        window.showToast(err.message, "error");
      }}
    }};

    window.removeItem = async (id) => {{
      try {{
        await window.AppApi[CFG.table].remove(id);
        window.showToast(`${{CFG.name}} #${{id}} deleted.`, "success");
        await refreshData();
      }} catch (err) {{
        window.showToast(err.message, "error");
      }}
    }};

    document.getElementById("entity-form").addEventListener("submit", async (e) => {{
      e.preventDefault();
      const payload = {{}};
      CFG.fields.forEach(f => {{
        const el = document.getElementById("f-" + f.name);
        if (!el) return;
        if (f.type === "int") payload[f.name] = parseInt(el.value, 10) || 0;
        else if (f.type === "float") payload[f.name] = parseFloat(el.value) || 0;
        else if (f.type === "bool") payload[f.name] = Boolean(el.checked);
        else payload[f.name] = el.value.trim();
      }});
      CFG.foreignKeys.forEach(fk => {{
        const el = document.getElementById("f-" + fk.column);
        if (!el) return;
        payload[fk.column] = el.value ? parseInt(el.value, 10) : null;
      }});
      try {{
        await window.AppApi[CFG.table].create(payload);
        e.target.reset();
        window.closeModal();
        window.showToast(`${{CFG.name}} saved to SQLite.`, "success");
        await refreshData();
      }} catch (err) {{
        window.showToast("Failed to save: " + err.message, "error");
      }}
    }});

    (async () => {{
      await loadForeignKeys();
      await refreshData();
    }})();
  </script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Phase 10: Automated AI Aesthetic Critic (0-100 Design Review)
# ---------------------------------------------------------------------------

def evaluate_design_quality(
    html: str,
    *,
    is_dashboard: bool = False,
    bespoke_frontier: bool = False,
) -> dict[str, Any]:
    """Evaluate a generated HTML page across 5 design pillars (0-100) and detect contrast/layout defects.

    When ``bespoke_frontier=True``, grades real web-engineering craft (semantic hierarchy, responsive
    layout, styling, accessibility, live ``window.AppApi`` interactivity, and contrast hygiene) without
    penalizing frontier models for writing their own original CSS class names instead of OMNIS's
    internal ``ds-*`` fallback classes.
    """
    low = html.lower()
    issues: list[str] = []

    if bespoke_frontier:
        hierarchy = 0
        if "<h1" in low:
            hierarchy += 8
        if any(tok in low for tok in ("<header", "<nav", "<section", "hero")):
            hierarchy += 6
        if any(tok in low for tok in ("<article", "<table", "<main", "card", "grid")):
            hierarchy += 6
        if hierarchy < 14:
            issues.append("Weak visual hierarchy (missing semantic h1/header/section structure)")

        consistency = 0
        if "<style" in low or "/styles.css" in low or "/design-tokens.css" in low:
            consistency += 10
        if ":root" in low or "--" in low or "border-radius" in low:
            consistency += 5
        if "<nav" in low or "<header" in low:
            consistency += 5
        if re.search(r"background(?:-color)?\s*:\s*#(?:fff|ffffff|f8fafc|f4f4f9)", low) and 'data-theme="dark"' in low:
            consistency = max(0, consistency - 12)
            issues.append("Contrast hazard: hardcoded light background inside dark theme")

        spacing = 0
        if 'name="viewport"' in low:
            spacing += 7
        if "<main" in low or "<section" in low:
            spacing += 7
        if any(tok in low for tok in ("grid", "flex", "@media", "max-width")):
            spacing += 6

        readability = 0
        if "aria-label" in low or "role=" in low or "<label" in low:
            readability += 10
        if "lang=" in low and "<title" in low:
            readability += 5
        if "font-family" in low or "/styles.css" in low or "/design-tokens.css" in low:
            readability += 5

        modernity = 0
        if "window.appapi" in low:
            modernity += 10
        if any(tok in low for tok in ("addeventlistener", "onsubmit", "onclick", "async function")):
            modernity += 6
        if len(html) >= 1400:
            modernity += 4
        else:
            issues.append("Bespoke page too sparse (< 1400 chars)")

        score = hierarchy + consistency + spacing + readability + modernity
        return {
            "score": score,
            "passed": score >= 75 and "<style" in low and "window.appapi" in low and len(html) >= 1400,
            "pillars": {
                "visual_hierarchy": hierarchy,
                "consistency": consistency,
                "spacing": spacing,
                "readability": readability,
                "modernity": modernity,
            },
            "issues": issues,
        }

    # 1. Visual Hierarchy (0-20)
    hierarchy = 0
    if "<h1" in low:
        hierarchy += 8
    if "ds-hero" in low or "ds-panel" in low:
        hierarchy += 6
    if "ds-kpi" in low or "ds-card" in low or "ds-table" in low:
        hierarchy += 6
    if hierarchy < 14:
        issues.append("Weak visual hierarchy (missing hero/KPI/surface structure)")

    # 2. Consistency & Token Compliance (0-20)
    consistency = 0
    if "/design-tokens.css" in low or "/styles.css" in low:
        consistency += 8
    if ("/layout.css" in low and "/components.css" in low) or "<style" in low:
        consistency += 6
    if ("ds-sidebar" in low and "ds-topbar" in low) or ("<nav" in low and "<main" in low):
        consistency += 6
    # Detect dangerous inline light/dark clashes
    if re.search(r"background(?:-color)?\s*:\s*#(?:fff|ffffff|f8fafc|f4f4f9)", low) and 'data-theme="dark"' in low:
        consistency = max(0, consistency - 12)
        issues.append("Contrast hazard: hardcoded light background inside dark theme")

    # 3. Spacing & Responsive Layout (0-20)
    spacing = 0
    if 'name="viewport"' in low:
        spacing += 6
    if ("ds-content" in low and "ds-app" in low) or ("<main" in low and "<section" in low):
        spacing += 8
    if "ds-menu-toggle" in low or "ds-table-wrap" in low or "ds-kpi-grid" in low or "grid-template-columns" in low:
        spacing += 6

    # 4. Readability & WCAG AA Accessibility (0-20)
    readability = 0
    if "aria-label" in low:
        readability += 7
    if "ds-theme-toggle" in low or "data-theme" in low:
        readability += 6
    if is_dashboard or "<label" in low:
        readability += 7
    else:
        issues.append("Missing accessible <label> associations for form controls")

    # 5. Modernity & Premium UX (0-20)
    modernity = 0
    if ("ds-skeleton" in low and "ds-toast" in low) or ("ds-toast" in low and "window.appapi" in low):
        modernity += 8
    if is_dashboard:
        if ("chart.umd.js" in low and "<canvas" in low) or ("portfolio-hero" in low and "window.appapi" in low):
            modernity += 12
        else:
            issues.append("Dashboard missing Chart.js visualization canvas")
    else:
        if ("ds-modal" in low and "search-input" in low) or ("<form" in low and "window.appapi" in low):
            modernity += 12
        else:
            issues.append("Entity page missing modal dialog or live search toolbar")

    score = hierarchy + consistency + spacing + readability + modernity
    return {
        "score": score,
        "passed": score >= 80,
        "pillars": {
            "visual_hierarchy": hierarchy,
            "consistency": consistency,
            "spacing": spacing,
            "readability": readability,
            "modernity": modernity,
        },
        "issues": issues,
    }
