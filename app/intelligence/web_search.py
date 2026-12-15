"""OMNIS Online/Hybrid Live Web & Browser Research Grounding (Zero API Keys, Privacy-Safe).

Activated ONLY when the user is explicitly in Online or Hybrid mode and asks about
current/recent events, product releases, explicit URLs, or facts beyond an LLM's
training cutoff (e.g. "do u know about openai skydive?", "latest news on ...",
"check https://...", "who is the current CEO of ...").

Pipeline:
  1. Multi-source live search (Bing Live Web RSS + Google News RSS + Wikipedia Summary)
  2. Live webpage reader with SSRF protection (blocks localhost/private/link-local IPs)
  3. Optional headless Playwright browser fallback for JS-rendered URLs
  4. Strict source citations (Title + URL + Date + Excerpt) for 100% verifiable answers

Never runs in Local Offline mode and never runs during unit tests unless explicitly enabled.
"""
from __future__ import annotations

import html
import ipaddress
import os
import re
import socket
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import urlparse
from xml.etree import ElementTree

import httpx

_URL_RE = re.compile(r"https?://[^\s<>'\"()]+", re.IGNORECASE)

_LIVE_SEARCH_TRIGGER_RE = re.compile(
    r"\b(?:do\s+(?:you|u)\s+know\s+about|have\s+(?:you|u)\s+heard\s+(?:of|about)|"
    r"latest|recent(?:ly)?|today(?:'s)?|yesterday|this\s+week|this\s+month|2025|2026|2027|"
    r"just\s+released|newly\s+released|new\s+release|released|launched|announced|release\s+date|"
    r"current\s+(?:price|ceo|president|prime\s+minister|leader|version|status|score|weather)|"
    r"who\s+is\s+the\s+(?:current|new)\b|stock\s+price|weather\s+in|who\s+won|"
    r"news\s+(?:about|on|today)|what\s+is\s+happening\s+with|what\s+happened\s+(?:to|with|in)|"
    r"search\s+(?:the\s+)?web|browse\s+(?:the\s+)?web|check\s+online|verify\s+online|look\s+up|"
    r"update\s+on|price\s+of)\b",
    re.IGNORECASE,
)

_SKIP_CODING_RE = re.compile(
    r"\b(?:write\s+(?:a|an|me)?\s*(?:python|js|javascript|typescript|sql|html|css|react|code|function|script)|"
    r"fix\s+this\s+(?:bug|error|code)|refactor|regex|algorithm)\b",
    re.IGNORECASE,
)

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 OMNIS/2.5"
)


def needs_live_web_search(message: str) -> bool:
    """Return True when a General Intelligence query likely needs fresh real-time web/browser info."""
    text = (message or "").strip()
    if len(text) < 6 or len(text) > 500:
        return False
    if _URL_RE.search(text):
        return True
    if _SKIP_CODING_RE.search(text):
        return False
    return bool(_LIVE_SEARCH_TRIGGER_RE.search(text))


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

    clean_q = _URL_RE.sub("", raw_text)
    clean_q = re.sub(
        r"^(?:hey\s+omnis[, ]*|do\s+(?:you|u)\s+know\s+about\s+|have\s+(?:you|u)\s+heard\s+(?:of|about)\s+|"
        r"tell\s+me\s+about\s+|search\s+(?:the\s+)?web\s+(?:for\s+)?|browse\s+(?:the\s+)?web\s+(?:for\s+)?|"
        r"check\s+online\s+(?:for\s+)?|verify\s+online\s+(?:for\s+)?|look\s+up\s+)",
        "",
        clean_q.strip(),
        flags=re.IGNORECASE,
    ).strip(" ?!.")

    if clean_q:
        with ThreadPoolExecutor(max_workers=3) as pool:
            f_news = pool.submit(_search_google_news_rss, clean_q, max_results, timeout)
            f_bing = pool.submit(_search_bing_rss, clean_q, max_results, timeout)
            f_wiki = pool.submit(_search_wikipedia, clean_q, 2, timeout)
            news_hits = f_news.result()
            bing_hits = f_bing.result()
            wiki_hits = f_wiki.result()

        # Merge & deduplicate by normalized title, prioritizing Bing Web + Google News + Wikipedia
        seen_titles: set[str] = {r["title"].lower()[:60] for r in results}
        merged: list[dict[str, str]] = []
        for bucket in (news_hits[:3], bing_hits[:4], wiki_hits[:2]):
            for item in bucket:
                key = item.get("title", "").lower()[:60]
                if key and key not in seen_titles:
                    seen_titles.add(key)
                    merged.append(item)

        # Deep-read the top direct Bing/Wikipedia webpage (not Google News redirect wrappers)
        # so the frontier model receives real verified article body text, not just 1-line RSS headlines.
        for item in merged:
            u = item.get("url", "")
            if u and "news.google.com" not in u and _is_safe_public_url(u):
                page_doc = fetch_page_excerpt(u, timeout=min(timeout, 3.5), allow_browser_fallback=False)
                if page_doc and len(page_doc["snippet"]) > len(item.get("snippet", "")):
                    item["snippet"] = page_doc["snippet"][:900]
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
        "2. Cite the verified source names and URLs inline or in a short 'Sources' section so the user can verify every claim.",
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
