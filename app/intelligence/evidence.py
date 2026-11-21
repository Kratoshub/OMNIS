from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class EvidenceReport:
    files: list[dict[str, Any]]
    symbols: list[dict[str, Any]]
    routes: list[dict[str, Any]]
    tests: list[dict[str, Any]]
    memories: list[dict[str, Any]]
    executions: list[dict[str, Any]]

    @property
    def evidence_count(self) -> int:
        return sum(map(len, (
            self.files, self.symbols, self.routes, self.tests,
            self.memories, self.executions,
        )))

    @property
    def sources_used(self) -> list[str]:
        return [
            name for name, items in (
                ("files", self.files), ("symbols", self.symbols), ("routes", self.routes),
                ("tests", self.tests),
                ("memories", self.memories), ("executions", self.executions),
            ) if items
        ]

    def as_dict(self) -> dict[str, Any]:
        return {
            "files": self.files, "symbols": self.symbols, "routes": self.routes,
            "tests": self.tests,
            "memories": self.memories, "executions": self.executions,
            "evidence_count": self.evidence_count,
            "sources_used": self.sources_used,
        }


class EvidenceEngine:
    def build(self, context_items: list[dict[str, Any]] | None = None,
              data: dict[str, Any] | None = None) -> EvidenceReport:
        data = data or {}
        files: list[dict[str, Any]] = []
        symbols: list[dict[str, Any]] = []
        routes: list[dict[str, Any]] = []
        tests: list[dict[str, Any]] = []
        memories: list[dict[str, Any]] = []
        executions: list[dict[str, Any]] = []
        identity = data.get("identity")
        verification = data.get("verification")
        if (
            isinstance(identity, dict)
            and isinstance(verification, dict)
            and verification.get("source") in {
                "identity_registry", "identity_registry_review",
            }
        ):
            creator = identity.get("creator", {})
            memories.append({
                "id": "identity:omnis",
                "content": (
                    f"OMNIS was created by {creator.get('name', 'unknown')} "
                    f"({creator.get('role', 'unknown role')})."
                ),
                "source": "identity_registry",
                "type": "verified_identity",
            })
        for item in context_items or []:
            kind = str(item.get("kind", "memory"))
            if kind == "repository_file":
                files.append(self._file(item))
            elif kind == "symbol":
                (routes if item.get("kind") == "route" else symbols).append(self._symbol(item))
                if "test" in str(item.get("file_path", "")).lower() or "spec" in str(item.get("file_path", "")).lower():
                    tests.append(self._symbol(item))
            elif kind == "execution":
                executions.append(self._execution(item))
            else:
                memories.append(self._memory(item))
        for item in self._flatten(data):
            kind = str(item.get("kind", ""))
            if "action" in item and "outcome" in item:
                executions.append({
                    "action": item["action"], "state": item["outcome"],
                    "evidence": "dispatcher result",
                })
                continue
            if kind in {"repository_file", "file"} and item not in files:
                files.append(self._file(item))
            elif kind == "symbol" and item not in symbols:
                symbols.append(self._symbol(item))
            elif kind == "execution" and item not in executions:
                executions.append(self._execution(item))
            elif ("memory" in kind or "content" in item) and item not in memories:
                memories.append(self._memory(item))
        return EvidenceReport(files[:20], symbols[:20], routes[:20], tests[:20], memories[:20], executions[:20])

    @staticmethod
    def _flatten(value: Any) -> list[dict[str, Any]]:
        if isinstance(value, dict):
            result = [value]
            for child in value.values():
                result.extend(EvidenceEngine._flatten(child))
            return result
        if isinstance(value, list):
            return [item for child in value for item in EvidenceEngine._flatten(child)]
        return []

    @staticmethod
    def _file(item): return {key: item[key] for key in ("path", "score", "language") if key in item}
    @staticmethod
    def _symbol(item): return {key: item[key] for key in ("file_path", "name", "kind", "line", "score") if key in item}
    @staticmethod
    def _memory(item): return {key: item[key] for key in ("id", "content", "source", "score", "type") if key in item}
    @staticmethod
    def _execution(item): return {key: item[key] for key in ("id", "command", "state", "stderr", "exit_code", "score") if key in item}


class ReflectionAgent:
    def reflect(self, answer: str, evidence: EvidenceReport) -> dict[str, Any]:
        assumptions: list[str] = []
        if evidence.evidence_count == 0:
            assumptions.append("No repository, memory, or execution evidence was available.")
        if evidence.files and not evidence.symbols:
            assumptions.append("The answer is file-grounded but not symbol-grounded.")
        if "success" in answer.lower() and not evidence.executions:
            assumptions.append("The answer contains a success claim without execution evidence.")
        return {
            "assumptions": assumptions,
            "hallucination_risk": "high" if not evidence.evidence_count else "low",
            "missing_evidence": [] if evidence.evidence_count else ["files", "symbols", "memories", "executions"],
        }
