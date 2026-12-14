from __future__ import annotations

import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

TOPICS = (
    "ai", "technology", "research", "cybersecurity", "open_source",
    "science", "business", "programming",
)


@dataclass(frozen=True)
class WorldItem:
    id: str
    topic: str
    source: str
    link: str
    timestamp: str
    title: str
    summary: str
    confidence: float
    verification: dict
    relevance: float = 0
    verification_status: str = "source_reported"
    affected_missions: tuple[dict, ...] = ()
    affected_projects: tuple[dict, ...] = ()
    insight: str = ""
    recommendation: str = ""
    recommendation_reason: str = ""
    impact: float = 0
    priority: float = 0
    risk_assessment: str = ""
    opportunity_assessment: str = ""
    personal_relevance: str = ""
    affected_goals: tuple[dict, ...] = ()
    affected_repositories: tuple[str, ...] = ()

    def as_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass(frozen=True)
class SourceConnector:
    source: str
    url: str
    topic: str


class WorldAwarenessService:
    """Fetches cited world intelligence and stores only verification-approved items."""

    CONNECTORS = (
        SourceConnector("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index", "technology"),
        SourceConnector(        "OpenAI News", "https://openai.com/news/rss.xml", "ai"),
        SourceConnector("KrebsOnSecurity", "https://krebsonsecurity.com/feed/", "cybersecurity"),
        SourceConnector(        "NASA", "https://www.nasa.gov/rss/dyn/breaking_news.rss", "science"),
        SourceConnector("GitHub Blog", "https://github.blog/feed/", "open_source"),
        SourceConnector("Hacker News", "https://news.ycombinator.com/rss", "programming"),
    )

    def __init__(self, database, verification_agent, identity=None, strategic_intelligence=None):
        self._database = database
        self._verification = verification_agent
        self._identity = identity
        self._strategic_intelligence = strategic_intelligence

    def sync(self, user_id: str, *, timeout_seconds: int = 6) -> dict:
        collected: list[WorldItem] = []
        candidates: list[tuple[SourceConnector, dict]] = []
        errors: list[str] = []
        seen_stories: set[str] = set()
        existing_items = self._database.list_world_items(user_id, limit=500)

        def _fetch_one(connector: SourceConnector) -> tuple[SourceConnector, list[dict] | None, str | None]:
            try:
                return connector, self._fetch(connector, timeout_seconds), None
            except (OSError, ValueError, TimeoutError, RuntimeError, ElementTree.ParseError) as exc:
                return connector, None, f"{connector.source}: {exc}"

        max_workers = max(1, min(6, len(self.CONNECTORS)))
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            fetched_results = list(pool.map(_fetch_one, self.CONNECTORS))

        for connector, entries, fetch_err in fetched_results:
            if fetch_err is not None or entries is None:
                if fetch_err:
                    errors.append(fetch_err)
                continue
            for entry in entries[:3]:
                try:
                    self._validate_source_entry(connector, entry)
                except ValueError as exc:
                    errors.append(f"{connector.source}: rejected feed entry ({exc})")
                    continue
                story_key = self._story_key(entry["title"])
                if story_key in seen_stories or self._is_duplicate(
                    user_id, entry, story_key, existing_items,
                ):
                    continue
                seen_stories.add(story_key)
                candidates.append((connector, entry))

        for connector, entry in candidates[:12]:
            claim = f"{entry['title']}: {entry['summary']}"
            evidence = [{
                "kind": "world_source",
                "source": connector.source,
                "feed_url": connector.url,
                "link": entry["link"],
                "timestamp": entry["timestamp"],
                "claim": claim,
            }]
            try:
                report = self._verification.verify(
                    claim, evidence=evidence, subject="world intelligence source report",
                    operation="world_awareness",
                )
                item = self._build_item(connector, entry, user_id, report)
                self._database.save_world_item(user_id, item.as_dict())
                self._database.save_world_insight(user_id, item.as_dict())
                collected.append(item)
            except (OSError, ValueError, TimeoutError, RuntimeError) as exc:
                errors.append(f"Verification Agent ({connector.source}): {exc}")
        dashboard = self.dashboard(user_id)
        return {
            **dashboard,
            "status": "SYNCED" if collected or not errors else "UNAVAILABLE",
            "items_added": len(collected),
            "errors": errors,
        }

    @staticmethod
    def _validate_source_entry(connector: SourceConnector, entry: dict) -> None:
        feed = urlsplit(connector.url)
        link = urlsplit(str(entry.get("link", "")))
        if feed.scheme != "https" or not feed.hostname:
            raise ValueError("configured feed must use HTTPS")
        if (link.scheme != "https" or not link.hostname or link.username
                or link.password or link.hostname.lower() in {"localhost", "127.0.0.1", "::1"}
                or link.hostname.lower().endswith(".local")):
            raise ValueError("story link must be a public HTTPS URL")
        if not str(entry.get("title", "")).strip():
            raise ValueError("story title is missing")

    @staticmethod
    def _normalized_link(link: str) -> str:
        parsed = urlsplit(link.strip())
        query = urlencode(sorted(
            (key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
            if not key.lower().startswith("utm_")
            and key.lower() not in {"fbclid", "gclid", "ref", "source"}
        ))
        return urlunsplit((
            parsed.scheme.lower(), (parsed.hostname or "").lower(),
            parsed.path.rstrip("/"), query, "",
        ))

    @staticmethod
    def _story_key(title: str) -> str:
        normalized = re.sub(r"[^a-z0-9]+", " ", title.casefold()).strip()
        return re.sub(r"\s+", " ", normalized)

    def _is_duplicate(
        self, user_id: str, entry: dict, story_key: str, existing_items: list[dict],
    ) -> bool:
        normalized_link = self._normalized_link(entry["link"])
        if self._database.world_item_exists(user_id, entry["link"]):
            return True
        return any(
            self._normalized_link(str(item.get("link", ""))) == normalized_link
            or self._story_key(str(item.get("title", ""))) == story_key
            for item in existing_items
        )

    def dashboard(self, user_id: str) -> dict:
        items = self._database.list_world_items(user_id, limit=100)
        insights = self._database.list_world_insights(user_id, limit=100)
        if self._strategic_intelligence:
            context = self._database.world_context(user_id)
            insights_by_id = {item["id"]: item for item in insights}
            items = [
                {
                    **item,
                    **{
                        key: insights_by_id[item["id"]][key]
                        for key in (
                            "affected_missions", "affected_projects", "affected_goals",
                            "affected_repositories", "risk_assessment",
                            "opportunity_assessment", "recommendation",
                            "recommendation_reason", "priority", "impact",
                        )
                        if item["id"] in insights_by_id
                        and key in insights_by_id[item["id"]]
                    },
                }
                for item in items
            ]
            items = [
                {
                    **item,
                    "strategic_context": self._strategic_intelligence.assess_world_item(
                        user_id, item, context,
                    ),
                }
                for item in items
            ]
            insights = [
                {
                    **item,
                    "strategic_context": self._strategic_intelligence.assess_world_item(
                        user_id, item, context,
                    ),
                }
                for item in insights
            ]
        mission_relevant = [
            item for item in items
            if (
                item.get("strategic_context", {})
                .get("mission_impact", {}).get("items")
                or item.get("affected_missions")
                or item.get("affected_goals")
            )
        ]
        project_impact = [
            item for item in insights
            if (
                item.get("strategic_context", {})
                .get("project_impact", {}).get("items")
                or item.get("affected_projects")
            )
        ]
        high_impact = [
            item for item in insights
            if float(item.get("impact") or 0) >= 0.8
        ]
        last_sync = self._database.world_last_sync(user_id)
        return {
            "identity": self._identity.get() if self._identity else None,
            "status": "AVAILABLE" if items else "UNAVAILABLE",
            "last_sync": last_sync,
            "cached": bool(items),
            "items": items,
            "topics": {topic: [item for item in items if item["topic"] == topic] for topic in TOPICS},
            "mission_relevant": mission_relevant,
            "insights": insights,
            "mission_impact": [
                item for item in insights
                if item.get("strategic_context", {}).get("mission_impact", {}).get("items")
                or item.get("affected_missions")
            ],
            "project_impact": project_impact,
            "high_impact": high_impact,
            "recommendations": [
                item for item in insights if item["recommendation"]
            ],
            "emerging_trends": self._trends(items),
            "technology_watchlist": [item for item in insights if item["topic"] in {"ai", "technology", "programming"}],
            "research_watchlist": [item for item in insights if item["topic"] in {"research", "science"}],
            "personal_relevance": [item for item in insights if item["personal_relevance"]],
            "emerging_opportunities": [
                item for item in insights if item["opportunity_assessment"]
            ],
        }

    def query(self, user_id: str, question: str) -> dict:
        terms = {term.lower() for term in re.findall(r"[a-z0-9]+", question) if len(term) > 2}
        items = self._database.list_world_items(user_id, limit=200)
        ranked = sorted(
            items,
            key=lambda item: (
                len(terms & set(re.findall(r"[a-z0-9]+", f"{item['title']} {item['summary']}".lower()))),
                item["confidence"],
            ),
            reverse=True,
        )
        selected = ranked[:20]
        dashboard = self.dashboard(user_id)
        strategic_by_id = {
            item["id"]: item.get("strategic_context")
            for item in dashboard["items"]
        }
        selected = [
            {**item, "strategic_context": strategic_by_id.get(item["id"])}
            for item in selected
        ]
        return {
            **dashboard,
            "status": "AVAILABLE" if selected else "UNAVAILABLE",
            "question": question,
            "items": selected,
            "topics": {
                topic: [item for item in selected if item["topic"] == topic]
                for topic in TOPICS
            },
            "mission_relevant": [
                item for item in selected
                if (
                    item.get("strategic_context", {})
                    .get("mission_impact", {}).get("items")
                    or item.get("affected_missions")
                    or item.get("affected_goals")
                )
            ],
        }

    def _build_item(self, connector: SourceConnector, entry: dict, user_id: str, report) -> WorldItem:
        if (
            report.verification_result != "verified"
            or report.risk_level != "low"
        ):
            raise ValueError("world intelligence did not pass verification")
        item_id = hashlib.sha256(entry["link"].encode("utf-8")).hexdigest()[:32]
        claim = f"{entry['title']}: {entry['summary']}"
        context = self._database.world_context(user_id)
        lowered = claim.lower()
        affected_missions = tuple(item for item in context["missions"]
                                  if self._matches(item, lowered))
        affected_projects = tuple(item for item in context["projects"]
                                  if self._matches(item, lowered))
        affected_goals = tuple(item for item in context["goals"]
                               if self._matches(item, lowered))
        affected_repositories = tuple(
            item["root_path"] for item in affected_projects if item.get("root_path")
        )
        confidence = min(report.confidence, 0.55)
        relevance = min(1.0, 0.45 * bool(affected_missions)
                        + 0.35 * bool(affected_goals)
                        + 0.2 * bool(affected_projects))
        impact = min(1.0, relevance + (0.15 if connector.topic in {"ai", "cybersecurity"} else 0))
        priority = round((impact * 0.6) + (confidence * 0.4), 3)
        recommendation, reason = self._recommendation(connector.topic, relevance)
        insight = self._insight(entry["title"], connector.topic, affected_projects)
        risk = self._risk(connector.topic, relevance)
        opportunity = self._opportunity(connector.topic, relevance)
        personal = self._personal_relevance(affected_missions, affected_goals, affected_projects)
        return WorldItem(
            id=item_id, topic=connector.topic, source=connector.source,
            link=entry["link"], timestamp=entry["timestamp"], title=entry["title"],
            summary=entry["summary"], confidence=confidence,
            verification={
                "verification_result": "source_reported",
                "source_policy": "configured_https_feed",
                "feed_url": connector.url,
                "feed_host": urlsplit(connector.url).hostname,
                "source_assessment": report.verification_result,
                "source_assessment_risk": report.risk_level,
                "verification_confidence": confidence,
                "model": report.model,
                "claim_status": "source_reported",
                "independent_corroboration": False,
            }, relevance=relevance,
            verification_status="source_reported",
            affected_missions=affected_missions,
            affected_projects=affected_projects,
            insight=insight,
            recommendation=recommendation,
            recommendation_reason=reason,
            impact=round(impact, 3), priority=priority,
            risk_assessment=risk, opportunity_assessment=opportunity,
            personal_relevance=personal, affected_goals=affected_goals,
            affected_repositories=affected_repositories,
        )

    @staticmethod
    def _matches(item: dict, text: str) -> bool:
        terms = [str(item.get(key, "")).lower() for key in ("title", "purpose", "name", "root_path")]
        terms.extend(
            str(value).lower()
            for field in ("languages", "frameworks", "package_managers")
            for value in (item.get(field, []) if isinstance(item.get(field, []), (list, tuple, set)) else [])
        )
        return any(term and len(term) > 2 and term in text for term in terms)

    @staticmethod
    def _insight(title: str, topic: str, projects: tuple[dict, ...]) -> str:
        subject = projects[0]["name"] if projects else "OMNIS"
        return f"{title} may be relevant to {subject}; evaluate its impact on {topic.replace('_', ' ')} capabilities."

    @staticmethod
    def _recommendation(topic: str, relevance: float) -> tuple[str, str]:
        if relevance >= 0.8:
            return "Review", "The event matches an active OMNIS mission or project context."
        if topic in {"ai", "cybersecurity", "programming"}:
            return "Monitor", "This topic can affect models, security posture, or engineering choices."
        return "Research", "Keep the development in view before deciding whether it affects OMNIS."

    @staticmethod
    def _risk(topic: str, relevance: float) -> str:
        if topic == "cybersecurity":
            return "Elevated: security developments may require review of OMNIS exposure."
        if relevance:
            return "Moderate: the event is connected to active OMNIS work."
        return "Unknown: no direct OMNIS impact has been established."

    @staticmethod
    def _opportunity(topic: str, relevance: float) -> str:
        if topic in {"ai", "programming", "open_source"}:
            return "Evaluate whether this development can improve OMNIS capabilities."
        if relevance:
            return "Investigate the connection before changing an active mission."
        return ""

    @staticmethod
    def _personal_relevance(missions, goals, projects) -> str:
        if missions:
            return f"Relevant to mission: {missions[0]['title']}."
        if goals:
            return f"Relevant to goal: {goals[0]['title']}."
        if projects:
            return f"Relevant to project: {projects[0]['name']}."
        return ""

    @staticmethod
    def _trends(items: list[dict]) -> list[dict]:
        counts: dict[str, int] = {}
        for item in items:
            counts[item["topic"]] = counts.get(item["topic"], 0) + 1
        return [{"topic": topic, "event_count": count} for topic, count in
                sorted(counts.items(), key=lambda pair: pair[1], reverse=True)]

    @staticmethod
    def _fetch(connector: SourceConnector, timeout: int) -> list[dict]:
        request = Request(connector.url, headers={"User-Agent": "OMNIS-WorldAwareness/1.0"})
        with urlopen(request, timeout=timeout) as response:
            root = ElementTree.fromstring(response.read())
        entries = []
        for node in root.findall(".//item") + root.findall(".//{http://www.w3.org/2005/Atom}entry"):
            title = WorldAwarenessService._text(node.find("title")) or WorldAwarenessService._text(
                node.find("{http://www.w3.org/2005/Atom}title"),
            )
            link_node = node.find("link")
            link = (link_node.get("href") if link_node is not None else None) or WorldAwarenessService._text(link_node)
            if not title or not link:
                continue
            summary = WorldAwarenessService._text(node.find("description")) or WorldAwarenessService._text(
                node.find("{http://www.w3.org/2005/Atom}summary"),
            ) or title
            date = WorldAwarenessService._text(node.find("pubDate")) or WorldAwarenessService._text(
                node.find("{http://www.w3.org/2005/Atom}updated"),
            )
            entries.append({"title": unescape(title.strip()), "link": link.strip(),
                            "summary": WorldAwarenessService._clean(summary),
                            "timestamp": WorldAwarenessService._date(date)})
        return entries

    @staticmethod
    def _text(node) -> str:
        return "".join(node.itertext()).strip() if node is not None else ""

    @staticmethod
    def _clean(value: str) -> str:
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", unescape(value))).strip()[:1000]

    @staticmethod
    def _date(value: str) -> str:
        try:
            return parsedate_to_datetime(value).astimezone(UTC).isoformat()
        except (TypeError, ValueError, OverflowError):
            return datetime.now(UTC).isoformat()
