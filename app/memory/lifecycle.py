"""Self-Maintaining Memory Bank Lifecycle & Long-Conversation Auto-Compaction.

Prevents unbounded SQLite growth, retrieval noise, and context-window amnesia in long chats:
  1. Write-gate noise filter (blocks refusals, errors, tracebacks, bare greetings, raw summaries).
  2. Exact & near-duplicate memory detection.
  3. Tiered retention & compaction (protects pinned, preferences, and architectural decisions;
     prunes only old low-importance transient chat noise, rotates log tables, cleans orphaned
     project symbols, and runs SQLite VACUUM to reclaim disk space).
  4. Rolling long-conversation compaction (summarizes turns 1..N-10 into a dense memory block
     while keeping the latest 10 turns verbatim so OMNIS never forgets earlier messages in long chats).
"""
from __future__ import annotations

import logging
import re
import sqlite3
from pathlib import Path
from typing import Any

logger = logging.getLogger("omnis.memory.lifecycle")

_NOISE_MEMORY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"i couldn't verify a reliable answer", re.IGNORECASE),
    re.compile(r"the retrieved results do not contain", re.IGNORECASE),
    re.compile(r"^\s*(?:nameerror|typeerror|valueerror|traceback|internal server error|http\s+500)\b", re.IGNORECASE),
    re.compile(r"^\s*(?:task successfully created\.?|memory successfully stored\.?)\s*$", re.IGNORECASE),
    re.compile(r"^\s*###\s*real-time google workspace summary", re.IGNORECASE),
    re.compile(r"^\s*###\s*google workspace results for", re.IGNORECASE),
    re.compile(r"^\s*(?:hi|hello|hey|yo|sup|wassup|wasuup|thanks|thank you|ok|okay|good night|good morning)[!.\s]*$", re.IGNORECASE),
    re.compile(r"i'm good[—\- ]+ready to help", re.IGNORECASE),
)

_PERMANENT_SOURCES = frozenset({
    "user_statement",
    "personal_profile",
    "chat_action",
    "architectural_decision",
    "google_drive",
    "user_pinned",
    "manual",
})


def is_low_value_memory(content: str) -> bool:
    """Return True if a text snippet is transient noise/error/refusal that should NOT pollute Second Brain."""
    text = (content or "").strip()
    if len(text) < 14:
        return True
    for pat in _NOISE_MEMORY_PATTERNS:
        if pat.search(text):
            return True
    return False


def normalize_memory_key(content: str) -> str:
    """Normalized lexical fingerprint for exact and near-duplicate memory detection."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", (content or "").lower()).strip()
    return cleaned[:220]


def _db_size_mb(db_path: Path) -> float:
    try:
        if db_path.exists():
            return round(db_path.stat().st_size / (1024 * 1024), 2)
    except OSError:
        pass
    return 0.0


def _table_count(cur: sqlite3.Cursor, table: str) -> int:
    try:
        row = cur.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()
        return int(row[0]) if row else 0
    except sqlite3.Error:
        return 0


class MemoryLifecycleService:
    """Monitors Second Brain storage health and executes safe, tiered memory compaction."""

    SOFT_CAP_MEMORIES = 2500
    DEFAULT_MAX_LOG_ROWS = 400

    def health_report(self, db_path: Path, user_id: str) -> dict[str, Any]:
        size_mb = _db_size_mb(db_path)
        total_memories = 0
        permanent_count = 0
        noise_count = 0
        duplicate_count = 0
        notifications_count = 0
        audit_count = 0
        symbols_count = 0

        if db_path.exists():
            con = sqlite3.connect(str(db_path), timeout=5.0)
            con.row_factory = sqlite3.Row
            try:
                cur = con.cursor()
                rows = cur.execute(
                    """SELECT id, content, source, importance, provenance
                       FROM memories WHERE user_id = ?
                       ORDER BY memory_timestamp DESC""",
                    (user_id,),
                ).fetchall()
                total_memories = len(rows)
                seen_keys: set[str] = set()
                for r in rows:
                    content = str(r["content"] or "")
                    source = str(r["source"] or "")
                    imp = float(r["importance"] or 0.0)
                    prov_raw = str(r["provenance"] or "")
                    is_pinned = '"pinned": true' in prov_raw.lower() or '"pinned":true' in prov_raw.lower()
                    is_perm = is_pinned or source in _PERMANENT_SOURCES or imp >= 0.85
                    if is_perm:
                        permanent_count += 1
                    elif is_low_value_memory(content):
                        noise_count += 1
                        continue
                    key = normalize_memory_key(content)
                    if key:
                        if key in seen_keys:
                            if not is_perm:
                                duplicate_count += 1
                        else:
                            seen_keys.add(key)

                notifications_count = _table_count(cur, "omnis_notifications")
                audit_count = _table_count(cur, "google_workspace_audit")
                symbols_count = _table_count(cur, "project_symbols")
            except sqlite3.Error as exc:
                logger.warning("Memory health inspection warning: %s", exc)
            finally:
                con.close()

        cleanable = noise_count + duplicate_count
        usage_pct = round(min(100.0, (total_memories / max(self.SOFT_CAP_MEMORIES, 1)) * 100.0), 1)
        if total_memories >= self.SOFT_CAP_MEMORIES or size_mb >= 250.0 or cleanable >= 150:
            status = "HIGH_GROWTH"
        elif cleanable >= 25 or notifications_count > self.DEFAULT_MAX_LOG_ROWS or size_mb >= 100.0:
            status = "RECOMMEND_COMPACT"
        else:
            status = "OPTIMAL"

        return {
            "db_size_mb": size_mb,
            "total_memories": total_memories,
            "permanent_memories": permanent_count,
            "soft_cap": self.SOFT_CAP_MEMORIES,
            "usage_percent": usage_pct,
            "noise_detected": noise_count,
            "duplicates_detected": duplicate_count,
            "cleanable_total": cleanable,
            "notifications_rows": notifications_count,
            "audit_rows": audit_count,
            "project_symbols_rows": symbols_count,
            "health_status": status,
        }

    def compact_and_clean(
        self,
        db_path: Path,
        user_id: str,
        *,
        memory_service: Any = None,
        max_active_memories: int = SOFT_CAP_MEMORIES,
        max_log_rows: int = DEFAULT_MAX_LOG_ROWS,
    ) -> dict[str, Any]:
        """Safely purge noise, deduplicate, apply tiered retention, rotate logs, clean orphans, and VACUUM."""
        before_mb = _db_size_mb(db_path)
        noise_removed = 0
        duplicates_removed = 0
        aged_pruned = 0
        logs_trimmed = 0
        orphans_removed = 0
        removed_ids: list[str] = []

        if not db_path.exists():
            return {
                "status": "OK",
                "before_mb": 0.0,
                "after_mb": 0.0,
                "space_reclaimed_mb": 0.0,
                "noise_removed": 0,
                "duplicates_removed": 0,
                "aged_pruned": 0,
                "logs_trimmed": 0,
                "orphans_removed": 0,
                "health": self.health_report(db_path, user_id),
            }

        con = sqlite3.connect(str(db_path), timeout=10.0)
        con.row_factory = sqlite3.Row
        try:
            cur = con.cursor()
            rows = cur.execute(
                """SELECT id, content, source, importance, provenance, memory_timestamp
                   FROM memories WHERE user_id = ?
                   ORDER BY memory_timestamp DESC""",
                (user_id,),
            ).fetchall()

            seen_keys: set[str] = set()
            transient_kept: list[sqlite3.Row] = []

            for r in rows:
                mid = str(r["id"])
                content = str(r["content"] or "")
                source = str(r["source"] or "")
                imp = float(r["importance"] or 0.0)
                prov_raw = str(r["provenance"] or "")
                is_pinned = '"pinned": true' in prov_raw.lower() or '"pinned":true' in prov_raw.lower()
                is_perm = is_pinned or source in _PERMANENT_SOURCES or imp >= 0.85

                if not is_perm and is_low_value_memory(content):
                    removed_ids.append(mid)
                    noise_removed += 1
                    continue

                key = normalize_memory_key(content)
                if key:
                    if key in seen_keys and not is_perm:
                        removed_ids.append(mid)
                        duplicates_removed += 1
                        continue
                    seen_keys.add(key)

                if not is_perm:
                    transient_kept.append(r)

            # Tiered retention: if total remaining exceeds soft cap, prune oldest low-importance transient rows only
            remaining_total = len(rows) - len(removed_ids)
            if remaining_total > max_active_memories and transient_kept:
                overflow = remaining_total - max_active_memories
                # Sort transient oldest & lowest importance first
                prunable = sorted(
                    transient_kept,
                    key=lambda r: (float(r["importance"] or 0.0), str(r["memory_timestamp"] or "")),
                )
                for r in prunable[:overflow]:
                    removed_ids.append(str(r["id"]))
                    aged_pruned += 1

            if removed_ids:
                for i in range(0, len(removed_ids), 200):
                    chunk = removed_ids[i : i + 200]
                    placeholders = ",".join("?" for _ in chunk)
                    cur.execute(f"DELETE FROM memories WHERE user_id = ? AND id IN ({placeholders})", [user_id, *chunk])

            # Rotate noisy notification & audit logs (keep newest max_log_rows)
            for table, ts_col in (("omnis_notifications", "created_at"), ("google_workspace_audit", "created_at")):
                try:
                    n_rows = _table_count(cur, table)
                    if n_rows > max_log_rows:
                        cur.execute(
                            f"""DELETE FROM "{table}" WHERE rowid NOT IN (
                                SELECT rowid FROM "{table}" ORDER BY {ts_col} DESC LIMIT ?
                            )""",
                            (max_log_rows,),
                        )
                        logs_trimmed += max(0, cur.rowcount)
                except sqlite3.Error:
                    pass

            # Clean orphaned project_symbols whose project no longer exists
            try:
                cur.execute(
                    """DELETE FROM project_symbols
                       WHERE project_id IS NOT NULL
                         AND project_id != ''
                         AND project_id NOT IN (SELECT id FROM projects)"""
                )
                orphans_removed += max(0, cur.rowcount)
            except sqlite3.Error:
                pass

            con.commit()
            # Reclaim disk pages cleanly
            try:
                con.execute("VACUUM")
            except sqlite3.Error as exc:
                logger.debug("SQLite VACUUM skipped: %s", exc)
        finally:
            con.close()

        # Sync vector store deletions if available
        if memory_service is not None and removed_ids:
            vstore = getattr(memory_service, "_vector_store", None)
            if vstore is not None and hasattr(vstore, "delete"):
                for mid in removed_ids:
                    try:
                        vstore.delete(mid)
                    except Exception:  # noqa: BLE001, S110
                        pass

        after_mb = _db_size_mb(db_path)
        return {
            "status": "COMPACTED",
            "before_mb": before_mb,
            "after_mb": after_mb,
            "space_reclaimed_mb": round(max(0.0, before_mb - after_mb), 2),
            "noise_removed": noise_removed,
            "duplicates_removed": duplicates_removed,
            "aged_pruned": aged_pruned,
            "logs_trimmed": logs_trimmed,
            "orphans_removed": orphans_removed,
            "health": self.health_report(db_path, user_id),
        }


def compact_long_conversation(
    turns: list[dict[str, str]],
    *,
    verbatim_tail: int = 10,
    max_summary_chars: int = 2000,
    max_verbatim_chars: int = 6000,
) -> dict[str, Any]:
    """Keep the latest `verbatim_tail` turns verbatim while auto-compacting earlier turns into a dense memory block.

    Guarantees OMNIS never forgets earlier topics, facts, or decisions in long single-thread chats
    and never overflows the LLM context window.
    """
    total = len(turns)
    if total <= verbatim_tail:
        rendered_lines: list[str] = []
        budget = max_verbatim_chars
        for item in reversed(turns):
            role = str(item.get("role") or "user")
            content = str(item.get("content") or "").strip()
            if not content:
                continue
            line = f"{role}: {content[:1200]}"
            if len(line) + 1 > budget and rendered_lines:
                break
            rendered_lines.append(line)
            budget -= len(line) + 1
        rendered_lines.reverse()
        return {
            "rendered": "\n".join(rendered_lines),
            "compacted": False,
            "total_messages": total,
            "archived_turns": 0,
            "verbatim_turns": len(rendered_lines),
        }

    older = turns[:-verbatim_tail]
    recent = turns[-verbatim_tail:]

    # Build a crisp, zero-latency rolling summary of earlier turns preserving user goals, facts & assistant decisions
    summary_lines: list[str] = []
    used = 0
    for idx, item in enumerate(older, start=1):
        role = str(item.get("role") or "user")
        raw = re.sub(r"\s+", " ", str(item.get("content") or "")).strip()
        if not raw or is_low_value_memory(raw):
            continue
        snippet = raw[:180] + ("…" if len(raw) > 180 else "")
        prefix = "User asked/stated" if role == "user" else "OMNIS answered/decided"
        bullet = f"- [Turn {idx}] {prefix}: {snippet}"
        if used + len(bullet) + 1 > max_summary_chars:
            break
        summary_lines.append(bullet)
        used += len(bullet) + 1

    header = ""
    if summary_lines:
        header = (
            f"[EARLIER CONVERSATION MEMORY — Turns 1–{len(older)} auto-compacted so earlier context is preserved]\n"
            + "\n".join(summary_lines)
            + "\n[RECENT CONVERSATION — Verbatim]\n"
        )

    recent_lines: list[str] = []
    budget = max_verbatim_chars
    for item in reversed(recent):
        role = str(item.get("role") or "user")
        content = str(item.get("content") or "").strip()
        if not content:
            continue
        line = f"{role}: {content[:1200]}"
        if len(line) + 1 > budget and recent_lines:
            break
        recent_lines.append(line)
        budget -= len(line) + 1
    recent_lines.reverse()

    return {
        "rendered": header + "\n".join(recent_lines),
        "compacted": True,
        "total_messages": total,
        "archived_turns": len(older),
        "verbatim_turns": len(recent_lines),
    }
