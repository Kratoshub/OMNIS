import logging
import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EvidenceRetrievalResult:
    evidence: list[dict[str, Any]]
    telemetry: dict[str, Any]


class EvidenceRetrievalService:
    """Searches all configured evidence stores and reports transparent ranking metrics."""

    SOURCES = (
        "knowledge_graph",
        "memory",
        "mission",
        "repository",
        "world_awareness",
    )
    _stop_words = frozenset({
        "a", "an", "and", "are", "as", "at", "be", "did", "do", "does",
        "for", "from", "how", "i", "in", "is", "it", "me", "of", "on",
        "the", "to", "what", "when", "where", "who", "with", "you",
    })

    def __init__(
        self,
        database,
        memory,
        knowledge_graph,
        missions,
        projects,
        world_awareness,
        *,
        top_k: int = 20,
    ):
        self._database = database
        self._memory = memory
        self._knowledge_graph = knowledge_graph
        self._missions = missions
        self._projects = projects
        self._world = world_awareness
        self._top_k = max(1, top_k)

    def retrieve(
        self,
        user_id: str,
        query: str,
        project_id: str | None = None,
        sources: tuple[str, ...] | None = None,
    ) -> EvidenceRetrievalResult:
        selected_sources = self.SOURCES if sources is None else tuple(sources)
        unknown_sources = set(selected_sources) - set(self.SOURCES)
        if unknown_sources:
            raise ValueError(
                f"Unknown evidence source(s): {', '.join(sorted(unknown_sources))}",
            )
        tokens = self._tokens(query)
        searchers: dict[str, Callable[[], list[dict[str, Any]]]] = {
            "knowledge_graph": lambda: self._search_knowledge_graph(user_id, query),
            "memory": lambda: self._search_memory(user_id, query),
            "mission": lambda: self._search_missions(user_id, query),
            "repository": lambda: self._search_repository(
                user_id, query, project_id, tokens,
            ),
            "world_awareness": lambda: self._search_world(user_id, query),
        }

        candidates: list[dict[str, Any]] = []
        source_metrics: dict[str, dict[str, Any]] = {}
        failed_retrievals = []
        for source in selected_sources:
            try:
                records = searchers[source]()
            except (OSError, RuntimeError, ValueError, LookupError, sqlite3.Error) as exc:
                logger.warning(
                    "Evidence retrieval failed for %s (%s)",
                    source, type(exc).__name__,
                )
                failed_retrievals.append(source)
                source_metrics[source] = {
                    "status": "failed",
                    "candidate_count": 0,
                    "error_type": type(exc).__name__,
                }
                continue
            for record in records:
                record["score"] = round(self._score(record["content"], tokens), 6)
            relevant_records = [
                record for record in records if self._is_relevant(record, tokens)
            ]
            source_metrics[source] = {
                "status": "matched" if relevant_records else "no_match",
                "candidate_count": len(records),
                "relevant_count": len(relevant_records),
            }
            if not relevant_records:
                failed_retrievals.append(source)
            candidates.extend(relevant_records)

        ranked = sorted(
            candidates,
            key=lambda item: (float(item["score"]), item["source"]),
            reverse=True,
        )
        selected = ranked[:self._top_k]
        relevant_total = sum(
            self._is_relevant(item, tokens) for item in ranked
        )
        relevant_selected = sum(
            self._is_relevant(item, tokens) for item in selected
        )
        evidence_coverage = round(
            sum(metric["status"] == "matched" for metric in source_metrics.values())
            / len(selected_sources),
            3,
        ) if selected_sources else 0.0
        telemetry = {
            "sequence": list(selected_sources),
            "source_metrics": source_metrics,
            "candidate_count": len(candidates),
            "selected_count": len(selected),
            "evidence_coverage": evidence_coverage,
            "evidence_recall": (
                round(relevant_selected / relevant_total, 3) if relevant_total else 0.0
            ),
            "evidence_precision": (
                round(relevant_selected / len(selected), 3) if selected else 0.0
            ),
            "failed_retrievals": failed_retrievals,
            "retrieval_errors": sum(
                metric["status"] == "failed" for metric in source_metrics.values()
            ),
            "no_match_sources": [
                source for source, metric in source_metrics.items()
                if metric["status"] == "no_match"
            ],
            "metrics_basis": (
                "Ranking-based estimates: relevance is token overlap with the query; "
                "ground-truth labels are not available."
            ),
        }
        return EvidenceRetrievalResult(
            evidence=[
                {
                    **item,
                    "kind": item.get("kind", "memory"),
                    "score": round(float(item["score"]), 4),
                }
                for item in selected
            ],
            telemetry=telemetry,
        )

    def _search_knowledge_graph(self, user_id: str, query: str) -> list[dict[str, Any]]:
        result = self._knowledge_graph.learned(user_id, query)
        records = []
        for entity in result.get("entities", []):
            content = " ".join((
                str(entity.get("label", "")),
                str(entity.get("entity_type", "")),
                str(entity.get("metadata", {})),
            )).strip()
            records.append(self._record(
                "knowledge_graph", entity.get("entity_type", "entity"),
                content, entity.get("source"), entity.get("id"),
            ))
        for edge in result.get("relationships", []):
            content = (
                f"{edge.get('source_type')} {edge.get('source_id')} "
                f"{edge.get('relation')} {edge.get('target_type')} "
                f"{edge.get('target_id')}"
            )
            records.append(self._record(
                "knowledge_graph", "relationship", content,
                edge.get("source"), edge.get("id"),
            ))
        return records

    def _search_memory(self, user_id: str, query: str) -> list[dict[str, Any]]:
        return [
            self._record(
                "memory", item.type, item.content, item.source, item.id,
                confidence=item.confidence, importance=item.importance,
                provenance=item.provenance,
            )
            for item in self._memory.search(query=query, user_id=user_id, limit=50)
        ]

    def _search_missions(self, user_id: str, query: str) -> list[dict[str, Any]]:
        records = []
        for mission in self._missions.list(user_id):
            records.append(self._record(
                "mission", "mission",
                f"{mission.title}. {mission.purpose}. Status: {mission.status}.",
                "mission_registry", mission.id,
            ))
            for goal in self._missions.goals(mission.id, user_id):
                records.append(self._record(
                    "mission", "goal",
                    f"{mission.title}. Goal: {goal.title}. {goal.description}. "
                    f"Status: {goal.status}.",
                    "mission_registry", goal.id,
                ))
        return records

    def _search_repository(
        self,
        user_id: str,
        query: str,
        project_id: str | None,
        tokens: set[str],
    ) -> list[dict[str, Any]]:
        projects = self._projects.list(user_id)
        project = next(
            (item for item in projects if item.id == project_id), None,
        ) if project_id else None
        if project_id and project is None:
            return []
        if not project_id:
            project = next(
                (item for item in projects if getattr(item, "is_active", False)),
                None,
            )
        if project is None:
            return []

        files = self._database.project_files(project.id)
        symbols = self._database.project_symbols(project.id)
        architecture = self._database.project_architecture(project.id)
        records = []
        for item in files:
            records.append(self._record(
                "repository", "repository_file",
                f"File {item.get('path', '')} {item.get('language', '')} "
                f"{item.get('kind', '')}",
                "repository_index", item.get("path"),
                path=item.get("path"), project_id=project.id,
            ))
        for item in symbols:
            records.append(self._record(
                "repository", "symbol",
                f"{item.get('kind', 'symbol')} {item.get('name', '')} "
                f"in {item.get('file_path', '')} line {item.get('line', '')}",
                "repository_index", item.get("name"),
                name=item.get("name"), file_path=item.get("file_path"),
                line=item.get("line"), project_id=project.id,
            ))
        for edge in architecture.get("edges", []):
            records.append(self._record(
                "repository", "dependency",
                f"{edge.get('source_path')} depends on {edge.get('target_path')}",
                "repository_index", edge.get("target_path"),
                edge=dict(edge),
            ))
        for item in records:
            item["score"] = self._score(item["content"], tokens)
        return records

    def _search_world(self, user_id: str, query: str) -> list[dict[str, Any]]:
        result = self._world.query(user_id, query)
        return [
            self._record(
                "world_awareness", "world_event",
                f"{item.get('title', '')}. {item.get('summary', '')}",
                item.get("source"), item.get("id"),
                confidence=item.get("confidence"),
                link=item.get("link"),
                verification_status=item.get("verification_status"),
            )
            for item in result.get("items", [])
        ]

    def _record(
        self,
        source: str,
        kind: str,
        content: str,
        origin: Any,
        identifier: Any,
        **metadata: Any,
    ) -> dict[str, Any]:
        record = {
            "source": source,
            "kind": kind,
            "content": content,
            "claim": content,
            "provenance": origin,
            "id": str(identifier) if identifier is not None else None,
            "score": 0.0,
        }
        record.update(metadata)
        return record

    @classmethod
    def _score(cls, content: str, query_tokens: set[str]) -> float:
        if not query_tokens:
            return 0.0
        candidate_tokens = cls._tokens(content)
        return len(candidate_tokens & query_tokens) / len(query_tokens)

    @classmethod
    def _is_relevant(cls, item: dict[str, Any], query_tokens: set[str]) -> bool:
        return bool(query_tokens & cls._tokens(str(item.get("content", ""))))

    @classmethod
    def _tokens(cls, text: str) -> set[str]:
        return {
            token for token in re.findall(r"[a-z0-9_]+", text.casefold())
            if len(token) > 2 and token not in cls._stop_words
        }
