"""OMNIS Chief Domain Expertise Engine (Phases 1, 2, 3, 5, 7, 8, 9).

Elevates OMNIS from entity recognition to domain expertise:
  - Phase 1: Domain Expert Interview -> domain_expert_profile.json
  - Phase 2: Workflow-first lifecycle stages per entity (e.g. Check-In -> Consultation -> Treatment -> Discharge)
  - Phase 3: Domain Component Registry -> domain_components.json
  - Phase 5: Domain Language Engine (eliminates generic 'Records' / 'Items' / 'Resources')
  - Phase 7: Domain Purity Check
  - Phase 8: Contamination Detector (catches prompt leakage & cross-domain bleed like 'Press Space To Play')
  - Phase 9: Domain Authenticity Scoring (0-100)
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

_CONTAMINATION_PATTERNS: list[tuple[str, str]] = [
    (r"press\s+space\s+to\s+play", "Game canvas prompt leaked into web application"),
    (r"\bgame\s+over\b", "Arcade game-over text leaked into web application"),
    (r"starter\s*/\s*pro\s*/\s*enterprise", "Generic SaaS pricing template leaked"),
    (r"lorem\s+ipsum", "Placeholder Lorem Ipsum text detected"),
    (r"todo:\s*implement", "Unimplemented TODO placeholder detected"),
]

_GENERIC_BANNED_PHRASES = [
    "active records",
    "entity volume overview",
    "total records",
    "generic resource",
]


def _strip_fences(raw: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL | re.IGNORECASE).strip()
    m = re.search(r"```(?:[a-zA-Z0-9_+-]*)\s*\n(.*?)```", text, flags=re.DOTALL)
    if m:
        return m.group(1).strip()
    return text.strip("`").strip()


def _builtin_expert_profile(brief: str) -> dict[str, Any]:
    low = brief.lower()

    if any(k in low for k in ("rpg", "dungeon", "campaign", "quest", "faction", "lore", "guild", "tabletop", "d&d", "character sheet")):
        return {
            "domain_key": "rpg",
            "domain": "Tabletop RPG Campaign Studio",
            "expert_role": "Veteran Dungeon Master & Worldbuilder",
            "tagline": "Living World & Campaign Chronicle",
            "users": ["Dungeon Masters", "Campaign Players", "Worldbuilders"],
            "core_thinking": [
                "Story arc momentum and narrative tension",
                "Quest chain progression from Available to Completed",
                "Faction reputation shifts and political intrigue",
                "Character growth and world-changing chronicles",
            ],
            "terminology": {
                "unit_plural": "Chronicle Entries",
                "activity_title": "World Events Chronicle",
                "primary_chart": "Campaign Lore & Quest Activity",
                "secondary_chart": "Worldbuilding Balance",
                "schedule_title": "Active Quest Chains & Story Arcs",
                "meter_label": "Quest Completion Rate",
                "status_label": "Realm Live",
            },
            "lifecycles": {
                "quests": ["Available", "Active", "Blocked", "Completed"],
                "campaigns": ["Planning", "Active", "Climax", "Completed"],
                "factions": ["Hostile", "Neutral", "Allied", "Sworn"],
            },
            "components": ["Quest Board", "Faction Reputation Meter", "World Events Chronicle", "Character Profiles", "Story Arc Timeline"],
        }

    if any(k in low for k in ("hospital", "clinic", "patient", "doctor", "medical", "healthcare", "appointment")):
        return {
            "domain_key": "hospital",
            "domain": "Clinical Operations & Patient Care",
            "expert_role": "Chief Medical Operations Officer",
            "tagline": "Clinical Scheduling & Patient Care Hub",
            "users": ["Physicians", "Triage Nurses", "Patients", "Clinic Coordinators"],
            "core_thinking": [
                "Minimizing patient wait times across clinics",
                "Balancing physician utilization and consultation load",
                "Tracking each patient from Check-In through Discharge",
            ],
            "terminology": {
                "unit_plural": "Clinical Cases",
                "activity_title": "Patient Journey Feed",
                "primary_chart": "Clinical Workload & Utilization",
                "secondary_chart": "Departmental Case Mix",
                "schedule_title": "Daily Appointment Queue",
                "meter_label": "Care Completion & Discharge Rate",
                "status_label": "Clinic Sync Active",
            },
            "lifecycles": {
                "appointments": ["Check-In", "Consultation", "Treatment", "Discharge"],
                "patients": ["Admitted", "In Consultation", "Treatment", "Discharged"],
            },
            "components": ["Patient Timeline", "Doctor Utilization Meter", "Appointment Queue", "Clinical Care Board"],
        }

    if any(k in low for k in ("university", "study", "school", "college", "student", "course", "academic", "classroom")):
        return {
            "domain_key": "university",
            "domain": "Academic Learning & Curriculum Hub",
            "expert_role": "University Dean of Academic Systems",
            "tagline": "Semester Progress & Assessment Studio",
            "users": ["Students", "Professors", "Teaching Assistants", "Department Chairs"],
            "core_thinking": [
                "Keeping coursework, credits, and assessments aligned with the semester",
                "Moving assignments from Assigned through Submitted to Graded",
                "Ensuring lecture materials and announcements reach students on time",
            ],
            "terminology": {
                "unit_plural": "Academic Items",
                "activity_title": "Campus Academic Feed",
                "primary_chart": "Course Load & Assessment Progress",
                "secondary_chart": "Curriculum Breakdown",
                "schedule_title": "Upcoming Assessment Deadlines",
                "meter_label": "Assignment Completion Rate",
                "status_label": "Semester Live",
            },
            "lifecycles": {
                "assignments": ["Assigned", "Submitted", "Graded", "Completed"],
            },
            "components": ["Course Cards", "Semester Progress Meter", "Assignment Board", "Academic Timeline"],
        }

    if any(k in low for k in ("startup", "founder", "runway", "investor", "funding", "burn rate", "foundry", "product development", "roadmap", "sprint")):
        return {
            "domain_key": "startup",
            "domain": "Startup & Product Operating System",
            "expert_role": "Seed-to-Series-B Startup Founder & VP Product",
            "tagline": "Execution Velocity & Founder Operations",
            "users": ["Founders", "Product Managers", "Engineers", "Designers"],
            "core_thinking": [
                "Protecting runway and capital efficiency while shipping fast",
                "Translating customer feedback and ideas into sprint velocity",
                "Tracking release readiness and milestone execution",
            ],
            "terminology": {
                "unit_plural": "Workstreams",
                "activity_title": "Execution & Milestone Feed",
                "primary_chart": "Sprint Velocity & Workstream Output",
                "secondary_chart": "Operational Focus Split",
                "schedule_title": "Upcoming Milestones & Releases",
                "meter_label": "Delivery & Milestone Readiness",
                "status_label": "Workspace Live",
            },
            "lifecycles": {
                "tasks": ["Backlog", "In Progress", "In Review", "Completed"],
                "milestones": ["Planned", "In Progress", "At Risk", "Completed"],
                "projects": ["Discovery", "Active", "In Review", "Shipped"],
                "sprints": ["Planned", "Active", "Review", "Completed"],
                "releases": ["Draft", "QA", "Ready", "Released"],
                "investors": ["Intro", "Diligence", "Term Sheet", "Committed"],
            },
            "components": ["Runway & Readiness Meter", "Milestone Timeline", "Sprint Kanban Board", "Workstream Analytics"],
        }

    if any(k in low for k in ("ecommerce", "e-commerce", "store", "shop", "marketplace", "retail", "cart")):
        return {
            "domain_key": "ecommerce",
            "domain": "Commerce Operations & Fulfillment",
            "expert_role": "Head of E-Commerce & Merchandising",
            "tagline": "Storefront Revenue & Fulfillment Command",
            "users": ["Store Owners", "Merchandisers", "Fulfillment Leads", "Customers"],
            "core_thinking": [
                "Maximizing GMV, average order value, and repeat customers",
                "Preventing stockouts on top-performing SKUs",
                "Advancing orders cleanly from Placed to Shipped and Delivered",
            ],
            "terminology": {
                "unit_plural": "Store Entities",
                "activity_title": "Live Storefront Activity",
                "primary_chart": "Catalog & Order Volume",
                "secondary_chart": "Store Operations Mix",
                "schedule_title": "Recent Fulfillment Queue",
                "meter_label": "Order Fulfillment Rate",
                "status_label": "Storefront Live",
            },
            "lifecycles": {
                "orders": ["Pending", "Processing", "Shipped", "Delivered"],
            },
            "components": ["Product Catalog Cards", "Order Fulfillment Ledger", "Inventory Health Meter", "Revenue Breakdown"],
        }

    if any(k in low for k in ("crm", "sales", "lead", "pipeline", "deal")):
        return {
            "domain_key": "crm",
            "domain": "Revenue & Deal Pipeline Operations",
            "expert_role": "VP of Sales & Revenue Operations",
            "tagline": "Pipeline Velocity & Revenue Forecast",
            "users": ["Account Executives", "Sales Directors", "RevOps"],
            "core_thinking": [
                "Converting inbound leads into qualified pipeline",
                "Advancing opportunities through Discovery, Proposal, Negotiation, Closed Won",
            ],
            "terminology": {
                "unit_plural": "Pipeline Accounts",
                "activity_title": "Deal Activity Stream",
                "primary_chart": "Pipeline Volume by Stage",
                "secondary_chart": "Revenue Mix",
                "schedule_title": "Active Closing Queue",
                "meter_label": "Win & Qualification Rate",
                "status_label": "Pipeline Live",
            },
            "lifecycles": {
                "leads": ["New", "Discovery", "Qualified", "Converted"],
                "opportunities": ["Discovery", "Proposal", "Negotiation", "Closed Won"],
            },
            "components": ["Deal Pipeline Board", "Revenue Forecast Meter", "Account Directory", "Activity Feed"],
        }

    return {
        "domain_key": "custom",
        "domain": "Specialized Operations Platform",
        "expert_role": "Principal Domain Systems Architect",
        "tagline": "Purpose-Built Operational Intelligence",
        "users": ["Domain Specialists", "Team Leads", "Operators"],
        "core_thinking": [
            "Structuring domain workflows from intake to completion",
            "Surfacing real-time operational health and bottlenecks",
        ],
        "terminology": {
            "unit_plural": "Domain Entries",
            "activity_title": "Live Operational Feed",
            "primary_chart": "Operational Volume Overview",
            "secondary_chart": "Workflow Distribution",
            "schedule_title": "Upcoming Operational Queue",
            "meter_label": "Workflow Completion Rate",
            "status_label": "System Live",
        },
        "lifecycles": {},
        "components": ["Operational Metrics", "Workflow Board", "Activity Timeline", "Analytics"],
    }


def run_domain_expert_interview(
    project_name: str,
    project_brief: str,
    *,
    model_used: str,
    ollama_caller: Callable[..., str] | None = None,
) -> dict[str, Any]:
    """Phase 1 & 5: Simulate a domain expert interview (LLM-first) -> domain_expert_profile.json."""
    profile = _builtin_expert_profile(project_brief)

    if ollama_caller is not None:
        prompt = (
            f'You are acting as a real-world domain expert designing "{project_name}".\n'
            f'PROJECT BRIEF:\n"""\n{project_brief[:2400]}\n"""\n\n'
            "Answer as an authentic professional in this field (e.g., Dungeon Master for RPG, "
            "Medical Director for Hospital, Startup Founder for Startup OS, Dean for University).\n"
            "NEVER use generic words like 'Records', 'Items', 'Objects', or 'Resources'.\n"
            "Return ONLY valid JSON:\n"
            "{\n"
            '  "domain": "Authentic 2-4 word domain name",\n'
            '  "expert_role": "Real professional persona",\n'
            '  "tagline": "Crisp 3-6 word product subtitle",\n'
            '  "users": ["Primary User 1", "Primary User 2"],\n'
            '  "core_thinking": ["Priority 1", "Priority 2", "Priority 3"],\n'
            '  "terminology": {\n'
            '    "unit_plural": "Domain-native plural noun (e.g. Quests, Clinical Cases, Workstreams)",\n'
            '    "activity_title": "Domain-native activity feed title",\n'
            '    "primary_chart": "Domain-native bar chart title",\n'
            '    "secondary_chart": "Domain-native doughnut chart title",\n'
            '    "schedule_title": "Domain-native queue/timeline title",\n'
            '    "meter_label": "Domain-native completion/health KPI label",\n'
            '    "status_label": "Short 2-3 word live status pill (e.g. Realm Live, Clinic Live)"\n'
            "  },\n"
            '  "lifecycles": {\n'
            '    "snake_case_table": ["Stage 1", "Stage 2", "Stage 3", "Completed"]\n'
            "  },\n"
            '  "components": ["Domain Widget 1", "Domain Widget 2", "Domain Widget 3"]\n'
            "}\n"
        )
        try:
            raw = ollama_caller(
                model=model_used,
                prompt=prompt,
                json_mode=True,
                max_tokens=1400,
                temperature=0.2,
            )
            parsed = json.loads(_strip_fences(raw))
            if isinstance(parsed, dict):
                for key in ("domain", "expert_role", "tagline"):
                    val = str(parsed.get(key) or "").strip()[:80]
                    if val and not re.match(r"^\s*(build|create|make|generate)\b", val, re.IGNORECASE):
                        profile[key] = val
                for list_key in ("users", "core_thinking", "components"):
                    vals = parsed.get(list_key)
                    if isinstance(vals, list) and vals:
                        profile[list_key] = [str(v).strip()[:90] for v in vals[:6] if str(v).strip()]
                raw_terms = parsed.get("terminology")
                if isinstance(raw_terms, dict):
                    merged_terms = dict(profile["terminology"])
                    for tk, tv in raw_terms.items():
                        if tk in merged_terms and isinstance(tv, str) and tv.strip():
                            clean_tv = tv.strip()[:70]
                            if clean_tv.lower() not in _GENERIC_BANNED_PHRASES:
                                merged_terms[tk] = clean_tv
                    profile["terminology"] = merged_terms
                raw_lc = parsed.get("lifecycles")
                if isinstance(raw_lc, dict):
                    clean_lc = dict(profile.get("lifecycles") or {})
                    for tbl, stages in raw_lc.items():
                        tbl_clean = re.sub(r"[^a-z0-9_]", "", str(tbl).lower())
                        if tbl_clean and isinstance(stages, list) and len(stages) >= 2:
                            clean_stages = [str(s).strip()[:32] for s in stages[:6] if str(s).strip()]
                            if len(clean_stages) >= 2:
                                clean_lc[tbl_clean] = clean_stages
                    profile["lifecycles"] = clean_lc
        except Exception:  # noqa: BLE001, S110
            pass

    profile["project_name"] = project_name
    profile["analyzed_by"] = model_used
    profile["analyzed_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    return profile


def build_domain_components_registry(
    expert_profile: dict[str, Any],
    schema: dict[str, Any],
) -> dict[str, Any]:
    """Phase 3: Produce domain_components.json mapping domain widgets to live entities."""
    lifecycles = expert_profile.get("lifecycles") or {}
    entity_widgets: list[dict[str, Any]] = []
    for ent in schema["entities"]:
        table = ent["table"]
        field_names = [f["name"] for f in ent["fields"]]
        stage_field = next((fn for fn in ("status", "stage") if fn in field_names), None)
        stages = lifecycles.get(table)
        if stage_field and not stages:
            stages = ["Planned", "Active", "In Review", "Completed"]
        entity_widgets.append({
            "entity": ent["name"],
            "table": table,
            "stage_field": stage_field,
            "lifecycle_stages": stages or [],
            "numeric_fields": [f["name"] for f in ent["fields"] if f["type"] in {"int", "float"}],
        })

    return {
        "domain": expert_profile["domain"],
        "expert_role": expert_profile["expert_role"],
        "specialized_widgets": expert_profile.get("components") or [],
        "terminology": expert_profile["terminology"],
        "entity_workflows": entity_widgets,
    }


def run_domain_purity_and_contamination_audit(
    *,
    project_name: str,
    project_brief: str,
    expert_profile: dict[str, Any],
    schema: dict[str, Any],
    files: dict[str, str],
) -> dict[str, Any]:
    """Phases 7, 8, 9: Domain Purity Check, Contamination Detector, and Authenticity Scoring (0-100)."""
    dash = files.get("frontend/pages/dashboard.html", "")
    all_html = "\n".join(v for k, v in files.items() if k.endswith(".html"))
    all_html_low = all_html.lower()
    dash_low = dash.lower()

    # Phase 8: Contamination Detector
    contaminations: list[str] = []
    for pattern, reason in _CONTAMINATION_PATTERNS:
        if re.search(pattern, all_html_low):
            contaminations.append(reason)
    if (
        re.match(r"^\s*(?:build|create|make|generate)\s+", project_brief.strip(), re.IGNORECASE)
        and project_brief.strip().lower() in dash_low
    ):
        contaminations.append("Raw imperative prompt leaked into dashboard hero")

    # Phase 7: Domain Purity Check (reject generic CRUD copy)
    purity_issues: list[str] = []
    for banned in _GENERIC_BANNED_PHRASES:
        if banned in dash_low:
            purity_issues.append(f"Generic label detected in dashboard: '{banned}'")

    tables = [e["table"] for e in schema["entities"]]
    if "resources" in tables:
        purity_issues.append("Generic 'resources' table used instead of domain entities")

    # Phase 9: 4-Pillar Domain Authenticity Scoring (0-100)
    domain_knowledge = 25
    if "domain_expert_profile.json" not in files:
        domain_knowledge -= 10
    if "resources" in tables:
        domain_knowledge -= 15

    workflow_authenticity = 25
    has_lifecycle_ui = "advanceStage" in all_html or "transitionStage" in all_html
    if not has_lifecycle_ui:
        workflow_authenticity -= 10
    if schema["relationship_count"] == 0:
        workflow_authenticity -= 10

    professional_authenticity = 25
    if purity_issues:
        professional_authenticity = max(0, professional_authenticity - 8 * len(purity_issues))
    if contaminations:
        professional_authenticity = max(0, professional_authenticity - 15 * len(contaminations))

    ui_authenticity = 25
    if "ds-progress-fill" not in dash_low:
        ui_authenticity -= 8
    if "chart.umd.js" not in dash_low:
        ui_authenticity -= 10
    if project_name.lower() not in dash_low:
        ui_authenticity -= 7

    total = max(0, min(100, domain_knowledge + workflow_authenticity + professional_authenticity + ui_authenticity))
    return {
        "domain_authenticity_score": total,
        "domain_purity_passed": len(purity_issues) == 0,
        "contamination_free": len(contaminations) == 0,
        "purity_issues": purity_issues,
        "contaminations": contaminations,
        "pillars": {
            "domain_knowledge": domain_knowledge,
            "workflow_authenticity": workflow_authenticity,
            "professional_authenticity": professional_authenticity,
            "ui_authenticity": ui_authenticity,
        },
    }
