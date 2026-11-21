from uuid import uuid4

from app.repair.models import ErrorCategory, RepairRecord, RepairSuggestion


class SelfRepairEngine:
    MAX_RETRIES = 3

    def __init__(self, database, terminal_service, memory=None):
        self._database = database
        self._terminal = terminal_service
        self._memory = memory

    def classify(self, error: str, command: list[str] | None = None) -> ErrorCategory:
        text = f"{' '.join(command or [])} {error}".lower()
        if "no module named" in text or "cannot find module" in text or "command not found" in text:
            return ErrorCategory.DEPENDENCY
        if "syntaxerror" in text or "syntax error" in text:
            return ErrorCategory.SYNTAX
        if "importerror" in text or "import error" in text or "cannot import" in text:
            return ErrorCategory.IMPORT
        if "configuration" in text or "config error" in text or "invalid config" in text:
            return ErrorCategory.CONFIGURATION
        if "mypy" in text or "type error" in text or "typing" in text:
            return ErrorCategory.TYPE_CHECK
        if "ruff" in text or "lint" in text or "format" in text:
            return ErrorCategory.LINT
        if "pytest" in text or "test" in text or "assertion" in text:
            return ErrorCategory.TEST
        if "build" in text or "compile" in text or "tsc" in text:
            return ErrorCategory.BUILD
        if "timeout" in text or "timed out" in text:
            return ErrorCategory.TIMEOUT
        return ErrorCategory.UNKNOWN

    def suggest(self, error: str, command: list[str] | None = None,
                history: list[RepairRecord] | None = None) -> list[RepairSuggestion]:
        category = self.classify(error, command)
        prior = [item for item in (history or []) if item.category == category]
        suggestions: list[RepairSuggestion] = []
        if category == ErrorCategory.DEPENDENCY:
            suggestions.append(RepairSuggestion(
                category, "Install the missing project dependency using the detected package manager.",
                None, 0.72, ["missing dependency signature"],
            ))
        elif category == ErrorCategory.SYNTAX:
            suggestions.append(RepairSuggestion(
                category, "Inspect the reported file and line, correct the syntax, then rerun the failing check.",
                command, 0.62, ["syntax error signature"],
            ))
        elif category == ErrorCategory.IMPORT:
            suggestions.append(RepairSuggestion(
                category, "Check the import path and exported name, then verify the affected module with a focused test.",
                command, 0.6, ["import error signature"],
            ))
        elif category == ErrorCategory.CONFIGURATION:
            suggestions.append(RepairSuggestion(
                category, "Validate the named configuration against the project's documented settings before changing it.",
                command, 0.58, ["configuration error signature"],
            ))
        elif category == ErrorCategory.TYPE_CHECK:
            suggestions.append(RepairSuggestion(
                category, "Run the type checker in report mode and fix the first reported type error.",
                command or ["mypy", "."], 0.68, ["type-check signature"],
            ))
        elif category == ErrorCategory.LINT:
            suggestions.append(RepairSuggestion(
                category, "Apply the project's formatter, then rerun lint checks.",
                ["ruff", "format", "."], 0.78, ["lint signature"],
            ))
        elif category == ErrorCategory.TEST:
            suggestions.append(RepairSuggestion(
                category, "Rerun the failing test in isolation before changing source code.",
                command or ["pytest", "-q"], 0.62, ["test failure signature"],
            ))
        elif category == ErrorCategory.TIMEOUT:
            suggestions.append(RepairSuggestion(
                category, "Retry once with the existing command and preserve the timeout evidence.",
                command, 0.55, ["timeout signature"],
            ))
        if prior:
            best = max(prior, key=lambda item: item.confidence)
            suggestions.insert(0, RepairSuggestion(
                category, f"Reuse prior repair: {best.repair}", None,
                min(0.95, best.confidence + 0.1), ["successful repair history"],
            ))
        return sorted(suggestions, key=lambda item: item.confidence, reverse=True)

    def record(self, project_id: str, user_id: str, error: str,
               repair: str, outcome: str, confidence: float,
               execution_id: str | None = None) -> RepairRecord:
        record = RepairRecord(
            id=str(uuid4()), project_id=project_id, user_id=user_id,
            execution_id=execution_id, error=error[:4000],
            category=self.classify(error), repair=repair[:4000],
            outcome=outcome, confidence=max(0.0, min(1.0, confidence)),
            created_at=self._database.now_iso(),
        )
        self._database.insert_repair_record(record)
        if self._memory is not None:
            self._memory.store(
                content=f"Repair {outcome}: {record.category.value}; {record.repair}",
                user_id=user_id, project_id=project_id, type="project",
                source="repair_history", confidence=record.confidence,
                importance=0.7, scope="project",
                provenance={"repair_id": record.id, "execution_id": execution_id},
            )
        return record

    def history(self, project_id: str, user_id: str, limit: int = 50) -> list[RepairRecord]:
        return self._database.list_repair_records(project_id, user_id, limit)

    def get(self, repair_id: str, user_id: str) -> RepairRecord | None:
        return self._database.get_repair_record(repair_id, user_id)

    def success_rate(self, project_id: str, user_id: str) -> float:
        records = self.history(project_id, user_id, 1000)
        if not records:
            return 0.0
        return round(sum(item.outcome == "SUCCESS" for item in records) / len(records), 3)
