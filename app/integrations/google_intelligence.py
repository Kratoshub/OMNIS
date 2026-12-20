"""Ultra-low-latency, high-precision Google Workspace Intelligence Engine for OMNIS v2.

Precision-first design:
- NEVER attach unrelated Drive files, college slides, or Memory entries to an email or meeting.
- Strips URLs, ISO timestamps, pure numbers, file extensions, and generic words before matching.
- Automated/no-reply/support emails (e.g. cs.linkedin.com, noreply@, alerts@) are NEVER cross-linked
  to personal Drive files or Second Brain memories.
- Cross-linking requires either an exact phrase match (length >= 5) OR >= 2 distinct meaningful domain tokens.
"""
from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from typing import Any

_DEADLINE_RE = re.compile(
    r"(?i)\b(?:by|before|due|deadline[:\s]+)\s*"
    r"((?:today|tomorrow|eod|end of (?:day|week)|monday|tuesday|wednesday|thursday|friday|"
    r"saturday|sunday|\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}|\d{4}-\d{2}-\d{2}))"
)
_EMAIL_ADDR_RE = re.compile(r"([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})")
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?)?\b")
_AUTOMATED_SENDER_RE = re.compile(
    r"(?i)(?:no-?reply|donotreply|support@|help@|alerts?@|notifications?@|mailer|newsletter|"
    r"billing@|security@|account@|updates?@|info@|team@|cs\.[a-z0-9-]+\.|bounce|automated)"
)
_STOPWORDS = {
    "this", "that", "with", "from", "have", "will", "your", "about", "please", "their", "there",
    "google", "calendar", "gmail", "drive", "document", "docs", "sheet", "sheets", "form", "forms",
    "slides", "pptx", "docx", "xlsx", "meeting", "update", "review", "project", "sync", "live",
    "today", "tomorrow", "friday", "monday", "tuesday", "wednesday", "thursday", "saturday", "sunday",
    "modified", "https", "http", "email", "message", "hello", "thanks", "thank", "regards", "dear",
    "account", "support", "customer", "service", "case", "ticket", "unit", "file", "folder", "link",
    "untrusted", "external", "context", "indexed", "synced", "recent", "untitled", "action", "required",
    "needed", "important", "unread", "subject", "status", "check", "below", "above", "click", "here",
}


def _meaningful_tokens(text: str) -> set[str]:
    """Extract only genuine non-numeric domain words (strips URLs, dates, extensions, boilerplate)."""
    if not text:
        return set()
    cleaned = _URL_RE.sub(" ", text)
    cleaned = _ISO_DATE_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\[[^\]]*\]", " ", cleaned)  # Strip [Google Drive · ...] wrapper prefixes
    cleaned = re.sub(r"\.[a-z0-9]{2,5}\b", " ", cleaned, flags=re.IGNORECASE)
    out: set[str] = set()
    for word in re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", cleaned):
        low = word.lower().strip("_-")
        if len(low) < 4 or low.isdigit() or low in _STOPWORDS:
            continue
        # Skip purely alphanumeric ticket IDs like "261213-004417" or hex hashes
        if sum(c.isdigit() for c in low) > len(low) // 2:
            continue
        out.add(low)
    return out


def _is_strong_match(source_text: str, source_tokens: set[str], target_title: str, target_body: str = "") -> bool:
    """Require strict relevance: exact title phrase (>= 6 chars) OR >= 2 distinct meaningful domain words."""
    clean_title = re.sub(r"\.[a-z0-9]{2,5}$", "", (target_title or "").strip(), flags=re.IGNORECASE)
    clean_title = re.sub(r"^\[[^\]]+\]\s*", "", clean_title).strip()
    if len(clean_title) >= 6 and clean_title.lower() not in _STOPWORDS:
        if clean_title.lower() in (source_text or "").lower():
            return True
    target_tokens = _meaningful_tokens(f"{clean_title} {target_body[:160]}")
    if not source_tokens or not target_tokens:
        return False
    overlap = source_tokens & target_tokens
    return len(overlap) >= 2


def _split_sender(raw: str) -> tuple[str, str]:
    clean = (raw or "").replace("From:", "").strip()
    m = _EMAIL_ADDR_RE.search(clean)
    email = m.group(1) if m else ""
    name = re.sub(r"<[^>]+>", "", clean).replace(email, "").strip(' "\'<>')
    if not name and email:
        name = email.split("@")[0].replace(".", " ").replace("_", " ").title()
    return name or "Unknown Sender", email


def _is_automated_sender(sender_name: str, sender_email: str, subject: str) -> bool:
    blob = f"{sender_name} {sender_email}"
    if _AUTOMATED_SENDER_RE.search(blob):
        return True
    sub_low = (subject or "").lower()
    return any(k in sub_low for k in ("verification code", "otp", "security alert", "case:", "ticket #", "receipt for", "password reset"))


def _match_project(text: str, text_tokens: set[str], projects: list[dict[str, Any]]) -> dict[str, Any] | None:
    low = (text or "").lower()
    if not low or not projects:
        return None
    best: tuple[int, dict[str, Any]] | None = None
    for proj in projects:
        name = str(proj.get("name") or "").strip()
        if len(name) < 3:
            continue
        score = 0
        if re.search(rf"\b{re.escape(name.lower())}\b", low):
            score += 6
        else:
            ptoks = _meaningful_tokens(name)
            overlap = ptoks & text_tokens
            if len(overlap) >= 2:
                score += len(overlap) * 2
        if score >= 4 and (best is None or score > best[0]):
            best = (score, {"id": str(proj.get("id") or ""), "name": name})
    return best[1] if best else None


def _detect_intent_sentiment_action(
    subject: str,
    snippet: str,
    priority: str,
    *,
    is_automated: bool,
) -> tuple[str, str, str, float]:
    blob = f"{subject} {snippet}".lower()
    if any(k in blob for k in ("recovery", "appeal", "account suspended", "verification code", "security alert", "password", "case:", "ticket")):
        return "Support & Account", "neutral", "Review status or reply with any requested verification details.", 0.91
    if is_automated and any(k in blob for k in ("receipt", "invoice", "order", "statement", "subscription")):
        return "Billing / Receipt", "neutral", "Review receipt or keep for your records.", 0.89
    if any(k in blob for k in ("approve", "signoff", "sign-off", "approval", "authorize")):
        return "Approval Required", "urgent", "Review details and confirm approval decision.", 0.92
    if any(k in blob for k in ("deadline", "overdue", "asap", "urgent", "due ")):
        return "Deadline", "urgent", "Confirm completion status before the deadline.", 0.90
    if any(k in blob for k in ("meeting", "schedule", "reschedule", "calendar", "invite", "meet.google")):
        return "Scheduling", "neutral", "Confirm availability or prepare for the meeting.", 0.87
    if any(k in blob for k in ("bug", "deploy", "architecture", "api", "pull request", "github", "database", "audit")):
        return "Engineering", "neutral", "Review technical details and respond if needed.", 0.86
    if "?" in blob or any(k in blob for k in ("could you", "can you", "please share", "let me know", "what do you think")):
        return "Reply Needed", "neutral", "Send a concise answer to the sender's question.", 0.84
    if is_automated:
        return "Notification", "neutral", "Informational update — no reply required.", 0.82
    return (
        "Priority Update" if priority == "critical" else "Update",
        "concerned" if any(k in blob for k in ("issue", "fail", "block", "delay", "risk")) else "neutral",
        "Review and reply if needed.",
        0.78,
    )


def _extract_action_items(text: str) -> list[str]:
    items: list[str] = []
    for sent in re.split(r"[.!?\n]+", text or ""):
        clean = sent.strip()
        if len(clean) < 12:
            continue
        low = clean.lower()
        if any(k in low for k in ("please approve", "please review", "please confirm", "please send", "need to", "deadline", "due ", "action required", "follow up")):
            items.append(clean[:160])
            if len(items) >= 2:
                break
    return items


def analyze_email_intelligence(
    messages: list[dict[str, Any]],
    *,
    projects: list[dict[str, Any]],
    documents: list[dict[str, Any]],
    memories: list[dict[str, Any]],
    calendar_events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build clean, high-precision Email Intelligence cards (zero unrelated cross-links)."""
    out: list[dict[str, Any]] = []
    for msg in messages:
        meta = msg.get("metadata") or {}
        subject = str(msg.get("title") or "(No subject)")
        snippet = str(msg.get("summary") or "")
        sender_raw = str(meta.get("sender") or msg.get("subtitle") or "")
        sender_name, sender_email = _split_sender(sender_raw)
        is_automated = _is_automated_sender(sender_name, sender_email, subject)
        blob = f"{subject} {snippet}"
        toks = _meaningful_tokens(blob)

        unread = bool(meta.get("unread") or msg.get("status") in {"unread", "action_required"})
        raw_priority = str(msg.get("priority") or "normal")
        intent, sentiment, req_action, conf = _detect_intent_sentiment_action(
            subject, snippet, raw_priority, is_automated=is_automated,
        )
        dl_match = _DEADLINE_RE.search(blob)
        deadline = dl_match.group(1).strip() if dl_match else None

        if intent in {"Approval Required", "Deadline"} and unread:
            priority = "critical"
        elif intent in {"Support & Account", "Reply Needed"} and unread:
            priority = "high"
        elif unread or raw_priority in {"critical", "high"}:
            priority = "high" if raw_priority != "critical" else "critical"
        else:
            priority = "normal"

        # Strict precision gate: never pollute automated/support notifications with unrelated personal docs or memories
        if is_automated:
            proj_match = None
            rel_docs: list[dict[str, Any]] = []
            rel_mems: list[dict[str, Any]] = []
            rel_meetings: list[dict[str, Any]] = []
        else:
            proj_match = _match_project(blob, toks, projects)
            rel_docs = [
                {"id": str(d["id"]), "title": str(d["title"]), "service": str(d.get("service") or "drive")}
                for d in documents
                if _is_strong_match(blob, toks, str(d.get("title") or ""))
            ][:2]
            rel_mems = [
                {"id": str(m["id"]), "content": str(m["content"])[:140]}
                for m in memories
                if not str(m.get("content") or "").startswith("[Google Drive")
                and _is_strong_match(blob, toks, "", str(m.get("content") or ""))
            ][:2]
            rel_meetings = [
                {"id": str(ev["id"]), "title": str(ev["title"]), "scheduled_at": ev.get("scheduled_at")}
                for ev in calendar_events
                if (sender_email and sender_email.lower() in [str(a).lower() for a in ((ev.get("metadata") or {}).get("attendees") or [])])
                or _is_strong_match(blob, toks, str(ev.get("title") or ""))
            ][:2]

        action_items = _extract_action_items(f"{subject}. {snippet}")
        if not action_items and intent in {"Approval Required", "Deadline", "Reply Needed"}:
            action_items = [req_action]

        key_points = [p.strip() for p in re.split(r"[.!?\n]+", snippet) if len(p.strip()) > 12][:3] or [subject]

        out.append({
            "id": str(msg["id"]),
            "thread_id": str(meta.get("thread_id") or ""),
            "subject": subject,
            "sender_name": sender_name,
            "sender_email": sender_email,
            "is_automated": is_automated,
            "received_at": msg.get("scheduled_at") or msg.get("updated_at"),
            "received_ms": int((msg.get("metadata") or {}).get("internal_date_ms") or 0),
            "unread": unread,
            "status": str(msg.get("status") or "read"),
            "intent": intent,
            "priority": priority,
            "deadline": deadline,
            "sentiment": sentiment,
            "referenced_project": proj_match,
            "required_action": req_action,
            "summary": snippet or subject,
            "key_points": key_points,
            "action_items": action_items,
            "related_documents": rel_docs,
            "related_memories": rel_mems,
            "related_meetings": rel_meetings,
            "confidence": round(conf, 2),
        })

    # Always show latest emails first (strict newest-first chronological ordering)
    def _recency_key(e: dict[str, Any]) -> tuple[int, str]:
        ms = int(e.get("received_ms") or 0)
        ts = str(e.get("received_at") or "")
        return (ms, ts)

    out.sort(key=_recency_key, reverse=True)
    return out


def analyze_document_intelligence(
    *,
    drive_items: list[dict[str, Any]],
    sheets_items: list[dict[str, Any]],
    forms_items: list[dict[str, Any]],
    projects: list[dict[str, Any]],
    memories: list[dict[str, Any]],
    contacts: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Transform Drive, Docs, Sheets & Google Forms into clean, accessible workspace files."""
    seen_ids: set[str] = set()
    combined: list[tuple[str, dict[str, Any]]] = []
    for item in forms_items:
        seen_ids.add(str(item["id"]))
        combined.append(("forms", item))
    for item in sheets_items:
        seen_ids.add(str(item["id"]))
        combined.append(("sheets", item))
    for item in drive_items:
        if str(item["id"]) not in seen_ids:
            combined.append(("drive", item))

    docs_out: list[dict[str, Any]] = []
    for svc, item in combined:
        meta = item.get("metadata") or {}
        title = str(item.get("title") or "Untitled")
        subtitle = str(item.get("subtitle") or "")
        summary_raw = str(item.get("summary") or "")
        mime = str(meta.get("mime_type") or "")
        kind = (
            "Google Form" if svc == "forms" or "form" in mime
            else "Google Sheet" if svc == "sheets" or "spreadsheet" in mime
            else "Google Doc" if "document" in mime
            else "Google Slides" if "presentation" in mime
            else "PDF" if "pdf" in mime
            else "Drive File"
        )
        blob = f"{title} {'' if summary_raw.startswith('http') else summary_raw}"
        toks = _meaningful_tokens(blob)
        proj_match = _match_project(blob, toks, projects)
        dl_match = _DEADLINE_RE.search(blob)
        action_items = _extract_action_items("" if summary_raw.startswith("http") else summary_raw)
        if kind == "Google Form" and int(meta.get("response_count") or 0) > 0:
            action_items.insert(0, f"Review {meta.get('response_count')} live response(s).")

        people = [
            str(c.get("title"))
            for c in contacts
            if _is_strong_match(blob, toks, str(c.get("title") or ""))
        ][:3]
        rel_mems = [
            {"id": str(m["id"]), "content": str(m["content"])[:130]}
            for m in memories
            if not str(m.get("content") or "").startswith("[Google Drive")
            and _is_strong_match(blob, toks, "", str(m.get("content") or ""))
        ][:2]

        clean_summary = (
            f"{meta.get('question_count', 0)} questions · {meta.get('response_count', 0)} responses"
            + (f" — {summary_raw}" if summary_raw and not summary_raw.startswith("http") else "")
            if kind == "Google Form"
            else (
                summary_raw if (summary_raw and not summary_raw.startswith("http"))
                else subtitle or kind
            )
        )

        docs_out.append({
            "id": str(item["id"]),
            "service": svc,
            "kind": kind,
            "title": title,
            "subtitle": subtitle,
            "summary": clean_summary,
            "web_link": str(meta.get("web_link") or (summary_raw if summary_raw.startswith("http") else "")),
            "modified_at": str(meta.get("modified_time") or item.get("updated_at") or ""),
            "referenced_project": proj_match,
            "action_items": action_items,
            "decisions": [],
            "deadlines": [dl_match.group(1)] if dl_match else [],
            "entities": sorted(toks)[:4],
            "people": people,
            "related_memories": rel_mems,
            "form_metrics": (
                {
                    "question_count": int(meta.get("question_count") or 0),
                    "response_count": int(meta.get("response_count") or 0),
                    "latest_response_at": str(meta.get("latest_response_at") or ""),
                }
                if kind == "Google Form" else None
            ),
            "sheet_tabs": list(meta.get("tabs") or []) if kind == "Google Sheet" else [],
            "confidence": 0.91 if proj_match else 0.84,
        })
    return docs_out


def analyze_calendar_intelligence(
    events: list[dict[str, Any]],
    *,
    email_intel: list[dict[str, Any]],
    doc_intel: list[dict[str, Any]],
    memories: list[dict[str, Any]],
    conflicts: list[dict[str, Any]],
    projects: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Enrich Calendar meetings strictly with verified attendee or strong topic matches."""
    conflict_by_id: dict[str, dict[str, Any]] = {}
    for c in conflicts:
        conflict_by_id[str(c["event_a_id"])] = c
        conflict_by_id[str(c["event_b_id"])] = c

    out: list[dict[str, Any]] = []
    for ev in events:
        meta = ev.get("metadata") or {}
        title = str(ev.get("title") or "(No title)")
        desc = str(ev.get("summary") or "")
        attendees = [str(a) for a in (meta.get("attendees") or [])]
        meet_link = str(meta.get("hangout_link") or "")
        blob = f"{title} {desc}"
        toks = _meaningful_tokens(blob)
        att_low = {a.lower() for a in attendees}
        conflict = conflict_by_id.get(str(ev["id"]))
        proj_match = _match_project(blob, toks, projects)

        rel_emails = [
            {"id": e["id"], "subject": e["subject"], "sender_name": e["sender_name"], "priority": e["priority"]}
            for e in email_intel
            if not e.get("is_automated")
            and ((e["sender_email"].lower() in att_low) or _is_strong_match(blob, toks, e["subject"]))
        ][:3]
        rel_docs = [
            {"id": d["id"], "title": d["title"], "kind": d["kind"]}
            for d in doc_intel
            if _is_strong_match(blob, toks, d["title"])
        ][:2]
        rel_mems = [
            {"id": str(m["id"]), "content": str(m["content"])[:130]}
            for m in memories
            if not str(m.get("content") or "").startswith("[Google Drive")
            and _is_strong_match(blob, toks, "", str(m.get("content") or ""))
        ][:2]

        high_imp = bool(
            conflict
            or len(attendees) >= 2
            or any(k in title.lower() for k in ("review", "architecture", "series", "launch", "client", "board", "demo", "interview", "audit"))
        )
        importance = "high" if high_imp else "medium" if (attendees or meet_link) else "normal"
        prep_reqs: list[str] = []
        if conflict:
            prep_reqs.append(f"Resolve {conflict['overlap_minutes']}m overlap with '{conflict['event_b_title']}'.")
        if rel_emails:
            prep_reqs.append(f"Review {len(rel_emails)} related email thread(s) before joining.")
        if rel_docs:
            prep_reqs.append(f"Open linked {rel_docs[0]['kind']}: '{rel_docs[0]['title']}'.")
        if not prep_reqs:
            prep_reqs.append(f"Confirm agenda & key decisions for '{title}'.")

        out.append({
            "id": str(ev["id"]),
            "title": title,
            "scheduled_at": ev.get("scheduled_at"),
            "end_at": meta.get("end_at"),
            "location": str(ev.get("location") or ""),
            "meet_link": meet_link,
            "attendees": attendees,
            "importance": importance,
            "has_conflict": conflict is not None,
            "conflict_detail": conflict,
            "referenced_project": proj_match,
            "preparation_requirements": prep_reqs,
            "related_emails": rel_emails,
            "related_documents": rel_docs,
            "related_memories": rel_mems,
            "suggested_prep_notes": desc[:220] or f"Align attendees on deliverables and next steps for {title}.",
        })
    return out


_ACTIONABLE_MAIL_RE = re.compile(
    r"\b(?:assignment|homework|submission|submit|deadline|due\s+(?:by|on|date)|"
    r"meeting|interview|call\s+scheduled|zoom|google\s+meet|calendar\s+invite|"
    r"to[- ]?do|action\s+required|please\s+(?:review|approve|complete|send|fill|sign|confirm|update|reply)|"
    r"deliverable|project\s+review|exam|quiz|presentation|demo|follow[- ]?up|invoice\s+due|rsvp)\b",
    re.IGNORECASE,
)


def build_default_completion_tips(title: str, *, kind: str = "task", due: str | None = None) -> list[str]:
    """Generate crisp, practical completion steps for any task, assignment, or meeting."""
    low = (title or "").lower()
    due_tip = f"Block a focused 30–45 minute slot ahead of {due} to avoid last-minute rush." if due else "Reserve a dedicated 30-minute focus block on your calendar today."
    if any(w in low for w in ("assignment", "homework", "exam", "quiz", "report", "paper", "lab")):
        return [
            "Break the assignment into 3 milestones: requirements check, core draft/solution, and final verification.",
            due_tip,
            "Open Chat with OMNIS to outline, debug, or review your draft before submitting.",
        ]
    if kind == "meeting" or any(w in low for w in ("meeting", "call", "interview", "sync", "demo", "presentation", "review")):
        return [
            "List 3 key talking points or questions you want resolved during the session.",
            "Review any linked Project Brain files or Google Docs 15 minutes beforehand.",
            due_tip,
        ]
    if any(w in low for w in ("invoice", "payment", "form", "sign", "approve", "rsvp")):
        return [
            "Verify the sender, amount/details, and exact deadline before taking action.",
            due_tip,
            "Keep a quick confirmation note or receipt archived in Second Brain once completed.",
        ]
    return [
        f"Clarify the exact 'done' outcome for \"{title[:60]}\" and list the first concrete step.",
        due_tip,
        "Use 'Work in Chat →' to let OMNIS help draft, research, or execute the next step.",
    ]


def build_mail_todo_proposals(
    email_intel: list[dict[str, Any]],
    *,
    decided_email_ids: set[str] | None = None,
    existing_task_titles: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Inspect synced emails and propose To-Do items ONLY for actionable mails (assignments, deadlines, meetings, to-dos).

    Normal/FYI/newsletter emails are ignored completely. Every proposal waits for explicit user approval.
    """
    decided = decided_email_ids or set()
    existing = {t.strip().lower()[:60] for t in (existing_task_titles or set())}
    proposals: list[dict[str, Any]] = []

    for em in email_intel:
        eid = str(em.get("id") or "")
        if not eid or eid in decided:
            continue
        subj = str(em.get("subject") or "").strip()
        summary = str(em.get("summary") or "").strip()
        hay = f"{subj} {summary}"
        intent = str(em.get("intent") or "")
        is_auto = bool(em.get("is_automated"))

        has_actionable_signal = bool(_ACTIONABLE_MAIL_RE.search(hay)) or intent in {
            "Approval Required", "Deadline", "Meeting Request",
        }
        if not has_actionable_signal:
            continue
        if is_auto and not re.search(r"\b(?:assignment|deadline|due|meeting|interview|exam|submit|action\s+required|invoice\s+due)\b", hay, re.IGNORECASE):
            continue
        if subj.lower()[:60] in existing:
            continue

        if re.search(r"\b(?:assignment|homework|exam|quiz|submit|submission)\b", hay, re.IGNORECASE):
            reason = "Assignment / Submission detected in email"
            kind = "assignment"
        elif re.search(r"\b(?:meeting|interview|call|zoom|google\s+meet|rsvp)\b", hay, re.IGNORECASE) or intent == "Meeting Request":
            reason = "Meeting / Schedule date detected in email"
            kind = "meeting"
        elif em.get("deadline") or intent == "Deadline":
            reason = f"Deadline detected ({em.get('deadline') or 'upcoming'})"
            kind = "deadline"
        else:
            reason = f"Actionable To-Do detected ({intent or 'Follow-up'})"
            kind = "task"

        proposals.append({
            "id": f"mail-todo-{eid}",
            "email_id": eid,
            "title": subj[:140] or "Follow up on email",
            "sender": str(em.get("sender_name") or "Sender"),
            "summary": summary[:220],
            "reason": reason,
            "kind": kind,
            "due": em.get("deadline"),
            "priority": str(em.get("priority") or "normal"),
            "received_at": em.get("received_at"),
            "suggestions": build_default_completion_tips(subj, kind=kind, due=em.get("deadline")),
        })

    return proposals[:12]


def build_unified_tasks(
    *,
    google_tasks: list[dict[str, Any]],
    email_intel: list[dict[str, Any]],
    calendar_intel: list[dict[str, Any]],
    omnis_tasks: list[dict[str, Any]],
    task_suggestions: dict[str, list[str]] | None = None,
) -> list[dict[str, Any]]:
    """Unify approved Google Tasks, high-importance meeting prep & OMNIS tasks (emails require explicit approval first)."""
    unified: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    sugg_map = task_suggestions or {}

    def _add(item: dict[str, Any]) -> None:
        key = item["title"].strip().lower()[:60]
        if not key or key in seen_titles:
            return
        seen_titles.add(key)
        unified.append(item)

    for gt in google_tasks:
        raw_id = str(gt["id"])
        title = str(gt.get("title") or "Untitled Task")
        due = gt.get("scheduled_at")
        tips = sugg_map.get(raw_id) or build_default_completion_tips(title, due=str(due) if due else None)
        _add({
            "id": f"gtask-{raw_id}",
            "raw_id": raw_id,
            "source": "google_tasks",
            "source_label": "Google Tasks",
            "title": title,
            "detail": str(gt.get("summary") or gt.get("subtitle") or ""),
            "status": str(gt.get("status") or "open"),
            "priority": "normal",
            "due": due,
            "project_name": None,
            "suggestions": tips,
        })

    for ev in calendar_intel:
        if ev["importance"] == "high" or ev["has_conflict"]:
            title = f"Prepare for {ev['title']}"
            _add({
                "id": f"cal-prep-{ev['id']}",
                "raw_id": ev["id"],
                "source": "meeting_prep",
                "source_label": "Meeting Prep",
                "title": title,
                "detail": ev["preparation_requirements"][0],
                "status": "open",
                "priority": "high" if ev["has_conflict"] else "normal",
                "due": ev["scheduled_at"],
                "project_name": ev["referenced_project"]["name"] if ev["referenced_project"] else None,
                "suggestions": build_default_completion_tips(title, kind="meeting", due=str(ev.get("scheduled_at") or "")),
            })

    for ot in omnis_tasks:
        if str(ot.get("status") or "").lower() == "completed":
            continue
        raw_id = str(ot.get("id") or "")
        title = str(ot.get("title") or ot.get("description") or "OMNIS Task")
        due = ot.get("due_date")
        _add({
            "id": f"omnis-{raw_id}",
            "raw_id": raw_id,
            "source": "omnis_task",
            "source_label": "OMNIS Task",
            "title": title,
            "detail": str(ot.get("status") or "pending"),
            "status": str(ot.get("status") or "open"),
            "priority": str(ot.get("priority") or "normal"),
            "due": due,
            "project_name": ot.get("project_name"),
            "suggestions": sugg_map.get(raw_id) or build_default_completion_tips(title, due=str(due) if due else None),
        })

    order = {"critical": 0, "high": 1, "normal": 2, "low": 3}
    unified.sort(key=lambda t: (1 if t["status"] == "completed" else 0, order.get(t["priority"], 2)))
    return unified


def build_memory_candidates(
    *,
    email_intel: list[dict[str, Any]],
    doc_intel: list[dict[str, Any]],
    calendar_intel: list[dict[str, Any]],
    existing_memories: list[dict[str, Any]],
    dismissed_ids: set[str],
) -> list[dict[str, Any]]:
    """Surface ONLY high-signal approval-gated Memory Candidates (zero noise from random files/newsletters)."""
    existing_blob = " ".join(str(m.get("content") or "").lower() for m in existing_memories[:80])
    candidates: list[dict[str, Any]] = []

    def _cand_id(prefix: str, raw_id: str) -> str:
        digest = hashlib.sha1(f"{prefix}:{raw_id}".encode("utf-8")).hexdigest()[:10]
        return f"mcand-{digest}"

    for em in email_intel[:6]:
        if em.get("is_automated"):
            continue
        cid = _cand_id("gmail", em["id"])
        if cid in dismissed_ids or em["subject"].lower() in existing_blob:
            continue
        if em["intent"] in {"Approval Required", "Deadline", "Engineering"} or em["deadline"]:
            candidates.append({
                "id": cid,
                "category": "Email Commitment",
                "title": em["subject"],
                "content": (
                    f"From {em['sender_name']}: {em['subject']}"
                    + (f" (Deadline: {em['deadline']})" if em["deadline"] else "")
                    + f" — {em['summary'][:160]}"
                ),
                "source_service": "gmail",
                "source_id": em["id"],
                "project_id": em["referenced_project"]["id"] if em["referenced_project"] else None,
                "project_name": em["referenced_project"]["name"] if em["referenced_project"] else None,
                "confidence": em["confidence"],
            })

    for doc in doc_intel[:6]:
        # Only suggest a document as a memory candidate if it links to a project OR is an active Form with responses
        is_active_form = doc["kind"] == "Google Form" and (doc.get("form_metrics") or {}).get("response_count", 0) > 0
        if not doc.get("referenced_project") and not is_active_form:
            continue
        cid = _cand_id(doc["service"], doc["id"])
        if cid in dismissed_ids or doc["title"].lower() in existing_blob:
            continue
        candidates.append({
            "id": cid,
            "category": "Form Responses" if is_active_form else "Project Document",
            "title": doc["title"],
            "content": f"{doc['kind']} '{doc['title']}': {doc['summary'][:180]}",
            "source_service": doc["service"],
            "source_id": doc["id"],
            "project_id": doc["referenced_project"]["id"] if doc["referenced_project"] else None,
            "project_name": doc["referenced_project"]["name"] if doc["referenced_project"] else None,
            "confidence": doc["confidence"],
        })

    for ev in calendar_intel[:4]:
        cid = _cand_id("calendar", ev["id"])
        if cid in dismissed_ids or ev["title"].lower() in existing_blob:
            continue
        if ev["importance"] == "high":
            candidates.append({
                "id": cid,
                "category": "Upcoming Meeting",
                "title": ev["title"],
                "content": f"Meeting '{ev['title']}' with {', '.join(ev['attendees'][:3]) or 'team'}: {ev['suggested_prep_notes'][:150]}",
                "source_service": "calendar",
                "source_id": ev["id"],
                "project_id": ev["referenced_project"]["id"] if ev["referenced_project"] else None,
                "project_name": ev["referenced_project"]["name"] if ev["referenced_project"] else None,
                "confidence": 0.85,
            })

    return candidates[:5]


def compute_workspace_health(
    *,
    signed_in: bool,
    token_expires_at: str | None,
    email_intel: list[dict[str, Any]],
    calendar_intel: list[dict[str, Any]],
    doc_intel: list[dict[str, Any]],
    unified_tasks: list[dict[str, Any]],
    conflicts: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute real Workspace Health metrics and token health without fabricated data."""
    if not signed_in:
        return {
            "overall_score": 0,
            "inbox_health": 0,
            "meeting_load_label": "Not Connected",
            "meeting_count": 0,
            "conflicts_count": 0,
            "pending_responses": 0,
            "open_commitments": 0,
            "project_impact_pct": 0,
            "document_activity": 0,
            "context_coverage_pct": 0,
            "token_health": "disconnected",
            "token_expires_in_minutes": None,
        }

    total_mail = max(1, len(email_intel))
    unread_count = sum(1 for e in email_intel if e["unread"])
    critical_count = sum(1 for e in email_intel if e["priority"] == "critical")
    pending_resp = sum(
        1 for e in email_intel
        if e["unread"] and e["intent"] in {"Approval Required", "Deadline", "Reply Needed"}
    )
    inbox_health = max(25, min(100, int(100 - (unread_count / total_mail) * 35 - critical_count * 12)))

    meeting_count = len(calendar_intel)
    meeting_load = (
        "Heavy" if meeting_count >= 6 or len(conflicts) >= 2
        else "Balanced" if meeting_count >= 2
        else "Light"
    )
    open_commitments = sum(1 for t in unified_tasks if t["status"] != "completed")
    total_artifacts = max(1, len(email_intel) + len(doc_intel) + len(calendar_intel))
    linked_projects = (
        sum(1 for e in email_intel if e["referenced_project"])
        + sum(1 for d in doc_intel if d["referenced_project"])
        + sum(1 for c in calendar_intel if c["referenced_project"])
    )
    linked_context = (
        sum(1 for e in email_intel if e["related_documents"] or e["related_memories"] or e["referenced_project"])
        + sum(1 for d in doc_intel if d["related_memories"] or d["referenced_project"])
        + sum(1 for c in calendar_intel if c["related_emails"] or c["related_documents"] or c["related_memories"])
    )
    project_impact_pct = min(100, int(round((linked_projects / total_artifacts) * 100)))
    context_coverage_pct = min(100, int(round((linked_context / total_artifacts) * 100)))
    overall = max(30, min(100, int(round(inbox_health * 0.55 + (100 - len(conflicts) * 18) * 0.25 + max(50, context_coverage_pct) * 0.20))))

    token_health = "valid"
    expires_mins: int | None = None
    if token_expires_at:
        try:
            exp_dt = datetime.fromisoformat(str(token_expires_at).replace("Z", "+00:00"))
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=UTC)
            expires_mins = int((exp_dt - datetime.now(UTC)).total_seconds() // 60)
            if expires_mins <= 0:
                token_health = "auto_refresh_ready"
            elif expires_mins <= 10:
                token_health = "expiring_soon"
        except ValueError:
            pass

    return {
        "overall_score": overall,
        "inbox_health": inbox_health,
        "meeting_load_label": meeting_load,
        "meeting_count": meeting_count,
        "conflicts_count": len(conflicts),
        "pending_responses": pending_resp,
        "open_commitments": open_commitments,
        "project_impact_pct": project_impact_pct,
        "document_activity": len(doc_intel),
        "context_coverage_pct": context_coverage_pct,
        "token_health": token_health,
        "token_expires_in_minutes": expires_mins,
    }


def build_executive_briefing_lines(
    *,
    email_intel: list[dict[str, Any]],
    calendar_intel: list[dict[str, Any]],
    doc_intel: list[dict[str, Any]],
    conflicts: list[dict[str, Any]],
    workflows_waiting: int,
) -> list[dict[str, str]]:
    """Generate crisp, 100%-real executive briefing bullets."""
    lines: list[dict[str, str]] = []
    important_mail = [e for e in email_intel if e["priority"] in {"critical", "high"}]
    if important_mail:
        verb = "needs" if len(important_mail) == 1 else "need"
        lines.append({
            "tone": "amber" if any(e["priority"] == "critical" for e in important_mail) else "cyan",
            "text": f"{len(important_mail)} important email{'s' if len(important_mail) != 1 else ''} {verb} attention.",
        })
    if calendar_intel:
        suffix = f" ({len(conflicts)} conflict{'s' if len(conflicts) != 1 else ''})" if conflicts else ""
        lines.append({
            "tone": "amber" if conflicts else "gold",
            "text": f"{len(calendar_intel)} upcoming meeting{'s' if len(calendar_intel) != 1 else ''}{suffix}.",
        })
    proj_docs = [d for d in doc_intel if d["referenced_project"]]
    if proj_docs:
        proj_name = proj_docs[0]["referenced_project"]["name"]
        lines.append({
            "tone": "cyan",
            "text": f"{proj_name} workspace documents updated ({len(proj_docs)} linked).",
        })
    elif doc_intel:
        forms_n = sum(1 for d in doc_intel if d["kind"] == "Google Form")
        lines.append({
            "tone": "gold",
            "text": f"{len(doc_intel)} workspace file{'s' if len(doc_intel) != 1 else ''} available"
            + (f" ({forms_n} Google Form{'s' if forms_n != 1 else ''})." if forms_n else "."),
        })
    deadlines = [e for e in email_intel if e["deadline"]]
    if deadlines:
        lines.append({
            "tone": "amber",
            "text": f"{len(deadlines)} deadline{'s' if len(deadlines) != 1 else ''} approaching (next: {deadlines[0]['deadline']}).",
        })
    if workflows_waiting > 0:
        lines.append({
            "tone": "amber",
            "text": f"{workflows_waiting} approval gate{'s' if workflows_waiting != 1 else ''} awaiting your decision.",
        })
    return lines
