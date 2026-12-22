"""OMNIS V2 Cognitive Insight Engine — Phases 1–8 (Model-Agnostic).

Transforms OMNIS from an Evidence Reporter into a Project Intelligence Partner:
  Phase 1: RelevanceEngine        — Scores every item 0.0–1.0 and keeps only top 10–15 relevant items.
  Phase 2: ConflictEngine         — Detects Database, Backend, Frontend, Auth, Deployment,
                                    Requirement, Status, and Stale-Memory contradictions.
  Phase 3: InsightGraph           — Synthesizes cross-domain patterns strictly requiring >= 2 sources.
  Phase 4: ActionEngine           — Produces structured actions (Priority, Why, Evidence Used, Impact).
  Phase 5: ProjectIsolationLayer  — Tags project ownership & blocks cross-project contamination.
  Phase 6: Confidence Calibration V2 — Dynamic 6-factor score (never flat 95%).
  Phase 7: Insight Quality Rules  — Enforces patterns/conflicts/risks/actions over raw dumps.
  Phase 8: Executive Briefing Mode — Produces Current State, What Changed, Conflicts, Risks,
                                     Opportunities, Open/Untracked Decisions, Missing Info,
                                     Recommended Actions, and Calibrated Confidence.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.cognition.brain_router import BrainDomain, BrainRouteDecision


# ============================================================================
# DATA MODELS
# ============================================================================
@dataclass(frozen=True)
class EvidencePackage:
    source: str
    label: str
    confidence: float
    freshness: str  # "fresh" | "recent" | "stale" | "unavailable"
    evidence_count: int
    items: list[dict[str, Any]] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    missing_notes: list[str] = field(default_factory=list)
    verified: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "label": self.label,
            "confidence": round(self.confidence, 3),
            "freshness": self.freshness,
            "evidence_count": self.evidence_count,
            "counts": dict(self.counts),
            "missing_notes": list(self.missing_notes),
            "verified": self.verified,
        }


@dataclass(frozen=True)
class ScoredEvidenceItem:
    source: str
    source_label: str
    kind: str
    title: str
    subtitle: str
    detail: str
    status: str
    relevance_score: float
    project_owner: str
    project_confidence: float
    justification: str
    freshness: str = "fresh"

    def as_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "source_label": self.source_label,
            "kind": self.kind,
            "title": self.title,
            "subtitle": self.subtitle,
            "detail": self.detail,
            "status": self.status,
            "relevance_score": round(self.relevance_score, 3),
            "project_owner": self.project_owner,
            "project_confidence": round(self.project_confidence, 3),
            "justification": self.justification,
        }


@dataclass(frozen=True)
class ConflictRecord:
    category: str
    summary: str
    sources: tuple[str, ...]
    evidence_snippets: tuple[str, ...]
    confidence: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "summary": self.summary,
            "sources": list(self.sources),
            "evidence_snippets": list(self.evidence_snippets),
            "confidence": round(self.confidence, 3),
        }


@dataclass(frozen=True)
class CrossDomainInsight:
    topic: str
    summary: str
    sources: tuple[str, ...]
    evidence_count: int
    confidence: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "summary": self.summary,
            "sources": list(self.sources),
            "evidence_count": self.evidence_count,
            "confidence": round(self.confidence, 3),
        }


@dataclass(frozen=True)
class ActionRecommendation:
    priority: str  # "HIGH" | "MEDIUM" | "LOW"
    action: str
    why: str
    evidence_used: tuple[str, ...]
    expected_impact: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "priority": self.priority,
            "action": self.action,
            "why": self.why,
            "evidence_used": list(self.evidence_used),
            "expected_impact": self.expected_impact,
        }


@dataclass(frozen=True)
class InsightBundle:
    changes: list[str]
    inconsistencies: list[str]
    conflicts: list[ConflictRecord]
    cross_domain_insights: list[CrossDomainInsight]
    risks: list[str]
    opportunities: list[str]
    open_decisions: list[str]
    recommended_actions: list[str]
    structured_actions: list[ActionRecommendation]
    consistency_score: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "changes": list(self.changes),
            "inconsistencies": list(self.inconsistencies),
            "conflicts": [c.as_dict() for c in self.conflicts],
            "cross_domain_insights": [i.as_dict() for i in self.cross_domain_insights],
            "risks": list(self.risks),
            "opportunities": list(self.opportunities),
            "open_decisions": list(self.open_decisions),
            "recommended_actions": list(self.recommended_actions),
            "structured_actions": [a.as_dict() for a in self.structured_actions],
            "consistency_score": round(self.consistency_score, 3),
        }


@dataclass(frozen=True)
class UnifiedEvidenceContext:
    packages: tuple[EvidencePackage, ...]
    domains_used: tuple[str, ...]
    domain_labels: tuple[str, ...]
    total_raw_evidence_count: int
    total_evidence_count: int
    relevant_items: tuple[ScoredEvidenceItem, ...]
    excluded_contaminated_count: int
    active_project_name: str
    overall_freshness: str
    calibrated_confidence: float
    confidence_breakdown: dict[str, float]
    missing_notes: tuple[str, ...]
    insights: InsightBundle
    reasoning_mode: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "domains_used": list(self.domains_used),
            "domain_labels": list(self.domain_labels),
            "raw_evidence_count": self.total_raw_evidence_count,
            "evidence_count": self.total_evidence_count,
            "excluded_contaminated_count": self.excluded_contaminated_count,
            "active_project_name": self.active_project_name,
            "freshness": self.overall_freshness,
            "calibrated_confidence": round(self.calibrated_confidence, 3),
            "confidence_breakdown": dict(self.confidence_breakdown),
            "reasoning_mode": self.reasoning_mode,
            "missing_notes": list(self.missing_notes),
            "relevant_items": [i.as_dict() for i in self.relevant_items[:15]],
            "packages": [p.as_dict() for p in self.packages],
            "insights": self.insights.as_dict(),
        }


# ============================================================================
# HELPERS & UNIVERSAL ENGINEERING TAXONOMY
# ============================================================================
_STOPWORDS = frozenset({
    "the", "and", "for", "with", "from", "this", "that", "have", "will", "your",
    "about", "please", "what", "when", "where", "which", "would", "could", "should",
    "there", "their", "into", "over", "after", "only", "using", "based", "current",
    "active", "project", "evidence", "workspace", "memory", "google", "brain",
    "workflow", "studio", "tell", "show", "find", "check", "compare", "give",
    "make", "list", "does", "been", "being", "than", "then", "also", "more",
    "most", "some", "such", "each", "very", "just", "know", "need", "want",
})

_CONFLICT_TAXONOMY: dict[str, dict[str, tuple[str, ...]]] = {
    "Database Strategy": {
        "SQLite": ("sqlite", "sqlite3"),
        "PostgreSQL": ("postgresql", "postgres", "psycopg"),
        "MySQL": ("mysql", "mariadb"),
        "MongoDB": ("mongodb", "mongoose"),
        "Supabase": ("supabase",),
    },
    "Backend Framework": {
        "FastAPI": ("fastapi", "uvicorn"),
        "Django": ("django",),
        "Flask": ("flask",),
        "Express/Node": ("express", "expressjs", "nestjs"),
        "Spring Boot": ("spring boot", "springboot"),
    },
    "Frontend Framework": {
        "React": ("react", "reactjs", "vite"),
        "Vue": ("vue", "vuejs", "nuxt"),
        "Angular": ("angular",),
        "Svelte": ("svelte", "sveltekit"),
        "Next.js": ("next.js", "nextjs"),
    },
    "Authentication Strategy": {
        "JWT": ("jwt", "json web token"),
        "OAuth2": ("oauth", "oauth2", "oidc"),
        "Session Cookies": ("session cookie", "cookie-based auth"),
        "Firebase Auth": ("firebase auth",),
    },
    "Deployment Target": {
        "Local-First Desktop": ("local-first", "offline-first", "electron", "localhost"),
        "Docker/Kubernetes": ("kubernetes", "k8s", "helm", "docker compose"),
        "Serverless Cloud": ("vercel", "netlify", "cloudflare workers", "aws lambda"),
    },
}

_CORRELATION_TOPICS: dict[str, tuple[str, ...]] = {
    "Authentication & Security": ("auth", "oauth", "jwt", "login", "security", "permission", "token", "rbac", "encrypt"),
    "Database & Persistence": ("database", "sqlite", "postgres", "postgresql", "mysql", "mongodb", "schema", "migration", "sql"),
    "API & Backend Architecture": ("api", "endpoint", "backend", "fastapi", "rest", "graphql", "webhook", "server"),
    "Frontend & User Experience": ("frontend", "react", "ui", "ux", "dashboard", "layout", "component", "responsive"),
    "Requirements & Scope": ("requirement", "spec", "feature", "scope", "milestone", "deadline", "deliverable"),
    "Testing, Reliability & Deployment": ("test", "testing", "verification", "deploy", "deployment", "docker", "ci", "bug", "latency"),
    "Billing, Triage & Domain Logic": ("billing", "payment", "triage", "patient", "inventory", "catalog", "checkout", "order"),
}


def _tokenize(text: str) -> set[str]:
    return {
        tok for tok in re.findall(r"[a-z0-9]{3,}", text.lower())
        if tok not in _STOPWORDS
    }


def _freshness_from_iso(iso_ts: str | None) -> tuple[str, float]:
    if not iso_ts or not str(iso_ts).strip():
        return ("recent", 0.72)
    try:
        dt = datetime.fromisoformat(str(iso_ts).strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        age_sec = max(0.0, (datetime.now(UTC) - dt).total_seconds())
        if age_sec <= 300:
            return ("fresh", 1.0)
        if age_sec <= 3600 * 24:
            return ("recent", 0.82)
        return ("stale", 0.55)
    except ValueError:
        return ("recent", 0.72)


# ============================================================================
# EVIDENCE AGGREGATOR (Collects ONLY Router-Authorized Domains)
# ============================================================================
class EvidenceAggregator:
    """Collects standardized EvidencePackages strictly from router-authorized domains."""

    def __init__(
        self,
        *,
        projects=None,
        google_suite=None,
        memory=None,
        tasks=None,
        database=None,
        autonomous_engine=None,
    ) -> None:
        self._projects = projects
        self._google_suite = google_suite
        self._memory = memory
        self._tasks = tasks
        self._database = database
        self._autonomous_engine = autonomous_engine

    def active_and_other_projects(
        self, user_id: str, message: str, project_id: str | None,
    ) -> tuple[str, list[str]]:
        if self._projects is None:
            return ("", [])
        all_projects = list(self._projects.list(user_id) or [])
        if not all_projects:
            return ("", [])
        msg_low = message.lower()
        target = next(
            (p for p in all_projects if len(str(getattr(p, "name", ""))) >= 3 and str(p.name).lower() in msg_low),
            None,
        ) or next(
            (p for p in all_projects if project_id and p.id == project_id),
            None,
        ) or next(
            (p for p in all_projects if getattr(p, "is_active", False)),
            None,
        ) or all_projects[0]
        active_name = str(getattr(target, "name", "") or "")
        other_names = [
            str(getattr(p, "name", "") or "")
            for p in all_projects
            if getattr(p, "id", None) != getattr(target, "id", None) and len(str(getattr(p, "name", "") or "")) >= 3
        ]
        return (active_name, other_names)

    def collect(
        self,
        user_id: str,
        message: str,
        decision: BrainRouteDecision,
        *,
        project_id: str | None = None,
        attachments: list[dict[str, str]] | None = None,
    ) -> list[EvidencePackage]:
        packages: list[EvidencePackage] = []
        active = decision.active_domains

        if BrainDomain.DOCUMENT_CONTEXT in active or attachments:
            packages.append(self._collect_document(attachments or []))

        if BrainDomain.GOOGLE_WORKSPACE in active:
            packages.append(self._collect_google(user_id))

        if BrainDomain.PROJECT_BRAIN in active:
            packages.append(self._collect_project(user_id, message, project_id))

        if BrainDomain.WORKFLOW_STUDIO in active:
            packages.append(self._collect_workflow(user_id, project_id))

        if BrainDomain.SECOND_BRAIN_MEMORY in active:
            packages.append(self._collect_memory(user_id))

        return packages

    def _collect_document(self, attachments: list[dict[str, str]]) -> EvidencePackage:
        items: list[dict[str, Any]] = []
        for idx, att in enumerate(attachments):
            name = str(att.get("name") or f"attachment-{idx + 1}")
            text = str(att.get("text") or "").strip()
            items.append({
                "kind": "document",
                "title": name,
                "subtitle": "User Attachment",
                "detail": text[:650] if text else f"Attached file ({att.get('content_type', 'file')})",
                "status": "attached",
            })
        if not items:
            return EvidencePackage(
                source="document_context",
                label="Document Context",
                confidence=0.35,
                freshness="unavailable",
                evidence_count=0,
                counts={"documents": 0},
                missing_notes=["No attached document or file was provided in this turn."],
                verified=False,
            )
        return EvidencePackage(
            source="document_context",
            label="Document Context",
            confidence=0.94,
            freshness="fresh",
            evidence_count=len(items),
            items=items,
            counts={"documents": len(items)},
            verified=True,
        )

    def _collect_google(self, user_id: str) -> EvidencePackage:
        if self._google_suite is None:
            return EvidencePackage(
                source="google_workspace",
                label="Google Workspace",
                confidence=0.0,
                freshness="unavailable",
                evidence_count=0,
                counts={"emails": 0, "docs": 0, "meetings": 0, "tasks": 0},
                missing_notes=["Google Workspace integration is not enabled on this instance."],
                verified=False,
            )
        try:
            dash = self._google_suite.dashboard(user_id)
        except Exception:  # noqa: BLE001
            return EvidencePackage(
                source="google_workspace",
                label="Google Workspace",
                confidence=0.0,
                freshness="unavailable",
                evidence_count=0,
                counts={"emails": 0, "docs": 0, "meetings": 0, "tasks": 0},
                missing_notes=["Could not read Google Workspace cache."],
                verified=False,
            )

        status = dash.get("status") or {}
        signed_in = bool(status.get("signed_in"))
        emails = list(dash.get("gmail") or [])
        docs = list(dash.get("drive") or [])
        meetings = list(dash.get("calendar") or [])
        gtasks = list(dash.get("tasks") or [])

        if not signed_in and not (emails or docs or meetings or gtasks):
            return EvidencePackage(
                source="google_workspace",
                label="Google Workspace",
                confidence=0.25,
                freshness="unavailable",
                evidence_count=0,
                counts={"emails": 0, "docs": 0, "meetings": 0, "tasks": 0},
                missing_notes=["Google Workspace is not connected yet — sign in under /google to sync live emails, Docs, Calendar, and Tasks."],
                verified=False,
            )

        freshness, fresh_score = _freshness_from_iso(status.get("last_sync_at"))
        items: list[dict[str, Any]] = []
        unread_count = 0
        # Collect wide pool (up to 120 items) so RelevanceEngine can filter 200+ items down to Top 10!
        for m in emails[:60]:
            st = str(m.get("status") or "")
            if st in {"unread", "action_required"}:
                unread_count += 1
            items.append({
                "kind": "email",
                "title": str(m.get("title") or "(No subject)"),
                "subtitle": str(m.get("subtitle") or ""),
                "detail": str(m.get("summary") or "")[:240],
                "status": st,
            })
        for d in docs[:40]:
            items.append({
                "kind": "doc",
                "title": str(d.get("title") or "Untitled file"),
                "subtitle": str(d.get("subtitle") or "Google Drive"),
                "detail": str(d.get("summary") or "")[:240],
                "status": str(d.get("status") or "indexed"),
            })
        for ev in meetings[:15]:
            items.append({
                "kind": "meeting",
                "title": str(ev.get("title") or "Meeting"),
                "subtitle": str(ev.get("scheduled_at") or ev.get("subtitle") or ""),
                "detail": str(ev.get("summary") or "")[:180],
                "status": str(ev.get("status") or "upcoming"),
            })
        for t in gtasks[:15]:
            items.append({
                "kind": "google_task",
                "title": str(t.get("title") or "Task"),
                "subtitle": str(t.get("scheduled_at") or ""),
                "detail": str(t.get("summary") or "")[:160],
                "status": str(t.get("status") or "pending"),
            })

        total = len(emails) + len(docs) + len(meetings) + len(gtasks)
        missing: list[str] = []
        if not emails:
            missing.append("No synced Gmail messages found in the current window.")
        if not docs:
            missing.append("No synced Google Drive documents found.")
        conf = round(min(0.95, 0.55 + 0.25 * fresh_score + (0.15 if total > 0 else 0.0)), 3)
        return EvidencePackage(
            source="google_workspace",
            label="Google Workspace",
            confidence=conf,
            freshness=freshness,
            evidence_count=total,
            items=items,
            counts={
                "emails": len(emails),
                "unread_emails": unread_count,
                "docs": len(docs),
                "meetings": len(meetings),
                "tasks": len(gtasks),
            },
            missing_notes=missing,
            verified=True,
        )

    def _collect_project(self, user_id: str, message: str, project_id: str | None) -> EvidencePackage:
        if self._projects is None:
            return EvidencePackage(
                source="project_brain",
                label="Project Brain",
                confidence=0.2,
                freshness="unavailable",
                evidence_count=0,
                counts={"projects": 0, "open_tasks": 0},
                missing_notes=["Project service is unavailable."],
                verified=False,
            )
        all_projects = list(self._projects.list(user_id) or [])
        if not all_projects:
            return EvidencePackage(
                source="project_brain",
                label="Project Brain",
                confidence=0.3,
                freshness="unavailable",
                evidence_count=0,
                counts={"projects": 0, "open_tasks": 0},
                missing_notes=["No projects are registered in Project Brain yet."],
                verified=False,
            )

        msg_low = message.lower()
        target = next(
            (p for p in all_projects if len(str(getattr(p, "name", ""))) >= 3 and str(p.name).lower() in msg_low),
            None,
        ) or next(
            (p for p in all_projects if project_id and p.id == project_id),
            None,
        ) or next(
            (p for p in all_projects if getattr(p, "is_active", False)),
            None,
        ) or all_projects[0]

        items: list[dict[str, Any]] = []
        langs = list(getattr(target, "languages", None) or [])
        fws = list(getattr(target, "frameworks", None) or [])
        root_path = str(getattr(target, "root_path", "") or "")
        summary = str(getattr(target, "summary", "") or "")
        reqs: list[str] = []
        arch_text_extra = ""
        arch_missing = False

        if root_path:
            arch_file = Path(root_path) / "architecture.json"
            if arch_file.is_file():
                try:
                    arch_obj = json.loads(arch_file.read_text(encoding="utf-8"))
                    s1 = arch_obj.get("stage_1_objective") or {}
                    raw_reqs = s1.get("user_requirements") or arch_obj.get("key_requirements") or []
                    reqs = [str(r) for r in raw_reqs[:10]]
                    db_choice = arch_obj.get("database") or (arch_obj.get("stack") or {}).get("database")
                    be_choice = arch_obj.get("backend") or (arch_obj.get("stack") or {}).get("backend")
                    fe_choice = arch_obj.get("frontend") or (arch_obj.get("stack") or {}).get("frontend")
                    auth_choice = arch_obj.get("auth") or (arch_obj.get("stack") or {}).get("auth")
                    bits = [
                        f"Database: {db_choice}" if db_choice else "",
                        f"Backend: {be_choice}" if be_choice else "",
                        f"Frontend: {fe_choice}" if fe_choice else "",
                        f"Auth: {auth_choice}" if auth_choice else "",
                    ]
                    arch_text_extra = " | ".join(b for b in bits if b)
                except Exception:  # noqa: BLE001
                    arch_missing = True
            else:
                arch_missing = True

        # Pull indexed repository_architecture & project-scoped architectural memories for imported repos
        repo_arch_snippets: list[str] = []
        target_id = str(getattr(target, "id", "") or "")
        target_name_low = str(getattr(target, "name", "") or "").strip().lower()
        if self._memory is not None and target_id:
            try:
                if hasattr(self._memory, "list_all"):
                    proj_mems = list(self._memory.list_all(user_id) or [])
                elif hasattr(self._memory, "_repository") and hasattr(self._memory._repository, "list_for_search"):
                    proj_mems = list(self._memory._repository.list_for_search(user_id, None, target_id, None) or [])
                elif hasattr(self._memory, "_repository") and hasattr(self._memory._repository, "list"):
                    proj_mems = list(self._memory._repository.list(user_id) or [])
                else:
                    proj_mems = []
                for m in proj_mems:
                    is_d = isinstance(m, dict)
                    m_pid = str(m.get("project_id", "") if is_d else getattr(m, "project_id", "") or "")
                    if m_pid != target_id:
                        continue
                    m_content = str(m.get("content", "") if is_d else getattr(m, "content", "")).strip()
                    m_src = str(m.get("source", "") if is_d else getattr(m, "source", "") or "")
                    if (
                        not m_content
                        or m_content.startswith(("INSUFFICIENT EVIDENCE:", "Welcome back.", "Offline fallback:"))
                        or "I couldn't verify a reliable answer" in m_content
                    ):
                        continue
                    if m_src == "repository_architecture" or "Repository architecture for" in m_content:
                        repo_arch_snippets.append(m_content[:500])
                        items.append({
                            "kind": "architecture_index",
                            "title": f"{target.name} Indexed Repository Architecture",
                            "subtitle": "Project Brain AST & Dependency Scan",
                            "detail": m_content[:500],
                            "status": "verified",
                            "project_id": target_id,
                        })
                        if not arch_text_extra:
                            arch_text_extra = m_content[:360]
                        arch_missing = False
                        if len(repo_arch_snippets) >= 3:
                            break
            except Exception:  # noqa: BLE001
                pass

        items.append({
            "kind": "project",
            "title": str(target.name),
            "subtitle": f"Languages: {', '.join(langs) if langs else 'Indexed'} · Stack: {', '.join(fws) if fws else 'Indexed'}",
            "detail": " ".join(x for x in (summary, arch_text_extra, f"Requirements: {', '.join(reqs)}." if reqs else "") if x),
            "status": "active" if getattr(target, "is_active", False) else "indexed",
            "project_id": target_id,
        })

        for req in reqs[:6]:
            items.append({
                "kind": "requirement",
                "title": f"{target.name} Requirement: {req}",
                "subtitle": "Project Brain Architecture",
                "detail": f"Recorded requirement for {target.name}: {req}",
                "status": "recorded",
                "project_id": target_id,
            })

        open_tasks: list[dict[str, Any]] = []
        if self._tasks is not None:
            try:
                raw_tasks = self._tasks.list_tasks(user_id)
                for t in raw_tasks:
                    t_dict = t if isinstance(t, dict) else getattr(t, "__dict__", {})
                    if str(t_dict.get("status", "")).lower() in {"completed", "done"}:
                        continue
                    t_pid = str(t_dict.get("project_id") or "").strip()
                    t_title = str(t_dict.get("title") or t_dict.get("description") or "").strip()
                    if t_pid:
                        if t_pid != target_id:
                            continue
                    else:
                        if t_title.startswith("[Gmail]"):
                            continue
                        if len(target_name_low) < 3 or target_name_low not in t_title.lower():
                            continue
                    open_tasks.append(t_dict)
            except Exception:  # noqa: BLE001
                pass

        for t in open_tasks[:12]:
            items.append({
                "kind": "project_task",
                "title": str(t.get("title") or t.get("description") or "Open task"),
                "subtitle": str(t.get("status") or "pending"),
                "detail": str(t.get("description") or "")[:180],
                "status": str(t.get("status") or "pending"),
                "project_id": str(t.get("project_id") or target_id),
            })

        missing: list[str] = []
        if not langs and not fws and not arch_text_extra and not repo_arch_snippets:
            missing.append(f"Project '{target.name}' has not had its repository stack scanned yet.")
        if arch_missing and not repo_arch_snippets:
            missing.append(f"No architecture.json blueprint found in '{target.name}'.")

        ev_count = len(items)
        conf = round(min(0.95, 0.72 + (0.14 if (langs or fws or arch_text_extra or repo_arch_snippets) else 0.0) + (0.09 if reqs else 0.0)), 3)
        return EvidencePackage(
            source="project_brain",
            label="Project Brain",
            confidence=conf,
            freshness="fresh",
            evidence_count=ev_count,
            items=items,
            counts={
                "projects": len(all_projects),
                "requirements": len(reqs),
                "open_tasks": len(open_tasks),
                "stack_detected": len(langs) + len(fws) + (1 if (arch_text_extra or repo_arch_snippets) else 0),
            },
            missing_notes=missing,
            verified=True,
        )

    def _collect_workflow(self, user_id: str, project_id: str | None) -> EvidencePackage:
        items: list[dict[str, Any]] = []
        if self._database is not None and hasattr(self._database, "list_autonomous_workflows"):
            try:
                wfs = list(self._database.list_autonomous_workflows(user_id, limit=12) or [])
                for wf in wfs:
                    items.append({
                        "kind": "workflow",
                        "title": str(wf.get("project_name") or wf.get("objective") or "Workflow"),
                        "subtitle": f"Stage: {wf.get('current_stage') or wf.get('state') or 'unknown'} · {wf.get('progress_percent', 0)}%",
                        "detail": str(wf.get("objective") or "")[:200],
                        "status": str(wf.get("state") or "unknown").lower(),
                        "project_id": str(wf.get("project_id") or ""),
                    })
            except Exception:  # noqa: BLE001
                pass

        if not items:
            return EvidencePackage(
                source="workflow_studio",
                label="Workflow Studio",
                confidence=0.55,
                freshness="fresh",
                evidence_count=0,
                counts={"workflows": 0},
                missing_notes=["No active or historical Workflow Studio runs are recorded for this workspace yet."],
                verified=True,
            )

        blocked = sum(1 for i in items if i["status"] in {"failed", "blocked", "awaiting_approval"})
        return EvidencePackage(
            source="workflow_studio",
            label="Workflow Studio",
            confidence=0.90,
            freshness="fresh",
            evidence_count=len(items),
            items=items,
            counts={"workflows": len(items), "blocked_or_waiting": blocked},
            verified=True,
        )

    def _collect_memory(self, user_id: str) -> EvidencePackage:
        if self._memory is None:
            return EvidencePackage(
                source="second_brain_memory",
                label="Second Brain Memory",
                confidence=0.2,
                freshness="unavailable",
                evidence_count=0,
                counts={"memories": 0},
                missing_notes=["Memory service is unavailable."],
                verified=False,
            )
        try:
            if hasattr(self._memory, "list_all"):
                raw_mems = list(self._memory.list_all(user_id) or [])
            elif hasattr(self._memory, "_repository") and hasattr(self._memory._repository, "list_for_search"):
                raw_mems = list(self._memory._repository.list_for_search(user_id, None, None, None) or [])
            elif hasattr(self._memory, "_repository") and hasattr(self._memory._repository, "list"):
                raw_mems = list(self._memory._repository.list(user_id) or [])
            else:
                raw_mems = list(self._memory.search(query="memory", user_id=user_id, limit=100) or [])
        except Exception:  # noqa: BLE001
            raw_mems = []

        items: list[dict[str, Any]] = []
        for idx, m in enumerate(raw_mems[:120]):
            is_d = isinstance(m, dict)
            content = str(m.get("content", "") if is_d else getattr(m, "content", "")).strip()
            if (
                not content
                or content.startswith(("INSUFFICIENT EVIDENCE:", "Welcome back.", "Offline fallback:"))
                or "I couldn't verify a reliable answer" in content
            ):
                continue
            src = str(m.get("source", "memory") if is_d else getattr(m, "source", "memory"))
            pid = str(m.get("project_id", "") if is_d else getattr(m, "project_id", "") or "")
            items.append({
                "kind": "memory",
                "title": f"Memory ({src})",
                "subtitle": f"scope={m.get('scope', 'user') if is_d else getattr(m, 'scope', 'user')}",
                "detail": content[:260],
                "status": "stale" if "deprecated" in content.lower() or "old" in content.lower() else "verified",
                "project_id": pid,
            })

        if not items:
            return EvidencePackage(
                source="second_brain_memory",
                label="Second Brain Memory",
                confidence=0.45,
                freshness="fresh",
                evidence_count=0,
                counts={"memories": 0},
                missing_notes=["No saved personal or architectural memories were found in Second Brain yet."],
                verified=True,
            )

        return EvidencePackage(
            source="second_brain_memory",
            label="Second Brain Memory",
            confidence=0.91,
            freshness="fresh",
            evidence_count=len(items),
            items=items,
            counts={"memories": len(items)},
            verified=True,
        )


# ============================================================================
# PHASE 1 & 5: PROJECT ISOLATION LAYER + RELEVANCE ENGINE
# ============================================================================
class RelevanceEngine:
    """Scores every raw evidence item 0.0–1.0, enforces ProjectIsolationLayer,
    and returns ONLY the top 10–15 truly relevant items with explicit justifications."""

    def filter_and_rank(
        self,
        packages: list[EvidencePackage],
        message: str,
        *,
        active_project_name: str = "",
        other_project_names: list[str] | None = None,
        max_items: int = 12,
    ) -> tuple[list[ScoredEvidenceItem], int]:
        query_tokens = _tokenize(message)
        proj_low = active_project_name.strip().lower()
        proj_tokens = _tokenize(active_project_name) if proj_low else set()
        others_low = [n.strip().lower() for n in (other_project_names or []) if len(n.strip()) >= 3 and n.strip().lower() != proj_low]

        # Detect multi-domain personal/environment queries (e.g., Google Workspace + Project Brain + Memory together)
        active_source_names = {p.source for p in packages}
        msg_low = message.lower()
        is_multi_domain_personal = len(active_source_names) >= 2 and (
            "google_workspace" in active_source_names or "second_brain_memory" in active_source_names
        ) and bool(re.search(
            r"\b(?:environment|attention\s+right\s+now|priorit(?:y|ies)|google\s+workspace|gmail|calendar|tasks?|memor(?:y|ies)|what\s+deserves|across\s+(?:my|all))\b",
            msg_low,
        ))

        # Strict project isolation applies only when focused narrowly on the active project
        strict_project_scope = bool(proj_low) and not is_multi_domain_personal and not (
            len(packages) == 1 and packages[0].source == "google_workspace" and proj_low not in msg_low
        )
        effective_max_items = max(max_items, 15) if is_multi_domain_personal else max_items

        scored: list[ScoredEvidenceItem] = []
        excluded_contaminated = 0

        for pkg in packages:
            for raw in pkg.items:
                title = str(raw.get("title") or "")
                subtitle = str(raw.get("subtitle") or "")
                detail = str(raw.get("detail") or "")
                kind = str(raw.get("kind") or pkg.source)
                status = str(raw.get("status") or "")
                hay = f"{title} {subtitle} {detail}".lower()
                item_tokens = _tokenize(hay)

                # Phase 5: ProjectIsolationLayer ownership & contamination check
                mentions_active = bool(proj_low) and (
                    proj_low in hay or (bool(proj_tokens) and len(proj_tokens & item_tokens) >= max(1, len(proj_tokens)))
                )
                matched_other = next((o for o in others_low if o in hay), None)

                # Cross-project contamination guard!
                asks_all_projects = bool(re.search(r"\b(?:all|every|across(?:\s+all|\s+my)?)\s+projects?\b", msg_low))
                if (
                    matched_other
                    and not mentions_active
                    and matched_other not in msg_low
                    and not asks_all_projects
                    and (strict_project_scope or bool(proj_low))
                ):
                    excluded_contaminated += 1
                    continue

                # Also reject generic newsletter / unrelated spam from Gmail when project-scoped
                if strict_project_scope and pkg.source == "google_workspace" and any(
                    spam in hay for spam in ("substack", "unsubscribe", "dude ranch", "promotional", "flash sale", "pin ")
                ) and not mentions_active:
                    excluded_contaminated += 1
                    continue

                reasons: list[str] = []
                score = 0.0

                # 1. Domain Authority & Project Match (0.38)
                if pkg.source == "project_brain" or kind in {"project", "requirement", "document"}:
                    score += 0.36
                    project_owner = active_project_name or "active_project"
                    project_conf = 0.96
                    reasons.append(f"authoritative {pkg.label} record")
                elif mentions_active:
                    score += 0.38
                    project_owner = active_project_name
                    project_conf = 0.94
                    reasons.append(f"matches active project '{active_project_name}'")
                elif is_multi_domain_personal and pkg.source in {"google_workspace", "second_brain_memory", "workflow_studio"}:
                    # Equal footing for real Gmail, Calendar, Tasks & Second Brain memories in unified personal queries
                    score += 0.30
                    project_owner = "personal_workspace"
                    project_conf = 0.88
                    reasons.append(f"authoritative {pkg.label} ({kind}) record")
                else:
                    project_owner = "general"
                    project_conf = 0.45 if strict_project_scope else 0.72

                # 2. Query / Conversation Token Match (0.26)
                overlap = query_tokens & item_tokens
                if overlap:
                    q_ratio = min(1.0, len(overlap) / max(1, min(4, len(query_tokens))))
                    score += 0.26 * q_ratio
                    reasons.append(f"matches query terms ({', '.join(sorted(overlap)[:3])})")

                # 3. Architectural / Decision / Conflict Signal (0.18)
                if re.search(r"\b(decision|architecture|database|sqlite|postgres|postgresql|fastapi|react|auth|oauth|jwt|requirement|spec|migration|risk|blocked|conflict|deadline|security)\b", hay):
                    score += 0.18
                    reasons.append("contains architectural/decision signal")

                # 4. Action / Priority / Status Signal (0.10)
                if status in {"unread", "action_required", "pending", "in_progress", "blocked", "failed", "awaiting_approval"}:
                    score += 0.10
                    reasons.append(f"active state ({status})")

                # 5. Freshness Bonus (0.08)
                if pkg.freshness == "fresh":
                    score += 0.08
                elif pkg.freshness == "recent":
                    score += 0.05

                # Threshold gate: drop low-signal noise when strict project scope is active
                threshold = 0.32 if strict_project_scope else 0.16
                if score < threshold:
                    excluded_contaminated += 1
                    continue

                scored.append(ScoredEvidenceItem(
                    source=pkg.source,
                    source_label=pkg.label,
                    kind=kind,
                    title=title,
                    subtitle=subtitle,
                    detail=detail,
                    status=status,
                    relevance_score=min(1.0, round(score, 3)),
                    project_owner=project_owner,
                    project_confidence=project_conf,
                    justification="; ".join(reasons) if reasons else "relevant workspace evidence",
                    freshness=pkg.freshness,
                ))

        # Sort within each source by relevance desc, then select via round-robin across active domains
        # so Project Brain can NEVER starve Google Workspace (Gmail/Calendar/Tasks) or Second Brain Memory!
        by_source: dict[str, list[ScoredEvidenceItem]] = {}
        for item in sorted(scored, key=lambda x: (-x.relevance_score, x.source, x.title)):
            by_source.setdefault(item.source, []).append(item)

        selected: list[ScoredEvidenceItem] = []
        if is_multi_domain_personal and len(by_source) >= 2:
            # Priority order for unified personal intelligence: Google Workspace, Project Brain, Memory, Workflow
            ordered_sources = [
                s for s in ("google_workspace", "project_brain", "second_brain_memory", "workflow_studio", "document_context")
                if s in by_source
            ] + [s for s in by_source if s not in {"google_workspace", "project_brain", "second_brain_memory", "workflow_studio", "document_context"}]
            per_source_cap = max(4, effective_max_items // len(ordered_sources) + 1)
            indices = {s: 0 for s in ordered_sources}
            while len(selected) < effective_max_items:
                progressed = False
                for s in ordered_sources:
                    idx = indices[s]
                    if idx < len(by_source[s]) and idx < per_source_cap and len(selected) < effective_max_items:
                        selected.append(by_source[s][idx])
                        indices[s] = idx + 1
                        progressed = True
                if not progressed:
                    break
        else:
            scored.sort(key=lambda x: (-x.relevance_score, x.source, x.title))
            per_source_cap = max(4, effective_max_items // max(1, len(by_source)) + 2)
            per_source_count: dict[str, int] = {}
            for item in scored:
                if len(selected) >= effective_max_items:
                    break
                c = per_source_count.get(item.source, 0)
                if c >= per_source_cap:
                    continue
                per_source_count[item.source] = c + 1
                selected.append(item)

        return (selected, excluded_contaminated)


# ============================================================================
# PHASE 2: CONFLICT DETECTION ENGINE
# ============================================================================
class ConflictEngine:
    """Detects architectural, requirement, status, and stale-memory contradictions across domains."""

    def detect(self, items: list[ScoredEvidenceItem]) -> list[ConflictRecord]:
        conflicts: list[ConflictRecord] = []

        # 1. Universal Technical Stack Contradictions (Database, Backend, Frontend, Auth, Deployment)
        for dim_name, variants in _CONFLICT_TAXONOMY.items():
            hits: dict[str, list[ScoredEvidenceItem]] = {}
            for item in items:
                hay = f"{item.title} {item.subtitle} {item.detail}".lower()
                for tech_label, keywords in variants.items():
                    if any(re.search(rf"\b{re.escape(kw)}\b", hay) for kw in keywords):
                        hits.setdefault(tech_label, []).append(item)

            if len(hits) >= 2:
                # Check if conflicting technologies come from different sources or items
                tech_names = sorted(hits.keys())
                all_sources = tuple(dict.fromkeys(i.source_label for lst in hits.values() for i in lst))
                snippets = tuple(
                    f"{tech}: {hits[tech][0].source_label} — '{hits[tech][0].title}'"
                    for tech in tech_names[:3]
                )
                conf = 0.88 if len(all_sources) >= 2 else 0.76
                conflicts.append(ConflictRecord(
                    category=f"{dim_name} Conflict",
                    summary=(
                        f"Conflicting {dim_name.lower()} choices detected ({' vs '.join(tech_names)}) "
                        f"across {', '.join(all_sources)}."
                    ),
                    sources=all_sources,
                    evidence_snippets=snippets,
                    confidence=conf,
                ))

        # 2. Requirement / Decision Drift (Mentioned in Google Email/Doc or Memory, absent from Project Brain)
        pb_text = " ".join(
            f"{i.title} {i.detail}".lower() for i in items if i.source == "project_brain"
        )
        if pb_text:
            for item in items:
                if item.source not in {"google_workspace", "second_brain_memory"}:
                    continue
                hay = f"{item.title} {item.detail}"
                req_match = re.search(
                    r"\b(?:require(?:ment|s)?|must\s+support|switch\s+to|migrate\s+to|add\s+support\s+for|decision:\s*)([^.;\n]{6,90})",
                    hay,
                    re.IGNORECASE,
                )
                if req_match:
                    phrase = req_match.group(1).strip()
                    phrase_tokens = _tokenize(phrase)
                    if phrase_tokens and not (phrase_tokens & _tokenize(pb_text)):
                        conflicts.append(ConflictRecord(
                            category="Untracked Requirement / Decision Drift",
                            summary=(
                                f"{item.source_label} ('{item.title}') specifies '{phrase}', "
                                "which is not recorded in Project Brain."
                            ),
                            sources=(item.source_label, "Project Brain"),
                            evidence_snippets=(f"{item.source_label}: {item.title} — {phrase}",),
                            confidence=0.84,
                        ))

        # 3. Workflow / Status Contradictions (Completed vs Pending/Blocked)
        wf_blocked = [i for i in items if i.source == "workflow_studio" and i.status in {"failed", "blocked", "awaiting_approval"}]
        if wf_blocked:
            conflicts.append(ConflictRecord(
                category="Workflow Execution Conflict",
                summary=f"Workflow '{wf_blocked[0].title}' is currently '{wf_blocked[0].status}' and requires resolution before launch.",
                sources=("Workflow Studio", "Project Brain"),
                evidence_snippets=(f"Workflow Studio: {wf_blocked[0].title} ({wf_blocked[0].subtitle})",),
                confidence=0.91,
            ))

        # Deduplicate by category + summary prefix
        seen: set[str] = set()
        unique: list[ConflictRecord] = []
        for c in conflicts:
            key = f"{c.category}|{c.summary[:48]}"
            if key not in seen:
                seen.add(key)
                unique.append(c)
        return unique[:6]


# ============================================================================
# PHASE 3: INSIGHT GRAPH (Strict >= 2 Evidence Sources Rule)
# ============================================================================
class InsightGraph:
    """Correlates evidence across >= 2 distinct domains to produce true multi-source insights."""

    def correlate(self, items: list[ScoredEvidenceItem]) -> list[CrossDomainInsight]:
        insights: list[CrossDomainInsight] = []
        for topic_name, keywords in _CORRELATION_TOPICS.items():
            matched_items = [
                item for item in items
                if any(
                    re.search(rf"\b{re.escape(kw)}\b", f"{item.title} {item.detail}".lower())
                    for kw in keywords
                )
            ]
            distinct_sources = tuple(dict.fromkeys(i.source_label for i in matched_items))
            # Strict Phase 3 Rule: Insight MUST require 2 or more distinct evidence sources!
            if len(distinct_sources) >= 2:
                avg_rel = sum(i.relevance_score for i in matched_items) / len(matched_items)
                sample_titles = ", ".join(f"'{i.title}'" for i in matched_items[:3])
                insights.append(CrossDomainInsight(
                    topic=topic_name,
                    summary=(
                        f"{len(distinct_sources)} sources ({', '.join(distinct_sources)}) converge on "
                        f"{topic_name.lower()} ({sample_titles}), signaling an active cross-domain priority."
                    ),
                    sources=distinct_sources,
                    evidence_count=len(matched_items),
                    confidence=round(min(0.94, 0.65 + 0.08 * len(distinct_sources) + 0.18 * avg_rel), 3),
                ))

        insights.sort(key=lambda x: (-len(x.sources), -x.confidence))
        return insights[:6]


# ============================================================================
# PHASE 4: ACTION ENGINE (Why + Evidence Used + Expected Impact + Priority)
# ============================================================================
class ActionEngine:
    """Produces prioritized, evidence-backed executive recommendations."""

    def recommend(
        self,
        conflicts: list[ConflictRecord],
        cross_insights: list[CrossDomainInsight],
        items: list[ScoredEvidenceItem],
        missing_notes: list[str],
    ) -> list[ActionRecommendation]:
        actions: list[ActionRecommendation] = []

        # High-priority actions for every detected conflict
        for c in conflicts[:3]:
            actions.append(ActionRecommendation(
                priority="HIGH",
                action=f"Resolve {c.category}",
                why=c.summary,
                evidence_used=c.evidence_snippets or c.sources,
                expected_impact="Eliminates cross-domain contradiction and aligns architecture decisions before implementation.",
            ))

        # High/Medium actions for cross-domain patterns not yet consolidated
        for ins in cross_insights[:2]:
            actions.append(ActionRecommendation(
                priority="HIGH" if len(ins.sources) >= 3 else "MEDIUM",
                action=f"Consolidate {ins.topic} into Project Brain",
                why=ins.summary,
                evidence_used=ins.sources,
                expected_impact="Captures scattered requirements and decisions into a single source of truth.",
            ))

        # Unreferenced Google Docs (present in Google Workspace, never mentioned in Memory)
        mem_text = " ".join(i.detail.lower() for i in items if i.source == "second_brain_memory")
        unreferenced_docs = [
            i for i in items
            if i.source == "google_workspace" and i.kind == "doc" and i.title.lower() not in mem_text
        ]
        if unreferenced_docs:
            actions.append(ActionRecommendation(
                priority="MEDIUM",
                action=f"Attach '{unreferenced_docs[0].title}' into Project Brain & Second Brain",
                why="This project-relevant Google Doc has not been referenced in Second Brain memory yet.",
                evidence_used=(f"Google Workspace: {unreferenced_docs[0].title}",),
                expected_impact="Ensures future reasoning and workflow plans stay grounded in the latest document.",
            ))

        # Missing information remediation
        if missing_notes and len(actions) < 4:
            actions.append(ActionRecommendation(
                priority="LOW",
                action="Close missing intelligence coverage gaps",
                why=missing_notes[0],
                evidence_used=("OMNIS Coverage Audit",),
                expected_impact="Raises reasoning confidence and eliminates blind spots.",
            ))

        if not actions:
            actions.append(ActionRecommendation(
                priority="LOW",
                action="Proceed with next implementation milestone",
                why="Active domains show no unresolved conflicts or missing critical evidence.",
                evidence_used=tuple(dict.fromkeys(i.source_label for i in items[:3])) or ("Project Brain",),
                expected_impact="Maintains momentum with verified architectural alignment.",
            ))

        return actions[:5]


# ============================================================================
# PHASE 6–8: INSIGHT ENGINE (Confidence Calibration V2 + Executive Briefing)
# ============================================================================
class InsightEngine:
    """Orchestrates RelevanceEngine -> ConflictEngine -> InsightGraph -> ActionEngine -> Confidence V2."""

    def __init__(self) -> None:
        self._relevance = RelevanceEngine()
        self._conflicts = ConflictEngine()
        self._graph = InsightGraph()
        self._actions = ActionEngine()

    def synthesize(
        self,
        packages: list[EvidencePackage],
        decision: BrainRouteDecision,
        *,
        message: str = "",
        active_project_name: str = "",
        other_project_names: list[str] | None = None,
    ) -> UnifiedEvidenceContext:
        raw_total = sum(p.evidence_count for p in packages)
        relevant_items, excluded_count = self._relevance.filter_and_rank(
            packages,
            message,
            active_project_name=active_project_name,
            other_project_names=other_project_names,
            max_items=12,
        )

        conflicts = self._conflicts.detect(relevant_items)
        cross_insights = self._graph.correlate(relevant_items)
        all_missing = [n for p in packages for n in p.missing_notes]

        # Extract verified changes, risks, opportunities, and untracked decisions
        changes: list[str] = []
        risks: list[str] = []
        opportunities: list[str] = []
        open_decisions: list[str] = []

        for item in relevant_items:
            if item.source == "google_workspace" and item.status in {"unread", "action_required"}:
                changes.append(f"Unread email '{item.title}' ({item.subtitle}) flagged as relevant ({int(item.relevance_score * 100)}% match).")
            elif item.source == "google_workspace" and item.kind == "doc":
                changes.append(f"Synced document '{item.title}' affects {active_project_name or 'active workspace'}.")
            elif item.source == "workflow_studio":
                changes.append(f"Workflow '{item.title}' is at {item.subtitle}.")
            if item.source == "second_brain_memory" and re.search(r"\b(decision|migrate|migration|prefer|use |switch )\b", item.detail, re.IGNORECASE):
                open_decisions.append(f"Memory decision: {item.detail[:140]}")

        for c in conflicts:
            risks.append(f"[{c.category}] {c.summary}")
        for m in all_missing[:3]:
            risks.append(f"[Missing Coverage] {m}")

        if cross_insights:
            opportunities.append(
                f"Detected {len(cross_insights)} multi-source pattern(s) spanning {', '.join(cross_insights[0].sources)}."
            )
        if excluded_count > 0:
            opportunities.append(
                f"Filtered out {excluded_count} low-relevance or cross-project item(s) to keep synthesis noise-free."
            )

        structured_actions = self._actions.recommend(conflicts, cross_insights, relevant_items, all_missing)
        flat_actions = [
            f"[{a.priority}] {a.action} — Why: {a.why} | Impact: {a.expected_impact}"
            for a in structured_actions
        ]

        # ------------------------------------------------------------------
        # PHASE 6: CONFIDENCE CALIBRATION V2 (6-factor dynamic formula!)
        # ------------------------------------------------------------------
        total_domains = max(1, len(packages))
        populated_domains = sum(1 for p in packages if p.evidence_count > 0)
        coverage = populated_domains / total_domains

        fresh_weights = {"fresh": 1.0, "recent": 0.80, "stale": 0.50, "unavailable": 0.15}
        freshness_score = sum(fresh_weights.get(p.freshness, 0.7) for p in packages) / total_domains
        verification_score = sum(1.0 if p.verified else 0.25 for p in packages) / total_domains
        avg_relevance = (
            sum(i.relevance_score for i in relevant_items) / len(relevant_items)
            if relevant_items else 0.20
        )
        cross_agreement = (
            min(1.0, 0.60 + 0.12 * len(cross_insights))
            if cross_insights
            else (0.45 if len(relevant_items) >= 3 else 0.25)
        )
        conflict_penalty = min(0.26, 0.09 * len(conflicts))
        sparse_penalty = 0.18 if len(relevant_items) <= 2 else 0.0

        raw_conf = (
            0.28 * coverage
            + 0.16 * freshness_score
            + 0.16 * verification_score
            + 0.20 * cross_agreement
            + 0.20 * avg_relevance
            - conflict_penalty
            - sparse_penalty
        )
        calibrated = round(max(0.28, min(0.95, raw_conf)), 3)
        consistency_score = round(max(0.35, 0.94 - conflict_penalty), 3)

        confidence_breakdown = {
            "coverage": round(coverage, 3),
            "freshness": round(freshness_score, 3),
            "verification": round(verification_score, 3),
            "cross_source_agreement": round(cross_agreement, 3),
            "project_relevance": round(avg_relevance, 3),
            "conflict_penalty": round(-conflict_penalty, 3),
        }

        if all(p.freshness == "fresh" for p in packages):
            overall_freshness = "fresh"
        elif populated_domains == 0:
            overall_freshness = "unavailable"
        elif any(p.freshness == "stale" for p in packages):
            overall_freshness = "stale"
        else:
            overall_freshness = "recent"

        domains_used = tuple(p.source for p in packages)
        domain_labels = tuple(p.label for p in packages)
        reasoning_mode = (
            "Executive Cross-Domain Synthesis"
            if len(packages) > 1
            else f"{packages[0].label} Insight Synthesis" if packages else decision.execution_mode
        )

        return UnifiedEvidenceContext(
            packages=tuple(packages),
            domains_used=domains_used,
            domain_labels=domain_labels,
            total_raw_evidence_count=raw_total,
            total_evidence_count=len(relevant_items),
            relevant_items=tuple(relevant_items),
            excluded_contaminated_count=excluded_count,
            active_project_name=active_project_name,
            overall_freshness=overall_freshness,
            calibrated_confidence=calibrated,
            confidence_breakdown=confidence_breakdown,
            missing_notes=tuple(all_missing),
            insights=InsightBundle(
                changes=changes[:6],
                inconsistencies=[c.summary for c in conflicts],
                conflicts=conflicts,
                cross_domain_insights=cross_insights,
                risks=risks[:6],
                opportunities=opportunities[:4],
                open_decisions=open_decisions[:5],
                recommended_actions=flat_actions,
                structured_actions=structured_actions,
                consistency_score=consistency_score,
            ),
            reasoning_mode=reasoning_mode,
        )

    @staticmethod
    def build_strict_evidence_prompt(unified: UnifiedEvidenceContext) -> str:
        """Compact, model-agnostic Insight-First prompt block (top relevant items only)."""
        conf_pct = int(round(unified.calibrated_confidence * 100))
        lines: list[str] = [
            "=== VERIFIED OMNIS EVIDENCE CONTEXT (INSIGHT ENGINE AUTHORITATIVE) ===",
            f"Active Project: {unified.active_project_name or 'Workspace-wide'}",
            f"Domains Retrieved: {', '.join(unified.domain_labels) or 'None'}",
            f"Filtered Evidence: {unified.total_evidence_count} top relevant item(s) selected from {unified.total_raw_evidence_count} total ({unified.excluded_contaminated_count} unrelated/contaminated excluded)",
            f"Freshness: {unified.overall_freshness} | Calibrated Confidence: {conf_pct}%",
            "",
            "MANDATORY INSIGHT QUALITY RULES (STRICT):",
            "1. Answer the USER'S EXACT QUESTION directly across ALL retrieved domains below — NEVER narrow a multi-domain personal priority question into a single-project review.",
            "2. Reason ONLY from the verified evidence below. Cite the exact source label, item type, and item title (e.g., `[Google Workspace · tasks · 'for learning KUNG FU']`, `[Project Brain · Gym on]`, `[Second Brain Memory]`) and give a confidence level for each key conclusion.",
            "3. Clearly distinguish Verified Facts, Reasonable Inferences, and Unavailable/Empty Sources (check [Per-Source Coverage] below).",
            "4. Highlight every detected conflict and explain why each recommended action matters (Priority, Evidence Used, Why, Next Step). Never execute mutations without explicit user approval.",
            "",
            "[Per-Source Coverage & Availability]",
        ]
        for pkg in unified.packages:
            selected_from_pkg = sum(1 for it in unified.relevant_items if it.source == pkg.source)
            note_str = f" · Notes: {'; '.join(pkg.missing_notes)}" if pkg.missing_notes else ""
            lines.append(
                f"- {pkg.label} (`{pkg.source}`): {selected_from_pkg} selected / {len(pkg.items)} retrieved · freshness=`{pkg.freshness}`{note_str}"
            )

        lines.append("")
        lines.append("[Top Relevant Evidence Set]")
        for idx, item in enumerate(unified.relevant_items[:15], start=1):
            sub_tag = f" · {item.subtitle}" if item.subtitle else ""
            status_tag = f" · status={item.status}" if item.status else ""
            lines.append(
                f"{idx}. [{item.source_label} · {item.kind}{status_tag}{sub_tag} | freshness={item.freshness} | score={item.relevance_score:.2f}] "
                f"{item.title}: {item.detail}"
            )

        if unified.insights.conflicts:
            lines.append("\n[Detected Conflicts]")
            for c in unified.insights.conflicts:
                lines.append(f"- {c.category} ({int(c.confidence * 100)}%): {c.summary}")

        if unified.insights.cross_domain_insights:
            lines.append("\n[Correlated Multi-Source Insights (>= 2 sources)]")
            for ins in unified.insights.cross_domain_insights:
                lines.append(f"- {ins.topic}: {ins.summary}")

        if unified.missing_notes:
            lines.append("\n[Missing / Unverified Information]")
            for note in unified.missing_notes:
                lines.append(f"- {note}")

        return "\n".join(lines)

    @staticmethod
    def format_structured_intelligence_report(unified: UnifiedEvidenceContext, user_message: str) -> str:
        """Phase 8: Executive Briefing Mode — structured intelligence report (never raw dumps)."""
        title_domains = " + ".join(unified.domain_labels) if unified.domain_labels else "OMNIS Intelligence"
        conf_pct = int(round(unified.calibrated_confidence * 100))
        proj_tag = f" ({unified.active_project_name})" if unified.active_project_name else ""

        sections: list[str] = [
            f"### Executive Intelligence Briefing{proj_tag} — {title_domains}",
            (
                f"Synthesized **{unified.total_evidence_count} high-relevance item(s)** "
                f"(filtered from {unified.total_raw_evidence_count} total; {unified.excluded_contaminated_count} unrelated/cross-project excluded) "
                f"across {title_domains}. Calibrated Confidence: **{conf_pct}%** (freshness: `{unified.overall_freshness}`)."
            ),
            "",
            "**Current State & Selected Evidence:**",
        ]
        for item in unified.relevant_items[:10]:
            sections.append(
                f"- **{item.title}** ({item.source_label} · relevance `{int(item.relevance_score * 100)}%`): "
                f"{item.justification}."
            )

        if unified.insights.changes:
            sections.append("")
            sections.append("**What Changed:**")
            for c in unified.insights.changes[:5]:
                sections.append(f"- **Verified Change**: {c}")

        sections.append("")
        sections.append("**Conflicts & Inconsistencies:**")
        if unified.insights.conflicts:
            for c in unified.insights.conflicts:
                sections.append(
                    f"- **{c.category}** (`{int(c.confidence * 100)}%` · {', '.join(c.sources)}): {c.summary}"
                )
        else:
            sections.append("- **Aligned**: No direct architectural or requirement contradictions detected across the verified evidence.")

        if unified.insights.cross_domain_insights:
            sections.append("")
            sections.append("**Cross-Domain Patterns & Insights (>= 2 Sources):**")
            for ins in unified.insights.cross_domain_insights:
                sections.append(
                    f"- **{ins.topic}** ({', '.join(ins.sources)}): {ins.summary}"
                )

        if unified.insights.risks:
            sections.append("")
            sections.append("**Emerging Risks:**")
            for r in unified.insights.risks[:5]:
                sections.append(f"- **Risk**: {r}")

        if unified.insights.open_decisions:
            sections.append("")
            sections.append("**Open & Untracked Decisions:**")
            for d in unified.insights.open_decisions[:4]:
                sections.append(f"- **Decision**: {d}")

        if unified.missing_notes:
            sections.append("")
            sections.append("**Missing / Unverifiable Information:**")
            for m in unified.missing_notes:
                sections.append(f"- **Missing**: {m}")

        sections.append("")
        sections.append("**Recommended Actions:**")
        for a in unified.insights.structured_actions:
            sections.append(
                f"- **[{a.priority}] {a.action}**: Why: {a.why} | Evidence: {', '.join(a.evidence_used)} | Impact: {a.expected_impact}"
            )

        return "\n".join(sections)


# Model-agnostic anti-refusal patterns: NEVER allowed when OMNIS retrieved verified evidence!
_FORBIDDEN_REFUSAL_RE = re.compile(
    r"\b(?:"
    r"i\s+(?:do\s+not|don't|cannot|can't)\s+have\s+(?:direct\s+)?access\s+to"
    r"|i\s+(?:cannot|can't|am\s+unable\s+to|am\s+not\s+able\s+to)\s+(?:directly\s+)?(?:access|view|read|check|connect\s+to|browse|retrieve)\s+(?:your\s+)?(?:google|gmail|drive|docs|calendar|files|workspace|project|memory|emails?)"
    r"|as\s+an\s+ai(?:\s+language\s+model)?,?\s+i\s+(?:do\s+not|don't|cannot|can't)"
    r"|i\s+have\s+no\s+access\s+to\s+your"
    r")\b",
    re.IGNORECASE,
)


def enforce_evidence_guardrail(
    llm_text: str,
    unified: UnifiedEvidenceContext,
    user_message: str,
) -> tuple[str, bool]:
    """Guarantees NO model can falsely claim lack of access OR collapse a multi-domain synthesis into a shallow single-domain stub."""
    cleaned = (llm_text or "").strip()
    if unified.total_evidence_count <= 0:
        return (cleaned, False)
    if not cleaned or _FORBIDDEN_REFUSAL_RE.search(cleaned):
        return (
            InsightEngine.format_structured_intelligence_report(unified, user_message),
            True,
        )
    # E2E-BUG-10 Guard: when 2+ real domains were retrieved with evidence, never allow a small local LLM
    # to collapse the answer into a tiny stub (<220 chars) or silently ignore retrieved Google Workspace evidence.
    if len(unified.domains_used) >= 2 and unified.total_evidence_count >= 3:
        low = cleaned.lower()
        has_gws_items = any(it.source == "google_workspace" for it in unified.relevant_items)
        mentions_gws = any(k in low for k in ("google", "gmail", "email", "inbox", "calendar", "task", "drive", "doc", "meeting"))
        has_proj_items = any(it.source == "project_brain" for it in unified.relevant_items)
        mentions_proj = any(k in low for k in ("project", "repo", "code", "workflow", "architecture", "mission"))
        collapsed_stub = len(cleaned) < 220
        dropped_domain = (has_gws_items and not mentions_gws) or (has_proj_items and not mentions_proj)
        if collapsed_stub or dropped_domain:
            return (
                InsightEngine.format_structured_intelligence_report(unified, user_message),
                True,
            )
    return (cleaned, False)
