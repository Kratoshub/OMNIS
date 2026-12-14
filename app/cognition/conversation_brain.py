"""OMNIS Unified Conversation Brain (Phases 1–6).

Transforms Converse (/chat) from a repository-bound assistant into a self-aware
Personal Intelligence Operating System:
  * Phase 1: 11-category Conversational Intent Router (persisted in SQLite).
  * Phase 2: 16-source Context Ranking Router.
  * Phase 3: Pull-on-Demand Live Environment Awareness (Gmail, Calendar, Approvals, Watcher).
  * Phase 4: Unified OmnisStateModel (Project, Mission, Approvals, Executions,
    Conversations, Files, Attachments, Events) available to every response.
  * Phase 5: Self-Aware Conversation ("What is happening right now?", "What did I work on yesterday?",
    "Do I have any new emails?", "What meetings do I have today?", "What should I focus on today?").
  * Phase 6: Dismissible Proactive Assistant Observations in Converse.
"""
from __future__ import annotations

import json
import math
import os
import re
import uuid
from datetime import UTC, datetime
from typing import Any, ClassVar

import httpx

QUESTION_TYPES = (
    "personal_information",
    "memory_recall",
    "email",
    "calendar",
    "tasks",
    "approvals",
    "projects",
    "repository",
    "world_knowledge",
    "os_state",
    "mixed_query",
)

ALL_CONTEXT_SOURCES = (
    "chat_history",
    "memory",
    "personal_profile",
    "current_project",
    "active_mission",
    "tasks",
    "approvals",
    "runtime_state",
    "attachments",
    "repository",
    "world_awareness",
    "email",
    "calendar",
    "contacts",
    "tools",
    "local_system_state",
)


def _parse_dt(raw: Any, fallback: datetime) -> datetime:
    if isinstance(raw, datetime):
        return raw.astimezone(UTC) if raw.tzinfo else raw.replace(tzinfo=UTC)
    if isinstance(raw, str) and raw.strip():
        try:
            dt = datetime.fromisoformat(raw.strip())
            return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
        except ValueError:
            pass
    return fallback


def _parse_sender(raw: str) -> tuple[str, str]:
    """Return (display_name, email_address) from a raw From/attendee header."""
    cleaned = raw.replace("From:", "").strip()
    angle = re.search(r"([^<]+)<([^>]+@[^>]+)>", cleaned)
    if angle:
        disp = angle.group(1).strip().strip('"')
        addr = angle.group(2).strip().lower()
        return (disp or addr.split("@")[0].title(), addr)
    plain = re.search(r"([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})", cleaned)
    if plain:
        addr = plain.group(1).lower()
        local = re.split(r"[._+-]+", addr.split("@")[0])[0].title()
        return (local, addr)
    return (cleaned or "Contact", "")


def _tokenize_semantic(text: str) -> dict[str, float]:
    words = [
        w
        for w in re.findall(r"[a-z0-9']+", text.lower())
        if w not in {"the", "a", "an", "is", "are", "to", "of", "in", "for", "and", "or", "do", "i", "my", "me"}
    ]
    vec: dict[str, float] = {}
    for idx, w in enumerate(words):
        vec[w] = vec.get(w, 0.0) + 1.0
        if idx + 1 < len(words):
            bg = f"{w}_{words[idx + 1]}"
            vec[bg] = vec.get(bg, 0.0) + 1.4
    return vec


def _cosine_sim(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(val * b.get(k, 0.0) for k, val in a.items())
    if dot <= 0.0:
        return 0.0
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if (na > 0 and nb > 0) else 0.0


class SemanticHybridDisambiguator:
    """Semantic prototype + entity-aware + optional local-Ollama hybrid intent disambiguator."""

    _IMPLICIT_EMAIL_RE = re.compile(
        r"\b(?:get\s+back\s+to\s+me|got\s+back\s+to\s+me|hear(?:d)?\s+(?:back|from)|"
        r"repl(?:y|ied)\s+to|respond(?:ed)?\s+to|any\s+word\s+from|reach(?:ed)?\s+out|"
        r"wrote\s+back|write\s+back|message\s+from|follow[\s-]?up\s+from)\b",
        re.IGNORECASE,
    )
    _IMPLICIT_CALENDAR_RE = re.compile(
        r"\b(?:am\s+i\s+free|free\s+slot|open\s+slot|double[\s-]?booked|schedule\s+conflict|"
        r"call\s+with|sync\s+with|1:1\s+with|coffee\s+with|chat\s+with|speaking\s+with|"
        r"about\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|next\s+week|this\s+afternoon))\b",
        re.IGNORECASE,
    )
    _PREP_BRIEF_RE = re.compile(
        r"\b(?:prep\s+me(?:\s+for)?|prepare\s+me(?:\s+for)?|brief\s+me\s+(?:for|on|before)|"
        r"context\s+(?:on|for)|dossier\s+(?:on|for)|everything\s+(?:on|about|with)\s+[A-Z]\w+|"
        r"catch\s+me\s+up\s+on\s+[A-Z]\w+)\b",
        re.IGNORECASE,
    )
    _IMPLICIT_APPROVAL_RE = re.compile(
        r"\b(?:waiting\s+on\s+my\s+sign[\s-]?off|needs?\s+my\s+sign[\s-]?off|gated\s+on\s+me|holding\s+up\s+deployment)\b",
        re.IGNORECASE,
    )
    _IMPLICIT_TASK_RE = re.compile(
        r"\b(?:on\s+my\s+plate|left\s+to\s+finish|slipping\s+through\s+the\s+cracks|my\s+backlog)\b",
        re.IGNORECASE,
    )

    _PROTOTYPES: ClassVar[dict[str, tuple[str, ...]]] = {
        "email": (
            "did someone reply respond get back to me hear from message follow up",
            "unread mail inbox sender subject urgent correspondence",
        ),
        "calendar": (
            "am i free open slot double booked afternoon tomorrow friday schedule call sync",
            "upcoming meeting appointment attendee time location commute",
        ),
        "approvals": (
            "waiting on sign off review queue blocked gate pending decision authorize",
        ),
        "tasks": (
            "on my plate backlog left to finish action items checklist open work",
        ),
        "os_state": (
            "status right now active running system health workspace overview",
        ),
    }

    def __init__(self) -> None:
        self._proto_vecs: dict[str, list[dict[str, float]]] = {
            intent: [_tokenize_semantic(sample) for sample in samples]
            for intent, samples in self._PROTOTYPES.items()
        }

    def disambiguate(
        self,
        prompt: str,
        regex_matched: list[str],
        *,
        entity_matches: list[dict[str, Any]] | None = None,
        use_llm_tiebreaker: bool = False,
    ) -> tuple[list[str], str]:
        intents = list(regex_matched)
        mode = "deterministic"
        entities = entity_matches or []

        # 1. Cross-Source Call Prep / Entity Dossier ("Prep me for my call with Maya")
        if self._PREP_BRIEF_RE.search(prompt) and (entities or re.search(r"\b(?:call|meeting|sync)\s+with\b", prompt, re.IGNORECASE)):
            for d in ("calendar", "email", "approvals", "tasks", "os_state"):
                if d not in intents:
                    intents.append(d)
            return intents, "entity_graph_prep"

        # 2. Implicit Phrase + Entity Hybrid ("Did Maya get back to me about Friday?")
        added_implicit = False
        if self._IMPLICIT_EMAIL_RE.search(prompt) and "email" not in intents:
            intents.append("email")
            added_implicit = True
        if self._IMPLICIT_CALENDAR_RE.search(prompt) and "calendar" not in intents:
            intents.append("calendar")
            added_implicit = True
        if self._IMPLICIT_APPROVAL_RE.search(prompt) and "approvals" not in intents:
            intents.append("approvals")
            added_implicit = True
        if self._IMPLICIT_TASK_RE.search(prompt) and "tasks" not in intents:
            intents.append("tasks")
            added_implicit = True

        if entities and not intents:
            # Prompt asks directly about a known linked contact/initiative (e.g. "Any updates from Maya?")
            for ent in entities:
                if ent.get("kind") == "person":
                    for d in ("email", "calendar"):
                        if d not in intents:
                            intents.append(d)
                    added_implicit = True

        if added_implicit:
            mode = "semantic_entity_hybrid" if entities else "semantic_prototype"
            return intents, mode

        # 3. Semantic Prototype Cosine Similarity when no explicit regex hit
        if not intents:
            q_vec = _tokenize_semantic(prompt)
            scored: list[tuple[float, str]] = []
            for intent, vecs in self._proto_vecs.items():
                best = max((_cosine_sim(q_vec, pv) for pv in vecs), default=0.0)
                if best >= 0.28:
                    scored.append((best, intent))
            scored.sort(reverse=True)
            if scored:
                top_score, top_intent = scored[0]
                intents.append(top_intent)
                for sc, sec_intent in scored[1:]:
                    if sc >= top_score * 0.82 and sec_intent not in intents:
                        intents.append(sec_intent)
                return intents, "semantic_prototype"

        # 4. Optional Local Ollama LLM Tie-Breaker for ambiguous phrasing
        llm_enabled = use_llm_tiebreaker or os.getenv("OMNIS_CONVERSE_LLM_TIEBREAKER") == "1"
        if not intents and llm_enabled:
            llm_intents = self._try_ollama_tiebreaker(prompt)
            if llm_intents:
                return llm_intents, "ollama_hybrid"

        return intents, mode

    @staticmethod
    def _try_ollama_tiebreaker(prompt: str) -> list[str]:
        base = os.getenv("OMNIS_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        model = os.getenv("OMNIS_CONVERSE_ROUTER_MODEL", "llama3.1:8b")
        sys_prompt = (
            "Classify the user prompt into 1-3 intents from: "
            "personal_information, memory_recall, email, calendar, tasks, approvals, "
            "projects, repository, world_knowledge, os_state. "
            'Return strict JSON: {"intents": ["..."]}'
        )
        try:
            resp = httpx.post(
                f"{base}/api/generate",
                json={
                    "model": model,
                    "prompt": f"{sys_prompt}\nUser: {prompt}",
                    "format": "json",
                    "stream": False,
                    "options": {"temperature": 0.0, "num_predict": 60},
                },
                timeout=1.2,
            )
            if resp.status_code == 200:
                raw = resp.json().get("response", "{}")
                parsed = json.loads(raw)
                valid = [
                    str(i)
                    for i in (parsed.get("intents") or [])
                    if str(i) in QUESTION_TYPES and str(i) != "mixed_query"
                ]
                return valid[:3]
        except Exception:  # noqa: BLE001, S110
            pass
        return []


class CrossSourceEntityGraph:
    """Links People (contacts) & Initiatives across Gmail, Calendar, Drive Docs, Missions, Tasks & Memory."""

    def __init__(
        self,
        *,
        database: Any,
        projects: Any,
        missions: Any,
        tasks: Any,
        memory: Any,
    ) -> None:
        self._database = database
        self._projects = projects
        self._missions = missions
        self._tasks = tasks
        self._memory = memory

    def _collect_raw_sources(self, user_id: str) -> dict[str, list[Any]]:
        has_g = hasattr(self._database, "list_google_items")
        emails = self._database.list_google_items(user_id, "gmail") if has_g else []
        events = self._database.list_google_items(user_id, "calendar") if has_g else []
        drive = self._database.list_google_items(user_id, "drive") if has_g else []
        routes = self._database.list_google_items(user_id, "maps") if has_g else []
        missions = list(self._missions.list(user_id)) if self._missions else []
        tasks = list(self._tasks.list(user_id)) if self._tasks else []
        try:
            memories = list(self._memory._repository.list_for_search(user_id, scope="user")[:20])
        except Exception:  # noqa: BLE001
            memories = []
        return {
            "emails": emails,
            "events": events,
            "drive": drive,
            "routes": routes,
            "missions": missions,
            "tasks": tasks,
            "memories": memories,
        }

    def build_graph(self, user_id: str) -> dict[str, Any]:
        raw = self._collect_raw_sources(user_id)
        people: dict[str, dict[str, Any]] = {}

        def upsert_person(display: str, email_addr: str) -> dict[str, Any]:
            key = email_addr.lower() if email_addr else display.lower()
            if key not in people:
                first_token = re.split(r"[\s._+-]+", display.strip())[0].lower()
                domain_token = email_addr.split("@")[1].split(".")[0].lower() if "@" in email_addr else ""
                aliases = {display.lower(), first_token}
                if email_addr:
                    aliases.add(email_addr.lower())
                    aliases.add(email_addr.split("@")[0].lower())
                if domain_token and domain_token not in {"gmail", "yahoo", "outlook", "hotmail", "icloud", "example"}:
                    aliases.add(domain_token)
                people[key] = {
                    "id": f"person:{key}",
                    "kind": "person",
                    "name": display,
                    "email": email_addr,
                    "aliases": sorted(a for a in aliases if len(a) >= 3),
                    "topic_keywords": set(),
                    "emails": [],
                    "calendar_events": [],
                    "drive_files": [],
                    "missions": [],
                    "tasks": [],
                    "memories": [],
                }
            return people[key]

        # 1. Seed & link from Gmail messages
        for em in raw["emails"]:
            sender_raw = str(em.get("metadata", {}).get("sender") or em.get("subtitle") or "")
            disp, addr = _parse_sender(sender_raw)
            if disp or addr:
                node = upsert_person(disp, addr)
                node["emails"].append(em)
                for tok in re.findall(r"[a-zA-Z]{4,}", f"{em.get('title', '')} {em.get('summary', '')}"):
                    tl = tok.lower()
                    if tl not in {"action", "required", "please", "before", "approve", "urgent", "message", "inbox"}:
                        node["topic_keywords"].add(tl)

        # 2. Seed & link from Calendar attendees + event titles ("Call with Maya")
        for ev in raw["events"]:
            matched_keys: set[str] = set()
            for att in ev.get("metadata", {}).get("attendees", []) or []:
                disp, addr = _parse_sender(str(att))
                if disp or addr:
                    node = upsert_person(disp, addr)
                    node["calendar_events"].append(ev)
                    matched_keys.add(node["id"])
                    for tok in re.findall(r"[a-zA-Z]{4,}", f"{ev.get('title', '')} {ev.get('summary', '')}"):
                        tl = tok.lower()
                        if tl not in {"live", "call", "with", "sync", "meeting", "google", "calendar", "synced", "from"}:
                            node["topic_keywords"].add(tl)

            # Also check if event title/summary mentions an existing person or "with <Name>"
            ev_text = f"{ev.get('title', '')} {ev.get('summary', '')}"
            with_match = re.search(r"\b(?:with|&)\s+([A-Z][a-z]{2,})\b", ev.get("title", ""))
            if with_match:
                cand_name = with_match.group(1)
                existing = next(
                    (p for p in people.values() if cand_name.lower() in p["aliases"]),
                    None,
                )
                target_node = existing or upsert_person(cand_name, "")
                if target_node["id"] not in matched_keys:
                    target_node["calendar_events"].append(ev)
                    matched_keys.add(target_node["id"])

            for p in list(people.values()):
                if p["id"] in matched_keys:
                    continue
                if any(re.search(rf"\b{re.escape(al)}\b", ev_text, re.IGNORECASE) for al in p["aliases"]) or any(
                    kw in ev_text.lower() for kw in list(p["topic_keywords"])[:6]
                ):
                    p["calendar_events"].append(ev)
                    matched_keys.add(p["id"])

        # 3. Link Google Drive files, OMNIS Missions, Tasks, and Memories across entities
        for p in people.values():
            match_terms = set(p["aliases"]) | set(p["topic_keywords"])
            for df in raw["drive"]:
                d_text = f"{df.get('title', '')} {df.get('summary', '')}".lower()
                if any(term in d_text for term in match_terms) or "omnis" in d_text:
                    p["drive_files"].append(df)
            for m in raw["missions"]:
                m_text = f"{m.title} {m.purpose}".lower()
                if any(term in m_text for term in match_terms) or m.status == "active":
                    p["missions"].append({
                        "id": m.id,
                        "title": m.title,
                        "purpose": m.purpose,
                        "status": m.status,
                    })
            for t in raw["tasks"]:
                t_text = f"{t.get('title', '')} {t.get('description', '')}".lower()
                if any(term in t_text for term in match_terms):
                    p["tasks"].append(t)
            for mem in raw["memories"]:
                if any(term in mem.content.lower() for term in p["aliases"]):
                    p["memories"].append({"id": mem.id, "content": mem.content})

            p["topic_keywords"] = sorted(p["topic_keywords"])
            p["linked_sources_count"] = sum(
                1
                for k in ("emails", "calendar_events", "drive_files", "missions", "tasks", "memories")
                if p[k]
            )

        entities_list = sorted(
            people.values(),
            key=lambda item: (-item["linked_sources_count"], item["name"]),
        )
        return {
            "entities": entities_list,
            "routes": raw["routes"],
            "total_entities": len(entities_list),
        }

    _SYSTEM_ENTITY_STOP_ALIASES: ClassVar[frozenset[str]] = frozenset({
        # Platform / service names
        "google", "gmail", "drive", "docs", "sheets", "calendar", "tasks",
        "workspace", "noreply", "no-reply", "donotreply", "notifications",
        "support", "security", "accounts", "team", "admin", "info", "omnis",
        "substack", "weekender", "newsletter", "digest", "linkedin", "github",
        "medium", "mailer", "alert", "alerts", "news", "daily", "weekly",
        "updates", "update", "post", "mail", "email", "hello", "welcome",
        # Common English stopwords (>= 3 chars) so newsletter titles like "The Substack Post" NEVER match!
        "the", "and", "for", "with", "from", "this", "that", "your", "you",
        "who", "what", "when", "where", "why", "how", "are", "was", "were",
        "has", "have", "had", "not", "but", "can", "will", "all", "any",
        "our", "out", "new", "one", "two", "about", "into", "over", "after",
        "creator", "created", "project", "document", "sheet", "file", "plan",
    })

    _AUTOMATED_SENDER_TOKENS: ClassVar[tuple[str, ...]] = (
        "noreply", "no-reply", "donotreply", "mailer-daemon", "notifications@",
        "substack.com", "post+", "newsletter", "digest@", "updates@", "alerts@",
        "linkedin.com", "github.com", "google.com", "medium.com", "beehiiv.com",
        "mailchimp", "sendgrid", "automated@", "bounce", "hello@", "support@",
    )

    def match_prompt_entities(self, user_id: str, prompt: str) -> list[dict[str, Any]]:
        graph = self.build_graph(user_id)
        matches: list[dict[str, Any]] = []
        for ent in graph["entities"]:
            ent_email = str(ent.get("email") or "").lower()
            ent_name = str(ent.get("name") or "").lower()
            if any(tok in ent_email for tok in self._AUTOMATED_SENDER_TOKENS):
                continue
            if any(tok in ent_name for tok in ("substack", "newsletter", "digest", "noreply", "no-reply", "google", "linkedin", "github")):
                continue
            for alias in ent["aliases"]:
                alias_low = alias.strip().lower()
                if len(alias_low) < 3 or alias_low in self._SYSTEM_ENTITY_STOP_ALIASES:
                    continue
                if re.search(rf"\b{re.escape(alias)}\b", prompt, re.IGNORECASE):
                    matches.append(ent)
                    break
        return matches

    def build_dossier(self, user_id: str, query: str) -> dict[str, Any] | None:
        cleaned = query.strip()
        if not cleaned:
            return None
        matches = self.match_prompt_entities(user_id, cleaned)
        if not matches:
            graph = self.build_graph(user_id)
            ql = cleaned.lower()
            matches = [
                e for e in graph["entities"]
                if ql in e["name"].lower() or ql in e["email"].lower()
            ]
        if not matches:
            return None
        top = matches[0]
        return {
            "found": True,
            "query": cleaned,
            "entity": top,
        }


class ConversationalIntentRouter:
    """Phase 1: Classifies every prompt into one of the 11 canonical OS question types (Regex + Semantic Hybrid)."""

    _DOMAIN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
        (
            "email",
            re.compile(
                r"\b(?:emails?|inbox|gmail|unread\s+messages?|new\s+messages?|mail\s+from|threads?)\b",
                re.IGNORECASE,
            ),
        ),
        (
            "calendar",
            re.compile(
                r"\b(?:calendar|meetings?|agenda|appointments?|events?\s+today|my\s+schedule|calls?\s+today|who\s+am\s+i\s+meeting)\b",
                re.IGNORECASE,
            ),
        ),
        (
            "approvals",
            re.compile(
                r"\b(?:approvals?|awaiting\s+approval|pending\s+actions?|waiting\s+for\s+(?:me|my\s+approval)|review\s+queue|decisions?\s+waiting)\b",
                re.IGNORECASE,
            ),
        ),
        (
            "tasks",
            re.compile(
                r"\b(?:tasks?|todos?|to-dos?|action\s+items?|open\s+items?|overdue\s+tasks?|forgotten\s+tasks?)\b",
                re.IGNORECASE,
            ),
        ),
        (
            "projects",
            re.compile(
                r"\b(?:my\s+(?:active\s+)?(?:projects?|workspaces?)|"
                r"(?:registered|active|unfinished|stalled)\s+projects?|"
                r"(?:which|what)\s+(?:project|workspace)|"
                r"project\s+needs\s+attention|"
                r"(?:list|show)\s+(?:my\s+)?projects?|"
                r"projects?\s+(?:status|overview)|"
                r"status\s+of\s+(?:my\s+)?projects?)\b",
                re.IGNORECASE,
            ),
        ),
        (
            "repository",
            re.compile(
                r"\b(?:repository|repo|codebase|code\s+base|what\s+calls|who\s+calls|what\s+depends\s+on|symbol|class\s+\w+|function\s+\w+|architecture\s+graph)\b",
                re.IGNORECASE,
            ),
        ),
        (
            "memory_recall",
            re.compile(
                r"\b(?:remember|memories|recall|yesterday|last\s+week|what\s+did\s+i\s+work\s+on|where\s+did\s+we\s+leave\s+off|earlier\s+conversation)\b",
                re.IGNORECASE,
            ),
        ),
        (
            "personal_information",
            re.compile(
                r"\b(?:my\s+(?:name|habits?|preferences?|communication\s+style|interests?|workflows?)|know\s+about\s+me|my\s+goal\s+is|i\s+prefer|every\s+(?:morning|friday|monday|day|week)|i\s+usually)\b",
                re.IGNORECASE,
            ),
        ),
        (
            "os_state",
            re.compile(
                r"\b(?:what(?:'s|\s+is)\s+happening(?:\s+right\s+now|\s+now)?|right\s+now|active\s+mission|current\s+mission|running\s+executions?|system\s+state|os\s+state|status\s+report)\b",
                re.IGNORECASE,
            ),
        ),
    )

    _HOLISTIC_MIXED_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(r"\bwhat\s+should\s+i\s+(?:focus\s+on|prioritize|work\s+on|do\s+next|tackle)(?:\s+today|\s+now|\s+first)?\b", re.IGNORECASE),
        re.compile(r"\b(?:morning\s+briefing|daily\s+briefing|brief\s+me|catch\s+me\s+up|prepare\s+me\s+for\s+today)\b", re.IGNORECASE),
    )

    def __init__(self) -> None:
        self.disambiguator = SemanticHybridDisambiguator()

    def classify(
        self,
        prompt: str,
        *,
        entity_matches: list[dict[str, Any]] | None = None,
        use_llm_tiebreaker: bool = False,
    ) -> dict[str, Any]:
        text = prompt.strip()
        matched: list[str] = []
        for domain, pattern in self._DOMAIN_PATTERNS:
            if pattern.search(text):
                matched.append(domain)

        is_holistic = any(p.search(text) for p in self._HOLISTIC_MIXED_PATTERNS)
        if is_holistic:
            for d in ("os_state", "projects", "tasks", "approvals", "memory_recall"):
                if d not in matched:
                    matched.append(d)
            return {
                "question_type": "mixed_query",
                "label": "Mixed Query",
                "matched_intents": matched,
                "disambiguation_mode": "deterministic",
            }

        # Run Semantic + Entity Graph + optional LLM Hybrid Disambiguation
        is_excluded = any(
            re.search(pat, text, re.IGNORECASE)
            for pat in (
                r"\bwho\s+(?:created|made|built|founded)\s+(?:you|u|omnis)\b",
                r"\bwhat\s+is\s+your\s+name\b",
                r"\bwho\s+owns\s+this\s+computer\b",
                r"\bwhat\s+company\s+do\s+i\s+work\s+for\b",
                r"\bwhat\s+is\s+my\s+salary\b",
                r"\bhow\s+much\s+do\s+i\s+earn\b",
                r"\bwhat\s+is\s+my\s+name\b",
            )
        )
        disambiguation_mode = "deterministic"
        if not is_excluded:
            matched, disambiguation_mode = self.disambiguator.disambiguate(
                text,
                matched,
                entity_matches=entity_matches,
                use_llm_tiebreaker=use_llm_tiebreaker,
            )

        # Distinct non-overlapping multi-domain prompts become Mixed Query
        distinct = [m for m in matched if not (m == "repository" and "projects" in matched)]
        if len(distinct) >= 2:
            return {
                "question_type": "mixed_query",
                "label": "Mixed Query",
                "matched_intents": matched,
                "disambiguation_mode": disambiguation_mode,
            }

        if matched:
            primary = matched[0]
            return {
                "question_type": primary,
                "label": primary.replace("_", " ").title() if primary != "os_state" else "OS State",
                "matched_intents": matched,
                "disambiguation_mode": disambiguation_mode,
            }

        return {
            "question_type": "world_knowledge",
            "label": "World Knowledge",
            "matched_intents": ["world_knowledge"],
            "disambiguation_mode": disambiguation_mode,
        }


class ContextSourceRouter:
    """Phase 2: Ranks all 16 context sources and determines which should be queried."""

    _INTENT_WEIGHTS: ClassVar[dict[str, dict[str, float]]] = {
        "personal_information": {
            "personal_profile": 0.98,
            "memory": 0.90,
            "chat_history": 0.82,
            "active_mission": 0.55,
        },
        "memory_recall": {
            "memory": 0.98,
            "chat_history": 0.92,
            "current_project": 0.80,
            "tasks": 0.72,
            "runtime_state": 0.65,
            "personal_profile": 0.60,
        },
        "email": {
            "email": 0.99,
            "contacts": 0.82,
            "tasks": 0.55,
            "memory": 0.48,
        },
        "calendar": {
            "calendar": 0.99,
            "contacts": 0.84,
            "tools": 0.65,
            "active_mission": 0.50,
        },
        "tasks": {
            "tasks": 0.99,
            "active_mission": 0.78,
            "current_project": 0.68,
            "email": 0.50,
        },
        "approvals": {
            "approvals": 0.99,
            "runtime_state": 0.82,
            "active_mission": 0.72,
            "current_project": 0.65,
        },
        "projects": {
            "current_project": 0.98,
            "repository": 0.78,
            "active_mission": 0.72,
            "runtime_state": 0.68,
            "tasks": 0.60,
        },
        "repository": {
            "repository": 0.99,
            "current_project": 0.92,
            "attachments": 0.55,
            "memory": 0.50,
        },
        "world_knowledge": {
            "world_awareness": 0.85,
            "memory": 0.55,
            "personal_profile": 0.48,
            "chat_history": 0.46,
        },
        "os_state": {
            "local_system_state": 0.99,
            "current_project": 0.92,
            "active_mission": 0.92,
            "approvals": 0.90,
            "runtime_state": 0.90,
            "tasks": 0.80,
            "chat_history": 0.65,
        },
        "mixed_query": {
            "active_mission": 0.95,
            "current_project": 0.92,
            "approvals": 0.92,
            "tasks": 0.90,
            "memory": 0.86,
            "personal_profile": 0.82,
            "calendar": 0.80,
            "email": 0.78,
            "runtime_state": 0.74,
            "local_system_state": 0.88,
        },
    }

    def rank(
        self,
        prompt: str,
        classification: dict[str, Any],
        *,
        has_attachments: bool = False,
        entity_matches: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        scores: dict[str, float] = {src: 0.15 for src in ALL_CONTEXT_SOURCES}
        scores["local_system_state"] = 0.55  # Phase 4: OmnisStateModel always available

        qtype = str(classification["question_type"])
        matched = list(classification.get("matched_intents") or [qtype])

        for intent in [qtype, *matched]:
            for src, weight in self._INTENT_WEIGHTS.get(intent, {}).items():
                scores[src] = max(scores[src], weight)

        lower = prompt.lower()
        if has_attachments or any(w in lower for w in ("attached", "attachment", "uploaded", "pdf", "image", "screenshot")):
            scores["attachments"] = max(scores["attachments"], 0.96)
        if entity_matches or any(w in lower for w in ("contact", "who is", "email address", "attendee", "sender", "get back to me", "call with")):
            scores["contacts"] = max(scores["contacts"], 0.94)
        if (
            classification.get("disambiguation_mode") == "entity_graph_prep"
            or any(w in lower for w in ("tool", "mcp", "drive", "google doc", "sheet", "maps", "traffic", "commute", "prep me", "prepare me"))
        ):
            scores["tools"] = max(scores["tools"], 0.91)
        if any(w in lower for w in ("news", "world", "latest in ai", "industry", "security advisory")):
            scores["world_awareness"] = max(scores["world_awareness"], 0.94)

        ranked = sorted(
            [{"source": src, "score": round(sc, 2)} for src, sc in scores.items()],
            key=lambda item: (-item["score"], item["source"]),
        )
        queried = [item["source"] for item in ranked if item["score"] >= 0.48]
        return {
            "ranked_sources": ranked,
            "queried_sources": queried,
        }


class ConversationBrain:
    """Unified OS Conversational Intelligence orchestrating Phases 1–6."""

    def __init__(
        self,
        *,
        database: Any,
        projects: Any,
        missions: Any,
        tasks: Any,
        memory: Any,
        personal_profile: Any,
        proactive_partner: Any,
        google_suite: Any = None,
        project_watcher: Any = None,
        mcp_bridge: Any = None,
        tool_registry: Any = None,
        plugin_registry: Any = None,
        world_awareness: Any = None,
        event_bus: Any = None,
    ) -> None:
        self._database = database
        self._projects = projects
        self._missions = missions
        self._tasks = tasks
        self._memory = memory
        self._personal_profile = personal_profile
        self._proactive = proactive_partner
        self._google = google_suite
        self._watcher = project_watcher
        self._mcp = mcp_bridge
        self._tools = tool_registry
        self._plugins = plugin_registry
        self._world = world_awareness
        self._events = event_bus
        self.intent_router = ConversationalIntentRouter()
        self.context_router = ContextSourceRouter()
        self.entity_graph = CrossSourceEntityGraph(
            database=database,
            projects=projects,
            missions=missions,
            tasks=tasks,
            memory=memory,
        )

    # -------------------------------------------------------------------------
    # PHASE 4: UNIFIED OMNIS STATE MODEL
    # -------------------------------------------------------------------------
    def build_state_model(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        conversation_id: str | None = None,
        staged_attachments: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        now = datetime.now(UTC)
        all_projects = self._projects.list(user_id)
        activity_map = (
            self._database.get_project_activity_map(user_id)
            if hasattr(self._database, "get_project_activity_map") else {}
        )

        target_proj = None
        if project_id:
            target_proj = next((p for p in all_projects if p.id == project_id), None)
        if target_proj is None:
            target_proj = next((p for p in all_projects if getattr(p, "is_active", False)), None) or (
                all_projects[0] if all_projects else None
            )

        current_project = None
        recent_files: list[dict[str, Any]] = []
        if target_proj is not None:
            act_info = activity_map.get(target_proj.id, {})
            last_dt = _parse_dt(act_info.get("last_worked_at") or getattr(target_proj, "updated_at", None), now)
            days_inactive = max(0, int((now - last_dt).total_seconds() // 86400))
            current_project = {
                "id": target_proj.id,
                "name": target_proj.name,
                "root_path": target_proj.root_path,
                "languages": list(getattr(target_proj, "languages", []) or []),
                "frameworks": list(getattr(target_proj, "frameworks", []) or []),
                "days_inactive": days_inactive,
                "last_worked_at": act_info.get("last_worked_at") or last_dt.isoformat(timespec="seconds"),
                "activity_source": act_info.get("source", "registered"),
            }
            try:
                file_hashes = self._database.list_project_file_hashes(target_proj.id)
                for fpath in list(file_hashes.keys())[:8]:
                    recent_files.append({"path": fpath, "project": target_proj.name, "kind": "project_file"})
            except Exception:  # noqa: BLE001, S110
                pass

        # Current Mission
        all_missions = self._missions.list(user_id)
        active_m = next((m for m in all_missions if m.status == "active"), None) or (
            all_missions[0] if all_missions else None
        )
        current_mission = None
        if active_m is not None:
            pct = 0
            next_act = None
            bottleneck = None
            try:
                snap = self._missions.snapshot(active_m.id, user_id)
                pct = int(snap["progress"]["percent"])
                if isinstance(snap.get("next_action"), dict):
                    next_act = snap["next_action"].get("title")
                if isinstance(snap.get("bottleneck"), dict):
                    bottleneck = snap["bottleneck"].get("title")
            except Exception:  # noqa: BLE001, S110
                pass
            current_mission = {
                "id": active_m.id,
                "title": active_m.title,
                "purpose": active_m.purpose,
                "status": active_m.status,
                "progress_percent": pct,
                "next_action": next_act,
                "bottleneck": bottleneck,
            }

        # Unified Pending Approvals (Core + MCP + Google)
        core_approvals = list(self._database.list_pending_approvals(user_id))
        mcp_approvals = [
            {
                "id": str(p["proposal_id"]),
                "kind": "mcp_proposal",
                "title": f"MCP {p['server_id']}.{p['tool_name']}",
            }
            for p in (self._mcp.list_proposals() if self._mcp else [])
            if p.get("status") == "AWAITING_APPROVAL"
        ]
        google_approvals = [
            {
                "id": str(g["id"]),
                "kind": "google_action",
                "title": str(g["title"]),
            }
            for g in (
                self._database.list_google_pending_actions(user_id, state="AWAITING_APPROVAL")
                if hasattr(self._database, "list_google_pending_actions") else []
            )
        ]
        plugin_approvals = [
            {
                "id": str(pa["id"]),
                "kind": "plugin_action",
                "title": str(pa["title"]),
            }
            for pa in (
                self._database.list_plugin_pending_approvals(user_id, state="AWAITING_APPROVAL")
                if hasattr(self._database, "list_plugin_pending_approvals") else []
            )
        ]
        pending_approvals = [*core_approvals, *mcp_approvals, *google_approvals, *plugin_approvals]

        # Running & Recent Executions
        running_executions: list[dict[str, Any]] = []
        warnings: list[str] = []
        try:
            for p in all_projects:
                for term in self._database.list_terminal_executions(p.id, user_id)[:5]:
                    st = term.state.value if hasattr(term.state, "value") else str(term.state)
                    cmd = " ".join(term.command) if isinstance(term.command, (list, tuple)) else str(term.command)
                    if st in {"RUNNING", "APPROVED", "AWAITING_APPROVAL"}:
                        running_executions.append({
                            "id": term.id,
                            "kind": "terminal",
                            "title": cmd,
                            "state": st,
                            "project": p.name,
                        })
                    elif st == "FAILED" or (term.exit_code not in (None, 0)):
                        warnings.append(f"Terminal command '{cmd}' failed in {p.name} (exit {term.exit_code}).")
        except Exception:  # noqa: BLE001, S110
            pass

        if self._proactive is not None:
            for sim_fail in self._proactive._simulated_failures.get(user_id, []):
                warnings.append(f"Execution '{sim_fail.get('command', 'command')}' failed recently.")

        # Recent Conversations
        recent_conversations: list[dict[str, Any]] = []
        try:
            for conv in self._database.list_conversations(user_id)[:5]:
                recent_conversations.append({
                    "id": conv.get("id"),
                    "title": conv.get("title"),
                    "preview": conv.get("preview", ""),
                    "updated_at": conv.get("updated_at"),
                })
        except Exception:  # noqa: BLE001, S110
            pass

        # Active Attachments
        active_attachments: list[dict[str, Any]] = [
            {"name": a.get("name", "attachment"), "kind": a.get("kind", "staged")}
            for a in (staged_attachments or [])
        ]
        try:
            if conversation_id and hasattr(self._database, "list_conversation_attachments"):
                for att in self._database.list_conversation_attachments(conversation_id, user_id)[:5]:
                    active_attachments.append({
                        "name": att.get("name"),
                        "kind": att.get("kind", "persisted"),
                    })
        except Exception:  # noqa: BLE001, S110
            pass

        # Recent Watcher & System Events
        recent_events: list[dict[str, Any]] = []
        if self._watcher is not None:
            try:
                w_status = self._watcher.status(user_id=user_id)
                for ev in w_status.get("recent_events", [])[-5:]:
                    changed_files = [
                        *ev.get("added", []),
                        *ev.get("modified", []),
                        *ev.get("deleted", []),
                    ]
                    for cf in changed_files[:4]:
                        recent_files.insert(0, {"path": cf, "project": ev.get("project_name"), "kind": "external_edit"})
                    recent_events.append({
                        "type": "repository_changed_externally",
                        "project_name": ev.get("project_name"),
                        "files_changed": len(changed_files),
                        "job_id": ev.get("job_id"),
                        "detected_at": ev.get("detected_at"),
                    })
            except Exception:  # noqa: BLE001, S110
                pass

        return {
            "generated_at": now.isoformat(timespec="seconds"),
            "current_project": current_project,
            "current_mission": current_mission,
            "pending_approvals": pending_approvals,
            "running_executions": running_executions,
            "recent_conversations": recent_conversations,
            "recent_files": recent_files[:10],
            "active_attachments": active_attachments,
            "recent_events": recent_events,
            "warnings": warnings[:5],
        }

    # -------------------------------------------------------------------------
    # PHASE 3: LIVE PULL-ON-DEMAND SOURCE RETRIEVAL
    # -------------------------------------------------------------------------
    def gather_ranked_context(
        self,
        user_id: str,
        prompt: str,
        *,
        request_id: str | None = None,
        project_id: str | None = None,
        conversation_id: str | None = None,
        staged_attachments: list[dict[str, str]] | None = None,
        allow_entity_graph: bool = True,
    ) -> dict[str, Any]:
        entity_matches = (
            self.entity_graph.match_prompt_entities(user_id, prompt)
            if allow_entity_graph
            else []
        )
        classification = self.intent_router.classify(prompt, entity_matches=entity_matches)
        routing = self.context_router.rank(
            prompt,
            classification,
            has_attachments=bool(staged_attachments),
            entity_matches=entity_matches,
        )
        queried = set(routing["queried_sources"])
        live_refreshed: list[str] = []

        # Phase 3: Live pull-on-demand refresh when Email, Calendar, Contacts, or Entity Prep are queried
        if self._google is not None and (queried.intersection({"email", "calendar", "contacts", "tools"}) or entity_matches):
            try:
                g_status = self._google.get_status(user_id)
                if g_status.get("online") and g_status.get("signed_in"):
                    sync_res = self._google.sync_all(user_id)
                    for svc in sync_res.get("synced_live_services", []):
                        if svc == "gmail" and "email" in queried:
                            live_refreshed.append("email")
                        elif svc == "calendar" and "calendar" in queried:
                            live_refreshed.append("calendar")
                        elif svc == "drive" and "tools" in queried:
                            live_refreshed.append("drive")
                        elif svc in queried:
                            live_refreshed.append(svc)
                    # Refresh entity links with any newly pulled cloud items
                    entity_matches = self.entity_graph.match_prompt_entities(user_id, prompt)
            except Exception:  # noqa: BLE001, S110
                pass

        # Live watcher check if asking about project/OS changes
        if (
            self._watcher is not None
            and queried.intersection({"projects", "local_system_state"})
            and any(w in prompt.lower() for w in ("changed", "happening", "updated", "attention"))
        ):
            try:
                self._watcher.scan_now(user_id=user_id, wait_for_index=False)
                live_refreshed.append("local_system_state")
            except Exception:  # noqa: BLE001, S110
                pass

        state_model = self.build_state_model(
            user_id,
            project_id=project_id,
            conversation_id=conversation_id,
            staged_attachments=staged_attachments,
        )

        # Assemble structured items per queried source
        bundle: dict[str, Any] = {}
        context_sources: list[dict[str, Any]] = []

        if "email" in queried and hasattr(self._database, "list_google_items"):
            g_status = self._google.get_status(user_id) if self._google else {"online": False, "signed_in": False}
            emails = self._database.list_google_items(user_id, "gmail") if (g_status.get("online") and g_status.get("signed_in")) else []
            bundle["email"] = {"status": g_status, "items": emails}
            for em in emails[:4]:
                context_sources.append({
                    "kind": "email",
                    "id": em["id"],
                    "title": em["title"],
                    "detail": f"{em['subtitle']} ({em['status']})",
                    "score": 0.98,
                })

        if "calendar" in queried and hasattr(self._database, "list_google_items"):
            g_status = self._google.get_status(user_id) if self._google else {"online": False, "signed_in": False}
            events = self._database.list_google_items(user_id, "calendar") if (g_status.get("online") and g_status.get("signed_in")) else []
            routes = self._database.list_google_items(user_id, "maps") if (g_status.get("online") and g_status.get("signed_in")) else []
            bundle["calendar"] = {"status": g_status, "events": events, "routes": routes}
            for ev in events[:4]:
                context_sources.append({
                    "kind": "calendar",
                    "id": ev["id"],
                    "title": ev["title"],
                    "detail": f"{ev['subtitle']} · {ev.get('scheduled_at') or ''}",
                    "score": 0.98,
                })

        if "contacts" in queried and hasattr(self._database, "list_google_items"):
            contacts: list[str] = []
            for em in self._database.list_google_items(user_id, "gmail"):
                sender = em.get("metadata", {}).get("sender")
                if sender and sender not in contacts:
                    contacts.append(str(sender))
            for ev in self._database.list_google_items(user_id, "calendar"):
                for att in ev.get("metadata", {}).get("attendees", []):
                    if att and att not in contacts:
                        contacts.append(str(att))
            bundle["contacts"] = contacts[:10]

        if "tasks" in queried:
            omnis_tasks = self._tasks.list(user_id)
            g_tasks = (
                self._database.list_google_items(user_id, "tasks")
                if (self._google and self._google.get_status(user_id).get("signed_in"))
                else []
            )
            bundle["tasks"] = {"omnis_tasks": omnis_tasks, "google_tasks": g_tasks}
            for t in omnis_tasks[:4]:
                context_sources.append({
                    "kind": "tasks",
                    "id": t.get("id"),
                    "title": t.get("title"),
                    "detail": f"OMNIS Task ({t.get('status')})",
                    "score": 0.92,
                })

        if "approvals" in queried:
            bundle["approvals"] = state_model["pending_approvals"]
            for app in state_model["pending_approvals"][:4]:
                context_sources.append({
                    "kind": "approval",
                    "id": app.get("id"),
                    "title": app.get("title") or app.get("command") or app.get("id"),
                    "detail": f"Pending {app.get('kind', 'approval')}",
                    "score": 0.96,
                })

        if "current_project" in queried or "projects" in classification.get("matched_intents", []):
            all_projs = self._projects.list(user_id)
            act_map = (
                self._database.get_project_activity_map(user_id)
                if hasattr(self._database, "get_project_activity_map") else {}
            )
            now = datetime.now(UTC)
            proj_details = []
            for p in all_projs:
                ainfo = act_map.get(p.id, {})
                ldt = _parse_dt(ainfo.get("last_worked_at") or getattr(p, "updated_at", None), now)
                days = max(0, int((now - ldt).total_seconds() // 86400))
                proj_details.append({
                    "id": p.id,
                    "name": p.name,
                    "root_path": p.root_path,
                    "is_active": bool(getattr(p, "is_active", False)),
                    "days_inactive": days,
                    "last_worked_at": ainfo.get("last_worked_at") or ldt.isoformat(timespec="seconds"),
                    "source": ainfo.get("source", "registered"),
                })
                context_sources.append({
                    "kind": "project",
                    "id": p.id,
                    "title": p.name,
                    "detail": f"Inactive {days}d · {p.root_path}",
                    "score": 0.90,
                })
            bundle["projects"] = proj_details

        if "active_mission" in queried and state_model["current_mission"]:
            cm = state_model["current_mission"]
            bundle["active_mission"] = cm
            context_sources.append({
                "kind": "mission",
                "id": cm["id"],
                "title": cm["title"],
                "detail": f"{cm['progress_percent']}% complete · Next: {cm.get('next_action') or cm['purpose']}",
                "score": 0.94,
            })

        if "memory" in queried:
            mems = self._memory.search(query=prompt, user_id=user_id, limit=6)
            if not mems:
                try:
                    mems = self._memory._repository.list_for_search(user_id, scope="user")[:6]
                except Exception:  # noqa: BLE001
                    mems = []
            bundle["memory"] = [
                {"id": m.id, "content": m.content, "source": m.source, "timestamp": m.timestamp.isoformat(timespec="seconds")}
                for m in mems
            ]
            for m in bundle["memory"][:3]:
                context_sources.append({
                    "kind": "memory",
                    "id": m["id"],
                    "title": m["content"][:80],
                    "detail": f"Source: {m['source']} ({m['timestamp'][:10]})",
                    "score": 0.86,
                })

        if "personal_profile" in queried and self._personal_profile is not None:
            traits = self._personal_profile.list_entries(user_id)
            bundle["personal_profile"] = traits

        if entity_matches:
            bundle["entity_dossiers"] = entity_matches
            for ent in entity_matches[:3]:
                context_sources.append({
                    "kind": "contacts",
                    "id": ent["id"],
                    "title": f"{ent['name']}" + (f" <{ent['email']}>" if ent.get("email") else ""),
                    "detail": (
                        f"Cross-source graph: {len(ent['emails'])} email(s), "
                        f"{len(ent['calendar_events'])} meeting(s), "
                        f"{len(ent['drive_files'])} Drive doc(s), "
                        f"{len(ent['missions'])} mission(s)"
                    ),
                    "score": 0.99,
                })
                for df in ent.get("drive_files", [])[:3]:
                    context_sources.append({
                        "kind": "tools",
                        "id": df["id"],
                        "title": df["title"],
                        "detail": f"Linked Google Drive Doc ({df.get('subtitle', 'Drive')})",
                        "score": 0.91,
                    })

        # Persist Phase 1 & Phase 2 decision in SQLite
        routing_record = {
            "id": f"route-{uuid.uuid4().hex[:10]}",
            "request_id": request_id,
            "question_type": classification["question_type"],
            "question_type_label": classification["label"],
            "matched_intents": classification["matched_intents"],
            "disambiguation_mode": classification.get("disambiguation_mode", "deterministic"),
            "matched_entities": [
                {"id": e["id"], "name": e["name"], "email": e.get("email", "")}
                for e in entity_matches
            ],
            "ranked_sources": routing["ranked_sources"],
            "queried_sources": routing["queried_sources"],
            "live_refreshed_sources": live_refreshed,
        }
        if hasattr(self._database, "insert_conversation_routing_log"):
            try:
                self._database.insert_conversation_routing_log(
                    routing_id=routing_record["id"],
                    request_id=request_id,
                    user_id=user_id,
                    prompt=prompt,
                    question_type=classification["question_type"],
                    matched_intents=classification["matched_intents"],
                    ranked_sources=routing["ranked_sources"][:8],
                    queried_sources=routing["queried_sources"],
                    live_refreshed_sources=live_refreshed,
                )
            except Exception:  # noqa: BLE001, S110
                pass

        return {
            "routing": routing_record,
            "state_model": state_model,
            "bundle": bundle,
            "context_sources": context_sources,
        }

    # -------------------------------------------------------------------------
    # PHASE 5: SELF-AWARE CONVERSATION SYNTHESIS
    # -------------------------------------------------------------------------
    _GUARDRAIL_EXCLUSIONS: tuple[re.Pattern[str], ...] = (
        re.compile(r"\bwho\s+(?:created|made|built|founded)\s+(?:you|u|omnis)\b", re.IGNORECASE),
        re.compile(r"\bwhat\s+is\s+your\s+name\b", re.IGNORECASE),
        re.compile(r"\bwhat\s+does\s+omnis\s+(?:mean|stand\s+for)\b", re.IGNORECASE),
        re.compile(r"\bwho\s+owns\s+this\s+computer\b", re.IGNORECASE),
        re.compile(r"\bwhat\s+company\s+do\s+i\s+work\s+for\b", re.IGNORECASE),
        re.compile(r"\bwhat\s+is\s+my\s+salary\b", re.IGNORECASE),
        re.compile(r"\bhow\s+much\s+do\s+i\s+earn\b", re.IGNORECASE),
        re.compile(r"\bwhat\s+is\s+my\s+name\b", re.IGNORECASE),
        re.compile(r"\bwhich\s+language\s+should\s+(?:you|i)\s+use\s+for\s+examples\b", re.IGNORECASE),
    )

    def should_synthesize_directly(
        self,
        prompt: str,
        classification: dict[str, Any],
        *,
        has_attachments: bool = False,
    ) -> bool:
        """Determine if ConversationBrain should answer directly from live OS & connected sources."""
        if has_attachments:
            return False
        text = prompt.strip()
        if any(p.search(text) for p in self._GUARDRAIL_EXCLUSIONS):
            return False
        # Mutating action verbs and analytical/deep-reasoning prompts must go through ActionRouter / LLM Synthesis
        lower = text.lower()
        if re.match(
            r"^(?:please\s+)?(?:create|generate|make|develop|build|fix|refactor|modify|edit|update|enhance|upgrade|run|execute|schedule|reschedule|cancel|send|draft|append|automate|analyze|analyse|explain|summarize|summarise|compare|review|evaluate|help\s+me\s+(?:understand|learn|master|study))\b",
            lower,
        ):
            return False
        if re.search(
            r"\b(?:affects?\s+my|impact\s+(?:on|of)|what\s+do\s+you\s+know\s+about|tell\s+me\s+about\s+[a-z0-9]|how\s+does\s+.+\s+work|what\s+did\s+(?:you|u)\s+understand|what\s+do\s+(?:you|u)\s+understand|from\s+this\s+(?:document|doc|sheet|file|email|attachment))\b",
            lower,
        ):
            return False

        qtype = classification["question_type"]
        if self._plugins is not None and re.search(r"\b(?:plugins?|installed\s+plugins?|os\s+plugins?)\b", lower):
            return True
        if qtype in {"email", "calendar", "tasks", "approvals", "projects", "os_state", "mixed_query"}:
            return True
        if qtype == "memory_recall" and re.search(
            r"\b(?:what\s+did\s+i\s+work\s+on|where\s+did\s+we\s+leave\s+off|what\s+do\s+you\s+remember)\b",
            lower,
        ):
            return True
        return bool(qtype == "personal_information" and self._personal_profile is not None)

    def synthesize_os_response(
        self,
        user_id: str,
        prompt: str,
        gathered: dict[str, Any],
    ) -> dict[str, Any]:
        """Generate a natural, executive-partner OS response grounded in the ranked context bundle."""
        # Extract any stated personal traits first
        extracted_traits = (
            self._personal_profile.extract_from_message(user_id, prompt)
            if self._personal_profile is not None else []
        )

        routing = gathered["routing"]
        state = gathered["state_model"]
        bundle = gathered["bundle"]
        qtype = routing["question_type"]
        intents = set(routing["matched_intents"])
        lower = prompt.lower()
        sections: list[str] = []

        if extracted_traits:
            learned = ", ".join(
                f"**{t['category'].replace('_', ' ')}** (*{t['value']}*)" for t in extracted_traits
            )
            sections.append(f"I've anchored that in your Personal Intelligence profile: {learned}.")

        if self._plugins is not None and re.search(r"\b(?:plugins?|installed\s+plugins?|os\s+plugins?)\b", lower):
            plist = self._plugins.list_plugins(include_health=True)
            plines = [
                f"- **{p['name']}** (`{p['id']}` · *{p['organ_role']}*) — "
                f"{'Enabled' if p['enabled'] else 'Disabled'} · Health: `{p['health']['mode']}` ({p['health']['detail']})"
                for p in plist
            ]
            sections.append(f"### OMNIS OS Plugins ({len(plist)} Core Capabilities)\n" + "\n".join(plines))

        entity_dossiers: list[dict[str, Any]] = bundle.get("entity_dossiers", [])
        disambig_mode = routing.get("disambiguation_mode", "deterministic")
        rendered_dossier = False

        # 0. Cross-Source Entity Graph Briefing ("Prep me for my call with Maya", "Did Maya get back to me about Friday?")
        if entity_dossiers and (
            disambig_mode in {"entity_graph_prep", "semantic_entity_hybrid"}
            or any(w in lower for w in ("prep", "prepare", "call with", "meeting with", "get back", "hear from", "context on", "dossier"))
        ):
            rendered_dossier = True
            for ent in entity_dossiers[:2]:
                ent_header = f"### Cross-Source Briefing: {ent['name']}" + (
                    f" (`{ent['email']}`)" if ent.get("email") else ""
                )
                d_lines: list[str] = []
                if ent["emails"]:
                    d_lines.append("**Linked Gmail Threads:**")
                    for m in ent["emails"][:3]:
                        d_lines.append(
                            f"- **{m['title']}** (`{m.get('status', 'inbox').upper()}`) — *{m.get('summary', '')[:140]}*"
                        )
                else:
                    d_lines.append("- **Gmail**: No direct threads from this contact yet.")

                if ent["calendar_events"]:
                    d_lines.append("**Linked Calendar Events:**")
                    for ev in ent["calendar_events"][:3]:
                        d_lines.append(
                            f"- **{ev['title']}** — `{ev.get('scheduled_at') or 'Upcoming'}` · *{ev.get('subtitle', '')}*"
                        )
                routes = bundle.get("calendar", {}).get("routes", [])
                if routes and ent["calendar_events"]:
                    r0 = routes[0]
                    d_lines.append(f"- **Commute ETA**: `{r0['title']}` — {r0['subtitle']}")

                if ent["drive_files"]:
                    d_lines.append("**Linked Google Drive & Docs:**")
                    for df in ent["drive_files"][:3]:
                        d_lines.append(f"- **{df['title']}** ({df.get('subtitle', 'Google Drive')})")

                if ent["missions"]:
                    d_lines.append("**Linked OMNIS Missions:**")
                    for ms in ent["missions"][:2]:
                        d_lines.append(f"- **{ms['title']}** — *{ms['purpose']}*")

                if ent["tasks"]:
                    d_lines.append("**Linked OMNIS Tasks:**")
                    for tk in ent["tasks"][:3]:
                        d_lines.append(f"- **{tk.get('title')}** (`{tk.get('status', 'pending')}`)")

                sections.append(ent_header + "\n" + "\n".join(d_lines))

        # 1. Self-Aware OS State ("What is happening right now?", "What is my active mission?")
        if (qtype == "os_state" or "happening" in lower) and disambig_mode != "entity_graph_prep":
            if "active mission" in lower and "happening" not in lower:
                cm = state["current_mission"]
                if cm:
                    sections.append(
                        f"Your active mission is **{cm['title']}** ({cm['progress_percent']}% complete).\n"
                        f"- **Purpose**: {cm['purpose']}\n"
                        f"- **Next milestone**: {cm.get('next_action') or 'All current milestones complete'}"
                        + (f"\n- **Bottleneck**: {cm['bottleneck']}" if cm.get("bottleneck") else "")
                    )
                else:
                    sections.append("You don't have an active mission yet—tell me what you're aiming to build and I'll set one up.")
            else:
                proj_line = (
                    f"**`{state['current_project']['name']}`** ({state['current_project']['days_inactive']}d inactive)"
                    if state["current_project"] else "None active"
                )
                miss_line = (
                    f"**{state['current_mission']['title']}** ({state['current_mission']['progress_percent']}% complete)"
                    if state["current_mission"] else "None active"
                )
                app_count = len(state["pending_approvals"])
                run_count = len(state["running_executions"])
                wf_rows = (
                    self._database.list_autonomous_workflows(user_id, limit=25)
                    if hasattr(self._database, "list_autonomous_workflows")
                    else []
                )
                completed_wfs = [w for w in wf_rows if w.get("state") == "COMPLETED"]
                all_projs = self._projects.list(user_id) if hasattr(self._projects, "list") else []
                mems_count = len(self._memory.list_all(user_id)) if hasattr(self._memory, "list_all") else 0
                lines = [
                    "### Live OMNIS Operating State",
                    f"- **Active Project**: {proj_line} ({len(all_projs)} registered workspace(s) total)",
                    f"- **Active Mission**: {miss_line}",
                    f"- **Autonomous Workflows**: **{len(completed_wfs)}** completed of **{len(wf_rows)}** total builds (`/workflows`)",
                    f"- **Stored Memories**: **{mems_count}** held in consciousness (`/memory`)",
                    f"- **Pending Approvals**: **{app_count}** waiting"
                    + (
                        " (" + ", ".join(str(a.get("title") or a.get("kind")) for a in state["pending_approvals"][:3]) + ")"
                        if app_count else " (queue clear)"
                    ),
                    f"- **Running Executions**: **{run_count}** active"
                    + (
                        " (" + ", ".join(f"`{r['title']}` [{r['state']}]" for r in state["running_executions"][:3]) + ")"
                        if run_count else " (idle)"
                    ),
                ]
                if state["recent_events"]:
                    ev = state["recent_events"][-1]
                    lines.append(
                        f"- **Recent Environment Event**: Repository `{ev['project_name']}` changed externally ({ev['files_changed']} file(s) synced & architecture graph refreshed)"
                    )
                if state["warnings"]:
                    lines.append("- **Warnings**: " + "; ".join(state["warnings"][:2]))
                briefing = self._proactive.daily_briefing(user_id) if self._proactive else None
                if briefing and briefing.get("priorities"):
                    lines.append(f"- **Recommended Next Step**: {briefing['priorities'][0]['title']}")
                sections.append("\n".join(lines))

        # 2. Email Awareness ("Do I have any new emails?", "Do I have any emails?")
        if (qtype == "email" or "email" in intents) and not rendered_dossier:
            email_data = bundle.get("email", {})
            g_stat = email_data.get("status", {})
            items = email_data.get("items", [])
            refreshed_tag = " *(refreshed live just now)*" if "email" in routing["live_refreshed_sources"] else ""
            if not g_stat.get("online"):
                sections.append("**Email Status:** Device is currently offline—connect to the internet to check live Gmail.")
            elif not g_stat.get("signed_in"):
                sections.append("**Email Status:** Your Google account isn't signed in yet. Connect your account in **Google Suite** (`/google`) to read live Gmail messages here.")
            elif not items:
                sections.append(f"**Gmail Inbox{refreshed_tag}:** Your inbox is clear—no unread or priority emails right now.")
            else:
                unread = [m for m in items if m.get("status") in {"unread", "action_required"} or m.get("metadata", {}).get("unread")]
                target_list = unread if ("new" in lower or "unread" in lower) and unread else items
                header = f"### Gmail Inbox ({len(unread)} unread of {len(items)} recent){refreshed_tag}"
                mail_lines = [
                    f"- **{m['title']}** — {m['subtitle']}"
                    + (f" · `{m['status'].upper()}`" if m.get("status") == "action_required" else "")
                    + (f"\n  *{m['summary'][:130]}*" if m.get("summary") else "")
                    for m in target_list[:5]
                ]
                sections.append(header + "\n" + "\n".join(mail_lines))

        # 3. Calendar Awareness ("What meetings do I have today?")
        if (qtype == "calendar" or "calendar" in intents) and not rendered_dossier:
            cal_data = bundle.get("calendar", {})
            g_stat = cal_data.get("status", {})
            events = cal_data.get("events", [])
            routes = cal_data.get("routes", [])
            refreshed_tag = " *(refreshed live)*" if "calendar" in routing["live_refreshed_sources"] else ""
            if not g_stat.get("online"):
                sections.append("**Calendar Status:** Google Calendar is currently offline—connect to the internet to sync live events.")
            elif not g_stat.get("signed_in"):
                sections.append("**Calendar Status:** Sign in to your Google account in **Google Suite** (`/google`) to check your live agenda.")
            elif not events:
                sections.append(f"**Google Calendar{refreshed_tag}:** You have no upcoming meetings scheduled on your calendar.")
            else:
                ev_lines = [
                    f"- **{ev['title']}** — `{ev.get('scheduled_at') or 'Scheduled'}` · *{ev['subtitle']}*"
                    for ev in events[:6]
                ]
                if routes:
                    r0 = routes[0]
                    ev_lines.append(f"- **Commute ETA**: `{r0['title']}` — {r0['subtitle']}")
                sections.append(f"### Upcoming Calendar Agenda ({len(events)} event(s)){refreshed_tag}\n" + "\n".join(ev_lines))

        # 4. Approvals Awareness ("Any approvals waiting for me?")
        if qtype == "approvals" or ("approvals" in intents and qtype != "mixed_query"):
            pending = state["pending_approvals"]
            if not pending:
                sections.append("**Approval Queue:** Clear — there are 0 pending approvals waiting for your decision.")
            else:
                app_lines = [
                    f"- **{a.get('title') or a.get('command') or a.get('id')}** (`{a.get('kind', 'approval')}`)"
                    for a in pending[:6]
                ]
                sections.append(
                    f"### Pending Approvals ({len(pending)} waiting for you)\n"
                    + "\n".join(app_lines)
                    + "\n\nYou can approve them inline in the **Context Engine** panel or in **Approvals** (`/approvals`)."
                )

        # 5. Tasks Awareness
        if qtype == "tasks" or ("tasks" in intents and qtype != "mixed_query" and "work on yesterday" not in lower):
            t_bundle = bundle.get("tasks", {})
            omnis_open = [
                t for t in t_bundle.get("omnis_tasks", [])
                if str(t.get("status", "")).lower() in {"pending", "in_progress"}
            ]
            g_open = [
                t for t in t_bundle.get("google_tasks", [])
                if str(t.get("status", "")).lower() != "completed"
            ]
            if not omnis_open and not g_open:
                sections.append("**Task Queue:** All clear—you have no open OMNIS or Google Tasks right now.")
            else:
                t_lines = [f"- **[OMNIS]** **{t['title']}** (`{t.get('status', 'pending')}`)" for t in omnis_open[:5]]
                t_lines.extend(f"- **[Google Tasks]** **{gt['title']}**" for gt in g_open[:5])
                sections.append(f"### Active Tasks ({len(omnis_open) + len(g_open)} open)\n" + "\n".join(t_lines))

        # 6. Projects Awareness ("What project needs attention?")
        if qtype == "projects" or ("projects" in intents and qtype != "mixed_query" and "work on yesterday" not in lower):
            projs = bundle.get("projects", [])
            if not projs:
                sections.append("You haven't registered any projects yet. Create or register one in **Projects** (`/projects`) or ask me to bootstrap a workspace.")
            else:
                stale = sorted([p for p in projs if p["days_inactive"] >= 3], key=lambda x: -x["days_inactive"])
                if stale:
                    top = stale[0]
                    p_lines = [
                        f"**`{top['name']}`** needs your attention most — untouched for **{top['days_inactive']} days**.",
                        "",
                        "**All Workspaces:**",
                        *[
                            f"- **`{p['name']}`**: {'Inactive for ' + str(p['days_inactive']) + ' days' if p['days_inactive'] >= 3 else 'Active recently'} (`{p['root_path']}`)"
                            for p in projs[:6]
                        ],
                    ]
                    sections.append("### Project Attention Summary\n" + "\n".join(p_lines))
                else:
                    sections.append(
                        "### Project Status\nAll registered projects have recent activity:\n"
                        + "\n".join(
                            f"- **`{p['name']}`** {'*(Active)*' if p['is_active'] else ''} — `{p['root_path']}`"
                            for p in projs[:6]
                        )
                    )

        # 7. Temporal Activity & Memory Recall ("What did I work on yesterday?")
        if qtype == "memory_recall":
            projs = bundle.get("projects") or []
            if not projs and hasattr(self._projects, "list"):
                act_map = self._database.get_project_activity_map(user_id) if hasattr(self._database, "get_project_activity_map") else {}
                now = datetime.now(UTC)
                for p in self._projects.list(user_id):
                    ainfo = act_map.get(p.id, {})
                    ldt = _parse_dt(ainfo.get("last_worked_at") or getattr(p, "updated_at", None), now)
                    projs.append({
                        "name": p.name,
                        "days_inactive": max(0, int((now - ldt).total_seconds() // 86400)),
                        "last_worked_at": ldt.isoformat(timespec="seconds"),
                    })
            mems = bundle.get("memory", [])
            tasks_all = self._tasks.list(user_id)
            rec_lines: list[str] = []
            for p in projs:
                if p["days_inactive"] in {0, 1, 2}:
                    when = "yesterday" if p["days_inactive"] == 1 else f"{p['days_inactive']}d ago" if p["days_inactive"] > 0 else "today"
                    rec_lines.append(f"- **Project `{p['name']}`** (last activity {when} · `{p['last_worked_at'][:10]}`)")
            for t in tasks_all[:4]:
                rec_lines.append(f"- **Task**: *{t.get('title')}* (`{t.get('status')}`)")
            for m in mems[:3]:
                rec_lines.append(f"- **Memory**: {m['content'][:120]}")
            if state["recent_conversations"]:
                c0 = state["recent_conversations"][0]
                rec_lines.append(f"- **Recent Conversation**: *{c0.get('title')}*")
            if rec_lines:
                sections.append("### Recent Work & Memory Timeline\n" + "\n".join(rec_lines))
            else:
                sections.append("No recorded project, task, or memory activity was found for yesterday yet.")

        # 8. Holistic Mixed Query ("What should I focus on today?", "What should I prioritize today?")
        if qtype == "mixed_query" and not sections:
            briefing = self._proactive.daily_briefing(user_id) if self._proactive else {"headline": "Ready", "priorities": []}
            continuity = self._proactive.session_continuity(user_id) if self._proactive else {}
            mix_lines = [f"### {briefing['headline']}"]
            if briefing.get("priorities"):
                mix_lines.append(
                    "**Top priorities right now (synthesized across Missions, Projects, Approvals, Tasks & Memory):**\n"
                    + "\n".join(f"{idx + 1}. {p['title']}" for idx, p in enumerate(briefing["priorities"]))
                )
            cal_events = bundle.get("calendar", {}).get("events", [])
            if cal_events:
                mix_lines.append(
                    "**Today's Calendar Commitments:**\n"
                    + "\n".join(f"- **{ev['title']}** ({ev['subtitle']})" for ev in cal_events[:3])
                )
            unread_mails = [
                m for m in bundle.get("email", {}).get("items", [])
                if m.get("status") in {"action_required", "unread"}
            ]
            if unread_mails:
                mix_lines.append(
                    "**Unread Priority Emails:**\n"
                    + "\n".join(f"- **{m['title']}** ({m['subtitle']})" for m in unread_mails[:3])
                )
            if continuity.get("last_project") or continuity.get("last_mission"):
                resume_parts = []
                if continuity.get("last_project"):
                    resume_parts.append(f"project **`{continuity['last_project']['name']}`**")
                if continuity.get("last_mission"):
                    resume_parts.append(f"mission **`{continuity['last_mission']['title']}`** ({continuity['last_mission']['progress_percent']}%)")
                mix_lines.append("Resume immediately with " + " and ".join(resume_parts) + ".")
            sections.append("\n\n".join(mix_lines))

        # 9. Personal Information fallback
        if not sections and qtype == "personal_information":
            traits = bundle.get("personal_profile", [])
            if traits:
                sections.append(
                    "### Your Personal Intelligence Profile\n"
                    + "\n".join(
                        f"- **{t['category'].replace('_', ' ').title()}** (`{t['key']}`): {t['value']}"
                        for t in traits
                    )
                )
            else:
                sections.append(
                    "You haven't saved personal traits yet—tell me your goals, habits, or preferences (e.g., *“My goal is to launch v1 in May”*) and I'll remember them."
                )

        if not sections:
            sections.append("I'm synced with your workspace and ready—ask about your projects, missions, approvals, tasks, calendar, or emails.")

        # Build Inline Action Execution Cards inside the chat reply bubble
        conversational_actions = self._build_inline_actions(
            qtype=qtype,
            intents=intents,
            state=state,
            bundle=bundle,
            entity_dossiers=entity_dossiers,
        )

        reply_message = "\n\n".join(sections)
        evidence_memories = [
            {
                "id": str(src.get("id") or f"os-src-{idx}"),
                "kind": "memory",
                "type": "system_capability",
                "source": "capability_registry",
                "content": f"[{src.get('kind', 'os')}] {src.get('title')}: {src.get('detail')}",
            }
            for idx, src in enumerate(gathered["context_sources"][:8])
        ] or [
            {
                "id": "omnis-live-state-model",
                "kind": "memory",
                "type": "system_capability",
                "source": "capability_registry",
                "content": reply_message[:400],
            }
        ]

        return {
            "message": reply_message,
            "memories": evidence_memories,
            "context_sources": gathered["context_sources"],
            "conversational_routing": routing,
            "conversational_actions": conversational_actions,
            "entity_dossiers": entity_dossiers,
            "omnis_state": state,
        }

    def _build_inline_actions(
        self,
        *,
        qtype: str,
        intents: set[str],
        state: dict[str, Any],
        bundle: dict[str, Any],
        entity_dossiers: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        actions: list[dict[str, Any]] = []
        seen: set[str] = set()

        # 1. Inline Approval Cards (plans, terminal runs, changesets, Google action proposals)
        if qtype in {"approvals", "os_state", "mixed_query"} or "approvals" in intents:
            for app in state.get("pending_approvals", [])[:3]:
                aid = str(app.get("id") or "")
                key = f"approve:{aid}"
                if aid and key not in seen:
                    seen.add(key)
                    actions.append({
                        "id": f"act-approve-{aid}",
                        "action_kind": "approve_item",
                        "target_id": aid,
                        "approval_kind": str(app.get("kind") or "plan"),
                        "title": str(app.get("title") or app.get("command") or aid),
                        "subtitle": f"Pending {str(app.get('kind') or 'plan').replace('_', ' ')} approval",
                    })

        # 2. Inline Gmail Reply Cards (human approval gated before send!)
        candidate_emails: list[dict[str, Any]] = []
        for ent in entity_dossiers:
            candidate_emails.extend(ent.get("emails", [])[:2])
        if qtype in {"email", "mixed_query"} or "email" in intents:
            candidate_emails.extend(bundle.get("email", {}).get("items", [])[:2])
        for em in candidate_emails:
            mid = str(em.get("id") or "")
            key = f"reply:{mid}"
            if not mid or key in seen:
                continue
            disp, addr = _parse_sender(str(em.get("metadata", {}).get("sender") or em.get("subtitle") or ""))
            if not addr:
                continue
            seen.add(key)
            orig_subj = str(em.get("title") or "Message")
            reply_subj = orig_subj if orig_subj.lower().startswith("re:") else f"Re: {orig_subj}"
            actions.append({
                "id": f"act-reply-{mid}",
                "action_kind": "gmail_reply",
                "target_id": mid,
                "to": addr,
                "recipient_name": disp,
                "subject": reply_subj,
                "thread_id": str(em.get("metadata", {}).get("thread_id") or ""),
                "title": f"Reply to {disp} ({addr})",
                "subtitle": orig_subj,
                "suggested_body": f"Hi {disp}, thanks for the note regarding '{orig_subj}' — following up now.",
            })
            if sum(1 for a in actions if a["action_kind"] == "gmail_reply") >= 2:
                break

        # 3. Inline Task Completion Cards (OMNIS Tasks + Google Tasks)
        candidate_omnis_tasks: list[dict[str, Any]] = []
        for ent in entity_dossiers:
            candidate_omnis_tasks.extend(ent.get("tasks", [])[:2])
        if qtype in {"tasks", "mixed_query"} or "tasks" in intents:
            t_bundle = bundle.get("tasks", {})
            candidate_omnis_tasks.extend(t_bundle.get("omnis_tasks", [])[:3])
            for gt in t_bundle.get("google_tasks", [])[:2]:
                if str(gt.get("status", "")).lower() == "completed":
                    continue
                gid = str(gt.get("id") or "")
                key = f"gtask:{gid}"
                if gid and key not in seen:
                    seen.add(key)
                    actions.append({
                        "id": f"act-gtask-{gid}",
                        "action_kind": "complete_task",
                        "task_source": "google",
                        "target_id": gid,
                        "title": str(gt.get("title") or gid),
                        "subtitle": "Google Tasks · Open",
                    })

        for ot in candidate_omnis_tasks:
            if str(ot.get("status", "")).lower() not in {"pending", "in_progress"}:
                continue
            tid = str(ot.get("id") or "")
            key = f"otask:{tid}"
            if tid and key not in seen:
                seen.add(key)
                actions.append({
                    "id": f"act-otask-{tid}",
                    "action_kind": "complete_task",
                    "task_source": "omnis",
                    "target_id": tid,
                    "title": str(ot.get("title") or tid),
                    "subtitle": f"OMNIS Task · {ot.get('status', 'pending')}",
                })
            if sum(1 for a in actions if a["action_kind"] == "complete_task") >= 3:
                break

        return actions[:6]

    # -------------------------------------------------------------------------
    # PHASE 6: DISMISSIBLE PROACTIVE ASSISTANT OBSERVATIONS IN CONVERSE
    # -------------------------------------------------------------------------
    def list_observations(self, user_id: str) -> list[dict[str, Any]]:
        now = datetime.now(UTC)
        state = self.build_state_model(user_id)
        persisted_states = (
            self._database.list_nudge_states(user_id)
            if hasattr(self._database, "list_nudge_states") else {}
        )
        candidates: list[dict[str, Any]] = []

        # 1. Pending approvals observation ("You have 3 pending approvals.")
        app_count = len(state["pending_approvals"])
        if app_count > 0:
            candidates.append({
                "id": "obs-pending-approvals",
                "kind": "approvals",
                "message": f"You have {app_count} pending approval{'s' if app_count != 1 else ''}.",
                "ask_prompt": "Any approvals waiting for me?",
                "state_fingerprint": f"obs-approvals:{app_count}",
            })

        # 2. External repository change & architecture graph refresh observations
        for ev in reversed(state["recent_events"]):
            pname = ev.get("project_name", "Workspace")
            fp = f"obs-watcher:{pname}:{ev.get('detected_at')}"
            candidates.append({
                "id": f"obs-repo-changed-{pname}",
                "kind": "repository_changed",
                "message": f"The repository '{pname}' changed externally ({ev.get('files_changed', 1)} file(s) updated).",
                "ask_prompt": "What is happening right now?",
                "state_fingerprint": fp,
            })
            candidates.append({
                "id": f"obs-arch-refreshed-{pname}",
                "kind": "architecture_refreshed",
                "message": f"The architecture graph for '{pname}' was refreshed.",
                "ask_prompt": "What project needs attention?",
                "state_fingerprint": f"{fp}:graph",
            })
            break

        # 3. Inactive project observation ("Project Alpha has not been updated in 10 days.")
        act_map = (
            self._database.get_project_activity_map(user_id)
            if hasattr(self._database, "get_project_activity_map") else {}
        )
        for proj in self._projects.list(user_id):
            ainfo = act_map.get(proj.id, {})
            ldt = _parse_dt(ainfo.get("last_worked_at") or getattr(proj, "updated_at", None), now)
            days = max(0, int((now - ldt).total_seconds() // 86400))
            if days >= 3:
                candidates.append({
                    "id": f"obs-stale-proj-{proj.id}",
                    "kind": "stale_project",
                    "message": f"{proj.name} has not been updated in {days} days.",
                    "ask_prompt": "What project needs attention?",
                    "state_fingerprint": f"obs-proj:{proj.id}:{ainfo.get('last_worked_at', '')}",
                })

        # 4. Unread priority Gmail observation
        if self._google is not None:
            try:
                gs = self._google.get_status(user_id)
                if gs.get("online") and gs.get("signed_in"):
                    unread = [
                        m for m in self._database.list_google_items(user_id, "gmail")
                        if m.get("status") in {"action_required", "unread"}
                    ]
                    if unread:
                        candidates.append({
                            "id": "obs-unread-email",
                            "kind": "email",
                            "message": f"You have {len(unread)} unread priority email{'s' if len(unread) != 1 else ''}.",
                            "ask_prompt": "Do I have any new emails?",
                            "state_fingerprint": f"obs-email:{len(unread)}:{unread[0]['id']}",
                        })
            except Exception:  # noqa: BLE001, S110
                pass

        visible: list[dict[str, Any]] = []
        for obs in candidates:
            saved = persisted_states.get(obs["id"])
            if saved and saved.get("state_fingerprint") == obs["state_fingerprint"]:
                continue
            visible.append(obs)
            if len(visible) >= 4:
                break
        return visible

    def dismiss_observation(
        self, user_id: str, obs_id: str, state_fingerprint: str | None = None,
    ) -> dict[str, Any]:
        resolved_fp = state_fingerprint
        if resolved_fp is None:
            for obs in self.list_observations(user_id):
                if obs["id"] == obs_id:
                    resolved_fp = obs["state_fingerprint"]
                    break
        return self._database.upsert_nudge_state(
            user_id=user_id,
            nudge_id=obs_id,
            mode="dismiss_until_change",
            state_fingerprint=resolved_fp or "dismissed",
        )
