import json
from pathlib import Path
from typing import Any

from app.domain.services import AuthorizationService
from app.infrastructure.sqlite import SQLiteDatabase
from app.tools.registry import ToolRegistry


class ToolExecutionError(RuntimeError):
    pass


class ToolExecutionService:
    def __init__(self, registry: ToolRegistry, authorization: AuthorizationService,
                 database: SQLiteDatabase, allowed_roots: list[Path] | None = None):
        self._registry = registry
        self._authorization = authorization
        self._database = database
        self._allowed_roots = [root.resolve() for root in (allowed_roots or [Path.cwd()])]

    def execute(self, name: str, user_id: str, input_data: dict[str, Any]) -> dict[str, Any]:
        try:
            tool = self._registry.get(name)
        except KeyError as exc:
            self._audit(user_id, name, False, str(exc), input_data)
            raise ToolExecutionError(str(exc)) from exc
        decision = self._authorization.authorize("tool.read", user_id, destructive=tool.contract.destructive)
        if not decision.allowed:
            self._audit(user_id, name, False, decision.reason, input_data)
            raise PermissionError(decision.reason)
        try:
            self._validate_paths(input_data)
            result = tool.handler(input_data)
        except PermissionError as exc:
            self._audit(user_id, name, False, str(exc), input_data)
            raise
        except Exception as exc:
            self._audit(user_id, name, False, str(exc), input_data)
            raise ToolExecutionError(str(exc)) from exc
        self._audit(user_id, name, True, None, input_data)
        return result

    def _validate_paths(self, input_data: dict[str, Any]) -> None:
        for key in ("path", "root"):
            value = input_data.get(key)
            if not isinstance(value, str):
                continue
            candidate = Path(value).expanduser().resolve()
            if not any(candidate == root or root in candidate.parents for root in self._allowed_roots):
                raise PermissionError(f"path is outside configured tool roots: {candidate}")

    def _audit(self, user_id: str, name: str, success: bool, error: str | None,
               input_data: dict[str, Any]) -> None:
        self._database.audit_tool_execution(
            user_id, name, "execute", success, error, json.dumps(input_data, default=str)[:2000],
        )
