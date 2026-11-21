"""Bounded, relevance-ranked context assembly for model requests."""

import re
from dataclasses import dataclass, field
from typing import Any

from app.intelligence.repository_questions import RepositoryQuestionEngine


@dataclass(frozen=True)
class ContextItem:
    kind: str
    score: float
    content: dict[str, Any]


@dataclass(frozen=True)
class ContextBundle:
    files: list[ContextItem] = field(default_factory=list)
    symbols: list[ContextItem] = field(default_factory=list)
    memories: list[ContextItem] = field(default_factory=list)
    executions: list[ContextItem] = field(default_factory=list)
    modifications: list[ContextItem] = field(default_factory=list)
    tasks: list[ContextItem] = field(default_factory=list)
    conversation: list[ContextItem] = field(default_factory=list)
    repository_questions: list[ContextItem] = field(default_factory=list)
    attachments: list[ContextItem] = field(default_factory=list)
    approvals: list[ContextItem] = field(default_factory=list)

    def as_prompt_context(self) -> dict[str, list[dict[str, Any]]]:
        return {
            name: [
                {"score": round(item.score, 3), **item.content}
                for item in values
            ]
            for name, values in (
                ("files", self.files), ("symbols", self.symbols),
                ("memories", self.memories), ("executions", self.executions),
                ("modifications", self.modifications), ("tasks", self.tasks),
                ("conversation", self.conversation),
                ("repository_questions", self.repository_questions),
                ("attachments", self.attachments), ("approvals", self.approvals),
            )
        }


class ContextEngine:
    """Selects a small, explainable context slice from indexed project data."""

    _stop_words = frozenset({
        "a", "an", "and", "are", "as", "at", "by", "for", "from", "how",
        "in", "into", "is", "it", "of", "on", "or", "the", "to", "use",
        "where", "what", "with", "work", "project", "please",
    })

    def __init__(self, database, memory, projects, *,
                 max_files: int = 12, max_symbols: int = 20,
                 max_memories: int = 8, max_executions: int = 6,
                 max_tasks: int = 6, max_conversation: int = 6,
                 max_modifications: int = 6, max_approvals: int = 4):
        self._database = database
        self._memory = memory
        self._projects = projects
        self._limits = {
            "files": max_files, "symbols": max_symbols, "memories": max_memories,
            "executions": max_executions, "tasks": max_tasks,
            "conversation": max_conversation,
            "modifications": max_modifications,
            "approvals": max_approvals,
        }

    def assemble(self, user_id: str, user_goal: str,
                 project_id: str | None = None,
                 conversation: list[dict[str, str]] | None = None) -> ContextBundle:
        tokens = self._tokens(user_goal)
        attachments = self._database.search_conversation_attachments(
            user_id, user_goal, project_id, limit=4,
        )
        attachment_items = [
            ContextItem(
                "attachment", float(item.get("score", 0.0)),
                dict(item),
            )
            for item in attachments
        ]
        approvals = self._database.list_pending_approvals(user_id)
        approval_items = self._rank_rows(
            approvals, user_goal, tokens, "approvals",
        )
        executions = self._database.list_terminal_history_for_user(user_id)
        execution_items = self.select_relevant_executions(user_goal, executions)
        if not project_id:
            return ContextBundle(
                memories=self._rank_memories(user_id, user_goal, None, tokens),
                tasks=self._rank_rows(
                    self._database.list_tasks(user_id), user_goal, tokens, "tasks",
                ),
                conversation=self._rank_rows(
                    conversation or [], user_goal, tokens, "conversation",
                ),
                executions=execution_items,
                attachments=attachment_items,
                approvals=approval_items,
            )
        self._projects.get(project_id, user_id)
        files = self._database.project_files(project_id)
        symbols = self._database.project_symbols(project_id)
        architecture = self._database.project_architecture(project_id)
        semantic_edges = [
            {
                "source_path": edge["source_file"],
                "target_path": edge["target_file"],
                "source_symbol": edge["source_symbol"],
                "target_symbol": edge["target_symbol"],
                "kind": edge["kind"],
                "line": edge["line"],
                "confidence": edge["confidence"],
            }
            for edge in architecture["semantic_edges"]
        ]
        question_context = RepositoryQuestionEngine().answer_context(
            user_goal, files, symbols, [*architecture["edges"], *semantic_edges],
        )
        file_items = self.select_relevant_files(user_goal, files, architecture["edges"])
        symbol_items = self.select_relevant_symbols(user_goal, symbols, file_items)
        return ContextBundle(
            files=file_items[:self._limits["files"]],
            symbols=symbol_items[:self._limits["symbols"]],
            memories=self._rank_memories(user_id, user_goal, project_id, tokens),
            executions=self.select_relevant_executions(
                user_goal, self._database.list_terminal_history(project_id, user_id),
            ),
            modifications=self._rank_rows(
                self._database.list_project_modifications(project_id, user_id),
                user_goal, tokens, "modifications",
            ),
            tasks=self._rank_rows(
                self._database.list_tasks(user_id), user_goal, tokens, "tasks",
            ),
            conversation=self._rank_rows(
                conversation or [], user_goal, tokens, "conversation",
            ),
            repository_questions=[ContextItem("repository_question", 1.0, question_context)],
            attachments=attachment_items,
            approvals=approval_items,
        )

    def select_relevant_files(self, user_goal: str, files: list[dict[str, Any]],
                              edges: list[dict[str, Any]] | None = None) -> list[ContextItem]:
        tokens = self._tokens(user_goal)
        ranked = [
            ContextItem("file", self._score(self._file_text(item), tokens),
                        dict(item))
            for item in files
        ]
        selected = self._ranked(ranked, self._limits["files"])
        selected_paths = {item.content.get("path") for item in selected}
        for edge in edges or []:
            if edge.get("source_path") in selected_paths or edge.get("target_path") in selected_paths:
                for path in (edge.get("source_path"), edge.get("target_path")):
                    match = next((item for item in files if item.get("path") == path), None)
                    if match and path not in selected_paths:
                        selected.append(ContextItem(
                            "file", max(0.25, self._score(self._file_text(match), tokens) * 0.8),
                            dict(match),
                        ))
                        selected_paths.add(path)
        return sorted(selected, key=lambda item: item.score, reverse=True)

    def select_relevant_symbols(self, user_goal: str, symbols: list[dict[str, Any]],
                                files: list[ContextItem] | None = None) -> list[ContextItem]:
        tokens = self._tokens(user_goal)
        selected_files = {item.content.get("path") for item in files or []}
        ranked = []
        for symbol in symbols:
            text = f"{symbol.get('name', '')} {symbol.get('kind', '')} {symbol.get('file_path', '')}"
            score = self._score(text, tokens)
            if symbol.get("file_path") in selected_files:
                score = min(1.0, score + 0.15)
            ranked.append(ContextItem("symbol", score, dict(symbol)))
        return self._ranked(ranked, self._limits["symbols"])

    def select_relevant_memories(self, user_id: str, user_goal: str,
                                 project_id: str | None = None) -> list[ContextItem]:
        return self._rank_memories(
            user_id, user_goal, project_id, self._tokens(user_goal),
        )

    def select_relevant_executions(self, user_goal: str,
                                   executions: list[Any]) -> list[ContextItem]:
        tokens = self._tokens(user_goal)
        rows = []
        for execution in executions:
            content = {
                "id": execution.id,
                "command": execution.command,
                "state": execution.state.value,
                "stdout": execution.stdout[-2000:],
                "stderr": execution.stderr[-2000:],
                "exit_code": execution.exit_code,
            }
            text = " ".join(map(str, content.values()))
            score = self._score(text, tokens)
            if execution.state.value == "FAILED" or execution.stderr:
                score = min(1.0, score + 0.15)
            rows.append(ContextItem("execution", score, content))
        return self._ranked(rows, self._limits["executions"])

    def _rank_memories(self, user_id: str, goal: str, project_id: str | None,
                       tokens: set[str]) -> list[ContextItem]:
        memories = self._memory.search(
            query=goal, user_id=user_id, project_id=project_id,
            scope="project" if project_id else None, limit=self._limits["memories"],
        )
        if project_id:
            memories.extend(self._memory.search(
                query=goal, user_id=user_id, scope="user",
                limit=self._limits["memories"],
            ))
        unique_memories = {memory.id: memory for memory in memories}
        return self._ranked([
            ContextItem("memory", min(1.0, self._score(memory.content, tokens)
                                      + memory.confidence * 0.2
                                      + memory.importance * 0.15),
                        {"id": memory.id, "content": memory.content,
                         "source": memory.source, "type": memory.type,
                         "scope": memory.scope, "project_id": memory.project_id})
            for memory in unique_memories.values()
        ], self._limits["memories"])

    def _rank_rows(self, rows: list[dict[str, Any]], goal: str,
                   tokens: set[str], kind: str) -> list[ContextItem]:
        return self._ranked([
            ContextItem(kind, self._score(" ".join(map(str, row.values())), tokens), dict(row))
            for row in rows
        ], self._limits[kind])

    @classmethod
    def _tokens(cls, text: str) -> set[str]:
        return {
            token for token in re.findall(r"[a-z0-9_]+", text.lower())
            if len(token) > 2 and token not in cls._stop_words
        }

    @staticmethod
    def _file_text(item: dict[str, Any]) -> str:
        return " ".join(str(item.get(key, "")) for key in ("path", "language", "kind"))

    @staticmethod
    def _score(text: str, tokens: set[str]) -> float:
        candidate = set(re.findall(r"[a-z0-9_]+", text.lower()))
        if not tokens:
            return 0.0
        overlap = len(candidate & tokens) / len(tokens)
        return min(1.0, overlap)

    @staticmethod
    def _ranked(items: list[ContextItem], limit: int) -> list[ContextItem]:
        return sorted(items, key=lambda item: item.score, reverse=True)[:limit]
