"""OMNIS V2 Evidence-First Intelligence Layer — Model-Agnostic EvidenceAggregator,
InsightEngine, Calibrated Confidence, and Anti-Refusal Response Guardrail.

Works consistently across ANY local or online model (3B, 7B, 8B, 14B, 70B+, cloud)
and ANY user workspace state (connected or offline, 0 or many projects/memories):
  1. EvidencePackage   — Standardized, verified per-domain evidence bundle.
  2. EvidenceAggregator — Merges ONLY domains authorized by BrainIntentRouter.
  3. InsightEngine      — Deterministically extracts Changes, Inconsistencies,
                          Risks, Opportunities, and Recommended Actions.
  4. Calibrated Confidence — Computed from Evidence Coverage, Freshness,
                          Verification, and Cross-Domain Consistency (never fake 100%).
  5. Anti-Refusal Guardrail — Intercepts generic AI disclaimers ("I do not have
                          access...", "As an AI...") whenever verified evidence exists
                          and replaces them with a grounded Intelligence Report.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.cognition.brain_router import BrainDomain, BrainRouteDecision, DOMAIN_METADATA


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
class InsightBundle:
    changes: list[str]
    inconsistencies: list[str]
    risks: list[str]
    opportunities: list[str]
    recommended_actions: list[str]
    consistency_score: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "changes": list(self.changes),
            "inconsistencies": list(self.inconsistencies),
            "risks": list(self.risks),
            "opportunities": list(self.opportunities),
            "recommended_actions": list(self.recommended_actions),
            "consistency_score": round(self.consistency_score, 3),
        }


@dataclass(frozen=True)
class UnifiedEvidenceContext:
    packages: tuple[EvidencePackage, ...]
    domains_used: tuple[str, ...]
    domain_labels: tuple[str, ...]
    total_evidence_count: int
    overall_freshness: str
    calibrated_confidence: float
    missing_notes: tuple[str, ...]
    insights: InsightBundle
    reasoning_mode: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "domains_used": list(self.domains_used),
            "domain_labels": list(self.domain_labels),
            "evidence_count": self.total_evidence_count,
            "freshness": self.overall_freshness,
            "calibrated_confidence": round(self.calibrated_confidence, 3),
            "reasoning_mode": self.reasoning_mode,
            "missing_notes": list(self.missing_notes),
            "packages": [p.as_dict() for p in self.packages],
            "insights": self.insights.as_dict(),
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
        if age_sec <= 3600 * 12:
            return ("recent", 0.82)
        return ("stale", 0.55)
    except ValueError:
        return ("recent", 0.72)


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
    ) -> None:
        self._projects = projects
        self._google_suite = google_suite
        self._memory = memory
        self._tasks = tasks
        self._database = database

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

        if BrainDomain.PROJECT_BRAIN in active or BrainDomain.WORKFLOW_STUDIO in active:
            packages.append(self._collect_project(user_id, message, project_id))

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
                "detail": text[:600] if text else f"Attached file ({att.get('content_type', 'file')})",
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
        for m in emails[:8]:
            st = str(m.get("status") or "")
            if st in {"unread", "action_required"}:
                unread_count += 1
            items.append({
                "kind": "email",
                "title": str(m.get("title") or "(No subject)"),
                "subtitle": str(m.get("subtitle") or ""),
                "detail": str(m.get("summary") or "")[:180],
                "status": st,
            })
        for d in docs[:8]:
            items.append({
                "kind": "doc",
                "title": str(d.get("title") or "Untitled file"),
                "subtitle": str(d.get("subtitle") or "Google Drive"),
                "detail": str(d.get("summary") or "")[:160],
                "status": str(d.get("status") or "indexed"),
            })
        for ev in meetings[:5]:
            items.append({
                "kind": "meeting",
                "title": str(ev.get("title") or "Meeting"),
                "subtitle": str(ev.get("scheduled_at") or ev.get("subtitle") or ""),
                "detail": str(ev.get("summary") or "")[:140],
                "status": str(ev.get("status") or "upcoming"),
            })
        for t in gtasks[:6]:
            items.append({
                "kind": "google_task",
                "title": str(t.get("title") or "Task"),
                "subtitle": str(t.get("scheduled_at") or ""),
                "detail": str(t.get("summary") or "")[:120],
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
        arch_missing = False

        if root_path:
            arch_file = Path(root_path) / "architecture.json"
            if arch_file.is_file():
                try:
                    arch_obj = json.loads(arch_file.read_text(encoding="utf-8"))
                    s1 = arch_obj.get("stage_1_objective") or {}
                    raw_reqs = s1.get("user_requirements") or arch_obj.get("key_requirements") or []
                    reqs = [str(r) for r in raw_reqs[:6]]
                except Exception:  # noqa: BLE001
                    arch_missing = True
            else:
                arch_missing = True

        items.append({
            "kind": "project",
            "title": str(target.name),
            "subtitle": f"Languages: {', '.join(langs) if langs else 'Not yet scanned'} · Stack: {', '.join(fws) if fws else 'Not yet scanned'}",
            "detail": (summary or "Registered OMNIS project.") + (f" Key requirements: {', '.join(reqs)}." if reqs else ""),
            "status": "active" if getattr(target, "is_active", False) else "indexed",
        })

        open_tasks: list[dict[str, Any]] = []
        if self._tasks is not None:
            try:
                raw_tasks = self._tasks.list_tasks(user_id)
                for t in raw_tasks:
                    t_dict = t if isinstance(t, dict) else getattr(t, "__dict__", {})
                    if str(t_dict.get("status", "")).lower() not in {"completed", "done"}:
                        open_tasks.append(t_dict)
            except Exception:  # noqa: BLE001
                pass

        for t in open_tasks[:6]:
            items.append({
                "kind": "project_task",
                "title": str(t.get("title") or t.get("description") or "Open task"),
                "subtitle": str(t.get("status") or "pending"),
                "detail": str(t.get("description") or "")[:140],
                "status": str(t.get("status") or "pending"),
            })

        missing: list[str] = []
        if not langs and not fws:
            missing.append(f"Project '{target.name}' has not had its repository stack scanned yet.")
        if arch_missing:
            missing.append(f"No architecture.json blueprint found in '{target.name}'.")

        ev_count = 1 + len(reqs) + len(open_tasks)
        conf = round(min(0.95, 0.72 + (0.12 if (langs or fws) else 0.0) + (0.10 if reqs else 0.0)), 3)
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
                "stack_detected": len(langs) + len(fws),
            },
            missing_notes=missing,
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
            raw_mems = list(self._memory.list_all(user_id) or [])
        except Exception:  # noqa: BLE001
            raw_mems = []

        clean_mems = []
        for m in raw_mems:
            content = str(getattr(m, "content", "") if not isinstance(m, dict) else m.get("content", "")).strip()
            if not content or content.startswith(("INSUFFICIENT EVIDENCE:", "Welcome back.", "Offline fallback:")):
                continue
            clean_mems.append(content)

        if not clean_mems:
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

        items = [
            {"kind": "memory", "title": f"Memory #{idx + 1}", "detail": text[:200], "status": "verified"}
            for idx, text in enumerate(clean_mems[:8])
        ]
        return EvidencePackage(
            source="second_brain_memory",
            label="Second Brain Memory",
            confidence=0.91,
            freshness="fresh",
            evidence_count=len(clean_mems),
            items=items,
            counts={"memories": len(clean_mems)},
            verified=True,
        )


class InsightEngine:
    """Transforms retrieved EvidencePackages into verified Changes, Inconsistencies,
    Risks, Opportunities, Recommended Actions, and Calibrated Confidence."""

    def synthesize(
        self,
        packages: list[EvidencePackage],
        decision: BrainRouteDecision,
    ) -> UnifiedEvidenceContext:
        by_src = {p.source: p for p in packages}
        changes: list[str] = []
        inconsistencies: list[str] = []
        risks: list[str] = []
        opportunities: list[str] = []
        actions: list[str] = []

        g_pkg = by_src.get("google_workspace")
        p_pkg = by_src.get("project_brain")
        m_pkg = by_src.get("second_brain_memory")
        d_pkg = by_src.get("document_context")

        # 1. CHANGES (verified items only)
        if g_pkg and g_pkg.evidence_count > 0:
            unread = g_pkg.counts.get("unread_emails", 0)
            docs_n = g_pkg.counts.get("docs", 0)
            meets_n = g_pkg.counts.get("meetings", 0)
            if unread > 0:
                top_mail = next((i["title"] for i in g_pkg.items if i.get("kind") == "email"), "")
                changes.append(f"{unread} unread email(s) in Gmail (latest: '{top_mail}').")
            if docs_n > 0:
                top_doc = next((i["title"] for i in g_pkg.items if i.get("kind") == "doc"), "")
                changes.append(f"{docs_n} synced Google Drive/Docs file(s) available (latest: '{top_doc}').")
            if meets_n > 0:
                changes.append(f"{meets_n} upcoming Google Calendar meeting(s) scheduled.")
        if p_pkg and p_pkg.evidence_count > 0:
            proj_title = next((i["title"] for i in p_pkg.items if i.get("kind") == "project"), "Active project")
            open_t = p_pkg.counts.get("open_tasks", 0)
            if open_t > 0:
                changes.append(f"Project '{proj_title}' currently has {open_t} open task(s) tracked.")
        if d_pkg and d_pkg.evidence_count > 0:
            doc_names = [i["title"] for i in d_pkg.items[:2]]
            changes.append(f"Attached document context loaded: {', '.join(doc_names)}.")

        # 2. INCONSISTENCIES (cross-domain verified signals only)
        if g_pkg and p_pkg and g_pkg.evidence_count > 0 and p_pkg.evidence_count > 0:
            proj_name = next((i["title"] for i in p_pkg.items if i.get("kind") == "project"), "").lower()
            matching_g = [
                i for i in g_pkg.items
                if proj_name and len(proj_name) >= 3 and proj_name in f"{i.get('title', '')} {i.get('detail', '')}".lower()
            ]
            if matching_g and p_pkg.counts.get("open_tasks", 0) == 0:
                inconsistencies.append(
                    f"Google Workspace contains {len(matching_g)} item(s) referencing '{proj_name}', "
                    "but Project Brain has 0 open tasks tracking them."
                )
            elif not matching_g:
                inconsistencies.append(
                    f"No direct requirement changes matching '{proj_name}' were found across synced Google Workspace items."
                )
        if p_pkg and p_pkg.counts.get("stack_detected", 0) == 0 and p_pkg.evidence_count > 0:
            inconsistencies.append("Project is registered, but repository language/framework stack metadata is not yet indexed.")

        # 3. OPEN RISKS (verified only)
        if g_pkg and g_pkg.freshness == "stale":
            risks.append("Google Workspace local cache is stale — recent emails or docs may not be reflected yet.")
        if g_pkg and g_pkg.counts.get("unread_emails", 0) >= 5:
            risks.append(f"{g_pkg.counts['unread_emails']} unread emails may contain unreviewed action items or deadlines.")
        if p_pkg and p_pkg.counts.get("open_tasks", 0) >= 5:
            risks.append(f"{p_pkg.counts['open_tasks']} unresolved project tasks remain open and could slow delivery.")
        for pkg in packages:
            for note in pkg.missing_notes:
                risks.append(note)

        # 4. OPPORTUNITIES & RECOMMENDED ACTIONS
        if g_pkg and g_pkg.counts.get("unread_emails", 0) > 0:
            top_mail = next((i["title"] for i in g_pkg.items if i.get("kind") == "email"), "recent emails")
            actions.append(f"Review unread email '{top_mail}' and convert any commitments into tracked tasks.")
        if p_pkg and p_pkg.counts.get("stack_detected", 0) == 0 and p_pkg.evidence_count > 0:
            actions.append("Run 'Analyze Architecture' in Project Brain to index stack, symbols, and dependencies.")
        if p_pkg and p_pkg.counts.get("open_tasks", 0) > 0:
            actions.append("Prioritize the top open project tasks in Project Brain or launch a guided plan in Workflow Studio.")
        if d_pkg and d_pkg.evidence_count > 0:
            actions.append("Review the extracted document takeaways and link any key decisions into Second Brain.")
        if not actions:
            actions.append("All active partitions are aligned — specify the next feature or workflow you want to execute.")

        if g_pkg and p_pkg and g_pkg.evidence_count > 0:
            opportunities.append("Cross-domain sync is active: you can attach priority Docs or emails directly into Project Brain.")
        if m_pkg and m_pkg.evidence_count > 0:
            opportunities.append(f"{m_pkg.evidence_count} verified Second Brain memory node(s) are available for long-term continuity.")

        # 5. CALIBRATED CONFIDENCE (Coverage + Freshness + Verification + Consistency)
        # Never fakes 100% — reflects true evidence completeness honestly!
        total_domains = max(1, len(packages))
        populated_domains = sum(1 for p in packages if p.evidence_count > 0)
        coverage = populated_domains / total_domains

        fresh_weights = {"fresh": 1.0, "recent": 0.82, "stale": 0.55, "unavailable": 0.20}
        freshness_avg = sum(fresh_weights.get(p.freshness, 0.7) for p in packages) / total_domains
        verified_ratio = sum(1.0 if p.verified else 0.3 for p in packages) / total_domains
        consistency = 0.92 if len(inconsistencies) <= 1 else max(0.65, 0.92 - 0.08 * len(inconsistencies))

        raw_conf = 0.40 * coverage + 0.25 * freshness_avg + 0.20 * verified_ratio + 0.15 * consistency
        # Cap synthesized analytical briefings at 0.95 (only deterministic registry fast-paths hit 0.99)
        calibrated = round(max(0.25, min(0.95, raw_conf)), 3)

        if all(p.freshness == "fresh" for p in packages):
            overall_freshness = "fresh"
        elif any(p.freshness == "unavailable" for p in packages) and populated_domains == 0:
            overall_freshness = "unavailable"
        elif any(p.freshness == "stale" for p in packages):
            overall_freshness = "stale"
        else:
            overall_freshness = "recent"

        all_missing = tuple(n for p in packages for n in p.missing_notes)
        total_ev = sum(p.evidence_count for p in packages)
        domains_used = tuple(p.source for p in packages)
        domain_labels = tuple(p.label for p in packages)

        reasoning_mode = (
            "Cross-Domain Evidence Synthesis"
            if len(packages) > 1
            else f"{packages[0].label} Evidence Reasoning" if packages else decision.execution_mode
        )

        return UnifiedEvidenceContext(
            packages=tuple(packages),
            domains_used=domains_used,
            domain_labels=domain_labels,
            total_evidence_count=total_ev,
            overall_freshness=overall_freshness,
            calibrated_confidence=calibrated,
            missing_notes=all_missing,
            insights=InsightBundle(
                changes=changes,
                inconsistencies=inconsistencies,
                risks=risks,
                opportunities=opportunities,
                recommended_actions=actions,
                consistency_score=consistency,
            ),
            reasoning_mode=reasoning_mode,
        )

    @staticmethod
    def build_strict_evidence_prompt(unified: UnifiedEvidenceContext) -> str:
        """Compact, crystal-clear Evidence-First prompt block designed to work on ANY model (3B to 70B+)."""
        lines: list[str] = [
            "=== VERIFIED OMNIS EVIDENCE CONTEXT (AUTHORITATIVE) ===",
            f"Domains Retrieved: {', '.join(unified.domain_labels) or 'None'}",
            f"Total Verified Evidence Items: {unified.total_evidence_count} | Freshness: {unified.overall_freshness} | Calibrated Confidence: {int(round(unified.calibrated_confidence * 100))}%",
            "",
            "MANDATORY REASONING RULES (STRICT):",
            "1. Reason ONLY from the verified evidence below. Never invent facts.",
            "2. NEVER say 'I do not have access', 'As an AI', or 'I cannot access your Google Workspace/files' when evidence is listed below — OMNIS already retrieved it for you.",
            "3. If a domain has 0 items or missing notes, explicitly state what is missing instead of guessing.",
            "4. Structure your answer clearly with Executive Summary, Evidence Found, Key Findings/Risks, and Recommended Actions.",
            "",
        ]
        for pkg in unified.packages:
            counts_str = ", ".join(f"{k}: {v}" for k, v in pkg.counts.items())
            lines.append(f"[{pkg.label} | freshness={pkg.freshness} | items={pkg.evidence_count} | {counts_str}]")
            for item in pkg.items[:6]:
                title = item.get("title", "")
                sub = f" ({item['subtitle']})" if item.get("subtitle") else ""
                det = f" — {item['detail']}" if item.get("detail") else ""
                lines.append(f"- {title}{sub}{det}")
            for note in pkg.missing_notes:
                lines.append(f"- Missing: {note}")
            lines.append("")

        if unified.insights.changes or unified.insights.inconsistencies or unified.insights.risks:
            lines.append("[Pre-Computed Verified Signals]")
            for c in unified.insights.changes[:3]:
                lines.append(f"- Change: {c}")
            for inc in unified.insights.inconsistencies[:3]:
                lines.append(f"- Consistency Check: {inc}")
            for r in unified.insights.risks[:3]:
                lines.append(f"- Risk: {r}")
            lines.append("")

        return "\n".join(lines)

    @staticmethod
    def format_structured_intelligence_report(unified: UnifiedEvidenceContext, user_message: str) -> str:
        """Deterministic, high-signal Intelligence Report fallback used if any LLM slips into a false refusal."""
        title_domains = " + ".join(unified.domain_labels) if unified.domain_labels else "OMNIS Intelligence"
        conf_pct = int(round(unified.calibrated_confidence * 100))

        summary_bits: list[str] = [
            f"Synthesized {unified.total_evidence_count} verified evidence item(s) across {title_domains} "
            f"(freshness: {unified.overall_freshness}, calibrated confidence: {conf_pct}%)."
        ]
        if unified.insights.changes:
            summary_bits.append(unified.insights.changes[0])
        elif unified.missing_notes:
            summary_bits.append(unified.missing_notes[0])

        sections: list[str] = [
            f"### {title_domains} — Intelligence Briefing",
            " ".join(summary_bits),
            "",
            "**Evidence Found:**",
        ]
        for pkg in unified.packages:
            counts_summary = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in pkg.counts.items())
            sections.append(f"- **{pkg.label}** ({pkg.freshness}): {counts_summary or f'{pkg.evidence_count} items'}")
            for item in pkg.items[:3]:
                det = f" — {item['detail'][:110]}" if item.get("detail") else ""
                sections.append(f"- **{item.get('title', 'Item')}**{det}")

        if unified.insights.changes:
            sections.append("")
            sections.append("**What Changed:**")
            for c in unified.insights.changes[:5]:
                sections.append(f"- **Verified Update**: {c}")

        if unified.insights.inconsistencies:
            sections.append("")
            sections.append("**What May Be Inconsistent:**")
            for inc in unified.insights.inconsistencies[:4]:
                sections.append(f"- **Cross-Domain Check**: {inc}")

        if unified.insights.risks:
            sections.append("")
            sections.append("**Open Risks & Gaps:**")
            for r in unified.insights.risks[:5]:
                sections.append(f"- **Risk**: {r}")

        if unified.insights.recommended_actions:
            sections.append("")
            sections.append("**Recommended Actions:**")
            for a in unified.insights.recommended_actions[:4]:
                sections.append(f"- **Next Step**: {a}")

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
    """Guarantees NO model (3B/8B/14B/cloud) can falsely claim lack of access when evidence was retrieved.

    Returns (final_text, guardrail_triggered).
    """
    cleaned = (llm_text or "").strip()
    if unified.total_evidence_count <= 0:
        return (cleaned, False)
    if not cleaned or _FORBIDDEN_REFUSAL_RE.search(cleaned):
        return (
            InsightEngine.format_structured_intelligence_report(unified, user_message),
            True,
        )
    return (cleaned, False)
