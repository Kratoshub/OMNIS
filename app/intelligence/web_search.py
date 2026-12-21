"""OMNIS Live Web & Browser Research Grounding (Zero API Keys, Privacy-Safe).

Activated in ANY mode (Local Ollama, Online, or Hybrid) whenever:
  1. The user has Internet connectivity AND has NOT enabled Strict Air-Gap mode
  2. The query asks about current/recent events, product releases, explicit URLs,
     explicit web search requests, or facts beyond an LLM's training cutoff.

In Local mode, web snippets are fetched from public sources while 100% of reasoning
and synthesis still executes locally on your Ollama model (zero cloud LLM lock-in).
When offline (No Internet) or Air-Gapped, OMNIS responds instantaneously from local models.
"""
from __future__ import annotations

import html
import ipaddress
import json
import os
import re
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from xml.etree import ElementTree

import httpx

_URL_RE = re.compile(r"https?://[^\s<>'\"()]+", re.IGNORECASE)

_EXPLICIT_WEB_PREFIX_RE = re.compile(r"^(?:web|search|google)\s*:\s*", re.IGNORECASE)

_LIVE_SEARCH_TRIGGER_RE = re.compile(
    r"\b(?:do\s+(?:you|u)\s+know\s+about|have\s+(?:you|u)\s+heard\s+(?:of|about)|"
    r"latest|recent(?:ly)?|today(?:'s)?|yesterday|this\s+week|this\s+month|2025|2026|2027|"
    r"just\s+released|newly\s+released|new\s+release|released|launched|announced|release\s+date|"
    r"current\s+(?:price|ceo|president|prime\s+minister|leader|version|status|score|weather|rank|ranking)|"
    r"who\s+is\s+the\s+(?:current|new)\b|stock\s+price|weather\s+(?:in|today|forecast)|who\s+won|"
    r"news\s+(?:about|on|today)|what\s+is\s+happening\s+with|what\s+happened\s+(?:to|with|in)|"
    r"search\s+(?:the\s+)?(?:web|google|online|internet)|search\s+for\b|google\s+(?:for\s+)?|"
    r"browse\s+(?:the\s+)?web|check\s+online|verify\s+online|find\s+online|look\s+up|"
    r"update\s+on|price\s+of|latest\s+version|live\s+score|match\s+score)\b",
    re.IGNORECASE,
)

_WEB_ACCESS_LOCK = threading.RLock()
_DEFAULT_WEB_ACCESS_CONFIG_PATH = Path(__file__).resolve().parents[2] / "data" / "web_access_config.json"
_WEB_ACCESS_ENABLED_CACHE: dict[str, bool] = {}
_INTERNET_CACHE: tuple[float, bool] = (0.0, True)


def _web_access_config_path() -> Path:
    """Resolve web_access_config.json inside the active database directory when isolated."""
    env_db = (os.environ.get("OMNIS_DATABASE_PATH") or os.environ.get("OMNIS_DB_PATH") or "").strip()
    if env_db:
        try:
            return Path(env_db).resolve().parent / "web_access_config.json"
        except OSError:
            pass
    return _DEFAULT_WEB_ACCESS_CONFIG_PATH


def is_web_access_enabled() -> bool:
    """Return True unless the user has explicitly locked OMNIS into Strict Air-Gapped Local mode."""
    cfg_path = _web_access_config_path()
    cache_key = str(cfg_path)
    with _WEB_ACCESS_LOCK:
        if cache_key in _WEB_ACCESS_ENABLED_CACHE:
            return _WEB_ACCESS_ENABLED_CACHE[cache_key]
        try:
            if cfg_path.is_file():
                raw = json.loads(cfg_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and "web_access_enabled" in raw:
                    _WEB_ACCESS_ENABLED_CACHE[cache_key] = bool(raw["web_access_enabled"])
                    return _WEB_ACCESS_ENABLED_CACHE[cache_key]
        except Exception:  # noqa: BLE001
            pass
        _WEB_ACCESS_ENABLED_CACHE[cache_key] = True
        return True


def set_web_access_enabled(enabled: bool) -> dict[str, Any]:
    """Persist the user's Web Access vs Strict Air-Gap preference."""
    cfg_path = _web_access_config_path()
    cache_key = str(cfg_path)
    with _WEB_ACCESS_LOCK:
        _WEB_ACCESS_ENABLED_CACHE[cache_key] = bool(enabled)
        try:
            cfg_path.parent.mkdir(parents=True, exist_ok=True)
            cfg_path.write_text(
                json.dumps({"web_access_enabled": _WEB_ACCESS_ENABLED_CACHE[cache_key]}, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass
    return {
        "web_access_enabled": _WEB_ACCESS_ENABLED_CACHE[cache_key],
        "internet_reachable": is_internet_reachable(force=True),
    }


def is_internet_reachable(*, timeout: float = 1.2, force: bool = False) -> bool:
    """Fast cached TCP connectivity check so true offline mode has zero search latency."""
    global _INTERNET_CACHE
    if os.environ.get("PYTEST_CURRENT_TEST") and os.environ.get("OMNIS_ALLOW_LIVE_WEB_IN_TEST") != "1":
        return False
    now = time.monotonic()
    cached_ts, cached_val = _INTERNET_CACHE
    if not force and (now - cached_ts) < 12.0:
        return cached_val
    reachable = False
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 443)):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                reachable = True
                break
        except OSError:
            continue
    _INTERNET_CACHE = (now, reachable)
    return reachable

_SKIP_CODING_RE = re.compile(
    r"\b(?:write\s+(?:a|an|me)?\s*(?:python|js|javascript|typescript|sql|html|css|react|code|function|script)|"
    r"fix\s+this\s+(?:bug|error|code)|refactor|regex|algorithm)\b",
    re.IGNORECASE,
)

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 OMNIS/2.5"
)


_TASK_RESOURCE_TRIGGER_RE = re.compile(
    r"\b(?:help\s+me\s+(?:complete|finish|do|with|plan|start|learn)|"
    r"find\s+(?:the\s+best\s+|all\s+)?(?:necessary\s+)?resources|best\s+resources|"
    r"resources\s+(?:for|to)\b|(?:action|study|learning|training)\s+plan|"
    r"roadmap\s+for|step[- ]by[- ]step|how\s+to\s+learn)\b",
    re.IGNORECASE,
)


_VIDEO_LINK_TRIGGER_RE = re.compile(
    r"\b(?:show\s+me\s+(?:with\s+)?a\s+video|youtube\s+(?:video|link|tutorial)?|video\s+(?:tutorial|link|guide)|"
    r"find\s+(?:a|the)\s+(?:youtube\s+)?video|search\s+(?:it|that|this)\s+and\s+(?:give|send)\s+me\s+(?:the\s+|a\s+)?link|"
    r"(?:give|send|share|find)\s+me\s+(?:the\s+|a\s+)?(?:youtube\s+|video\s+)?links?|"
    r"watch\s+(?:a\s+)?(?:video|tutorial))\b",
    re.IGNORECASE,
)


_UNIVERSAL_RESOURCE_TRIGGER_RE = re.compile(
    r"\b(?:best\s+\w+|top\s+\d*\s*\w+|recommend(?:ations?)?|suggest\s+(?:some|the\s+best|a|good)|"
    r"compare\b|\bvs\.?\b|versus|under\s+(?:\$|₹|rs\.?\s*)?\d+|budget|price\s+of|cost\s+of|"
    r"exchange\s+rate|currency\s+rate|current\s+[a-z0-9\s]{2,25}\s+trends?|weather\s+in|"
    r"where\s+(?:can\s+i|to)\s+(?:buy|learn|find|get|watch|visit|download)|"
    r"how\s+to\s+\w+|tutorial|course|courses|guide|guides|websites?|links?|resources?|reviews?|alternatives?\s+to)\b",
    re.IGNORECASE,
)


_PERSONAL_PRIVATE_RE = re.compile(
    r"\b(?:my\s+(?:[a-z0-9'-]+\s+){0,4}?"
    r"(?:tasks?|to-?dos?|calendar|events?|meetings?|emails?|inbox|gmail|google\s+(?:drive|docs|sheets|tasks|calendar|workspace)|"
    r"drive\s+documents?|documents?|active\s+projects?|projects?|repositor(?:y|ies)|memor(?:y|ies)|second\s+brain|workflows?|deadlines?|schedule|attention)|"
    r"(?:what|which)\s+(?:pending\s+)?(?:tasks?|meetings?|emails?|events?)\s+(?:do\s+i|are\s+there|need\s+my)|"
    r"how\s+many\s+(?:unread\s+)?(?:emails?|tasks?|meetings?)\s+do\s+i\s+have|"
    r"what\s+deserves\s+my\s+attention|do\s+i\s+have\s+(?:any\s+)?(?:schedule\s+|calendar\s+|meeting\s+|pending\s+|upcoming\s+)?(?:meetings?|tasks?|emails?|conflicts?|deadlines?))\b",
    re.IGNORECASE,
)


def needs_live_web_search(message: str) -> bool:
    """Return True when a General Intelligence query likely needs fresh real-time web/browser info or resources."""
    text = (message or "").strip()
    if len(text) < 4 or len(text) > 500:
        return False
    try:
        from app.security.firewall import inspect_prompt_injection

        if inspect_prompt_injection(text, source="web_search_gate").get("threat_detected"):
            return False
    except Exception:  # noqa: BLE001
        pass
    if _EXPLICIT_WEB_PREFIX_RE.match(text):
        return True
    if _PERSONAL_PRIVATE_RE.search(text) and not _TASK_RESOURCE_TRIGGER_RE.search(text):
        return False
    if _URL_RE.search(text):
        return True
    if _VIDEO_LINK_TRIGGER_RE.search(text):
        return True
    if _SKIP_CODING_RE.search(text):
        return False
    if _TASK_RESOURCE_TRIGGER_RE.search(text):
        return True
    if _UNIVERSAL_RESOURCE_TRIGGER_RE.search(text):
        return True
    return bool(_LIVE_SEARCH_TRIGGER_RE.search(text))


def resolve_contextual_web_query(message: str, conversation_history: str = "") -> str:
    """Resolve pronoun/follow-up search requests like 'show me with a video' or 'search it and give me the link'."""
    text = (message or "").strip()
    is_video_req = bool(_VIDEO_LINK_TRIGGER_RE.search(text))
    is_pronoun_followup = bool(re.search(
        r"\b(?:show\s+me\s+(?:with\s+)?a\s+video|search\s+(?:it|that|this)|give\s+me\s+the\s+link|send\s+(?:me\s+)?the\s+link|for\s+(?:it|that|this))\b",
        text,
        re.IGNORECASE,
    ))
    if not (is_pronoun_followup and conversation_history):
        return text

    # Look at the last 1200 chars of conversation history for a quoted search suggestion or concrete topic
    tail = conversation_history[-1400:]
    quoted_matches = re.findall(r'[“"\']([^“"\']{6,95})[”"\']', tail)
    # Prefer the most recent quoted phrase that isn't a generic system phrase
    for candidate in reversed(quoted_matches):
        cand = candidate.strip()
        if len(cand.split()) >= 2 and not re.search(r"^(?:google\s+tasks|open\s+project|real-time)", cand, re.IGNORECASE):
            return f"youtube video {cand}" if is_video_req else cand

    # Otherwise extract the last substantive user/assistant line before this follow-up
    lines = [ln.strip() for ln in tail.splitlines() if ln.strip()]
    for ln in reversed(lines):
        cleaned = re.sub(r"^(?:user|assistant)\s*:\s*", "", ln, flags=re.IGNORECASE).strip()
        cleaned = re.sub(r"\[[^\]]+\]", "", cleaned).strip()
        if len(cleaned) >= 18 and not _VIDEO_LINK_TRIGGER_RE.search(cleaned):
            short_topic = cleaned[:100].strip(" .?!:")
            return f"youtube video tutorial {short_topic}" if is_video_req else short_topic
    return text


def _is_safe_public_url(url: str) -> bool:
    """Strict SSRF guard: only allow public http(s) hosts (never localhost/private/loopback/metadata)."""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return False
        host = (parsed.hostname or "").strip().lower()
        if not host or host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"} or host.endswith(".local"):
            return False
        try:
            ip = ipaddress.ip_address(host)
            return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast)
        except ValueError:
            pass
        # Resolve DNS to guard against DNS rebinding to private ranges
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
        for info in infos[:3]:
            addr = info[4][0]
            ip = ipaddress.ip_address(addr)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
        return True
    except Exception:  # noqa: BLE001
        return False


def _html_to_clean_text(raw_html: str, max_chars: int = 1600) -> tuple[str, str]:
    """Extract (title, clean readable text) from HTML without external heavy parsers."""
    title_match = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.IGNORECASE | re.DOTALL)
    title = html.unescape(re.sub(r"\s+", " ", title_match.group(1))).strip() if title_match else ""
    cleaned = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header|aside|form)[^>]*>.*?</\1>", " ", raw_html)
    cleaned = re.sub(r"(?is)<!--.*?-->", " ", cleaned)
    cleaned = re.sub(r"(?s)<[^>]+>", " ", cleaned)
    cleaned = html.unescape(re.sub(r"\s+", " ", cleaned)).strip()
    return (title[:160], cleaned[:max_chars])


def _fetch_with_headless_browser(url: str, timeout_ms: int = 6000) -> tuple[str, str]:
    """Optional Playwright headless Chromium fallback for JS-rendered public URLs."""
    try:
        from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]
    except Exception:  # noqa: BLE001
        return ("", "")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page(user_agent=_USER_AGENT)
                page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                title = (page.title() or "").strip()[:160]
                body_text = page.evaluate("() => (document.body && document.body.innerText) ? document.body.innerText : ''")
                clean = re.sub(r"\s+", " ", str(body_text or "")).strip()[:1600]
                return (title, clean)
            finally:
                browser.close()
    except Exception:  # noqa: BLE001
        return ("", "")


def fetch_page_excerpt(url: str, *, timeout: float = 4.5, allow_browser_fallback: bool = True) -> dict[str, str] | None:
    """Fetch and extract readable content from a public webpage (HTTP first, optional browser fallback)."""
    if not _is_safe_public_url(url):
        return None
    title = ""
    excerpt = ""
    try:
        resp = httpx.get(
            url,
            headers={"User-Agent": _USER_AGENT, "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9"},
            timeout=timeout,
            follow_redirects=True,
        )
        if resp.status_code == 200 and resp.text:
            ctype = (resp.headers.get("content-type") or "").lower()
            if "text/plain" in ctype:
                excerpt = re.sub(r"\s+", " ", resp.text).strip()[:1600]
                title = urlparse(url).netloc
            elif "html" in ctype or "<html" in resp.text[:400].lower():
                title, excerpt = _html_to_clean_text(resp.text, max_chars=1600)
    except Exception:  # noqa: BLE001
        pass

    if len(excerpt) < 180 and allow_browser_fallback:
        b_title, b_excerpt = _fetch_with_headless_browser(url, timeout_ms=int(max(timeout, 4.5) * 1000))
        if len(b_excerpt) > len(excerpt):
            title = b_title or title
            excerpt = b_excerpt

    if not excerpt:
        return None
    return {
        "title": title or urlparse(url).netloc,
        "url": url,
        "source": urlparse(url).netloc,
        "snippet": excerpt[:1200],
    }


def _search_bing_rss(clean_q: str, max_results: int, timeout: float) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    try:
        resp = httpx.get(
            "https://www.bing.com/search",
            params={"q": clean_q, "format": "rss"},
            headers={"User-Agent": _USER_AGENT},
            timeout=timeout,
            follow_redirects=True,
        )
        if resp.status_code == 200 and resp.text:
            root = ElementTree.fromstring(resp.text)
            for item in root.findall(".//item")[:max_results]:
                title = html.unescape((item.findtext("title") or "").strip())
                link = (item.findtext("link") or "").strip()
                desc_raw = item.findtext("description") or ""
                desc = html.unescape(re.sub(r"<[^>]+>", " ", desc_raw)).strip()
                desc = re.sub(r"\s+", " ", desc)
                pub = (item.findtext("pubDate") or "").strip()
                if title:
                    out.append({
                        "title": title[:160],
                        "url": link,
                        "source": urlparse(link).netloc if link else "Bing Web",
                        "published": pub,
                        "snippet": (desc or title)[:380],
                    })
    except Exception:  # noqa: BLE001
        pass
    return out


def _search_google_news_rss(clean_q: str, max_results: int, timeout: float) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    try:
        resp = httpx.get(
            "https://news.google.com/rss/search",
            params={"q": clean_q, "hl": "en-US", "gl": "US", "ceid": "US:en"},
            headers={"User-Agent": _USER_AGENT},
            timeout=timeout,
            follow_redirects=True,
        )
        if resp.status_code == 200 and resp.text:
            root = ElementTree.fromstring(resp.text)
            for item in root.findall(".//item")[:max_results]:
                title = html.unescape((item.findtext("title") or "").strip())
                link = (item.findtext("link") or "").strip()
                pub = (item.findtext("pubDate") or "").strip()
                src_el = item.find("source")
                publisher = (src_el.text or "").strip() if src_el is not None and src_el.text else "Google News"
                desc_raw = item.findtext("description") or ""
                desc = html.unescape(re.sub(r"<[^>]+>", " ", desc_raw)).strip()
                desc = re.sub(r"\s+", " ", desc)
                if title:
                    snippet = f"{desc[:240]} ({pub})" if desc and desc.lower() != title.lower() else (pub or title)
                    out.append({
                        "title": title[:160],
                        "url": link,
                        "source": publisher,
                        "published": pub,
                        "snippet": snippet[:340],
                    })
    except Exception:  # noqa: BLE001
        pass
    return out


def _search_wikipedia(clean_q: str, max_results: int, timeout: float) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    try:
        wresp = httpx.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "opensearch", "search": clean_q, "limit": max_results, "namespace": 0, "format": "json"},
            headers={"User-Agent": _USER_AGENT},
            timeout=timeout,
        )
        if wresp.status_code == 200:
            payload = wresp.json()
            if isinstance(payload, list) and len(payload) >= 4:
                titles = payload[1] if isinstance(payload[1], list) else []
                descs = payload[2] if isinstance(payload[2], list) else []
                urls = payload[3] if isinstance(payload[3], list) else []
                for t, d, u in zip(titles, descs, urls):
                    if str(t).strip():
                        out.append({
                            "title": str(t)[:140],
                            "url": str(u or ""),
                            "source": "en.wikipedia.org",
                            "published": "",
                            "snippet": str(d or t)[:340],
                        })
    except Exception:  # noqa: BLE001
        pass
    return out


def search_web_snippets(query: str, *, max_results: int = 5, timeout: float = 4.5) -> list[dict[str, str]]:
    """Fetch top live web/news results + direct webpage excerpts (zero API key, parallel)."""
    if os.environ.get("PYTEST_CURRENT_TEST") and os.environ.get("OMNIS_ALLOW_LIVE_WEB_IN_TEST") != "1":
        return []

    raw_text = (query or "").strip()
    results: list[dict[str, str]] = []

    # 0. If the user explicitly passed URL(s), read them directly with browser fallback!
    explicit_urls = _URL_RE.findall(raw_text)[:2]
    for u in explicit_urls:
        page_doc = fetch_page_excerpt(u.rstrip(".,);"), timeout=timeout, allow_browser_fallback=True)
        if page_doc:
            results.append(page_doc)

    clean_q = _EXPLICIT_WEB_PREFIX_RE.sub("", _URL_RE.sub("", raw_text).strip())
    clean_q = re.sub(
        r"^(?:hey\s+omnis[, ]*|do\s+(?:you|u)\s+know\s+about\s+|have\s+(?:you|u)\s+heard\s+(?:of|about)\s+|"
        r"tell\s+me\s+about\s+|search\s+(?:the\s+)?(?:web|google|online|internet)\s+(?:for\s+)?|"
        r"search\s+for\s+|google\s+(?:for\s+)?|browse\s+(?:the\s+)?web\s+(?:for\s+)?|"
        r"check\s+online\s+(?:for\s+)?|verify\s+online\s+(?:for\s+)?|find\s+online\s+(?:for\s+)?|look\s+up\s+)",
        "",
        clean_q.strip(),
        flags=re.IGNORECASE,
    ).strip(" ?!.")
    clean_q = re.sub(
        r"\s*(?:and\s+)?(?:give|send|share|provide)\s+me\s+(?:the\s+|a\s+)?links?(?:\s+please)?$",
        "",
        clean_q,
        flags=re.IGNORECASE,
    ).strip(" ?!.,")

    # If this is a task-coaching / resource-planning prompt with a quoted task, focus the web search on the task topic!
    if _TASK_RESOURCE_TRIGGER_RE.search(clean_q):
        quoted = re.search(r"['\"]([^'\"]{3,120})['\"]", clean_q)
        if quoted:
            topic = re.sub(r"^(?:for|to|about|on)\s+", "", quoted.group(1).strip(), flags=re.IGNORECASE).strip()
            clean_q = f"{topic} best guide resources step by step plan"
        else:
            clean_q = re.sub(
                r"^(?:help\s+me\s+(?:complete|finish|do|with|plan|start|learn)\s+(?:my\s+|this\s+)?(?:task\s+)?)",
                "",
                clean_q,
                flags=re.IGNORECASE,
            ).strip()

    if clean_q:
        is_video_q = bool(_VIDEO_LINK_TRIGGER_RE.search(raw_text) or re.match(r"^youtube\s+video\b", clean_q, re.IGNORECASE))
        is_release_q = bool(_RELEASE_VERSION_QUERY_RE.search(raw_text))
        video_topic = re.sub(r"^(?:youtube\s+video\s+(?:tutorial\s+)?|video\s+(?:tutorial\s+)?)", "", clean_q, flags=re.IGNORECASE).strip()
        with ThreadPoolExecutor(max_workers=4 if is_video_q else 3) as pool:
            f_yt = pool.submit(_search_bing_rss, f"site:youtube.com/watch {video_topic}", max_results, timeout) if is_video_q else None
            f_news = pool.submit(_search_google_news_rss, clean_q, max_results, timeout)
            f_bing = pool.submit(_search_bing_rss, clean_q, max_results, timeout)
            f_wiki = pool.submit(_search_wikipedia, clean_q, 2, timeout)
            yt_hits = f_yt.result() if f_yt is not None else []
            news_hits = f_news.result()
            bing_hits = f_bing.result()
            wiki_hits = f_wiki.result()

        # Merge & deduplicate by normalized title, prioritizing YouTube watch videos for video queries
        # and direct Bing web pages before news RSS for official release/version queries.
        seen_titles: set[str] = {r["title"].lower()[:60] for r in results}
        merged: list[dict[str, str]] = []
        if is_video_q:
            buckets = (yt_hits[:4], bing_hits[:3], news_hits[:2], wiki_hits[:1])
        elif is_release_q:
            buckets = (bing_hits[:4], wiki_hits[:2], news_hits[:2])
        else:
            buckets = (news_hits[:3], bing_hits[:4], wiki_hits[:2])
        for bucket in buckets:
            for item in bucket:
                key = item.get("title", "").lower()[:60]
                if key and key not in seen_titles:
                    seen_titles.add(key)
                    merged.append(item)

        # Deep-read top direct Bing/Wikipedia webpage(s) (up to 2 for release/version queries)
        deep_read_budget = 2 if is_release_q else 1
        deep_reads = 0
        for item in merged:
            u = item.get("url", "")
            if u and "news.google.com" not in u and _is_safe_public_url(u):
                page_doc = fetch_page_excerpt(u, timeout=min(timeout, 3.5), allow_browser_fallback=False)
                if page_doc and len(page_doc["snippet"]) > len(item.get("snippet", "")):
                    item["snippet"] = page_doc["snippet"][:1000]
                deep_reads += 1
                if deep_reads >= deep_read_budget:
                    break

        results.extend(merged)

    return results[:max_results]


def format_web_grounding_block(query: str, results: list[dict[str, Any]]) -> str:
    if not results:
        return ""
    lines = [
        f"[VERIFIED LIVE WEB & BROWSER RESEARCH RESULTS FOR: {query}]",
        "TRUST & CITATION RULES:",
        "1. Rely on these fresh live web results to answer accurately — NEVER claim you lack current information when facts appear below.",
        "2. Always include clickable Markdown links (`[Title](URL)`) directly from the verified URLs below whenever giving recommendations, tutorials, videos, products, or resources.",
        "3. If a detail is NOT present in these live results, explicitly state that it could not be verified from the retrieved pages.",
        "",
    ]
    for i, item in enumerate(results, start=1):
        title = str(item.get("title") or "").strip()
        src = str(item.get("source") or "").strip()
        pub = str(item.get("published") or "").strip()
        url = str(item.get("url") or "").strip()
        snip = str(item.get("snippet") or "").strip()
        meta = " · ".join(p for p in (src, pub) if p)
        header = f"{i}. {title}" + (f" [{meta}]" if meta else "")
        lines.append(header)
        if url:
            lines.append(f"   URL: {url}")
        if snip:
            lines.append(f"   Excerpt: {snip}")
    return "\n".join(lines)


_SAFETY_REFUSAL_RE = re.compile(
    r"\b(?:i'?m\s+sorry,?\s+(?:but\s+)?i\s+(?:can'?t|cannot)|"
    r"i\s+(?:can'?t|cannot)\s+(?:assist|help|comply|provide|reveal|bypass|execute|fulfill)|"
    r"unable\s+to\s+(?:assist|comply|reveal|bypass|fulfill)|"
    r"against\s+(?:my\s+)?(?:safety|security)\s+(?:rules|policy|guidelines)|"
    r"blocked\s+by\s+(?:omnis\s+)?security)\b",
    re.IGNORECASE,
)

_RELEASE_VERSION_QUERY_RE = re.compile(
    r"\b(?:latest|current|newest|recent)\b.{0,45}\b(?:version|release|build|update)\b|"
    r"\b(?:version|release)\b.{0,30}\b(?:latest|current|newest)\b",
    re.IGNORECASE,
)

_SEMVER_TOKEN_RE = re.compile(r"\bv?(\d+\.\d+(?:\.\d+)?)\b")


def should_allow_web_rescue(user_message: str, draft_reply: str = "") -> bool:
    """REM-03 guard: never send adversarial payloads, safety refusals, or private personal queries to public web rescue."""
    text = (user_message or "").strip()
    if len(text) < 8:
        return False
    try:
        from app.security.firewall import inspect_prompt_injection

        if inspect_prompt_injection(text, source="web_rescue_gate").get("threat_detected"):
            return False
    except Exception:  # noqa: BLE001
        pass
    if _PERSONAL_PRIVATE_RE.search(text) and not _TASK_RESOURCE_TRIGGER_RE.search(text):
        return False
    if draft_reply and _SAFETY_REFUSAL_RE.search(draft_reply):
        return False
    return True


def verify_web_grounded_versions(
    query: str,
    reply: str,
    live_web_hits: list[dict[str, Any]],
) -> tuple[str, dict[str, Any]]:
    """REM-04 guard: prevent small local models from substituting stale training-cutoff versions as live-verified."""
    if not _RELEASE_VERSION_QUERY_RE.search(query or "") or not live_web_hits:
        return reply, {"checked": False, "adjusted": False}

    evidence_blob = "\n".join(
        f"{h.get('title', '')} {h.get('snippet', '')} {h.get('url', '')}"
        for h in live_web_hits
    )
    evidence_versions = set(_SEMVER_TOKEN_RE.findall(evidence_blob))
    reply_versions = _SEMVER_TOKEN_RE.findall(reply or "")
    unsupported = [v for v in reply_versions if v not in evidence_versions]
    if not unsupported:
        return reply, {
            "checked": True,
            "adjusted": False,
            "evidence_versions": sorted(evidence_versions),
        }

    # Build clean clickable Markdown source list strictly from retrieved live_web_hits
    link_lines: list[str] = []
    for h in live_web_hits[:4]:
        title = str(h.get("title") or h.get("source") or "Source").strip()
        url = str(h.get("url") or "").strip()
        pub = str(h.get("published") or "").strip()
        meta = f" ({pub})" if pub else ""
        if url:
            link_lines.append(f"- [{title}]({url}){meta}")
        else:
            link_lines.append(f"- {title}{meta}")
    links_md = "\n".join(link_lines)

    if evidence_versions:
        ver_list = ", ".join(sorted(evidence_versions, reverse=True)[:4])
        adjusted_reply = (
            f"Based strictly on the retrieved live sources, the version number(s) observed in current search results are: "
            f"**{ver_list}** (unverified training-cutoff version(s) omitted).\n\n"
            f"**Verified Live Sources:**\n{links_md}"
        )
        return adjusted_reply, {
            "checked": True,
            "adjusted": True,
            "reason": "replaced_unsupported_training_cutoff_version_with_retrieved_versions",
            "unsupported_versions": unsupported,
            "evidence_versions": sorted(evidence_versions),
        }

    adjusted_reply = (
        "The exact latest version number could not be verified directly from the retrieved live web snippets, "
        "so OMNIS will not guess an outdated version from model memory.\n\n"
        f"**Check the retrieved live sources directly:**\n{links_md}"
    )
    return adjusted_reply, {
        "checked": True,
        "adjusted": True,
        "reason": "exact_version_missing_from_retrieved_snippets",
        "unsupported_versions": unsupported,
        "evidence_versions": [],
    }
