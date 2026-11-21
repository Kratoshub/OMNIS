import re
from typing import Any


class RepositoryQuestionEngine:
    """Turns common repository questions into explainable graph lookups."""

    def answer_context(self, question: str, files: list[dict[str, Any]],
                       symbols: list[dict[str, Any]],
                       edges: list[dict[str, Any]]) -> dict[str, Any]:
        names = set(re.findall(r"\b[A-Z][A-Za-z0-9_]+\b", question))
        matches = [symbol for symbol in symbols if symbol.get("name") in names]
        matched_names = {symbol.get("name") for symbol in matches}
        matched_paths = {symbol.get("file_path") for symbol in matches}
        related = [
            edge for edge in edges
            if edge.get("source_path") not in matched_paths
            and (
                edge.get("target_symbol") in matched_names
                or (
                    not edge.get("target_symbol")
                    and edge.get("target_path") in matched_paths
                )
            )
        ]
        related_paths = {
            edge.get("source_path") for edge in related if edge.get("source_path")
        }
        question_lower = question.lower()
        category = (
            "authentication" if "authentication" in question_lower or "login" in question_lower
            else "usages" if any(
                verb in question_lower for verb in ("uses", "use ", "calls", "call ")
            )
            else "dependencies" if "depend" in question_lower
            else "tests" if "test" in question_lower or "validate" in question_lower
            else "impact" if "break" in question_lower or "changes" in question_lower
            else "repository"
        )
        return {
            "category": category,
            "matched_symbols": matches[:20],
            "related_files": [
                file for file in files
                if file.get("path") in matched_paths or file.get("path") in related_paths
            ][:20],
            "related_edges": related[:30],
            "evidence_note": "Derived from indexed symbols and internal dependency edges.",
        }
