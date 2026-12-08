"""OMNIS Domain Intelligence Layer, Global Project Manifest & Domain Quality Audit (Phases 2, 4, 5, 8).

Separates Project Name (branding/navigation) from Project Brief (requirements/workflows),
produces domain_intelligence.json and project_manifest.json as the canonical single source
of truth, prevents prompt leakage into generated dashboards, and audits domain/workflow authenticity.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_PROMPT_PREFIX_RE = re.compile(
    r"^\s*(?:please\s+)?(?:build|create|make|generate|develop|design|write)\s+(?:me\s+)?(?:a|an|the)?\s*",
    re.IGNORECASE,
)


def _strip_fences(raw: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL | re.IGNORECASE).strip()
    m = re.search(r"```(?:[a-zA-Z0-9_+-]*)\s*\n(.*?)```", text, flags=re.DOTALL)
    if m:
        return m.group(1).strip()
    return text.strip("`").strip()


def derive_clean_project_name(project_name: str | None, brief: str) -> str:
    """Return explicit Project Name untouched, or derive a crisp brand name without prompt leakage."""
    if project_name and project_name.strip():
        return project_name.strip()[:64]
    cleaned = _PROMPT_PREFIX_RE.sub("", brief.strip()).strip(" .!?:;")
    words = [w for w in re.split(r"\s+", cleaned) if w][:4]
    return " ".join(w if any(c.isupper() for c in w[1:]) else w.capitalize() for w in words) or "OMNIS Workspace"


def _builtin_domain_profile(brief: str) -> dict[str, Any]:
    low = brief.lower()
    if any(k in low for k in ("startup", "founder", "runway", "investor", "funding", "burn rate", "milestone", "foundry")):
        return {
            "domain_key": "startup_os",
            "domain": "Startup Operating System",
            "tagline": "Startup Operations Platform",
            "users": ["Founders", "Executive Team", "Investors", "Operations Leads"],
            "business_goals": [
                "Track runway, burn rate, and funding round progress",
                "Align teams around active projects and delivery milestones",
                "Maintain transparent investor updates and pipeline visibility",
            ],
            "workflows": ["Runway & Funding", "Investor Relations", "Active Projects", "Milestone Planning", "Team Capacity"],
            "dashboard_kpis": ["Active Projects", "Investors", "Funding Rounds", "Milestones", "Teams"],
            "preferred_ui": ["Kanban", "Milestone Timeline", "Founder KPI Cards", "Funding Analytics"],
        }
    if any(k in low for k in ("hospital", "clinic", "patient", "doctor", "medical", "healthcare", "appointment")):
        return {
            "domain_key": "hospital",
            "domain": "Clinical Operations & Scheduling",
            "tagline": "Healthcare Operations & Scheduling Platform",
            "users": ["Doctors", "Nurses", "Patients", "Clinic Administrators"],
            "business_goals": [
                "Coordinate doctor schedules and reduce appointment wait times",
                "Maintain structured patient intake and visit history",
                "Monitor clinician utilization and daily appointment load",
            ],
            "workflows": ["Doctor Directory", "Patient Records", "Appointment Scheduling"],
            "dashboard_kpis": ["Doctors", "Patients", "Appointments"],
            "preferred_ui": ["Doctor Cards", "Scheduling Table", "Patient Timeline"],
        }
    if any(k in low for k in ("university", "study", "school", "college", "student", "course", "academic", "classroom")):
        return {
            "domain_key": "university",
            "domain": "University Study Management",
            "tagline": "Academic Course & Study Workspace",
            "users": ["Students", "Professors", "Department Administrators"],
            "business_goals": [
                "Keep upcoming assignments and deadlines organized by course",
                "Centralize lecture materials and study guides",
                "Broadcast timely course announcements",
            ],
            "workflows": ["Courses & Subjects", "Assignments", "Study Materials", "Announcements", "Student Directory"],
            "dashboard_kpis": ["Subjects", "Assignments", "Materials", "Students", "Announcements"],
            "preferred_ui": ["Course Cards", "Assignment Board", "Progress Tracking"],
        }
    if any(k in low for k in ("ecommerce", "e-commerce", "store", "shop", "marketplace", "retail", "cart")):
        return {
            "domain_key": "ecommerce",
            "domain": "E-Commerce Platform",
            "tagline": "Commerce Operations & Storefront",
            "users": ["Store Managers", "Merchandising Team", "Fulfillment Ops", "Customers"],
            "business_goals": [
                "Monitor catalog inventory health and product pricing",
                "Track customer orders from checkout to fulfillment",
                "Grow repeat customer revenue",
            ],
            "workflows": ["Product Catalog", "Order Fulfillment", "Customer Directory", "Order Line Items"],
            "dashboard_kpis": ["Products", "Orders", "Customers", "Order Items"],
            "preferred_ui": ["Product Cards", "Order Ledger", "Sales Analytics"],
        }
    if any(k in low for k in ("crm", "sales", "lead", "customer", "pipeline", "deal")):
        return {
            "domain_key": "crm",
            "domain": "Customer Relationship Management",
            "tagline": "Revenue & Deal Pipeline Workspace",
            "users": ["Account Executives", "Sales Managers", "RevOps"],
            "business_goals": [
                "Advance qualified leads into active revenue opportunities",
                "Track deal stages, forecasts, and key stakeholder contacts",
            ],
            "workflows": ["Lead Qualification", "Deal Pipeline", "Contact Management"],
            "dashboard_kpis": ["Leads", "Opportunities", "Contacts"],
            "preferred_ui": ["Pipeline Board", "Deal Cards", "Contact Directory"],
        }
    if any(k in low for k in ("expense", "budget", "finance", "spending", "ledger", "invoice")):
        return {
            "domain_key": "expense",
            "domain": "Personal Finance & Expense Analytics",
            "tagline": "Financial Clarity & Budget Intelligence",
            "users": ["Individuals", "Finance Planners", "Household Budgeters"],
            "business_goals": [
                "Monitor spending against monthly category limits",
                "Spot recurring cost trends and savings opportunities",
            ],
            "workflows": ["Budget Categories", "Expense Ledger", "Spending Insights"],
            "dashboard_kpis": ["Categories", "Expenses"],
            "preferred_ui": ["Financial Charts", "Spending Breakdown", "Transaction Ledger"],
        }
    if any(k in low for k in ("portfolio", "personal site", "developer site", "resume", "agency")):
        return {
            "domain_key": "portfolio",
            "domain": "Engineering Portfolio & Studio",
            "tagline": "Selected Work & Technical Showcase",
            "users": ["Recruiters", "Founders", "Prospective Clients"],
            "business_goals": [
                "Showcase production software projects and technical depth",
                "Convert visitors into project inquiries",
            ],
            "workflows": ["Project Showcase", "Skills Matrix", "Client Inquiries"],
            "dashboard_kpis": ["Projects", "Skills", "Inquiries"],
            "preferred_ui": ["Project Cards", "Skills Overview", "Inquiry Inbox"],
        }
    return {
        "domain_key": "custom",
        "domain": "Operational Workspace",
        "tagline": "Focused Operations & Data Platform",
        "users": ["Operators", "Team Members", "Administrators"],
        "business_goals": ["Organize domain records and workflows with real-time visibility"],
        "workflows": ["Workspace Collections", "Record Management", "Analytics"],
        "dashboard_kpis": ["Collections", "Records"],
        "preferred_ui": ["Metric Cards", "Structured Tables", "Analytics Charts"],
    }


def analyze_domain_intelligence(
    project_name: str,
    project_brief: str,
    *,
    model_used: str,
    ollama_caller: Callable[..., str] | None = None,
) -> dict[str, Any]:
    """Phase 2: Produce structured domain_intelligence.json before architecture synthesis.

    LLM-first: when ollama_caller is available, ALWAYS analyze the user's actual brief
    rather than letting keyword heuristics override explicit user requirements.
    """
    profile = _builtin_domain_profile(project_brief)

    if ollama_caller is not None:
        prompt = (
            f'You are a Principal Product Strategist analyzing "{project_name}".\n'
            f'PROJECT BRIEF:\n"""\n{project_brief[:2400]}\n"""\n\n'
            "Read the brief carefully and extract the EXACT domain, product tagline, user personas, "
            "workflows, dashboard KPIs, and chart titles requested by the user.\n"
            "Return ONLY valid JSON:\n"
            "{\n"
            '  "domain": "Short 2-4 word domain category matching the brief",\n'
            '  "tagline": "Crisp 3-7 word product subtitle (NEVER start with Build/Create/Make)",\n'
            '  "users": ["Persona 1", "Persona 2", "Persona 3"],\n'
            '  "business_goals": ["Goal 1", "Goal 2", "Goal 3"],\n'
            '  "workflows": ["Workflow 1", "Workflow 2", "Workflow 3"],\n'
            '  "dashboard_kpis": ["KPI 1", "KPI 2", "KPI 3", "KPI 4"],\n'
            '  "preferred_ui": ["Timeline", "Kanban", "Cards", "Charts"],\n'
            '  "primary_chart_title": "Domain-specific bar chart title (e.g. Sprint Velocity & Module Volume)",\n'
            '  "secondary_chart_title": "Domain-specific doughnut chart title (e.g. Workstream Distribution)"\n'
            "}\n"
        )
        try:
            raw = ollama_caller(
                model=model_used,
                prompt=prompt,
                json_mode=True,
                max_tokens=1200,
                temperature=0.2,
            )
            parsed = json.loads(_strip_fences(raw))
            if isinstance(parsed, dict):
                tagline = str(parsed.get("tagline") or "").strip()[:80]
                if tagline and not _PROMPT_PREFIX_RE.match(tagline):
                    profile["tagline"] = tagline
                if isinstance(parsed.get("domain"), str) and parsed["domain"].strip():
                    profile["domain"] = parsed["domain"].strip()[:60]
                for key in ("users", "business_goals", "workflows", "dashboard_kpis", "preferred_ui"):
                    vals = parsed.get(key)
                    if isinstance(vals, list) and vals:
                        profile[key] = [str(v).strip()[:80] for v in vals[:8] if str(v).strip()]
                for chart_key in ("primary_chart_title", "secondary_chart_title"):
                    val = parsed.get(chart_key)
                    if isinstance(val, str) and val.strip():
                        profile[chart_key] = val.strip()[:70]
        except Exception:  # noqa: BLE001, S110
            pass

    return {
        "project_name": project_name,
        "project_brief": project_brief,
        "domain_key": profile["domain_key"],
        "domain": profile["domain"],
        "tagline": profile["tagline"],
        "users": profile["users"],
        "business_goals": profile["business_goals"],
        "workflows": profile["workflows"],
        "dashboard_kpis": profile["dashboard_kpis"],
        "preferred_ui": profile["preferred_ui"],
        "primary_chart_title": profile.get("primary_chart_title", "Workspace Volume Overview"),
        "secondary_chart_title": profile.get("secondary_chart_title", "Workstream Distribution"),
        "analyzed_by": model_used,
        "analyzed_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def build_project_manifest(
    *,
    project_name: str,
    project_brief: str,
    domain_intel: dict[str, Any],
    schema: dict[str, Any],
    arch_payload: dict[str, Any],
) -> dict[str, Any]:
    """Phase 5: Canonical project_manifest.json shared across Workflow Center, Projects, Chat & Runner."""
    return {
        "manifest_version": "1.0",
        "project_name": project_name,
        "project_brief": project_brief,
        "domain": domain_intel["domain"],
        "tagline": domain_intel["tagline"],
        "users": domain_intel["users"],
        "workflows": domain_intel["workflows"],
        "database_strategy": schema["database_strategy"],
        "entity_count": schema["entity_count"],
        "relationship_count": schema["relationship_count"],
        "entities": [e["table"] for e in schema["entities"]],
        "relationships": schema["relationships"],
        "pages": [p["slug"] for p in schema["pages"]],
        "model_used": arch_payload.get("model_used"),
        "design_score": arch_payload.get("design_score"),
        "domain_score": arch_payload.get("domain_score"),
        "workflow_score": arch_payload.get("workflow_score"),
        "updated_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def read_project_manifest(root: Path) -> dict[str, Any] | None:
    manifest_path = root / "project_manifest.json"
    if not manifest_path.is_file():
        return None
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:  # noqa: BLE001
        return None


def evaluate_domain_authenticity(
    *,
    project_name: str,
    project_brief: str,
    domain_intel: dict[str, Any],
    schema: dict[str, Any],
    files: dict[str, str],
) -> dict[str, Any]:
    """Phase 8: Audit Domain Authenticity, Workflow Authenticity, and Prompt-Leakage Prevention (0-100)."""
    dash_html = files.get("frontend/pages/dashboard.html", "")
    dash_low = dash_html.lower()

    # 1. Domain Authenticity (0-100)
    domain_score = 40
    tables = [e["table"] for e in schema["entities"]]
    if "resources" not in tables:
        domain_score += 20
    if schema["entity_count"] >= 3:
        domain_score += 15
    elif schema["entity_count"] >= 2:
        domain_score += 10
    if project_name.lower() in dash_low:
        domain_score += 15
    # Check prompt leakage (raw imperative prompt echoed in hero)
    prompt_leaked = bool(
        _PROMPT_PREFIX_RE.match(project_brief.strip())
        and project_brief.strip().lower() in dash_low
    )
    if not prompt_leaked:
        domain_score += 10
    else:
        domain_score = max(0, domain_score - 25)

    # 2. Workflow Authenticity (0-100)
    workflow_score = 40
    if schema["relationship_count"] >= 1:
        workflow_score += 20
    if len(schema["pages"]) >= schema["entity_count"] + 1:
        workflow_score += 15
    if "DATABASE_BLUEPRINT.md" in files and "domain_intelligence.json" in files:
        workflow_score += 15
    if "chart.umd.js" in dash_low:
        workflow_score += 10

    return {
        "domain_score": min(100, domain_score),
        "workflow_score": min(100, workflow_score),
        "prompt_leakage_detected": prompt_leaked,
        "personas_covered": len(domain_intel.get("users") or []),
        "workflows_covered": len(domain_intel.get("workflows") or []),
    }
