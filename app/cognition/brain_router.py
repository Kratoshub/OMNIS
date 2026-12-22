"""OMNIS V2 Partitioned Cognitive Architecture — BrainIntentRouter & 8 Isolated Domains.

Transforms OMNIS from a monolithic wake-everything pipeline into a strict
intent-routed cognitive operating system:
  1. omnis_identity       (< 15ms fast-path, zero LLM, curated user-facing OMNIS knowledge)
  2. session_briefing     (< 30ms fast-path, zero LLM, greetings & live OS counters)
  3. document_context     (attached files, Google Docs/Sheets/PDFs, file-centric reasoning)
  4. project_brain        (architecture, repo, dependencies, risks, tasks, health — no Gmail)
  5. google_workspace     (Gmail, Drive, Docs, Sheets, Calendar, Tasks, Forms, Meet — cache first)
  6. second_brain_memory  (personal memories, preferences, history, past decisions)
  7. workflow_studio      (app generation, 9-stage build pipeline, autonomous execution)
  8. general_intelligence (direct LLM coding, research, explanations — zero unrelated scans)

Supports:
  - Single-domain fast paths (< 15ms identity, < 30ms briefing, < 50ms workspace summary)
  - Multi-Domain Bridge (wakes ONLY the 2-3 explicitly referenced domains, never all 8)
  - Follow-Up Continuity (inherits previous_domain for ambiguous follow-up questions)
  - Strict Entity Graph Gate (only activates for explicit human/contact/meeting queries)
  - Per-partition Cache Freshness / TTL / Verification / Source metadata
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from app.identity.service import IDENTITY_RECORD


class BrainDomain(StrEnum):
    OMNIS_IDENTITY = "omnis_identity"
    SESSION_BRIEFING = "session_briefing"
    DOCUMENT_CONTEXT = "document_context"
    PROJECT_BRAIN = "project_brain"
    GOOGLE_WORKSPACE = "google_workspace"
    SECOND_BRAIN_MEMORY = "second_brain_memory"
    WORKFLOW_STUDIO = "workflow_studio"
    GENERAL_INTELLIGENCE = "general_intelligence"


DOMAIN_METADATA: dict[BrainDomain, dict[str, Any]] = {
    BrainDomain.OMNIS_IDENTITY: {
        "label": "OMNIS Identity",
        "allowed_sources": ("identity_registry",),
        "ttl_seconds": 3600,
        "core_state": "idle",
        "description": "Curated, verified, non-confidential user-facing OMNIS identity, mission, capabilities, privacy, and roadmap.",
    },
    BrainDomain.SESSION_BRIEFING: {
        "label": "Session & Briefing",
        "allowed_sources": ("os_counters", "briefing_snapshot"),
        "ttl_seconds": 30,
        "core_state": "idle",
        "description": "Greetings, time-of-day briefings, open approvals, active missions, and workspace health counters.",
    },
    BrainDomain.DOCUMENT_CONTEXT: {
        "label": "Document Context",
        "allowed_sources": ("user_attachments", "active_project_summary"),
        "ttl_seconds": 300,
        "core_state": "thinking",
        "description": "Uploaded files, attached Google Docs/Sheets/Emails, and file-centric comprehension.",
    },
    BrainDomain.PROJECT_BRAIN: {
        "label": "Project Brain",
        "allowed_sources": ("project_brain", "repository_index", "knowledge_graph", "project_tasks"),
        "ttl_seconds": 120,
        "core_state": "thinking",
        "description": "Project architecture, dependencies, files, risks, technical debt, decisions, and tasks.",
    },
    BrainDomain.GOOGLE_WORKSPACE: {
        "label": "Google Workspace",
        "allowed_sources": ("google_cache", "google_live_api"),
        "ttl_seconds": 120,
        "core_state": "memory_retrieval",
        "description": "Encrypted local cache + live Google Gmail, Calendar, Drive, Docs, Sheets, Forms, and Tasks.",
    },
    BrainDomain.SECOND_BRAIN_MEMORY: {
        "label": "Second Brain Memory",
        "allowed_sources": ("memory_bank", "conversation_history"),
        "ttl_seconds": 60,
        "core_state": "memory_retrieval",
        "description": "Approved personal memories, preferences, long-term knowledge, and chronological decisions.",
    },
    BrainDomain.WORKFLOW_STUDIO: {
        "label": "Workflow Studio",
        "allowed_sources": ("workflow_engine", "project_brain", "planning_service"),
        "ttl_seconds": 30,
        "core_state": "workflow_running",
        "description": "9-stage full-stack app generation, autonomous build pipelines, verification, and launch.",
    },
    BrainDomain.GENERAL_INTELLIGENCE: {
        "label": "General Intelligence",
        "allowed_sources": ("local_llm", "conversation_history"),
        "ttl_seconds": 0,
        "core_state": "thinking",
        "description": "Direct local LLM reasoning for coding, explanations, research, and brainstorming.",
    },
}


@dataclass(frozen=True)
class PartitionCacheTag:
    domain: str
    fresh: bool
    ttl_seconds: int
    age_seconds: float | None
    verified: bool
    source: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "domain": self.domain,
            "fresh": self.fresh,
            "ttl_seconds": self.ttl_seconds,
            "age_seconds": round(self.age_seconds, 2) if self.age_seconds is not None else None,
            "verified": self.verified,
            "source": self.source,
        }


@dataclass(frozen=True)
class BrainRouteDecision:
    primary_domain: BrainDomain
    secondary_domains: tuple[BrainDomain, ...] = ()
    fast_path: bool = False
    confidence: float = 0.9
    reason: str = ""
    allowed_sources: tuple[str, ...] = ()
    entity_graph_allowed: bool = False
    requires_llm: bool = True
    route_ms: float = 0.0
    inherited_from_previous: bool = False
    cache: dict[str, Any] = field(default_factory=dict)

    @property
    def active_domains(self) -> frozenset[BrainDomain]:
        return frozenset((self.primary_domain, *self.secondary_domains))

    @property
    def domain_label(self) -> str:
        return str(DOMAIN_METADATA[self.primary_domain]["label"])

    @property
    def execution_mode(self) -> str:
        if self.fast_path:
            return "Fast Path"
        if self.primary_domain == BrainDomain.GENERAL_INTELLIGENCE and not self.secondary_domains:
            return "Direct Reasoning"
        return "Retrieved + Reasoned"

    def allows(self, domain: BrainDomain) -> bool:
        return domain in self.active_domains

    def as_dict(self) -> dict[str, Any]:
        return {
            "primary_domain": self.primary_domain.value,
            "domain_label": self.domain_label,
            "secondary_domains": [d.value for d in self.secondary_domains],
            "secondary_labels": [str(DOMAIN_METADATA[d]["label"]) for d in self.secondary_domains],
            "fast_path": self.fast_path,
            "execution_mode": self.execution_mode,
            "confidence": round(self.confidence, 3),
            "reason": self.reason,
            "allowed_sources": list(self.allowed_sources),
            "entity_graph_allowed": self.entity_graph_allowed,
            "requires_llm": self.requires_llm,
            "route_ms": round(self.route_ms, 2),
            "inherited_from_previous": self.inherited_from_previous,
            "core_state": str(DOMAIN_METADATA[self.primary_domain]["core_state"]),
            "cache": self.cache,
        }


class PartitionCacheRegistry:
    """Tracks freshness, TTL, verification status, and source provenance per Brain Partition."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stamps: dict[tuple[str, str], tuple[float, str, bool]] = {}

    def record(self, user_id: str, domain: BrainDomain, *, source: str, verified: bool = True) -> PartitionCacheTag:
        ttl = int(DOMAIN_METADATA[domain]["ttl_seconds"])
        now = time.time()
        with self._lock:
            self._stamps[(user_id, domain.value)] = (now, source, verified)
        return PartitionCacheTag(
            domain=domain.value,
            fresh=True,
            ttl_seconds=ttl,
            age_seconds=0.0,
            verified=verified,
            source=source,
        )

    def inspect(
        self,
        user_id: str,
        domain: BrainDomain,
        *,
        external_timestamp_iso: str | None = None,
        default_source: str = "partition_cache",
    ) -> PartitionCacheTag:
        ttl = int(DOMAIN_METADATA[domain]["ttl_seconds"])
        if external_timestamp_iso:
            try:
                dt = datetime.fromisoformat(external_timestamp_iso.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=UTC)
                age = max(0.0, (datetime.now(UTC) - dt).total_seconds())
                return PartitionCacheTag(
                    domain=domain.value,
                    fresh=age <= ttl if ttl > 0 else True,
                    ttl_seconds=ttl,
                    age_seconds=age,
                    verified=True,
                    source=default_source,
                )
            except ValueError:
                pass
        with self._lock:
            entry = self._stamps.get((user_id, domain.value))
        if entry is None:
            return PartitionCacheTag(
                domain=domain.value,
                fresh=domain == BrainDomain.OMNIS_IDENTITY,
                ttl_seconds=ttl,
                age_seconds=0.0 if domain == BrainDomain.OMNIS_IDENTITY else None,
                verified=domain == BrainDomain.OMNIS_IDENTITY,
                source=default_source,
            )
        ts, src, verified = entry
        age = max(0.0, time.time() - ts)
        return PartitionCacheTag(
            domain=domain.value,
            fresh=age <= ttl if ttl > 0 else True,
            ttl_seconds=ttl,
            age_seconds=age,
            verified=verified,
            source=src,
        )


class OMNISIdentityPartition:
    """Domain 1: Curated, verified, non-confidential E2E OMNIS knowledge (< 15ms, zero LLM).

    Contains strictly user-friendly product knowledge synchronized from IdentityService.
    Never exposes internal secrets, API keys, tokens, file paths, or private user data.
    """

    def __init__(self, identity_service=None) -> None:
        self._identity = identity_service

    def _record(self) -> dict[str, Any]:
        if self._identity is not None:
            try:
                rec = self._identity.get()
                if isinstance(rec, dict) and rec.get("creator"):
                    return rec
            except Exception:  # noqa: BLE001 - safe immutable fallback
                pass
        return IDENTITY_RECORD

    def answer(self, message: str) -> dict[str, Any]:
        rec = self._record()
        creator = rec.get("creator") or IDENTITY_RECORD["creator"]
        creator_name = str(creator.get("name") or "Siva Balaji")
        creator_role = str(creator.get("role") or "Creator, Founder and Principal Architect")
        project_name = str(rec.get("project_name") or "OMNIS")
        meaning = str(rec.get("project_meaning") or IDENTITY_RECORD["project_meaning"])
        origin = str(rec.get("project_origin") or IDENTITY_RECORD["project_origin"])
        vision = str(rec.get("project_vision") or IDENTITY_RECORD["project_vision"])
        mission = str(rec.get("project_mission") or IDENTITY_RECORD["project_mission"])

        low = message.strip().lower()

        if re.search(r"\b(creator|created|founder|founded|built|made|inventor|who\s+(?:owns|developed|designed))\b", low):
            text = (
                f"### {project_name} Origin & Creator\n"
                f"**{project_name}** was created by **{creator_name}** ({creator_role}).\n\n"
                f"**Verified Identity Details:**\n"
                f"- **Creator**: {creator_name} — {creator_role}\n"
                f"- **Meaning**: {meaning}\n"
                f"- **Mission**: {mission}\n"
                f"- **Vision**: {vision}"
            )
            topic = "creator"
        elif re.search(r"\b(meaning|stand\s+for|acronym|full\s+form|name\s+mean)\b", low):
            text = (
                f"### Meaning of {project_name}\n"
                f"{meaning}\n\n"
                f"**Identity Foundations:**\n"
                f"- **Origin**: {origin}\n"
                f"- **Creator**: {creator_name} ({creator_role})\n"
                f"- **Vision**: {vision}"
            )
            topic = "meaning"
        elif re.search(r"\b(privac|secur|safe|encrypt|offline|local[- ]first|data\s+protect|trust)\b", low):
            text = (
                f"### {project_name} V2 Privacy & Security Architecture\n"
                f"{project_name} is built local-first so your private projects, memories, and workspace credentials stay under your control.\n\n"
                f"**Core Protections:**\n"
                f"- **Local-First Inference**: Runs local AI models directly on your machine through Ollama with zero mandatory cloud dependency.\n"
                f"- **Encrypted Credential Vault**: OAuth tokens and sensitive workspace state are encrypted at rest with OS-bound protection.\n"
                f"- **Mandatory Approval Gates**: {project_name} never auto-sends emails, never silently deletes files, and pauses every external write action for explicit confirmation.\n"
                f"- **Partitioned Brain Isolation**: Domain-scoped routing keeps personal memories, project code, and Google Workspace strictly isolated unless you bridge them."
            )
            topic = "privacy"
        elif re.search(r"\b(version|release|v2|roadmap|upcoming|future|what.?s\s+new)\b", low):
            text = (
                f"### {project_name} V2 Release & Evolution\n"
                f"You are running **{project_name} V2** — a Local-First Personal Intelligence Operating Environment.\n\n"
                f"**Core V2 Architecture:**\n"
                f"- **Living Intelligence Core**: Real-time reactive visual core reflecting cognitive state (Idle, Listening, Thinking, Memory Retrieval, Workflow Execution, Approval, Error).\n"
                f"- **Partitioned Cognitive Brain**: 8 strictly isolated intelligence domains routed upfront for low-latency, high-reliability responses.\n"
                f"- **Project Brain & Second Brain**: Deep repository understanding, knowledge graph, risk tracking, and user-approved long-term memory.\n"
                f"- **9-Stage Workflow Studio**: Guided Idea → Plan → Architecture → Database → Backend → Frontend → Testing → Verification → Launch.\n"
                f"- **Google Workspace Intelligence**: Approval-gated Gmail, Calendar, Drive, Docs, Sheets, Forms, and Tasks intelligence.\n\n"
                f"**Upcoming Roadmap:**\n"
                f"- **Hybrid Multi-Model Routing**: Seamless local Ollama + optional user-configured cloud providers.\n"
                f"- **Voice & Ambient Autonomy**: Natural voice input and deeper desktop workflow automation with human-in-the-loop safety."
            )
            topic = "version_roadmap"
        else:
            text = (
                f"### {project_name} — Personal Intelligence Operating Environment\n"
                f"{origin}\n\n"
                f"**Identity & Mission:**\n"
                f"- **Creator**: {creator_name} ({creator_role})\n"
                f"- **Meaning**: {meaning}\n"
                f"- **Mission**: {mission}\n\n"
                f"**What {project_name} Can Do:**\n"
                f"- **Project Brain**: Understands your repositories, architecture, dependencies, open tasks, and risks.\n"
                f"- **Workflow Studio**: Plans, generates, tests, verifies, and launches full-stack applications across 9 stages.\n"
                f"- **Second Brain Memory**: Remembers your preferences, decisions, and context with explicit user approval.\n"
                f"- **Google Workspace Intelligence**: Summarizes emails, meetings, Docs, Sheets, Forms, and Tasks while gating all external actions behind approval.\n"
                f"- **Local-First Privacy**: Runs locally through Ollama with encrypted local storage and strict domain isolation."
            )
            topic = "overview"

        return {
            "message": text,
            "topic": topic,
            "identity": rec,
            "memories": [{
                "id": f"omnis-identity-{topic}",
                "kind": "identity",
                "type": "identity_registry",
                "source": "identity_registry",
                "content": f"{project_name} verified identity ({topic}) — Creator: {creator_name}",
                "score": 1.0,
            }],
            "evidence": {
                "evidence_count": 1,
                "identity": [rec],
            },
            "verification": {
                "verification_passed": True,
                "verification_result": "verified",
                "risk_level": "low",
                "source": "identity_registry",
                "confidence": 0.99,
                "reason": "Answered directly from OMNIS Identity Partition (< 15ms fast path).",
            },
        }


class BrainIntentRouter:
    """Front-door cognitive router executing BEFORE ConversationBrain, EntityGraph, Memory, Google, or Ollama."""

    # Domain 1: OMNIS Identity patterns (natural variations including "u", "ur", "yourself", and common typos like "cretor")
    _IDENTITY_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(r"\bwho\s+(?:is\s+(?:the\s+)?|was\s+(?:the\s+)?|are\s+(?:the\s+)?)?(?:cre[ae]?t[eo]?r|founde?r|mak[eo]?r|build[eo]?r|author|invent[eo]?r|develope?r|owner)\s+(?:of\s+)?(?:you|u|ur|your|omnis)\b", re.IGNORECASE),
        re.compile(r"\bwho\s+(?:cre[ae]?t[eo]?d|made|built|founded|developed|designed|invented|owns)\s+(?:you|u|omnis)\b", re.IGNORECASE),
        re.compile(r"\b(?:who|what)\s+(?:are|r)\s+(?:you|u)\b(?!\s+(?:doing|working|up\s+to|thinking|running|building|analyzing|watching|planning))", re.IGNORECASE),
        re.compile(r"\b(?:what|who)\s+is\s+omnis\b", re.IGNORECASE),
        re.compile(r"\bwhat\s+(?:is\s+your\s+name|does\s+omnis\s+(?:mean|stand\s+for)|is\s+omnis.?\s*(?:mission|vision|origin|meaning|purpose|version|roadmap|architecture|privacy))\b", re.IGNORECASE),
        re.compile(r"\b(?:tell\s+me\s+about\s+(?:yourself|urself|omnis)|introduce\s+yourself)\b", re.IGNORECASE),
        re.compile(r"\b(?:what\s+can\s+(?:you|u|omnis)\s+do|what\s+are\s+(?:your|omnis.?s?)\s+capabilities|how\s+can\s+(?:you|u)\s+help)\b", re.IGNORECASE),
        re.compile(r"\b(?:which|what)\s+version\s+(?:of\s+omnis|are\s+you|is\s+this)\b", re.IGNORECASE),
        re.compile(r"\b(?:is\s+omnis\s+(?:private|secure|local|offline)|how\s+does\s+omnis\s+protect\s+my\s+(?:data|privacy)|explain\s+omnis\s+(?:v?\d+(?:\.\d+)?\s+)?(?:privacy|security|architecture|design))\b", re.IGNORECASE),
    )

    # Domain 2: Session & Briefing patterns
    _GREETING_EXACT: frozenset[str] = frozenset({
        "hi", "hii", "hiii", "hello", "hey", "heyy", "yo", "sup",
        "good morning", "good afternoon", "good evening", "good night",
        "are you there", "morning", "evening", "afternoon",
    })
    _BRIEFING_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(r"\b(?:daily\s+briefing|morning\s+briefing|afternoon\s+briefing|evening\s+briefing|status\s+report|system\s+status|what\s+is\s+happening\s+right\s+now|where\s+did\s+we\s+leave\s+off|what\s+should\s+i\s+focus\s+on\s+today)\b", re.IGNORECASE),
        re.compile(r"\b(?:what\s+(?:are|r)\s+(?:you|u)\s+(?:doing|working\s+on|up\s+to)|what(?:'s|s|\s+is)\s+(?:going\s+on|happening|new|up)|does\s+anything\s+need\s+my\s+attention|anything\s+(?:need(?:s|ing)?\s+(?:my\s+)?attention|urgent|pending|important|i\s+should\s+know)|need\s+anything\s+from\s+me|how\s+are\s+things\s+looking)\b", re.IGNORECASE),
        re.compile(r"\b(?:pending\s+approvals?|any\s+approvals?|how\s+many\s+(?:approvals|missions|tasks|projects))\b", re.IGNORECASE),
    )

    # Domain 3: Document Context patterns
    _DOCUMENT_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(r"\b(?:from\s+this\s+(?:document|doc|sheet|spreadsheet|pdf|file|attachment)|attached\s+(?:document|file|pdf|sheet|email)|summarize\s+this\s+(?:document|pdf|file|sheet|doc)|what\s+did\s+(?:you|u)\s+understand\s+from\s+this)\b", re.IGNORECASE),
    )

    # Domain 4: Project Brain patterns
    _PROJECT_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(r"\b(?:this|the|my|active|current)\s+(?:project|repo|repository|codebase|code\s+base|workspace)\b", re.IGNORECASE),
        re.compile(r"\b(?:project\s+(?:brain|health|risks?|records?|progress)|technical\s+debt|knowledge\s+graph|(?:my|this|the|project|repo|codebase)\s+architecture|architectural\s+decisions?|dependencies|requirements?|implementation|feature\s+[a-z0-9_-]+|what\s+calls|who\s+calls|what\s+depends\s+on|what\s+breaks\s+if|where\s+is\s+.+\s+implemented|conflicting\s+(?:database|backend|frontend|deployment))\b", re.IGNORECASE),
        re.compile(r"\b(?:what\s+projects?\s+(?:have\s+i|do\s+i|need(?:s|ing)?\s+attention)|which\s+projects?\s+need|list\s+(?:my\s+)?projects?)\b", re.IGNORECASE),
        re.compile(r"\b(?:technical\s+lead|executive\s+briefing|stopped\s+working\s+for\s+\d+\s+days|evidence\s+items?|verified\s+evidence|cannot\s+verify|across\s+at\s+least\s+2\s+different\s+evidence\s+sources|patterns?\s+can\s+you\s+identify)\b", re.IGNORECASE),
    )

    # Domain 5: Google Workspace patterns
    _GOOGLE_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(r"\bgoogle\s+(?:workspace|suite|drive|docs?|sheets?|forms?|calendar|tasks?|maps?|meet|contacts?|sync)\b", re.IGNORECASE),
        re.compile(r"\breschedule\s+(?:(?:a\s+)?(?:meeting|event|call)\s+)?['\"][^'\"]+['\"]", re.IGNORECASE),
        re.compile(r"\b(?:gmail|my\s+(?:current\s+)?(?:inbox|e?mails?|calendar|schedule|agenda|meetings?|drive|google\s+docs?|tasks?|to[- ]?dos?)|(?:today(?:'s)?|this\s+week(?:'s)?|tomorrow(?:'s)?)\s+(?:calendar|schedule|agenda|meetings?|events?|tasks?|to[- ]?dos?)|(?:anything|what(?:'s|\s+is))\s+(?:on\s+(?:my\s+)?)?(?:calendar|schedule|agenda|to[- ]?do\s+list)|(?:do\s+i\s+have|are\s+there)\s+(?:any\s+)?(?:unread\s+|important\s+|new\s+|upcoming\s+|open\s+|pending\s+)?(?:e?mails?|meetings?|events?|appointments?|calls?|tasks?|to[- ]?dos?)|what\s+(?:meetings?|events?|appointments?|calls?|tasks?|to[- ]?dos?)\s+(?:are\s+there|do\s+i\s+have|are\s+(?:left|open|pending|remaining))|(?:open|pending|remaining|current)\s+(?:tasks?|to[- ]?dos?)|to[- ]?do\s+list|(?:how\s+many|any|count\s+of)\s+(?:unread\s+|important\s+|new\s+|synced\s+|upcoming\s+|open\s+|pending\s+)?(?:e?mails?|meetings?|events?|docs?|sheets?|forms?|drive\s+files?|tasks?|to[- ]?dos?)|(?:check|show|list|read|summarize|tell\s+me\s+about)\s+(?:my\s+)?(?:unread\s+|important\s+|latest\s+|recent\s+|today(?:'s)?\s+|upcoming\s+|open\s+|pending\s+)?(?:e?mails?|inbox|calendar|schedule|agenda|meetings?|events?|google\s+docs?|sheets?|forms?|drive|tasks?|to[- ]?dos?)|unread\s+e?mails?|important\s+e?mails?|project[- ]related\s+e?mails?|e?mails?\s+and\s+documents?|between\s+e?mails?|mentioned\s+in\s+e?mails?|documents?\s+that\s+affect|upcoming\s+(?:meetings?|events?)|meetings?\s+(?:today|tomorrow|this\s+week)|events?\s+(?:today|tomorrow|this\s+week)|schedule\s+(?:a\s+)?(?:meeting|event|call)|reschedule\s+(?:meeting|event)|(?:send|draft)\s+(?:an?\s+)?e?mail\s+to|(?:add|create|schedule|register|complete|finish)\s+(?:a\s+|new\s+)?(?:google\s+)?(?:task|to[- ]?do)|remind\s+me\s+to\b|traffic\s+to|commute\s+to)\b", re.IGNORECASE),
    )

    # Domain 6: Second Brain Memory patterns
    _MEMORY_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(r"\b(?:second\s+brain|memory\s+bank|memor(?:y|ies)|what\s+do\s+you\s+(?:know\s+about\s+me|remember)|remember\s+that|recall\s+what\s+i\s+(?:told|said|shared)|what\s+is\s+my\s+name|who\s+am\s+i|my\s+(?:workflow\s+)?preferences?|what\s+did\s+i\s+(?:tell\s+you|decide|work\s+on))\b", re.IGNORECASE),
    )

    # Domain 7: Workflow Studio patterns
    _WORKFLOW_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(r"^(?:please\s+)?(?:build|create|generate|develop|make|scaffold|launch)\s+(?:a|an|me\s+a|me\s+an)?\s*(?:full[- ]?stack\s+)?(?:[\w-]+\s+){0,4}(?:app|application|website|web\s+app|platform|crm|dashboard|portal|store|saas|system|tool|workflow|game|tracker)\b", re.IGNORECASE),
        re.compile(r"\b(?:help\s+me\s+(?:build|launch|start|create)\s+(?:my|a|an)\s+(?:startup|company|business|product|saas|app|project))\b", re.IGNORECASE),
        re.compile(r"\b(?:workflow\s+studio|workflows?|9[- ]stage|autonomous\s+workflow|update\s+our\s+plan|step[- ]by[- ]step\s+(?:engineering|implementation|build|development|project)\s+plan|create\s+an\s+implementation\s+plan)\b", re.IGNORECASE),
    )

    # Explicit human / contact / relationship triggers for Entity Graph (ONLY these may wake Entity Graph!)
    _ENTITY_GRAPH_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(r"\b(?:prep(?:are)?\s+me\s+for\s+(?:my\s+)?(?:call|meeting|chat)\s+with)\b", re.IGNORECASE),
        re.compile(r"\b(?:did|has)\s+[A-Z]?[a-z]{2,}\s+(?:email|mail|message|reply|get\s+back|respond|reach\s+out|write)\b", re.IGNORECASE),
        re.compile(r"\b(?:emails?\s+from|messages?\s+from|meeting\s+with|call\s+with|dossier\s+(?:on|for)|context\s+on)\s+[A-Za-z]{2,}\b", re.IGNORECASE),
    )

    # Short ambiguous follow-up patterns (including back-reference pronouns like "used for it", "why did it fail")
    _FOLLOWUP_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(r"^(?:and\s+)?(?:what\s+about|what\s+are\s+the\s+(?:biggest\s+)?(?:risks?|gaps?|next\s+steps?|trade-?offs?)|which\s+(?:risk|issue|item|one)\s+should|explain\s+(?:that|this|point|more)|go\s+deeper|tell\s+me\s+more|summarize\s+(?:that|this|it)|turn\s+(?:that|this)\s+into|extract\s+action\s+items|identify\s+key\s+risks)\b", re.IGNORECASE),
        re.compile(r"\b(?:based\s+on\s+(?:this|that|the\s+above)\s+(?:analysis|answer|summary|report|info)|(?:used|built|made|written)\s+for\s+(?:it|that|this)|(?:tech\s*stack|technology\s+stack|stack|architecture|files?|status|errors?|reason|framework|language|database|backend|frontend)\s+(?:of|for|in)\s+(?:it|that|this)|its\s+(?:tech\s*stack|stack|architecture|files?|status|errors?|code|framework|language|database|backend|frontend)|why\s+did\s+(?:it|that)\s+fail|how\s+does\s+(?:it|that)\s+work|what(?:'s|\s+is)\s+(?:in|wrong\s+with)\s+(?:it|that)|can\s+(?:you|u)\s+(?:fix|run|launch|open|explain|inspect)\s+(?:it|that))\b", re.IGNORECASE),
    )

    def __init__(self, identity_service=None) -> None:
        self.identity_partition = OMNISIdentityPartition(identity_service=identity_service)
        self.cache_registry = PartitionCacheRegistry()
        self._lock = threading.Lock()
        self._last_domain: dict[tuple[str, str], BrainDomain] = {}
        self._route_counts: dict[str, int] = {d.value: 0 for d in BrainDomain}

    def remember_domain(self, user_id: str, conversation_id: str | None, domain: BrainDomain) -> None:
        if not conversation_id:
            return
        with self._lock:
            if len(self._last_domain) > 512:
                # Evict oldest quarter
                for key in list(self._last_domain.keys())[:128]:
                    self._last_domain.pop(key, None)
            self._last_domain[(user_id, conversation_id)] = domain

    def previous_domain(self, user_id: str, conversation_id: str | None) -> BrainDomain | None:
        if not conversation_id:
            return None
        with self._lock:
            return self._last_domain.get((user_id, conversation_id))

    def _record_stat(self, domain: BrainDomain) -> None:
        with self._lock:
            self._route_counts[domain.value] = self._route_counts.get(domain.value, 0) + 1

    def partition_status(self, user_id: str) -> dict[str, Any]:
        with self._lock:
            counts = dict(self._route_counts)
        partitions = []
        for dom in BrainDomain:
            meta = DOMAIN_METADATA[dom]
            cache_tag = self.cache_registry.inspect(user_id, dom)
            partitions.append({
                "id": dom.value,
                "label": meta["label"],
                "description": meta["description"],
                "allowed_sources": list(meta["allowed_sources"]),
                "core_state": meta["core_state"],
                "route_count": counts.get(dom.value, 0),
                "cache": cache_tag.as_dict(),
            })
        return {
            "router": "BrainIntentRouter v2",
            "total_domains": len(BrainDomain),
            "partitions": partitions,
        }

    @staticmethod
    def _matches_any(text: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
        return any(p.search(text) for p in patterns)

    @staticmethod
    def _compute_allowed_sources(
        primary: BrainDomain,
        secondary: tuple[BrainDomain, ...],
        entity_graph_allowed: bool,
    ) -> tuple[str, ...]:
        seen: list[str] = []
        for dom in (primary, *secondary):
            for src in DOMAIN_METADATA[dom]["allowed_sources"]:
                if src not in seen:
                    seen.append(src)
        if entity_graph_allowed and "entity_graph" not in seen:
            seen.append("entity_graph")
        return tuple(seen)

    def route(
        self,
        message: str,
        *,
        user_id: str = "desktop-user",
        conversation_id: str | None = None,
        has_attachments: bool = False,
        project_names: list[str] | None = None,
        previous_domain: BrainDomain | None = None,
    ) -> BrainRouteDecision:
        t0 = time.perf_counter()
        raw = message.strip()
        low = raw.lower()
        norm = " ".join(re.sub(r"[^\w\s]", " ", low).split())

        prev = previous_domain or self.previous_domain(user_id, conversation_id)

        def _finish(
            primary: BrainDomain,
            secondary: list[BrainDomain] | tuple[BrainDomain, ...] = (),
            *,
            fast_path: bool,
            confidence: float,
            reason: str,
            entity_graph_allowed: bool = False,
            requires_llm: bool = True,
            inherited: bool = False,
        ) -> BrainRouteDecision:
            sec_tuple = tuple(dict.fromkeys(d for d in secondary if d != primary))
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            allowed = self._compute_allowed_sources(primary, sec_tuple, entity_graph_allowed)
            cache_tag = self.cache_registry.inspect(user_id, primary).as_dict()
            self._record_stat(primary)
            self.remember_domain(user_id, conversation_id, primary)
            return BrainRouteDecision(
                primary_domain=primary,
                secondary_domains=sec_tuple,
                fast_path=fast_path,
                confidence=confidence,
                reason=reason,
                allowed_sources=allowed,
                entity_graph_allowed=entity_graph_allowed,
                requires_llm=requires_llm,
                route_ms=elapsed_ms,
                inherited_from_previous=inherited,
                cache=cache_tag,
            )

        # 1. Domain 3 (Document Context) — highest priority when attachments are explicitly provided
        if has_attachments:
            sec: list[BrainDomain] = []
            if self._matches_any(raw, self._PROJECT_PATTERNS):
                sec.append(BrainDomain.PROJECT_BRAIN)
            return _finish(
                BrainDomain.DOCUMENT_CONTEXT,
                sec,
                fast_path=False,
                confidence=0.98,
                reason="User attached document/file context; isolated to Document Context partition.",
                entity_graph_allowed=False,
                requires_llm=True,
            )

        # 2. Domain 1 (OMNIS Identity) — deterministic < 15ms fast path, zero LLM, zero Gmail/EntityGraph
        if self._matches_any(raw, self._IDENTITY_PATTERNS):
            return _finish(
                BrainDomain.OMNIS_IDENTITY,
                fast_path=True,
                confidence=0.99,
                reason="Matched verified OMNIS Identity partition (zero LLM, zero cross-domain scan).",
                entity_graph_allowed=False,
                requires_llm=False,
            )

        # 3. Domain 2 (Session & Briefing) — deterministic < 30ms fast path, zero LLM
        if norm in self._GREETING_EXACT or (
            len(norm.split()) <= 3
            and any(norm == g or norm.startswith(g + " omnis") for g in self._GREETING_EXACT)
        ):
            return _finish(
                BrainDomain.SESSION_BRIEFING,
                fast_path=True,
                confidence=0.99,
                reason="Matched Session & Briefing fast path (greeting).",
                entity_graph_allowed=False,
                requires_llm=False,
            )
        if self._matches_any(raw, self._BRIEFING_PATTERNS) and not self._matches_any(raw, self._GOOGLE_PATTERNS):
            return _finish(
                BrainDomain.SESSION_BRIEFING,
                fast_path=True,
                confidence=0.95,
                reason="Matched Session & Briefing fast path (live OS status).",
                entity_graph_allowed=False,
                requires_llm=False,
            )

        # Detect all candidate domains for Single-Domain vs Multi-Domain Bridge
        # Universal structural rule: a single-word project name (like "Amazon", "Portfolio", "Hospital", "Music")
        # must NEVER hijack general world/shopping/travel/learning/recommendation questions unless the user
        # also includes an explicit project/code/workspace cue (e.g. "my Amazon project", "Amazon repo", "architecture").
        has_explicit_project_cue = bool(re.search(
            r"\b(?:project|repo|repository|codebase|code|files?|stack|architecture|backend|frontend|"
            r"workflow|launch|deploy|errors?|bugs?|tests?|database|api|routes?|deps?|dependencies)\b",
            low,
        ))
        mentions_named_project = False
        for name in (project_names or []):
            nm = str(name or "").strip().lower()
            if len(nm) < 3:
                continue
            if not re.search(rf"\b{re.escape(nm)}\b", low):
                continue
            is_single_common_word = (" " not in nm and "-" not in nm and "_" not in nm and nm.isalpha())
            possessive_ref = bool(re.search(rf"\b(?:my|our|the)\s+{re.escape(nm)}\b", low))
            if is_single_common_word and not has_explicit_project_cue and not possessive_ref:
                continue
            mentions_named_project = True
            break
        is_doc = self._matches_any(raw, self._DOCUMENT_PATTERNS)
        is_google = self._matches_any(raw, self._GOOGLE_PATTERNS)
        is_project = self._matches_any(raw, self._PROJECT_PATTERNS) or mentions_named_project
        is_memory = self._matches_any(raw, self._MEMORY_PATTERNS)
        is_workflow = self._matches_any(raw, self._WORKFLOW_PATTERNS)
        is_entity_contact = self._matches_any(raw, self._ENTITY_GRAPH_PATTERNS)

        # 4. Document Context by explicit prompt reference (e.g. follow-up "summarize this document")
        if is_doc:
            sec = [BrainDomain.PROJECT_BRAIN] if is_project else []
            return _finish(
                BrainDomain.DOCUMENT_CONTEXT,
                sec,
                fast_path=False,
                confidence=0.93,
                reason="Matched Document Context reasoning on referenced file/document.",
                entity_graph_allowed=False,
                requires_llm=True,
            )

        # 5. Multi-Domain Bridge & Primary Domain Selection
        # Explicit Workflow build/generation takes primary unless combined with Google first
        # Multi-Domain Executive / Cross-Source Synthesis triggers (bridge all relevant domains!)
        is_executive_all_domains = bool(
            re.search(
                r"\b(?:technical\s+lead|executive\s+briefing|evidence\s+items?|across\s+at\s+least\s+2\s+different\s+evidence\s+sources|patterns?\s+can\s+you\s+identify|stopped\s+working\s+for\s+\d+\s+days|underrepresented\s+in\s+project\s+brain|hidden\s+risks?|all\s+available\s+evidence)\b",
                low,
            )
        )
        if is_executive_all_domains:
            return _finish(
                BrainDomain.PROJECT_BRAIN,
                [BrainDomain.GOOGLE_WORKSPACE, BrainDomain.SECOND_BRAIN_MEMORY, BrainDomain.WORKFLOW_STUDIO],
                fast_path=False,
                confidence=0.95,
                reason="Executive Multi-Domain Bridge across Project Brain, Google Workspace, Memory, and Workflow Studio.",
                entity_graph_allowed=False,
                requires_llm=True,
            )

        # Explicit Second Brain / personal recall queries take priority over accidental "workflow"/"architecture" words
        if is_memory and not is_google and re.search(
            r"\b(?:search\s+my\s+second\s+brain|what\s+did\s+i\s+tell\s+you|recall\s+what\s+i\s+told\s+you|my\s+(?:workflow\s+)?preferences?)\b",
            low,
        ):
            return _finish(
                BrainDomain.SECOND_BRAIN_MEMORY,
                fast_path=False,
                confidence=0.95,
                reason="Explicit Second Brain / personal memory recall query.",
                entity_graph_allowed=False,
                requires_llm=True,
            )

        is_explicit_build_or_plan = is_workflow and bool(
            re.match(r"^(?:please\s+)?(?:build|create|generate|develop|make|scaffold|launch)\b", low)
        )
        if (
            is_project
            and (is_google or is_memory or is_workflow)
            and not is_explicit_build_or_plan
            and not re.match(r"^(?:please\s+)?(?:check|search|show)\s+(?:my\s+)?(?:google|emails?|mails?|gmail|inbox|calendar|drive|docs?)\b", low)
        ):
            sec: list[BrainDomain] = []
            if is_google:
                sec.append(BrainDomain.GOOGLE_WORKSPACE)
            if is_memory:
                sec.append(BrainDomain.SECOND_BRAIN_MEMORY)
            if is_workflow:
                sec.append(BrainDomain.WORKFLOW_STUDIO)
            return _finish(
                BrainDomain.PROJECT_BRAIN,
                sec,
                fast_path=False,
                confidence=0.95,
                reason=f"Multi-Domain Bridge: Project Brain + {', '.join(d.value for d in sec)}.",
                entity_graph_allowed=is_entity_contact,
                requires_llm=True,
            )

        # Task Coaching / Planning / Resource Discovery -> route to General Intelligence (LLM + Live Web Resources),
        # NEVER trap inside Google Workspace read-only task-list fast-path!
        is_task_coaching = bool(re.search(
            r"\b(?:help\s+me\s+(?:complete|finish|do|with|plan|start|learn)|how\s+(?:do\s+i|can\s+i|to)\s+(?:complete|finish|accomplish|learn|prepare\s+for)|"
            r"step[- ]by[- ]step|find\s+(?:the\s+best\s+|all\s+)?(?:necessary\s+)?resources|resources\s+(?:for|to)\b|"
            r"(?:action|study|learning|workout|training)\s+plan|roadmap\s+for|guide\s+me\s+(?:through|on))\b",
            low,
        ))
        if is_task_coaching and not is_project and not is_workflow:
            return _finish(
                BrainDomain.GENERAL_INTELLIGENCE,
                fast_path=False,
                confidence=0.95,
                reason="Task coaching & resource planning — routed to Frontier/Local LLM + Live Web Resources.",
                entity_graph_allowed=False,
                requires_llm=True,
            )

        if is_google:
            sec = []
            if is_project:
                sec.append(BrainDomain.PROJECT_BRAIN)
            if is_workflow:
                sec.append(BrainDomain.WORKFLOW_STUDIO)
            if is_memory:
                sec.append(BrainDomain.SECOND_BRAIN_MEMORY)
            is_google_fast = not sec and not is_entity_contact and not re.search(
                r"\b(compare|analyze|analyse|audit|review|evaluate|explain|strategy|why|what\s+changed|inconsistent|what\s+should\s+i\s+do\s+next)\b", low,
            )
            return _finish(
                BrainDomain.GOOGLE_WORKSPACE,
                sec,
                fast_path=is_google_fast,
                confidence=0.96 if not sec else 0.93,
                reason=(
                    f"Multi-Domain Bridge: Google Workspace + {', '.join(d.value for d in sec)}."
                    if sec
                    else "Isolated to Google Workspace partition (encrypted cache first)."
                ),
                entity_graph_allowed=is_entity_contact,
                requires_llm=not is_google_fast,
            )

        if is_entity_contact:
            sec = [BrainDomain.GOOGLE_WORKSPACE]
            if is_project:
                sec.append(BrainDomain.PROJECT_BRAIN)
            return _finish(
                BrainDomain.GOOGLE_WORKSPACE,
                sec,
                fast_path=False,
                confidence=0.92,
                reason="Explicit person/contact relationship query; Entity Graph authorized.",
                entity_graph_allowed=True,
                requires_llm=False,
            )

        if is_workflow:
            sec = [BrainDomain.PROJECT_BRAIN] if is_project else []
            return _finish(
                BrainDomain.WORKFLOW_STUDIO,
                sec,
                fast_path=False,
                confidence=0.95,
                reason="Routed to Workflow Studio partition (build / planning pipeline).",
                entity_graph_allowed=False,
                requires_llm=True,
            )

        if is_memory:
            sec = [BrainDomain.PROJECT_BRAIN] if is_project else []
            return _finish(
                BrainDomain.SECOND_BRAIN_MEMORY,
                sec,
                fast_path=False,
                confidence=0.94,
                reason="Isolated to Second Brain Memory partition.",
                entity_graph_allowed=False,
                requires_llm=True,
            )

        if is_project:
            return _finish(
                BrainDomain.PROJECT_BRAIN,
                fast_path=False,
                confidence=0.94,
                reason="Isolated to Project Brain partition (zero Gmail / EntityGraph scan).",
                entity_graph_allowed=False,
                requires_llm=True,
            )

        # 6. Follow-Up Domain Continuity (keep ambiguous follow-ups in their active partition!)
        if (
            prev is not None
            and prev in {
                BrainDomain.DOCUMENT_CONTEXT,
                BrainDomain.PROJECT_BRAIN,
                BrainDomain.GOOGLE_WORKSPACE,
                BrainDomain.SECOND_BRAIN_MEMORY,
                BrainDomain.WORKFLOW_STUDIO,
            }
            and self._matches_any(raw, self._FOLLOWUP_PATTERNS)
        ):
            return _finish(
                prev,
                fast_path=False,
                confidence=0.86,
                reason=f"Inherited active conversation domain ({prev.value}) for follow-up question.",
                entity_graph_allowed=False,
                requires_llm=True,
                inherited=True,
            )

        # 7. Domain 8 (General Intelligence) — direct local LLM, zero unrelated scans!
        return _finish(
            BrainDomain.GENERAL_INTELLIGENCE,
            fast_path=False,
            confidence=0.90,
            reason="Routed directly to General Intelligence (local LLM only; zero Gmail/Memory/Project scan).",
            entity_graph_allowed=False,
            requires_llm=True,
        )
