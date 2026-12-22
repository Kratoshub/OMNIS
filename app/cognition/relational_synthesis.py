"""OMNIS Domain-Aware Relational Database & Full-Stack Synthesis Engine.

Upgrades Full-Stack Synthesis from a single generic resource table into a real
multi-entity SQLAlchemy 2.0 + SQLite relational application generator:
  - Phase 1: Domain Entity Discovery & DATABASE_BLUEPRINT.md generation
  - Phase 2: SQLAlchemy 2.0 Declarative ORM models (PKs, FKs, indexes, constraints, CASCADE)
  - Phase 3: Domain-aware CRUD endpoints (/api/<entity>) for every entity
  - Phase 4: Multi-entity frontend API client (frontend/api.js) & entity pages
  - Phase 5: Relational FastAPI TestClient integration tests (CRUD, FK, CASCADE, 422)
  - Phase 6: Transparency metadata (database_strategy, entity_count, relationship_count)
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

# ---------------------------------------------------------------------------
# Helpers & Sanitization
# ---------------------------------------------------------------------------

_SAFE_IDENT_RE = re.compile(r"^[a-z][a-z0-9_]{1,30}$")
_ALLOWED_TYPES = {"str", "text", "int", "float", "bool"}


def _to_snake(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", str(name or "").strip()).strip("_").lower()
    if not s or not s[0].isalpha():
        return ""
    return s[:30]


def _to_pascal(snake: str) -> str:
    return "".join(part.capitalize() for part in snake.split("_") if part) or "Entity"


def _strip_fences(raw: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL | re.IGNORECASE).strip()
    m = re.search(r"```(?:[a-zA-Z0-9_+-]*)\s*\n(.*?)```", text, flags=re.DOTALL)
    if m:
        return m.group(1).strip()
    text = re.sub(r"^```[a-zA-Z0-9_+-]*\s*", "", text).strip()
    text = re.sub(r"\s*```$", "", text).strip()
    return text


def _topological_sort_entities(entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order entities so parent tables always precede child tables referencing them."""
    by_table = {e["table"]: e for e in entities}
    visited: set[str] = set()
    ordered: list[dict[str, Any]] = []

    def visit(table: str, stack: set[str]) -> None:
        if table in visited or table not in by_table or table in stack:
            return
        stack.add(table)
        ent = by_table[table]
        for fk in ent.get("foreign_keys", []):
            parent = fk.get("references")
            if parent in by_table and parent != table:
                visit(parent, stack)
        stack.remove(table)
        visited.add(table)
        ordered.append(ent)

    for e in entities:
        visit(e["table"], set())
    return ordered


# ---------------------------------------------------------------------------
# Phase 1: Domain Entity Discovery (Built-in Relational Blueprints + LLM)
# ---------------------------------------------------------------------------

def _builtin_relational_blueprint(objective: str) -> dict[str, Any]:
    """Return a rich, domain-authentic multi-entity relational schema for common domains."""
    low = objective.lower()

    if any(k in low for k in ("portfolio", "personal website", "personal site", "resume", "cv site", "developer showcase")):
        return {
            "domain": "Personal Developer Portfolio",
            "entities": [
                {
                    "name": "SkillCategory",
                    "table": "skill_categories",
                    "view_mode": "cards",
                    "fields": [
                        {"name": "name", "type": "str", "required": True, "index": True},
                        {"name": "skills_list", "type": "text", "required": True, "default": "Python, TypeScript, React"},
                        {"name": "proficiency", "type": "int", "required": True, "default": 90, "min": 1},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"name": "AI & Systems Engineering", "skills_list": "Python, FastAPI, SQLAlchemy, Local LLMs, Multi-Agent Systems", "proficiency": 95},
                        {"name": "Frontend & Product Craft", "skills_list": "React, TypeScript, Electron, Framer Motion, Design Systems", "proficiency": 92},
                        {"name": "Data & Analytics", "skills_list": "SQL, Pandas, DuckDB, Data Pipelines, Distributed Systems", "proficiency": 88},
                    ],
                },
                {
                    "name": "Project",
                    "table": "projects",
                    "view_mode": "cards",
                    "fields": [
                        {"name": "title", "type": "str", "required": True, "index": True},
                        {"name": "tagline", "type": "str", "required": True, "default": "Production-grade software system"},
                        {"name": "tech_stack", "type": "str", "required": True, "default": "TypeScript · Python · FastAPI"},
                        {"name": "status", "type": "str", "required": True, "default": "Featured"},
                        {"name": "summary", "type": "text", "required": False, "default": ""},
                    ],
                    "foreign_keys": [
                        {"column": "category_id", "references": "skill_categories", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"title": "OMNIS Personal Intelligence OS", "tagline": "Local-first AI operating environment with Project Brain & Autonomous Studio", "tech_stack": "Electron · React · FastAPI · SQLite · Ollama", "status": "Featured", "summary": "Architected an end-to-end local-first AI desktop OS with partitioned cognition, living visualizations, and autonomous full-stack synthesis.", "category_id": 1},
                        {"title": "Real-Time Big Data Stream Explorer", "tagline": "Interactive telemetry ingestion and anomaly visualization workbench", "tech_stack": "Python · DuckDB · TypeScript · Chart.js", "status": "Featured", "summary": "Built sub-second analytical profiling and interactive multi-metric dashboards for high-volume operational datasets.", "category_id": 3},
                        {"title": "Adaptive Design System Kit", "tagline": "High-craft dark/light token architecture with spatial motion", "tech_stack": "TypeScript · CSS Tokens · Framer Motion", "status": "Shipped", "summary": "Crafted an accessible glassmorphism component library with automated contrast and layout verification.", "category_id": 2},
                    ],
                },
                {
                    "name": "Experience",
                    "table": "experiences",
                    "view_mode": "timeline",
                    "fields": [
                        {"name": "role", "type": "str", "required": True, "index": True},
                        {"name": "organization", "type": "str", "required": True, "default": "Independent Engineering"},
                        {"name": "period", "type": "str", "required": True, "default": "2024 – Present"},
                        {"name": "highlights", "type": "text", "required": True, "default": ""},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"role": "Founder & Solo Systems Architect", "organization": "OMNIS Labs", "period": "2025 – Present", "highlights": "Designed and shipped a full local-first AI desktop environment with multi-provider routing, approval governance, and repository intelligence."},
                        {"role": "B.Tech Big Data Analytics Engineer", "organization": "Engineering Program", "period": "2023 – Present", "highlights": "Focused on distributed data systems, applied machine learning, and production full-stack software engineering."},
                    ],
                },
                {
                    "name": "ContactMessage",
                    "table": "contact_messages",
                    "view_mode": "table",
                    "fields": [
                        {"name": "sender_name", "type": "str", "required": True, "index": True},
                        {"name": "sender_email", "type": "str", "required": True, "default": "hello@example.com"},
                        {"name": "subject", "type": "str", "required": True, "default": "Project Collaboration"},
                        {"name": "message", "type": "text", "required": True, "default": ""},
                        {"name": "status", "type": "str", "required": True, "default": "New"},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"sender_name": "Elena Rostova", "sender_email": "elena@venturelabs.io", "subject": "Technical Advisor Inquiry", "message": "Impressed by your local-first AI architecture—would love to connect next week.", "status": "New"},
                    ],
                },
            ],
        }

    if any(k in low for k in ("hospital", "clinic", "patient", "doctor", "medflow", "medical", "pharmacy", "healthcare", "medication", "prescription")):
        return {
            "domain": "Healthcare & Clinical Operations",
            "entities": [
                {
                    "name": "Department",
                    "table": "departments",
                    "view_mode": "cards",
                    "fields": [
                        {"name": "name", "type": "str", "required": True, "index": True},
                        {"name": "head_clinician", "type": "str", "required": True, "default": "Dr. Ananya Rao"},
                        {"name": "bed_capacity", "type": "int", "required": True, "default": 24, "min": 1},
                        {"name": "status", "type": "str", "required": True, "default": "Operational"},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"name": "Clinical Pharmacy & Dispensing", "head_clinician": "Dr. Meera Nair", "bed_capacity": 18, "status": "Operational"},
                        {"name": "Cardiology & Acute Care", "head_clinician": "Dr. Arjun Verma", "bed_capacity": 32, "status": "Operational"},
                    ],
                },
                {
                    "name": "Patient",
                    "table": "patients",
                    "view_mode": "table",
                    "fields": [
                        {"name": "full_name", "type": "str", "required": True, "index": True},
                        {"name": "age", "type": "int", "required": True, "default": 42, "min": 0},
                        {"name": "care_status", "type": "str", "required": True, "default": "Active"},
                        {"name": "notes", "type": "text", "required": False, "default": ""},
                    ],
                    "foreign_keys": [
                        {"column": "department_id", "references": "departments", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"full_name": "Rohan Kulkarni", "age": 54, "care_status": "Monitoring", "notes": "Routine hypertension follow-up.", "department_id": 2},
                        {"full_name": "Priya Deshmukh", "age": 31, "care_status": "Active", "notes": "Outpatient pharmacy refill scheduled.", "department_id": 1},
                    ],
                },
                {
                    "name": "Medication",
                    "table": "medications",
                    "view_mode": "cards",
                    "fields": [
                        {"name": "name", "type": "str", "required": True, "index": True},
                        {"name": "dosage", "type": "str", "required": True, "default": "500mg"},
                        {"name": "stock_units", "type": "int", "required": True, "default": 240, "min": 0},
                        {"name": "status", "type": "str", "required": True, "default": "In Stock"},
                    ],
                    "foreign_keys": [
                        {"column": "department_id", "references": "departments", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"name": "Amoxicillin Trihydrate", "dosage": "500mg Capsule", "stock_units": 420, "status": "In Stock", "department_id": 1},
                        {"name": "Atorvastatin Calcium", "dosage": "20mg Tablet", "stock_units": 85, "status": "Low Stock", "department_id": 2},
                    ],
                },
                {
                    "name": "Prescription",
                    "table": "prescriptions",
                    "view_mode": "kanban",
                    "fields": [
                        {"name": "medication_name", "type": "str", "required": True, "index": True},
                        {"name": "prescriber", "type": "str", "required": True, "default": "Dr. Arjun Verma"},
                        {"name": "status", "type": "str", "required": True, "default": "Pending Verification"},
                        {"name": "instructions", "type": "text", "required": False, "default": ""},
                    ],
                    "foreign_keys": [
                        {"column": "patient_id", "references": "patients", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"medication_name": "Atorvastatin 20mg", "prescriber": "Dr. Arjun Verma", "status": "Dispensed", "instructions": "Once daily after dinner.", "patient_id": 1},
                        {"medication_name": "Amoxicillin 500mg", "prescriber": "Dr. Meera Nair", "status": "Pending Verification", "instructions": "Twice daily for 5 days.", "patient_id": 2},
                    ],
                },
                {
                    "name": "Appointment",
                    "table": "appointments",
                    "view_mode": "timeline",
                    "fields": [
                        {"name": "title", "type": "str", "required": True, "index": True},
                        {"name": "scheduled_slot", "type": "str", "required": True, "default": "Tomorrow · 10:30 AM"},
                        {"name": "status", "type": "str", "required": True, "default": "Confirmed"},
                    ],
                    "foreign_keys": [
                        {"column": "patient_id", "references": "patients", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"title": "Cardiology ECG & Blood Panel", "scheduled_slot": "Dec 16 · 10:00 AM", "status": "Confirmed", "patient_id": 1},
                        {"title": "Clinical Pharmacist Consultation", "scheduled_slot": "Dec 16 · 02:30 PM", "status": "Scheduled", "patient_id": 2},
                    ],
                },
            ],
        }

    if any(k in low for k in ("rpg", "dungeon", "campaign", "quest", "faction", "lore", "guild", "tabletop", "d&d")):
        return {
            "domain": "Tabletop RPG Campaign Studio",
            "entities": [
                {
                    "name": "Campaign",
                    "table": "campaigns",
                    "view_mode": "cards",
                    "fields": [
                        {"name": "title", "type": "str", "required": True, "index": True},
                        {"name": "realm", "type": "str", "required": True, "default": "Eldoria"},
                        {"name": "status", "type": "str", "required": True, "default": "Active"},
                        {"name": "session_count", "type": "int", "required": True, "default": 1, "min": 0},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"title": "Chronicles of the Shattered Crown", "realm": "Vaelor", "status": "Active", "session_count": 14},
                        {"title": "Ashes of the Obsidian Spire", "realm": "Khar-Dûn", "status": "Planning", "session_count": 3},
                    ],
                },
                {
                    "name": "Faction",
                    "table": "factions",
                    "view_mode": "cards",
                    "fields": [
                        {"name": "name", "type": "str", "required": True, "index": True},
                        {"name": "alignment", "type": "str", "required": True, "default": "Neutral"},
                        {"name": "reputation", "type": "int", "required": True, "default": 55, "min": 0},
                        {"name": "stage", "type": "str", "required": True, "default": "Allied"},
                    ],
                    "foreign_keys": [
                        {"column": "campaign_id", "references": "campaigns", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"name": "Silver Dawn Guild", "alignment": "Lawful Good", "reputation": 82, "stage": "Allied", "campaign_id": 1},
                        {"name": "Veil of Ash", "alignment": "Chaotic Neutral", "reputation": 34, "stage": "Neutral", "campaign_id": 1},
                    ],
                },
                {
                    "name": "Character",
                    "table": "characters",
                    "view_mode": "cards",
                    "fields": [
                        {"name": "name", "type": "str", "required": True, "index": True},
                        {"name": "archetype", "type": "str", "required": True, "default": "Ranger"},
                        {"name": "level", "type": "int", "required": True, "default": 5, "min": 1},
                        {"name": "notes", "type": "text", "required": False, "default": ""},
                    ],
                    "foreign_keys": [
                        {"column": "campaign_id", "references": "campaigns", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"name": "Lyra Nightwind", "archetype": "Arcane Ranger", "level": 7, "notes": "Seeks the lost sigil of Vaelor.", "campaign_id": 1},
                        {"name": "Thorne Ironhelm", "archetype": "Oathbound Paladin", "level": 7, "notes": "Guardian of the Silver Dawn.", "campaign_id": 1},
                    ],
                },
                {
                    "name": "Quest",
                    "table": "quests",
                    "view_mode": "kanban",
                    "fields": [
                        {"name": "title", "type": "str", "required": True, "index": True},
                        {"name": "status", "type": "str", "required": True, "default": "Available"},
                        {"name": "reward_xp", "type": "int", "required": True, "default": 500, "min": 0},
                        {"name": "summary", "type": "text", "required": False, "default": ""},
                    ],
                    "foreign_keys": [
                        {"column": "campaign_id", "references": "campaigns", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"title": "Recover the Starlit Astrolabe", "status": "Active", "reward_xp": 1200, "summary": "Deep beneath the Sunken Library.", "campaign_id": 1},
                        {"title": "Broker Peace with the Veil of Ash", "status": "Available", "reward_xp": 850, "summary": "High-stakes guild council.", "campaign_id": 1},
                        {"title": "Clear the Moonstone Bridge", "status": "Completed", "reward_xp": 600, "summary": "Reopened trade route to the north.", "campaign_id": 1},
                    ],
                },
                {
                    "name": "WorldEvent",
                    "table": "world_events",
                    "view_mode": "timeline",
                    "fields": [
                        {"name": "headline", "type": "str", "required": True, "index": True},
                        {"name": "era_date", "type": "str", "required": True, "default": "Year 412 · Frostfall"},
                        {"name": "chronicle", "type": "text", "required": True, "default": ""},
                    ],
                    "foreign_keys": [
                        {"column": "campaign_id", "references": "campaigns", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"headline": "Eclipse Over the Citadel", "era_date": "Year 412 · Frostfall 14", "chronicle": "Arcane wards flickered across the northern border.", "campaign_id": 1},
                        {"headline": "Treaty of Emberwatch Signed", "era_date": "Year 412 · Frostfall 21", "chronicle": "Silver Dawn secured safe passage through the passes.", "campaign_id": 1},
                    ],
                },
            ],
        }

    if any(k in low for k in ("startup", "founder", "runway", "investor", "funding", "burn rate", "foundry")):
        return {
            "domain": "Startup Operating System",
            "entities": [
                {
                    "name": "Team",
                    "table": "teams",
                    "fields": [
                        {"name": "name", "type": "str", "required": True, "index": True},
                        {"name": "lead", "type": "str", "required": True, "default": "Alex Chen"},
                        {"name": "headcount", "type": "int", "required": True, "default": 5, "min": 1},
                        {"name": "capacity_pct", "type": "int", "required": True, "default": 80, "min": 0},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"name": "Core Platform", "lead": "Maya Lin", "headcount": 6, "capacity_pct": 85},
                        {"name": "Growth & GTM", "lead": "Jordan Park", "headcount": 4, "capacity_pct": 72},
                    ],
                },
                {
                    "name": "Project",
                    "table": "projects",
                    "fields": [
                        {"name": "title", "type": "str", "required": True, "index": True},
                        {"name": "status", "type": "str", "required": True, "default": "In Progress"},
                        {"name": "target_quarter", "type": "str", "required": True, "default": "Q1 2027"},
                        {"name": "budget", "type": "float", "required": True, "default": 45000.0, "min": 0.0},
                    ],
                    "foreign_keys": [
                        {"column": "team_id", "references": "teams", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"title": "v2.0 Enterprise Launch", "status": "In Progress", "target_quarter": "Q1 2027", "budget": 65000.0, "team_id": 1},
                        {"title": "Self-Serve PLG Funnel", "status": "Active", "target_quarter": "Q1 2027", "budget": 28000.0, "team_id": 2},
                    ],
                },
                {
                    "name": "Investor",
                    "table": "investors",
                    "fields": [
                        {"name": "firm_name", "type": "str", "required": True, "index": True},
                        {"name": "partner", "type": "str", "required": True, "default": "Sarah Kim"},
                        {"name": "stage", "type": "str", "required": True, "default": "Committed"},
                        {"name": "check_size", "type": "float", "required": True, "default": 500000.0, "min": 0.0},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"firm_name": "Sequoia Scout Fund", "partner": "Elena Vance", "stage": "Committed", "check_size": 750000.0},
                        {"firm_name": "Apex Ventures", "partner": "Marcus Cole", "stage": "Diligence", "check_size": 1200000.0},
                    ],
                },
                {
                    "name": "FundingRound",
                    "table": "funding_rounds",
                    "fields": [
                        {"name": "round_name", "type": "str", "required": True, "index": True},
                        {"name": "amount_raised", "type": "float", "required": True, "default": 2500000.0, "min": 0.0},
                        {"name": "monthly_burn", "type": "float", "required": True, "default": 110000.0, "min": 0.0},
                        {"name": "runway_months", "type": "int", "required": True, "default": 22, "min": 1},
                    ],
                    "foreign_keys": [
                        {"column": "investor_id", "references": "investors", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"round_name": "Seed Round", "amount_raised": 2800000.0, "monthly_burn": 115000.0, "runway_months": 24, "investor_id": 1},
                        {"round_name": "Series A Pipeline", "amount_raised": 1200000.0, "monthly_burn": 140000.0, "runway_months": 18, "investor_id": 2},
                    ],
                },
                {
                    "name": "Milestone",
                    "table": "milestones",
                    "fields": [
                        {"name": "title", "type": "str", "required": True, "index": True},
                        {"name": "status", "type": "str", "required": True, "default": "In Progress"},
                        {"name": "due_date", "type": "str", "required": True, "default": "2026-12-30"},
                    ],
                    "foreign_keys": [
                        {"column": "project_id", "references": "projects", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"title": "SOC 2 Type I Readiness", "status": "In Progress", "due_date": "2026-12-28", "project_id": 1},
                        {"title": "First 50 Design Partners", "status": "Completed", "due_date": "2026-12-15", "project_id": 2},
                    ],
                },
            ],
        }

    if any(k in low for k in ("hospital", "clinic", "patient", "doctor", "medical", "healthcare")):
        return {
            "domain": "Clinical Operations & Scheduling",
            "entities": [
                {
                    "name": "Doctor",
                    "table": "doctors",
                    "fields": [
                        {"name": "full_name", "type": "str", "required": True, "index": True},
                        {"name": "specialty", "type": "str", "required": True, "default": "Internal Medicine", "index": True},
                        {"name": "utilization_pct", "type": "int", "required": True, "default": 78, "min": 0},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"full_name": "Dr. Maya Lin", "specialty": "Cardiology", "utilization_pct": 84},
                        {"full_name": "Dr. Arjun Rao", "specialty": "Neurology", "utilization_pct": 76},
                    ],
                },
                {
                    "name": "Patient",
                    "table": "patients",
                    "fields": [
                        {"name": "full_name", "type": "str", "required": True, "index": True},
                        {"name": "age", "type": "int", "required": True, "default": 32, "min": 0},
                        {"name": "status", "type": "str", "required": True, "default": "Active"},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"full_name": "Sam Carter", "age": 34, "status": "Active"},
                        {"full_name": "Nadia Brooks", "age": 48, "status": "Follow-Up"},
                    ],
                },
                {
                    "name": "Appointment",
                    "table": "appointments",
                    "fields": [
                        {"name": "scheduled_at", "type": "str", "required": True, "default": "2026-12-15 10:00"},
                        {"name": "status", "type": "str", "required": True, "default": "Scheduled"},
                        {"name": "reason", "type": "text", "required": True, "default": "Routine Consultation"},
                    ],
                    "foreign_keys": [
                        {"column": "doctor_id", "references": "doctors", "on_delete": "CASCADE", "required": True},
                        {"column": "patient_id", "references": "patients", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"scheduled_at": "2026-12-15 10:00", "status": "Scheduled", "reason": "Annual Cardiac Review", "doctor_id": 1, "patient_id": 1},
                        {"scheduled_at": "2026-12-15 11:30", "status": "Confirmed", "reason": "Neurology Follow-Up", "doctor_id": 2, "patient_id": 2},
                    ],
                },
            ],
        }

    if any(k in low for k in ("university", "study", "school", "college", "student", "course", "academic", "classroom")):
        return {
            "domain": "University Study Management",
            "entities": [
                {
                    "name": "Student",
                    "table": "students",
                    "fields": [
                        {"name": "full_name", "type": "str", "required": True, "index": True},
                        {"name": "email", "type": "str", "required": True, "index": True},
                        {"name": "major", "type": "str", "required": True, "default": "Computer Science"},
                        {"name": "year", "type": "int", "required": True, "default": 1, "min": 1},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"full_name": "Aarav Sharma", "email": "aarav@university.edu", "major": "Computer Science", "year": 3},
                        {"full_name": "Maya Patel", "email": "maya@university.edu", "major": "Data Science", "year": 2},
                    ],
                },
                {
                    "name": "Subject",
                    "table": "subjects",
                    "fields": [
                        {"name": "code", "type": "str", "required": True, "index": True},
                        {"name": "title", "type": "str", "required": True, "index": True},
                        {"name": "instructor", "type": "str", "required": True, "default": "Dr. Lin"},
                        {"name": "credits", "type": "int", "required": True, "default": 3, "min": 1},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"code": "CS301", "title": "Algorithms & Data Structures", "instructor": "Dr. Elena Vance", "credits": 4},
                        {"code": "CS340", "title": "Database Systems", "instructor": "Prof. Marcus Cole", "credits": 3},
                        {"code": "MATH210", "title": "Linear Algebra", "instructor": "Dr. Priya Nair", "credits": 3},
                    ],
                },
                {
                    "name": "Material",
                    "table": "materials",
                    "fields": [
                        {"name": "title", "type": "str", "required": True, "index": True},
                        {"name": "resource_type", "type": "str", "required": True, "default": "Lecture Notes"},
                        {"name": "summary", "type": "text", "required": False, "default": ""},
                    ],
                    "foreign_keys": [
                        {"column": "subject_id", "references": "subjects", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"title": "Graph Traversal & Shortest Paths", "resource_type": "Lecture Slides", "summary": "BFS, DFS, Dijkstra, and A*.", "subject_id": 1},
                        {"title": "B-Trees & SQLite Indexing", "resource_type": "Reading Guide", "summary": "Query planning and relational normalization.", "subject_id": 2},
                    ],
                },
                {
                    "name": "Assignment",
                    "table": "assignments",
                    "fields": [
                        {"name": "title", "type": "str", "required": True, "index": True},
                        {"name": "due_date", "type": "str", "required": True, "default": "2026-12-20"},
                        {"name": "status", "type": "str", "required": True, "default": "Pending"},
                        {"name": "max_score", "type": "float", "required": True, "default": 100.0, "min": 0.0},
                    ],
                    "foreign_keys": [
                        {"column": "subject_id", "references": "subjects", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"title": "Implement Dijkstra Router", "due_date": "2026-12-18", "status": "In Progress", "max_score": 100.0, "subject_id": 1},
                        {"title": "Relational Schema Normalization Lab", "due_date": "2026-12-22", "status": "Pending", "max_score": 50.0, "subject_id": 2},
                    ],
                },
                {
                    "name": "Announcement",
                    "table": "announcements",
                    "fields": [
                        {"name": "headline", "type": "str", "required": True, "index": True},
                        {"name": "body", "type": "text", "required": True, "default": ""},
                        {"name": "posted_at", "type": "str", "required": True, "default": "2026-12-08"},
                    ],
                    "foreign_keys": [
                        {"column": "subject_id", "references": "subjects", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"headline": "Midterm Review Session", "body": "Room 402 at 4:00 PM Friday.", "posted_at": "2026-12-08", "subject_id": 1},
                        {"headline": "SQL Lab Office Hours Extended", "body": "Extra TA hours before submission.", "posted_at": "2026-12-08", "subject_id": 2},
                    ],
                },
            ],
        }

    if any(k in low for k in ("ecommerce", "e-commerce", "store", "shop", "marketplace", "retail", "cart")):
        return {
            "domain": "E-Commerce Platform",
            "entities": [
                {
                    "name": "User",
                    "table": "users",
                    "fields": [
                        {"name": "full_name", "type": "str", "required": True, "index": True},
                        {"name": "email", "type": "str", "required": True, "index": True},
                        {"name": "tier", "type": "str", "required": True, "default": "Standard"},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"full_name": "Jordan Lee", "email": "jordan@shop.local", "tier": "VIP"},
                        {"full_name": "Priya Nair", "email": "priya@shop.local", "tier": "Standard"},
                    ],
                },
                {
                    "name": "Product",
                    "table": "products",
                    "fields": [
                        {"name": "name", "type": "str", "required": True, "index": True},
                        {"name": "category", "type": "str", "required": True, "default": "Electronics", "index": True},
                        {"name": "price", "type": "float", "required": True, "default": 49.99, "min": 0.0},
                        {"name": "stock", "type": "int", "required": True, "default": 20, "min": 0},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"name": "Mechanical Keyboard Pro", "category": "Peripherals", "price": 149.0, "stock": 35},
                        {"name": "Noise-Canceling Studio Headset", "category": "Audio", "price": 229.0, "stock": 18},
                        {"name": "4K USB-C Monitor Dock", "category": "Accessories", "price": 89.5, "stock": 42},
                    ],
                },
                {
                    "name": "Order",
                    "table": "orders",
                    "fields": [
                        {"name": "order_code", "type": "str", "required": True, "index": True},
                        {"name": "status", "type": "str", "required": True, "default": "Processing"},
                        {"name": "total_amount", "type": "float", "required": True, "default": 0.0, "min": 0.0},
                        {"name": "ordered_at", "type": "str", "required": True, "default": "2026-12-08"},
                    ],
                    "foreign_keys": [
                        {"column": "user_id", "references": "users", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"order_code": "ORD-1001", "status": "Shipped", "total_amount": 378.0, "ordered_at": "2026-12-06", "user_id": 1},
                        {"order_code": "ORD-1002", "status": "Processing", "total_amount": 89.5, "ordered_at": "2026-12-08", "user_id": 2},
                    ],
                },
                {
                    "name": "OrderItem",
                    "table": "order_items",
                    "fields": [
                        {"name": "quantity", "type": "int", "required": True, "default": 1, "min": 1},
                        {"name": "unit_price", "type": "float", "required": True, "default": 0.0, "min": 0.0},
                    ],
                    "foreign_keys": [
                        {"column": "order_id", "references": "orders", "on_delete": "CASCADE", "required": True},
                        {"column": "product_id", "references": "products", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"quantity": 1, "unit_price": 149.0, "order_id": 1, "product_id": 1},
                        {"quantity": 1, "unit_price": 229.0, "order_id": 1, "product_id": 2},
                        {"quantity": 1, "unit_price": 89.5, "order_id": 2, "product_id": 3},
                    ],
                },
            ],
        }

    if any(k in low for k in ("crm", "sales", "lead", "customer", "pipeline")):
        return {
            "domain": "Customer Relationship Management",
            "entities": [
                {
                    "name": "Lead",
                    "table": "leads",
                    "fields": [
                        {"name": "company", "type": "str", "required": True, "index": True},
                        {"name": "source", "type": "str", "required": True, "default": "Inbound"},
                        {"name": "stage", "type": "str", "required": True, "default": "Qualified"},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"company": "Northstar Robotics", "source": "Partner", "stage": "Qualified"},
                        {"company": "Vanguard Logistics", "source": "Inbound", "stage": "Discovery"},
                    ],
                },
                {
                    "name": "Contact",
                    "table": "contacts",
                    "fields": [
                        {"name": "full_name", "type": "str", "required": True, "index": True},
                        {"name": "email", "type": "str", "required": True, "index": True},
                        {"name": "role", "type": "str", "required": True, "default": "VP Engineering"},
                    ],
                    "foreign_keys": [
                        {"column": "lead_id", "references": "leads", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"full_name": "Elena Rostova", "email": "elena@northstar.io", "role": "CTO", "lead_id": 1},
                        {"full_name": "Devon Brooks", "email": "devon@vanguard.io", "role": "Ops Director", "lead_id": 2},
                    ],
                },
                {
                    "name": "Opportunity",
                    "table": "opportunities",
                    "fields": [
                        {"name": "title", "type": "str", "required": True, "index": True},
                        {"name": "deal_value", "type": "float", "required": True, "default": 15000.0, "min": 0.0},
                        {"name": "status", "type": "str", "required": True, "default": "Proposal"},
                    ],
                    "foreign_keys": [
                        {"column": "lead_id", "references": "leads", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"title": "Enterprise Autonomy License", "deal_value": 48000.0, "status": "Negotiation", "lead_id": 1},
                        {"title": "Fleet Telemetry Rollout", "deal_value": 24000.0, "status": "Proposal", "lead_id": 2},
                    ],
                },
            ],
        }

    if any(k in low for k in ("expense", "budget", "finance", "spending", "ledger", "invoice")):
        return {
            "domain": "Personal Expense & Budget Analytics",
            "entities": [
                {
                    "name": "Category",
                    "table": "categories",
                    "fields": [
                        {"name": "name", "type": "str", "required": True, "index": True},
                        {"name": "monthly_limit", "type": "float", "required": True, "default": 500.0, "min": 0.0},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"name": "Housing", "monthly_limit": 1600.0},
                        {"name": "Groceries", "monthly_limit": 450.0},
                        {"name": "Cloud & Dev", "monthly_limit": 150.0},
                    ],
                },
                {
                    "name": "Expense",
                    "table": "expenses",
                    "fields": [
                        {"name": "title", "type": "str", "required": True, "index": True},
                        {"name": "amount", "type": "float", "required": True, "default": 0.0, "min": 0.0},
                        {"name": "spent_on", "type": "str", "required": True, "default": "2026-12-08"},
                        {"name": "notes", "type": "text", "required": False, "default": ""},
                    ],
                    "foreign_keys": [
                        {"column": "category_id", "references": "categories", "on_delete": "CASCADE", "required": True},
                    ],
                    "seed": [
                        {"title": "Monthly Apartment Rent", "amount": 1450.0, "spent_on": "2026-12-01", "notes": "Auto-pay", "category_id": 1},
                        {"title": "Organic Market Groceries", "amount": 132.4, "spent_on": "2026-12-04", "notes": "Weekly produce", "category_id": 2},
                        {"title": "Domain & GPU Compute", "amount": 64.0, "spent_on": "2026-12-06", "notes": "Infra", "category_id": 3},
                    ],
                },
            ],
        }

    if any(k in low for k in ("portfolio", "personal site", "developer site", "resume", "agency")):
        return {
            "domain": "Developer Portfolio & Inquiries",
            "entities": [
                {
                    "name": "Project",
                    "table": "projects",
                    "fields": [
                        {"name": "title", "type": "str", "required": True, "index": True},
                        {"name": "tech_stack", "type": "str", "required": True, "default": "Python · React"},
                        {"name": "summary", "type": "text", "required": True, "default": ""},
                        {"name": "repo_url", "type": "str", "required": False, "default": ""},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"title": "OMNIS Local AI OS", "tech_stack": "FastAPI · Electron · SQLAlchemy", "summary": "Autonomous local-first software synthesis workspace.", "repo_url": "https://github.com/example/omnis"},
                        {"title": "Edge Telemetry Visualizer", "tech_stack": "TypeScript · WebSockets", "summary": "Real-time fleet diagnostics dashboard.", "repo_url": "https://github.com/example/telemetry"},
                    ],
                },
                {
                    "name": "Skill",
                    "table": "skills",
                    "fields": [
                        {"name": "name", "type": "str", "required": True, "index": True},
                        {"name": "category", "type": "str", "required": True, "default": "Backend"},
                        {"name": "proficiency", "type": "int", "required": True, "default": 90, "min": 1},
                    ],
                    "foreign_keys": [],
                    "seed": [
                        {"name": "Python & FastAPI", "category": "Backend", "proficiency": 95},
                        {"name": "TypeScript & React", "category": "Frontend", "proficiency": 90},
                    ],
                },
                {
                    "name": "Inquiry",
                    "table": "inquiries",
                    "fields": [
                        {"name": "sender_name", "type": "str", "required": True, "index": True},
                        {"name": "sender_email", "type": "str", "required": True},
                        {"name": "message", "type": "text", "required": True, "default": ""},
                    ],
                    "foreign_keys": [
                        {"column": "project_id", "references": "projects", "on_delete": "CASCADE", "required": False},
                    ],
                    "seed": [
                        {"sender_name": "Alex Rivera", "sender_email": "alex@studio.dev", "message": "Interested in collaborating on a local AI workflow.", "project_id": 1},
                    ],
                },
            ],
        }

    # General multi-entity relational fallback (Workspace -> Items -> Notes)
    return {
        "domain": "Relational Workspace Application",
        "entities": [
            {
                "name": "Collection",
                "table": "collections",
                "fields": [
                    {"name": "name", "type": "str", "required": True, "index": True},
                    {"name": "description", "type": "text", "required": False, "default": ""},
                ],
                "foreign_keys": [],
                "seed": [
                    {"name": "Core Operations", "description": "Primary domain group"},
                    {"name": "Active Roadmap", "description": "Upcoming deliverables"},
                ],
            },
            {
                "name": "Record",
                "table": "records",
                "fields": [
                    {"name": "title", "type": "str", "required": True, "index": True},
                    {"name": "status", "type": "str", "required": True, "default": "Active"},
                    {"name": "value", "type": "float", "required": True, "default": 0.0, "min": 0.0},
                    {"name": "notes", "type": "text", "required": False, "default": ""},
                ],
                "foreign_keys": [
                    {"column": "collection_id", "references": "collections", "on_delete": "CASCADE", "required": True},
                ],
                "seed": [
                    {"title": "Initial Milestone", "status": "Active", "value": 100.0, "notes": "Seeded relational entry", "collection_id": 1},
                    {"title": "Architecture Review", "status": "Completed", "value": 85.0, "notes": "Verified schema", "collection_id": 2},
                ],
            },
        ],
    }


def _validate_and_normalize_schema(raw_schema: dict[str, Any]) -> dict[str, Any] | None:
    """Strictly validate an LLM-produced relational schema so codegen never breaks."""
    raw_entities = raw_schema.get("entities")
    if not isinstance(raw_entities, list) or len(raw_entities) < 2:
        # Backward-compatible adapter if LLM returns single-resource schema {"resource": "...", "pages": [...]}
        res = _to_snake(str(raw_schema.get("resource") or ""))
        if res and _SAFE_IDENT_RE.match(res):
            sing = _to_pascal(_to_snake(str(raw_schema.get("singular") or res.rstrip("s"))))
            raw_items = raw_schema.get("items") if isinstance(raw_schema.get("items"), list) else []
            adapted_seed = [
                {
                    "title": str(x.get("title") or f"Sample {sing}")[:120],
                    "amount": max(0.0, float(x.get("amount", 0) or 0)),
                    "notes": str(x.get("notes") or "")[:180],
                    "category_id": 1,
                }
                for x in raw_items[:4]
                if isinstance(x, dict)
            ] or [{"title": f"Sample {sing}", "amount": 10.0, "notes": "Seeded item", "category_id": 1}]
            adapted: dict[str, Any] = {
                "domain": str(raw_schema.get("domain") or f"{sing} Management")[:80],
                "entities": [
                    {
                        "name": "Category",
                        "table": "categories",
                        "fields": [{"name": "name", "type": "str", "required": True, "index": True}],
                        "foreign_keys": [],
                        "seed": [{"name": "General"}, {"name": "Featured"}],
                    },
                    {
                        "name": sing,
                        "table": res,
                        "fields": [
                            {"name": "title", "type": "str", "required": True, "index": True},
                            {"name": "amount", "type": "float", "required": True, "default": 0.0, "min": 0.0},
                            {"name": "notes", "type": "text", "required": False, "default": ""},
                        ],
                        "foreign_keys": [
                            {"column": "category_id", "references": "categories", "on_delete": "CASCADE", "required": True},
                        ],
                        "seed": adapted_seed,
                    },
                ],
            }
            if isinstance(raw_schema.get("pages"), list):
                adapted["custom_pages"] = raw_schema["pages"]
            return adapted
        return None

    clean_entities: list[dict[str, Any]] = []
    seen_tables: set[str] = set()
    allowed_views = {"cards", "kanban", "timeline", "table"}
    for item in raw_entities[:10]:
        if not isinstance(item, dict):
            continue
        table = _to_snake(str(item.get("table") or ""))
        name = _to_pascal(_to_snake(str(item.get("name") or table.rstrip("s"))))
        if not table or not _SAFE_IDENT_RE.match(table) or table in seen_tables or table in {"health", "stats"}:
            continue
        seen_tables.add(table)
        raw_view = str(item.get("view_mode") or "").strip().lower()
        view_mode = raw_view if raw_view in allowed_views else ""

        fields: list[dict[str, Any]] = []
        seen_cols: set[str] = {"id", "created_at"}
        for f in (item.get("fields") or [])[:6]:
            if not isinstance(f, dict):
                continue
            col = _to_snake(str(f.get("name") or ""))
            ftype = str(f.get("type") or "str").lower()
            if ftype not in _ALLOWED_TYPES:
                ftype = "str"
            if not col or not _SAFE_IDENT_RE.match(col) or col in seen_cols or col.endswith("_id"):
                continue
            seen_cols.add(col)
            f_entry: dict[str, Any] = {
                "name": col,
                "type": ftype,
                "required": bool(f.get("required", True)),
                "index": bool(f.get("index", len(fields) == 0)),
            }
            if "default" in f and f["default"] is not None:
                f_entry["default"] = f["default"]
            if ftype in {"int", "float"} and "min" in f:
                try:
                    f_entry["min"] = float(f["min"]) if ftype == "float" else int(f["min"])
                except (TypeError, ValueError):
                    pass
            fields.append(f_entry)

        if not fields:
            fields.append({"name": "title", "type": "str", "required": True, "index": True})

        ent_obj: dict[str, Any] = {
            "name": name,
            "table": table,
            "fields": fields,
            "foreign_keys": item.get("foreign_keys") if isinstance(item.get("foreign_keys"), list) else [],
            "seed": item.get("seed") if isinstance(item.get("seed"), list) else [],
        }
        if view_mode:
            ent_obj["view_mode"] = view_mode
        clean_entities.append(ent_obj)

    if len(clean_entities) < 2:
        return None

    valid_tables = {e["table"] for e in clean_entities}
    for ent in clean_entities:
        clean_fks: list[dict[str, Any]] = []
        seen_fk_cols: set[str] = set()
        for fk in ent["foreign_keys"][:3]:
            if not isinstance(fk, dict):
                continue
            ref = _to_snake(str(fk.get("references") or ""))
            col = _to_snake(str(fk.get("column") or f"{ref.rstrip('s')}_id"))
            if ref in valid_tables and ref != ent["table"] and col and col not in seen_fk_cols:
                seen_fk_cols.add(col)
                clean_fks.append({
                    "column": col,
                    "references": ref,
                    "on_delete": "CASCADE",
                    "required": bool(fk.get("required", True)),
                })
        ent["foreign_keys"] = clean_fks

    ordered = _topological_sort_entities(clean_entities)
    # Normalize seed records against final columns & parent IDs
    for ent in ordered:
        clean_seed: list[dict[str, Any]] = []
        for row in (ent.get("seed") or [])[:4]:
            if not isinstance(row, dict):
                continue
            normalized_row: dict[str, Any] = {}
            for f in ent["fields"]:
                val = row.get(f["name"])
                if val is None:
                    val = f.get("default", 1 if f["type"] == "int" else 10.0 if f["type"] == "float" else False if f["type"] == "bool" else f"Sample {ent['name']}")
                if f["type"] == "int":
                    try:
                        val = int(val)
                    except (TypeError, ValueError):
                        val = 1
                elif f["type"] == "float":
                    try:
                        val = float(val)
                    except (TypeError, ValueError):
                        val = 10.0
                elif f["type"] == "bool":
                    val = bool(val)
                else:
                    val = str(val)[:180]
                normalized_row[f["name"]] = val
            for fk in ent["foreign_keys"]:
                fk_val = row.get(fk["column"], 1)
                try:
                    normalized_row[fk["column"]] = max(1, int(fk_val))
                except (TypeError, ValueError):
                    normalized_row[fk["column"]] = 1
            clean_seed.append(normalized_row)
        if not clean_seed:
            fallback_row = {
                f["name"]: (
                    f.get("default")
                    if f.get("default") is not None
                    else (1 if f["type"] == "int" else 10.0 if f["type"] == "float" else False if f["type"] == "bool" else f"Sample {ent['name']}")
                )
                for f in ent["fields"]
            }
            for fk in ent["foreign_keys"]:
                fallback_row[fk["column"]] = 1
            clean_seed.append(fallback_row)
        ent["seed"] = clean_seed

    return {
        "domain": str(raw_schema.get("domain") or "Domain Relational Application")[:80],
        "entities": ordered,
    }


def discover_relational_schema(
    objective: str,
    project_name: str,
    *,
    model_used: str,
    ollama_caller: Callable[..., str] | None = None,
) -> dict[str, Any]:
    """Phase 1: Discover domain entities, relationships, view modes, and ownership.

    LLM-first: whenever ollama_caller is provided, ALWAYS let the coding model design the
    EXACT entities, foreign keys, and preferred view modes requested in the user's brief
    (e.g., all 9 modules of ForgeMind), falling back to built-in blueprints only if offline
    or if the LLM output fails strict relational validation.
    """
    schema = _builtin_relational_blueprint(objective)

    if ollama_caller is not None:
        prompt = (
            f'You are a Principal Database Architect designing a relational SQLite + SQLAlchemy 2.0 schema for "{project_name}".\n'
            f'PROJECT BRIEF:\n"""\n{objective[:2800]}\n"""\n\n'
            "CRITICAL DOMAIN-PURITY REQUIREMENTS:\n"
            "- Design ONLY entities that directly belong to THIS specific project brief and industry (typically 3 to 6 focused entities, or up to 9 ONLY when the brief explicitly names that many distinct modules).\n"
            "- NEVER invent unrelated generic SaaS/project-management tables (e.g., product_ideas, research_documents, feature_requests, product_roadmaps, sprints) unless the brief explicitly asks for a product-management platform!\n"
            "- Every entity, field, and seed row must match the exact domain of the brief (e.g., for a portfolio: projects, skill_categories, experiences, contact_messages; for healthcare: departments, patients, medications, prescriptions, appointments).\n"
            "- For each entity, also set `view_mode` to the best UI pattern for that entity: "
            '`"timeline"` (for experiences/schedules/appointments/milestones), `"kanban"` (for workflows/prescriptions/orders/pipelines), '
            '`"cards"` (for showcase projects/skills/catalog items/profiles), or `"table"` (for ledgers/messages/patients/logs).\n'
            "Return ONLY valid JSON matching this exact structure:\n"
            "{\n"
            '  "domain": "Short domain name",\n'
            '  "entities": [\n'
            "    {\n"
            '      "name": "PascalCaseEntity",\n'
            '      "table": "snake_case_plural",\n'
            '      "view_mode": "cards|kanban|timeline|table",\n'
            '      "fields": [\n'
            '        {"name": "field_name", "type": "str|text|int|float|bool", "required": true, "index": true}\n'
            "      ],\n"
            '      "foreign_keys": [\n'
            '        {"column": "parent_id", "references": "parent_table", "on_delete": "CASCADE", "required": true}\n'
            "      ],\n"
            '      "seed": [{"field_name": "Realistic value", "parent_id": 1}]\n'
            "    }\n"
            "  ]\n"
            "}\n"
            "Rules: Parent entities first; real 1:N foreign keys; 2-3 realistic seed rows per entity; no generic 'resources' table."
        )
        try:
            raw = ollama_caller(
                model=model_used,
                prompt=prompt,
                json_mode=True,
                max_tokens=4096,
                temperature=0.2,
            )
            parsed = json.loads(_strip_fences(raw))
            validated = _validate_and_normalize_schema(parsed) if isinstance(parsed, dict) else None
            if validated is not None:
                # Hard anti-contamination guard: reject hallucinated generic SaaS PM tables when brief is for another domain
                obj_low = objective.lower()
                pm_requested = any(k in obj_low for k in ("product idea", "feature request", "product roadmap", "sprint", "forgemind", "agile"))
                pm_tables = {"product_ideas", "research_documents", "feature_requests", "product_roadmaps", "sprints"}
                gen_tables = {e["table"] for e in validated.get("entities") or []}
                if pm_requested or len(gen_tables & pm_tables) < 2:
                    schema = validated
        except Exception:  # noqa: BLE001, S110
            pass

    entities = _topological_sort_entities(schema["entities"])
    relationships: list[dict[str, str]] = []
    by_table = {e["table"]: e["name"] for e in entities}
    for ent in entities:
        for fk in ent.get("foreign_keys", []):
            parent_table = fk["references"]
            relationships.append({
                "parent": by_table.get(parent_table, _to_pascal(parent_table)),
                "parent_table": parent_table,
                "child": ent["name"],
                "child_table": ent["table"],
                "foreign_key": fk["column"],
                "cardinality": "1:N",
                "on_delete": fk.get("on_delete", "CASCADE"),
            })

    custom_pages = schema.get("custom_pages")
    if isinstance(custom_pages, list) and len(custom_pages) >= 2:
        pages = []
        seen_slugs: set[str] = set()
        for cp in custom_pages[:5]:
            if not isinstance(cp, dict):
                continue
            slug = re.sub(r"[^a-z0-9-]", "-", str(cp.get("slug") or "").lower()).strip("-")
            title = str(cp.get("title") or "").strip()[:48]
            if slug and title and slug not in seen_slugs:
                seen_slugs.add(slug)
                pages.append({
                    "slug": slug,
                    "title": title,
                    "entity": entities[-1]["table"],
                    "file": f"frontend/pages/{slug}.html",
                    "purpose": str(cp.get("purpose") or f"{title} view")[:200],
                })
    else:
        pages = [
            {"slug": "dashboard", "title": "Dashboard", "entity": None, "file": "frontend/pages/dashboard.html", "purpose": f"Live overview and metrics across all {schema['domain']} entities"},
        ]
        for ent in entities:
            slug = ent["table"].replace("_", "-")
            title = ent["table"].replace("_", " ").title()
            pages.append({
                "slug": slug,
                "title": title,
                "entity": ent["table"],
                "file": f"frontend/pages/{slug}.html",
                "purpose": f"Manage {title} ({ent['name']}) records and linked relationships",
            })

    endpoints: list[dict[str, str]] = [
        {"method": "GET", "path": "/health", "purpose": "Server health check"},
        {"method": "GET", "path": "/api/stats", "purpose": "Aggregate relational counts across all entities"},
    ]
    for ent in entities:
        t = ent["table"]
        endpoints.extend([
            {"method": "GET", "path": f"/api/{t}", "purpose": f"List {t} (supports search & FK filters)"},
            {"method": "POST", "path": f"/api/{t}", "purpose": f"Create a new {ent['name']}"},
            {"method": "PUT", "path": f"/api/{t}/{{item_id}}", "purpose": f"Update {ent['name']} by ID"},
            {"method": "DELETE", "path": f"/api/{t}/{{item_id}}", "purpose": f"Delete {ent['name']} (with CASCADE)"},
        ])

    return {
        "domain": schema["domain"],
        "database_strategy": "relational_sqlalchemy_sqlite",
        "entities": entities,
        "relationships": relationships,
        "entity_count": len(entities),
        "relationship_count": len(relationships),
        "pages": pages,
        "endpoints": endpoints,
        "primary_resource": entities[-1]["table"],
        "model_used": model_used,
    }


def generate_database_blueprint_md(schema: dict[str, Any], project_name: str, objective: str) -> str:
    """Phase 1 deliverable: DATABASE_BLUEPRINT.md."""
    lines = [
        f"# Database Blueprint — {project_name}",
        "",
        f"- **Objective:** {objective}",
        f"- **Domain:** {schema['domain']}",
        f"- **Database Strategy:** `{schema['database_strategy']}` (SQLAlchemy 2.0 ORM + SQLite `PRAGMA foreign_keys = ON`)",
        f"- **Entities:** {schema['entity_count']}",
        f"- **Relationships:** {schema['relationship_count']}",
        "",
        "## Entities & Tables",
        "",
    ]
    for ent in schema["entities"]:
        lines.append(f"### `{ent['table']}` (`{ent['name']}`)")
        lines.append("| Column | Type | Constraints |")
        lines.append("| :--- | :--- | :--- |")
        lines.append("| `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` |")
        for f in ent["fields"]:
            c_parts = ["NOT NULL" if f.get("required", True) else "NULLABLE"]
            if f.get("index"):
                c_parts.append("INDEX")
            if "min" in f:
                c_parts.append(f"CHECK >= {f['min']}")
            lines.append(f"| `{f['name']}` | `{f['type'].upper()}` | {', '.join(c_parts)} |")
        for fk in ent.get("foreign_keys", []):
            req = "NOT NULL" if fk.get("required", True) else "NULLABLE"
            lines.append(f"| `{fk['column']}` | `INTEGER` | `{req}`, `INDEX`, `FOREIGN KEY -> {fk['references']}.id ON DELETE {fk.get('on_delete', 'CASCADE')}` |")
        lines.append("| `created_at` | `TEXT` | `NOT NULL` |")
        lines.append("")

    lines.append("## Relationships")
    lines.append("")
    if schema["relationships"]:
        for rel in schema["relationships"]:
            lines.append(
                f"- **{rel['parent']} -> {rel['child']} ({rel['cardinality']})** "
                f"via `{rel['child_table']}.{rel['foreign_key']} -> {rel['parent_table']}.id` "
                f"(`ON DELETE {rel['on_delete']}`)"
            )
    else:
        lines.append("- Independent domain entities.")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Phase 2: SQLAlchemy 2.0 ORM Models + Pydantic v2 Schemas + DB Session
# ---------------------------------------------------------------------------

def _sqla_type_expr(ftype: str) -> tuple[str, str]:
    if ftype == "text":
        return "str", "Text"
    if ftype == "int":
        return "int", "Integer"
    if ftype == "float":
        return "float", "Float"
    if ftype == "bool":
        return "bool", "Boolean"
    return "str", "String(200)"


def _py_type_name(ftype: str) -> str:
    return {"int": "int", "float": "float", "bool": "bool"}.get(ftype, "str")


def generate_sqlalchemy_models_py(schema: dict[str, Any], project_name: str) -> str:
    """Phase 2: Generate real SQLAlchemy 2.0 ORM models + Pydantic v2 CRUD schemas."""
    # Map parent_table -> list of (child_entity, fk_col)
    children_map: dict[str, list[tuple[dict[str, Any], str]]] = {}
    by_table = {e["table"]: e for e in schema["entities"]}
    for ent in schema["entities"]:
        for fk in ent.get("foreign_keys", []):
            children_map.setdefault(fk["references"], []).append((ent, fk["column"]))

    lines = [
        f'"""SQLAlchemy 2.0 relational ORM models & Pydantic v2 schemas for {project_name}."""',
        "from __future__ import annotations",
        "",
        "from datetime import UTC, datetime",
        "from typing import Optional",
        "",
        "from pydantic import BaseModel, ConfigDict, Field",
        "from sqlalchemy import Boolean, CheckConstraint, Float, ForeignKey, Integer, String, Text",
        "from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship",
        "",
        "",
        "def _utc_now() -> str:",
        '    return datetime.now(UTC).isoformat(timespec="seconds")',
        "",
        "",
        "class Base(DeclarativeBase):",
        "    pass",
        "",
    ]

    for ent in schema["entities"]:
        cls = ent["name"]
        table = ent["table"]
        checks: list[str] = []
        for f in ent["fields"]:
            if f["type"] in {"int", "float"} and "min" in f:
                fname = f["name"]
                fmin = f["min"]
                checks.append(f'CheckConstraint("{fname} >= {fmin}", name="ck_{table}_{fname}_min")')

        lines.append("")
        lines.append(f"class {cls}(Base):")
        lines.append(f'    __tablename__ = "{table}"')
        if checks:
            lines.append(f"    __table_args__ = ({', '.join(checks)},)")
        lines.append("    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)")

        for f in ent["fields"]:
            py_t, sqla_t = _sqla_type_expr(f["type"])
            req = f.get("required", True)
            opt_t = py_t if req else f"Optional[{py_t}]"
            idx_arg = ", index=True" if f.get("index") else ""
            default_val = f.get("default")
            default_arg = f", default={default_val!r}" if default_val is not None else ""
            fname = f["name"]
            lines.append(
                f"    {fname}: Mapped[{opt_t}] = mapped_column({sqla_t}, nullable={not req}{idx_arg}{default_arg})"
            )

        for fk in ent.get("foreign_keys", []):
            req = fk.get("required", True)
            opt_t = "int" if req else "Optional[int]"
            on_del = fk.get("on_delete", "CASCADE")
            fk_col = fk["column"]
            fk_ref = fk["references"]
            lines.append(
                f"    {fk_col}: Mapped[{opt_t}] = mapped_column("
                f'Integer, ForeignKey("{fk_ref}.id", ondelete="{on_del}"), '
                f"nullable={not req}, index=True)"
            )

        lines.append("    created_at: Mapped[str] = mapped_column(String(40), nullable=False, default=_utc_now)")

        # Relationships: parent links
        for fk in ent.get("foreign_keys", []):
            fk_col = fk["column"]
            fk_ref = fk["references"]
            parent_ent = by_table[fk_ref]
            p_name = parent_ent["name"]
            rel_name = fk_col.removesuffix("_id")
            if rel_name == fk_col:
                rel_name = f"{fk_ref}_parent"
            back_prop = f"{table}_via_{fk_col}" if sum(1 for c, _ in children_map.get(fk_ref, []) if c["table"] == table) > 1 else table
            lines.append(
                f'    {rel_name}: Mapped[Optional["{p_name}"]] = relationship('
                f'"{p_name}", back_populates="{back_prop}", foreign_keys=[{fk_col}])'
            )

        # Relationships: child collections with cascade delete-orphan
        for child_ent, fk_col in children_map.get(table, []):
            back_rel = fk_col.removesuffix("_id")
            if back_rel == fk_col:
                back_rel = f"{table}_parent"
            c_table = child_ent["table"]
            c_name = child_ent["name"]
            prop_name = f"{c_table}_via_{fk_col}" if sum(1 for c, _ in children_map.get(table, []) if c["table"] == c_table) > 1 else c_table
            lines.append(
                f'    {prop_name}: Mapped[list["{c_name}"]] = relationship('
                f'"{c_name}", back_populates="{back_rel}", '
                'cascade="all, delete-orphan", passive_deletes=True)'
            )

    # Pydantic v2 Create / Update / Read schemas
    for ent in schema["entities"]:
        cls = ent["name"]
        lines.append("")
        lines.append(f"class {cls}Create(BaseModel):")
        for f in ent["fields"]:
            py_t = _py_type_name(f["type"])
            req = f.get("required", True)
            if f["type"] in {"int", "float"} and "min" in f:
                if req and "default" not in f:
                    lines.append(f"    {f['name']}: {py_t} = Field(..., ge={f['min']})")
                elif req:
                    lines.append(f"    {f['name']}: {py_t} = Field(default={f['default']!r}, ge={f['min']})")
                else:
                    lines.append(f"    {f['name']}: Optional[{py_t}] = Field(default={f.get('default')!r}, ge={f['min']})")
            elif f["type"] == "str" and req:
                if "default" in f:
                    lines.append(f"    {f['name']}: str = Field(default={f['default']!r}, min_length=1, max_length=200)")
                else:
                    lines.append(f"    {f['name']}: str = Field(..., min_length=1, max_length=200)")
            elif req and "default" not in f:
                lines.append(f"    {f['name']}: {py_t}")
            elif req:
                lines.append(f"    {f['name']}: {py_t} = {f['default']!r}")
            else:
                lines.append(f"    {f['name']}: Optional[{py_t}] = {f.get('default')!r}")
        for fk in ent.get("foreign_keys", []):
            if fk.get("required", True):
                lines.append(f"    {fk['column']}: int = Field(..., ge=1)")
            else:
                lines.append(f"    {fk['column']}: Optional[int] = Field(default=None, ge=1)")

        lines.append("")
        lines.append(f"class {cls}Update(BaseModel):")
        for f in ent["fields"]:
            py_t = _py_type_name(f["type"])
            if f["type"] in {"int", "float"} and "min" in f:
                lines.append(f"    {f['name']}: Optional[{py_t}] = Field(default=None, ge={f['min']})")
            elif f["type"] == "str":
                lines.append(f"    {f['name']}: Optional[str] = Field(default=None, min_length=1, max_length=200)")
            else:
                lines.append(f"    {f['name']}: Optional[{py_t}] = None")
        for fk in ent.get("foreign_keys", []):
            lines.append(f"    {fk['column']}: Optional[int] = Field(default=None, ge=1)")

        lines.append("")
        lines.append(f"class {cls}Read(BaseModel):")
        lines.append("    model_config = ConfigDict(from_attributes=True)")
        lines.append("    id: int")
        for f in ent["fields"]:
            py_t = _py_type_name(f["type"])
            opt_t = py_t if f.get("required", True) else f"Optional[{py_t}]"
            lines.append(f"    {f['name']}: {opt_t}")
        for fk in ent.get("foreign_keys", []):
            opt_t = "int" if fk.get("required", True) else "Optional[int]"
            lines.append(f"    {fk['column']}: {opt_t}")
        lines.append("    created_at: str")

    lines.append("")
    return "\n".join(lines)


def generate_sqlalchemy_database_py(schema: dict[str, Any], project_name: str) -> str:
    """Phase 2: SQLAlchemy 2.0 SQLite engine with PRAGMA foreign_keys=ON and relational seeding."""
    import pprint

    seed_blocks: list[str] = []
    model_imports = ", ".join(e["name"] for e in schema["entities"])
    for ent in schema["entities"]:
        cls = ent["name"]
        rows_repr = pprint.pformat(ent.get("seed") or [], indent=4, width=100)
        seed_blocks.append(
            f"        if session.query({cls}).count() == 0:\n"
            f"            for row in {rows_repr}:\n"
            f"                session.add({cls}(**row))\n"
            f"            session.flush()"
        )
    seeding_code = "\n".join(seed_blocks) if seed_blocks else "        pass"

    return f'''"""SQLAlchemy 2.0 SQLite database engine & session lifecycle for {project_name}."""
from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from backend.models import Base, {model_imports}

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "app.db"


def _resolve_db_path() -> Path:
    raw = os.environ.get("APP_DATABASE_PATH")
    db_path = Path(raw) if raw else DEFAULT_DB_PATH
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return db_path


def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def build_engine(db_path: Path | None = None) -> Engine:
    target = db_path or _resolve_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    eng = create_engine(
        f"sqlite:///{{target}}",
        connect_args={{"check_same_thread": False}},
        future=True,
    )
    event.listen(eng, "connect", _enable_sqlite_foreign_keys)
    return eng


engine: Engine = build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def reconfigure_database(db_path: str | Path) -> None:
    """Rebind engine & session factory (used by automated tests)."""
    global engine, SessionLocal
    engine.dispose()
    engine = build_engine(Path(db_path))
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    init_db()


def dispose_database() -> None:
    engine.dispose()


def _seed_all() -> None:
    if os.environ.get("APP_DISABLE_SEED") == "1":
        return
    with SessionLocal() as session:
{seeding_code}
        session.commit()


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    try:
        _seed_all()
    except OperationalError:
        # Self-heal if an older/stale SQLite file has incompatible columns
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        _seed_all()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
'''


# ---------------------------------------------------------------------------
# Phase 3: Domain-Aware Multi-Entity FastAPI CRUD Server
# ---------------------------------------------------------------------------

def generate_relational_server_py(schema: dict[str, Any], project_name: str) -> str:
    """Phase 3: FastAPI server exposing full CRUD for every relational entity."""
    model_names: list[str] = []
    for ent in schema["entities"]:
        c = ent["name"]
        model_names.extend([c, f"{c}Create", f"{c}Read", f"{c}Update"])
    imports_str = ", ".join(model_names)

    stats_lines = [
        f'        "{ent["table"]}": db.query({ent["name"]}).count(),'
        for ent in schema["entities"]
    ]
    total_expr = " + ".join(f'counts["{ent["table"]}"]' for ent in schema["entities"])

    # Compute real SQLAlchemy domain metrics (sums, averages, status/stage completion %)
    metric_lines: list[str] = []
    for ent in schema["entities"]:
        cls = ent["name"]
        tbl = ent["table"]
        num_fields = [f["name"] for f in ent["fields"] if f["type"] in {"int", "float"}]
        stage_field = next((f["name"] for f in ent["fields"] if f["name"] in {"status", "stage"}), None)
        if num_fields:
            for nf in num_fields[:3]:
                metric_lines.append(
                    f'    sums.setdefault("{tbl}", {{}})["{nf}"] = round(float(db.query(func.coalesce(func.sum({cls}.{nf}), 0)).scalar() or 0), 2)'
                )
                metric_lines.append(
                    f'    averages.setdefault("{tbl}", {{}})["{nf}"] = round(float(db.query(func.coalesce(func.avg({cls}.{nf}), 0)).scalar() or 0), 2)'
                )
        if stage_field:
            metric_lines.append(
                f'    rows_{tbl} = [str(r[0] or "Unspecified") for r in db.query({cls}.{stage_field}).all()]'
            )
            metric_lines.append(
                f'    stage_counts_{tbl}: dict[str, int] = {{}}'
            )
            metric_lines.append(
                f'    for _st in rows_{tbl}: stage_counts_{tbl}[_st] = stage_counts_{tbl}.get(_st, 0) + 1'
            )
            metric_lines.append(
                f'    done_{tbl} = sum(1 for _st in rows_{tbl} if _st.lower() in _TERMINAL_STAGES)'
            )
            metric_lines.append(
                f'    status_breakdown["{tbl}"] = {{"stages": stage_counts_{tbl}, "completion_pct": round((done_{tbl} / len(rows_{tbl})) * 100, 1) if rows_{tbl} else 0.0}}'
            )
    metrics_code = "\n".join(metric_lines) if metric_lines else "    pass"

    route_blocks: list[str] = []
    for ent in schema["entities"]:
        cls = ent["name"]
        table = ent["table"]
        fks = ent.get("foreign_keys", [])
        str_fields = [f["name"] for f in ent["fields"] if f["type"] in {"str", "text"}]

        fk_params = "".join(f", {fk['column']}: int | None = None" for fk in fks)
        fk_filters = "\n".join(
            f"    if {fk['column']} is not None:\n        query = query.filter({cls}.{fk['column']} == {fk['column']})"
            for fk in fks
        )
        search_filter = ""
        if str_fields:
            conds = " | ".join(f"{cls}.{sf}.ilike(f'%{{q}}%')" for sf in str_fields[:3])
            search_filter = f"    if q:\n        query = query.filter({conds})"

        # Explicit parent FK existence check on create/update for clean 400 error
        fk_checks_create = "\n".join(
            f"    if payload.{fk['column']} is not None and db.get({next(e['name'] for e in schema['entities'] if e['table'] == fk['references'])}, payload.{fk['column']}) is None:\n"
            f'        raise HTTPException(status_code=400, detail="Referenced {fk["references"]} id not found")'
            for fk in fks
        )
        fk_checks_update = "\n".join(
            f"    if '{fk['column']}' in updates and updates['{fk['column']}'] is not None and db.get({next(e['name'] for e in schema['entities'] if e['table'] == fk['references'])}, updates['{fk['column']}']) is None:\n"
            f'        raise HTTPException(status_code=400, detail="Referenced {fk["references"]} id not found")'
            for fk in fks
        )

        route_blocks.append(f'''
@app.get("/api/{table}", response_model=list[{cls}Read])
def list_{table}(q: str | None = None{fk_params}, db: Session = Depends(get_db)):
    query = db.query({cls})
{fk_filters}
{search_filter}
    return query.order_by({cls}.id.desc()).all()


@app.get("/api/{table}/{{item_id}}", response_model={cls}Read)
def get_{table}(item_id: int, db: Session = Depends(get_db)):
    obj = db.get({cls}, item_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="{cls} not found")
    return obj


@app.post("/api/{table}", response_model={cls}Read, status_code=201)
def create_{table}(payload: {cls}Create, db: Session = Depends(get_db)):
{fk_checks_create}
    obj = {cls}(**payload.model_dump())
    db.add(obj)
    try:
        db.commit()
        db.refresh(obj)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Relational integrity error: {{exc.orig}}") from exc
    return obj


@app.put("/api/{table}/{{item_id}}", response_model={cls}Read)
def update_{table}(item_id: int, payload: {cls}Update, db: Session = Depends(get_db)):
    obj = db.get({cls}, item_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="{cls} not found")
    updates = payload.model_dump(exclude_none=True)
{fk_checks_update}
    for key, val in updates.items():
        setattr(obj, key, val)
    try:
        db.commit()
        db.refresh(obj)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Relational integrity error: {{exc.orig}}") from exc
    return obj


@app.delete("/api/{table}/{{item_id}}")
def delete_{table}(item_id: int, db: Session = Depends(get_db)) -> dict[str, object]:
    obj = db.get({cls}, item_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="{cls} not found")
    db.delete(obj)
    db.commit()
    return {{"deleted": item_id, "entity": "{table}"}}
''')

    routes_code = "\n".join(route_blocks)
    first_page = schema["pages"][0]["slug"]

    return f'''"""FastAPI Relational Backend Server for {project_name} (SQLAlchemy 2.0 + SQLite)."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import get_db, init_db
from backend.models import {imports_str}

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"

init_db()

app = FastAPI(title="{project_name}", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, object]:
    return {{
        "status": "ok",
        "service": "{project_name}",
        "database_strategy": "{schema['database_strategy']}",
        "entity_count": {schema['entity_count']},
        "relationship_count": {schema['relationship_count']},
    }}


_TERMINAL_STAGES = {{
    "completed", "complete", "done", "shipped", "released", "delivered",
    "discharge", "discharged", "graded", "committed", "closed won",
    "converted", "ready", "sworn", "allied",
}}


@app.get("/api/stats")
def get_stats(db: Session = Depends(get_db)) -> dict[str, object]:
    counts = {{
{chr(10).join(stats_lines)}
    }}
    sums: dict[str, dict[str, float]] = {{}}
    averages: dict[str, dict[str, float]] = {{}}
    status_breakdown: dict[str, dict[str, object]] = {{}}
{metrics_code}
    return {{
        "counts": counts,
        "sums": sums,
        "averages": averages,
        "status_breakdown": status_breakdown,
        "total_records": {total_expr},
        "entity_count": {schema['entity_count']},
        "relationship_count": {schema['relationship_count']},
    }}
{routes_code}

@app.get("/")
def root_redirect():
    entry = FRONTEND_DIR / "pages" / "{first_page}.html"
    if entry.is_file():
        return RedirectResponse(url="/pages/{first_page}.html")
    index_file = FRONTEND_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(str(index_file))
    return {{"status": "ok", "service": "{project_name}"}}


if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT") or os.environ.get("APP_PORT") or "8080")
    uvicorn.run(app, host="127.0.0.1", port=port)
'''


# ---------------------------------------------------------------------------
# Phase 4: Multi-Entity Frontend API Client & Entity-Matched UI Pages
# ---------------------------------------------------------------------------

def generate_relational_api_js(schema: dict[str, Any]) -> str:
    """Phase 4: frontend/api.js exposing CRUD clients for every relational entity."""
    entity_blocks: list[str] = []
    for ent in schema["entities"]:
        t = ent["table"]
        entity_blocks.append(f"""  {t}: {{
    list: (params = {{}}) => {{
      const qs = new URLSearchParams();
      Object.entries(params || {{}}).forEach(([k, v]) => {{
        if (v !== undefined && v !== null && v !== "" && v !== "All") qs.set(k, String(v));
      }});
      const suffix = qs.toString() ? `?${{qs.toString()}}` : "";
      return apiRequest(`/api/{t}${{suffix}}`);
    }},
    get: (id) => apiRequest(`/api/{t}/${{id}}`),
    create: (payload) => apiRequest("/api/{t}", {{ method: "POST", body: JSON.stringify(payload) }}),
    update: (id, payload) => apiRequest(`/api/{t}/${{id}}`, {{ method: "PUT", body: JSON.stringify(payload) }}),
    remove: (id) => apiRequest(`/api/{t}/${{id}}`, {{ method: "DELETE" }}),
  }},""")

    primary = schema["primary_resource"]
    return f'''/**
 * Relational Multi-Entity Backend API Client ({schema["domain"]}).
 * Connects directly to the FastAPI + SQLAlchemy SQLite backend on the active origin.
 */
const API_BASE = window.__OMNIS_APP_API_BASE__ || "";

async function apiRequest(path, options = {{}}) {{
  const res = await fetch(`${{API_BASE}}${{path}}`, {{
    headers: {{ "Content-Type": "application/json", ...(options.headers || {{}}) }},
    ...options,
  }});
  if (!res.ok) {{
    const text = await res.text();
    throw new Error(text || `API error ${{res.status}}`);
  }}
  return res.json();
}}

window.AppApi = {{
  entities: {json.dumps([e["table"] for e in schema["entities"]])},
  health: () => apiRequest("/health"),
  stats: () => apiRequest("/api/stats"),
{chr(10).join(entity_blocks)}
  // Convenience aliases pointing to primary entity ({primary})
  list: (params) => window.AppApi.{primary}.list(params),
  create: (payload) => window.AppApi.{primary}.create(payload),
  update: (id, payload) => window.AppApi.{primary}.update(id, payload),
  remove: (id) => window.AppApi.{primary}.remove(id),
}};
'''


def generate_relational_page_html(
    schema: dict[str, Any],
    project_name: str,
    objective: str,
    page: dict[str, Any],
) -> str:
    """Phase 4: Deterministic fallback HTML page matched to relational entities & foreign keys."""
    entity_table = page.get("entity")
    model_used = schema["model_used"]

    if not entity_table:
        # Relational Dashboard Page
        cards_html = "\n        ".join(
            f'<div class="card"><small>{e["table"].replace("_", " ").title()}</small>'
            f'<strong id="cnt-{e["table"]}" style="display:block;font-size:28px;margin:6px 0;">—</strong>'
            f'<a href="/pages/{e["table"].replace("_", "-")}.html">Manage {e["table"].replace("_", " ").title()} →</a></div>'
            for e in schema["entities"]
        )
        rel_items = "\n        ".join(
            f"<li><strong>{r['parent']} → {r['child']}</strong> ({r['cardinality']}, <code>{r['child_table']}.{r['foreign_key']}</code>, ON DELETE {r['on_delete']})</li>"
            for r in schema["relationships"]
        ) or "<li>Standalone entities</li>"
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{project_name} · Dashboard</title>
  <link rel="stylesheet" href="/styles.css" />
</head>
<body>
  <header>
    <nav>
      <strong>{project_name}</strong>
      <ul>
        {"".join(f'<li><a href="/pages/{p["slug"]}.html" class="{"active" if p["slug"] == page["slug"] else ""}">{p["title"]}</a></li>' for p in schema["pages"])}
      </ul>
      <span class="badge">SQLAlchemy Relational · {model_used}</span>
    </nav>
  </header>
  <main>
    <section>
      <h1>{project_name} · Relational Dashboard</h1>
      <p>{objective}</p>
      <div class="grid">
        {cards_html}
      </div>
    </section>
    <section>
      <h2>Active Relational Schema ({schema["entity_count"]} Entities · {schema["relationship_count"]} Relationships)</h2>
      <ul style="padding-left:20px;display:grid;gap:8px;">
        {rel_items}
      </ul>
    </section>
  </main>
  <script src="/api.js"></script>
  <script>
    async function loadDashboard() {{
      const stats = await window.AppApi.stats();
      Object.entries(stats.counts || {{}}).forEach(([table, count]) => {{
        const el = document.getElementById(`cnt-${{table}}`);
        if (el) el.textContent = String(count);
      }});
    }}
    loadDashboard();
  </script>
</body>
</html>
"""

    ent = next(e for e in schema["entities"] if e["table"] == entity_table)
    fields = ent["fields"]
    fks = ent.get("foreign_keys", [])

    # Build form inputs + parent <select> dropdowns for FKs
    input_html: list[str] = []
    for f in fields:
        inp_type = "number" if f["type"] in {"int", "float"} else "checkbox" if f["type"] == "bool" else "text"
        step = ' step="0.01"' if f["type"] == "float" else ""
        req = " required" if f.get("required", True) and f["type"] != "bool" else ""
        label = f["name"].replace("_", " ").title()
        if inp_type == "checkbox":
            input_html.append(f'<label style="display:flex;align-items:center;gap:6px;"><input id="f-{f["name"]}" type="checkbox" /> {label}</label>')
        else:
            input_html.append(f'<input id="f-{f["name"]}" type="{inp_type}"{step} placeholder="{label}"{req} />')

    for fk in fks:
        fk_label = fk["references"].replace("_", " ").title()
        req = " required" if fk.get("required", True) else ""
        input_html.append(f'<select id="f-{fk["column"]}"{req}><option value="">Select {fk_label}...</option></select>')

    # Columns for live table
    col_headers = "".join(f"<th>{f['name'].replace('_', ' ').title()}</th>" for f in fields)
    fk_headers = "".join(f"<th>{fk['column'].replace('_', ' ').title()}</th>" for fk in fks)

    # JS payload builder
    payload_lines: list[str] = []
    for f in fields:
        fid = f"f-{f['name']}"
        if f["type"] == "int":
            payload_lines.append(f"      {f['name']}: parseInt(document.getElementById('{fid}').value, 10) || 0,")
        elif f["type"] == "float":
            payload_lines.append(f"      {f['name']}: parseFloat(document.getElementById('{fid}').value) || 0,")
        elif f["type"] == "bool":
            payload_lines.append(f"      {f['name']}: Boolean(document.getElementById('{fid}').checked),")
        else:
            payload_lines.append(f"      {f['name']}: document.getElementById('{fid}').value.trim(),")
    for fk in fks:
        fid = f"f-{fk['column']}"
        if fk.get("required", True):
            payload_lines.append(f"      {fk['column']}: parseInt(document.getElementById('{fid}').value, 10),")
        else:
            payload_lines.append(f"      {fk['column']}: document.getElementById('{fid}').value ? parseInt(document.getElementById('{fid}').value, 10) : null,")

    # JS parent dropdown loader
    fk_loaders: list[str] = []
    for fk in fks:
        ref = fk["references"]
        parent_ent = next(e for e in schema["entities"] if e["table"] == ref)
        label_col = parent_ent["fields"][0]["name"]
        fk_loaders.append(f"""      {{
        const parents = await window.AppApi.{ref}.list();
        const sel = document.getElementById("f-{fk['column']}");
        if (sel) {{
          sel.innerHTML = '<option value="">Select {ref.replace("_", " ").title()}...</option>' +
            parents.map(p => `<option value="${{p.id}}">#${{p.id}} · ${{p.{label_col}}}</option>`).join("");
        }}
      }}""")

    row_cells = "".join(f"<td>${{row.{f['name']} ?? ''}}</td>" for f in fields)
    fk_cells = "".join(f"<td>#${{row.{fk['column']} ?? '—'}}</td>" for fk in fks)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{project_name} · {page["title"]}</title>
  <link rel="stylesheet" href="/styles.css" />
</head>
<body>
  <header>
    <nav>
      <strong>{project_name}</strong>
      <ul>
        {"".join(f'<li><a href="/pages/{p["slug"]}.html" class="{"active" if p["slug"] == page["slug"] else ""}">{p["title"]}</a></li>' for p in schema["pages"])}
      </ul>
      <span class="badge">SQLAlchemy Relational · {model_used}</span>
    </nav>
  </header>
  <main>
    <section>
      <h1>{page["title"]}</h1>
      <p>{page["purpose"]}</p>
      <form id="entity-form">
        {" ".join(input_html)}
        <button type="submit">Add {ent["name"]}</button>
      </form>
      <p id="status-msg" role="status"></p>
    </section>
    <section>
      <h2>All {page["title"]} (Live SQLite)</h2>
      <table>
        <thead>
          <tr><th>ID</th>{col_headers}{fk_headers}<th>Action</th></tr>
        </thead>
        <tbody id="entity-rows"></tbody>
      </table>
    </section>
  </main>
  <script src="/api.js"></script>
  <script>
    async function loadForeignKeys() {{
{chr(10).join(fk_loaders) if fk_loaders else "      // No parent foreign keys"}
    }}
    async function refreshRows() {{
      const rows = await window.AppApi.{entity_table}.list();
      const tbody = document.getElementById("entity-rows");
      tbody.innerHTML = rows.map(row => `
        <tr>
          <td>#${{row.id}}</td>{row_cells}{fk_cells}
          <td><button class="secondary" onclick="deleteItem(${{row.id}})">Delete</button></td>
        </tr>
      `).join("") || '<tr><td colspan="12">No records yet.</td></tr>';
    }}
    window.deleteItem = async (id) => {{
      await window.AppApi.{entity_table}.remove(id);
      await refreshRows();
    }};
    document.getElementById("entity-form").addEventListener("submit", async (e) => {{
      e.preventDefault();
      const payload = {{
{chr(10).join(payload_lines)}
      }};
      try {{
        await window.AppApi.{entity_table}.create(payload);
        e.target.reset();
        document.getElementById("status-msg").textContent = "Saved to SQLAlchemy SQLite.";
        await refreshRows();
      }} catch (err) {{
        document.getElementById("status-msg").textContent = "Error: " + err.message;
      }}
    }});
    (async () => {{
      await loadForeignKeys();
      await refreshRows();
    }})();
  </script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Phase 5: Relational FastAPI TestClient Integration Tests (FK + CASCADE + CRUD)
# ---------------------------------------------------------------------------

def _sample_payload_expr(ent: dict[str, Any], parent_var_map: dict[str, str]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for f in ent["fields"]:
        if f["type"] == "int":
            payload[f["name"]] = int(f.get("min", 1)) + 1
        elif f["type"] == "float":
            payload[f["name"]] = float(f.get("min", 1.0)) + 25.0
        elif f["type"] == "bool":
            payload[f["name"]] = True
        else:
            payload[f["name"]] = f"Test {ent['name']} {f['name']}"
    for fk in ent.get("foreign_keys", []):
        payload[fk["column"]] = f"__VAR__:{parent_var_map[fk['references']]}"
    return payload


def _render_payload_literal(payload: dict[str, Any]) -> str:
    parts = []
    for k, v in payload.items():
        if isinstance(v, str) and v.startswith("__VAR__:"):
            parts.append(f'"{k}": {v.split(":", 1)[1]}')
        else:
            parts.append(f'"{k}": {v!r}')
    return "{" + ", ".join(parts) + "}"


def generate_relational_test_api_py(schema: dict[str, Any]) -> str:
    """Phase 5: Integration tests for CRUD, foreign keys, cascade deletion, and validation."""
    entities = schema["entities"]
    parent_var_map: dict[str, str] = {}
    create_lines: list[str] = []
    crud_check_lines: list[str] = []

    for ent in entities:
        t = ent["table"]
        var_name = f"{t}_id"
        payload = _sample_payload_expr(ent, parent_var_map)
        payload_lit = _render_payload_literal(payload)
        parent_var_map[t] = var_name

        # Pick first mutable non-FK field for PUT verification
        first_field = ent["fields"][0]
        upd_val = (
            99 if first_field["type"] == "int"
            else 199.5 if first_field["type"] == "float"
            else False if first_field["type"] == "bool"
            else f"Updated {ent['name']}"
        )

        create_lines.append(
            f'        res_{t} = self.client.post("/api/{t}", json={payload_lit})\n'
            f'        self.assertEqual(res_{t}.status_code, 201, res_{t}.text)\n'
            f'        {var_name} = res_{t}.json()["id"]\n'
            f'        self.assertGreaterEqual(len(self.client.get("/api/{t}").json()), 1)\n'
            f'        upd_{t} = self.client.put(f"/api/{t}/{{{var_name}}}", json={{"{first_field["name"]}": {upd_val!r}}})\n'
            f'        self.assertEqual(upd_{t}.status_code, 200)\n'
            f'        self.assertEqual(upd_{t}.json()["{first_field["name"]}"], {upd_val!r})'
        )

    # Validation test on first entity (empty payload -> 422)
    first_table = entities[0]["table"]
    # Cascade deletion test on first relationship (if any)
    cascade_test = ""
    if schema["relationships"]:
        rel = schema["relationships"][0]
        p_table = rel["parent_table"]
        c_table = rel["child_table"]
        fk_col = rel["foreign_key"]
        child_ent = next(e for e in entities if e["table"] == c_table)
        bad_fk_payload = _sample_payload_expr(child_ent, {k: "999999" for k in parent_var_map})
        bad_fk_lit = _render_payload_literal(bad_fk_payload)

        cascade_test = f'''
    def test_foreign_key_integrity_and_cascade_delete(self) -> None:
        # 1. Invalid foreign key must be rejected (400 or 422)
        bad_fk = self.client.post("/api/{c_table}", json={bad_fk_lit})
        self.assertIn(bad_fk.status_code, (400, 422))

        # 2. Create full relational chain, then delete parent and verify CASCADE
{chr(10).join(create_lines)}
        del_parent = self.client.delete(f"/api/{p_table}/{{{p_table}_id}}")
        self.assertEqual(del_parent.status_code, 200)
        remaining_children = self.client.get(f"/api/{c_table}?{fk_col}={{{p_table}_id}}").json()
        self.assertEqual(remaining_children, [])
'''

    return f'''"""Relational FastAPI TestClient integration tests (CRUD, FKs, CASCADE, validation)."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class TestRelationalFullStackApi(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._db_path = Path(self._tmp.name) / "test_relational.db"
        os.environ["APP_DATABASE_PATH"] = str(self._db_path)
        os.environ["APP_DISABLE_SEED"] = "1"
        from fastapi.testclient import TestClient
        import backend.database as db_mod
        import backend.server as srv

        db_mod.reconfigure_database(self._db_path)
        self.db_mod = db_mod
        self.client = TestClient(srv.app)

    def tearDown(self) -> None:
        self.db_mod.dispose_database()
        self._tmp.cleanup()

    def test_health_stats_validation_and_entity_crud(self) -> None:
        h = self.client.get("/health")
        self.assertEqual(h.status_code, 200)
        self.assertEqual(h.json()["database_strategy"], "relational_sqlalchemy_sqlite")
        self.assertEqual(h.json()["entity_count"], {schema["entity_count"]})

        # Validation error on empty payload
        bad = self.client.post("/api/{first_table}", json={{}})
        self.assertEqual(bad.status_code, 422)

        # CRUD across every relational entity
{chr(10).join(create_lines)}
{chr(10).join(crud_check_lines)}

        stats = self.client.get("/api/stats")
        self.assertEqual(stats.status_code, 200)
        self.assertGreaterEqual(stats.json()["total_records"], {schema["entity_count"]})
{cascade_test}

if __name__ == "__main__":
    unittest.main()
'''
