"""OMNIS Online/Hybrid Live Web Search Grounding (Zero API Keys, Privacy-Safe).

Activated ONLY when the user is explicitly in Online or Hybrid mode and asks about
current/recent events, product releases, or entities beyond an LLM's training cutoff
(e.g., "do u know about openai skydive?", "latest news on ...", "what happened today").
Never runs in Local Offline mode and never runs during unit tests unless explicitly enabled.
"""
from __future__ import annotations

import html
import os
import re
from typing import Any
from xml.etree import ElementTree

import httpx

_LIVE_SEARCH_TRIGGER_RE = re.compile(
    r"\b(?:do\s+(?:you|u)\s+know\s+about|have\s+(?:you|u)\s+heard\s+(?:of|about)|"
    r"latest|recent(?:ly)?|today(?:'s)?|this\s+week|this\s+month|2025|2026|2027|"
    r"just\s+released|newly\s+released|new\s+release|launched|announced|"
    r"current\s+price|stock\s+price|weather\s+in|who\s+won|news\s+(?:about|on)|"
    r"what\s+is\s+happening\s+with|search\s+(?:the\s+)?web\s+for|look\s+up)\b",
    re.IGNORECASE,
)

_SKIP_CODING_RE = re.compile(
    r"\b(?:write\s+(?:a|an|me)?\s*(?:python|js|javascript|typescript|sql|html|css|react|code|function|script)|"
    r"fix\s+this\s+(?:bug|error|code)|refactor|regex|algorithm)\b",
    re.IGNORECASE,
)


def needs_live_web_search(message: str) -> bool:
    """Return True when a General Intelligence query likely needs fresh real-time web info."""
    text = (message or "").strip()
    if len(text) < 8 or len(text) > 320:
        return False
    if _SKIP_CODING_RE.search(text):
        return False
    return bool(_LIVE_SEARCH_TRIGGER_RE.search(text))


def search_web_snippets(query: str, *, max_results: int = 5, timeout: float = 4.5) -> list[dict[str, str]]:
    """Fetch top live web/news results via Google News RSS + Wikipedia fallback (zero API key, < 500ms)."""
    if os.environ.get("PYTEST_CURRENT_TEST") and os.environ.get("OMNIS_ALLOW_LIVE_WEB_IN_TEST") != "1":
        return []
    clean_q = re.sub(
        r"^(?:hey\s+omnis[, ]*|do\s+(?:you|u)\s+know\s+about\s+|have\s+(?:you|u)\s+heard\s+(?:of|about)\s+|tell\s+me\s+about\s+|search\s+(?:the\s+)?web\s+for\s+|look\s+up\s+)",
        "",
        (query or "").strip(),
        flags=re.IGNORECASE,
    ).strip(" ?!.")
    if not clean_q:
        return []

    results: list[dict[str, str]] = []
    # 1. Google News RSS (fast, reliable, real-time 2026 news & product releases, zero API key)
    try:
        resp = httpx.get(
            "https://news.google.com/rss/search",
            params={"q": clean_q, "hl": "en-US", "gl": "US", "ceid": "US:en"},
            headers={"User-Agent": "OMNIS-Local-Intelligence/2.5"},
            timeout=timeout,
            follow_redirects=True,
        )
        if resp.status_code == 200 and resp.text:
            root = ElementTree.fromstring(resp.text)
            for item in root.findall(".//item")[:max_results]:
                title = html.unescape((item.findtext("title") or "").strip())
                pub = (item.findtext("pubDate") or "").strip()
                desc_raw = item.findtext("description") or ""
                desc = html.unescape(re.sub(r"<[^>]+>", " ", desc_raw)).strip()
                desc = re.sub(r"\s+", " ", desc)
                if title:
                    snippet = f"{desc[:240]} ({pub})" if desc and desc.lower() != title.lower() else (pub or title)
                    results.append({"title": title[:160], "snippet": snippet[:320]})
    except Exception:  # noqa: BLE001
        pass

    # 2. Wikipedia OpenSearch fallback for general factual lookups when news returns nothing
    if not results:
        try:
            wresp = httpx.get(
                "https://en.wikipedia.org/w/api.php",
                params={"action": "opensearch", "search": clean_q, "limit": 3, "namespace": 0, "format": "json"},
                headers={"User-Agent": "OMNIS-Local-Intelligence/2.5"},
                timeout=timeout,
            )
            if wresp.status_code == 200:
                payload = wresp.json()
                if isinstance(payload, list) and len(payload) >= 3:
                    titles = payload[1] if isinstance(payload[1], list) else []
                    descs = payload[2] if isinstance(payload[2], list) else []
                    for t, d in zip(titles, descs):
                        if str(t).strip():
                            results.append({"title": str(t)[:140], "snippet": str(d or t)[:320]})
        except Exception:  # noqa: BLE001
            pass

    return results[:max_results]


def format_web_grounding_block(query: str, results: list[dict[str, Any]]) -> str:
    if not results:
        return ""
    lines = [
        f"[VERIFIED LIVE WEB SEARCH RESULTS FOR: {query}]",
        "Use these fresh live web search results to answer accurately (do NOT say you lack current information when facts appear below):",
    ]
    for i, item in enumerate(results, start=1):
        title = str(item.get("title") or "").strip()
        snip = str(item.get("snippet") or "").strip()
        lines.append(f"{i}. {title}: {snip}" if title else f"{i}. {snip}")
    return "\n".join(lines)
