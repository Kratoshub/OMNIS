import re

from app.actions.models import ActionCommand, ActionType


class IntentRouter:
    _new_project = re.compile(
        r"^(?:please\s+)?create\s+(?:a\s+)?new\s+project[.!]?$",
        re.IGNORECASE,
    )
    _project = re.compile(
        r"^(?:please\s+)?create\s+(?:a\s+)?project(?:\s+called|\s+named)?\s+['\"]?([^'\"]+?)['\"]?$",
        re.IGNORECASE,
    )
    _memory = re.compile(
        r"^(?:please\s+)?remember\s+(?:that\s+)?(.+)$", re.IGNORECASE,
    )
    _analyze = re.compile(
        r"^(?:please\s+)?analyze\s+(?:the\s+)?project(?:\s+called|\s+named)?\s+(.+)$",
        re.IGNORECASE,
    )
    _task = re.compile(
        r"^(?:please\s+)?(?:create|add)\s+(?:a\s+)?task(?:\s+called|\s+named)?\s+(.+)$",
        re.IGNORECASE,
    )
    _command = re.compile(
        r"^(?:please\s+)?run\s+(.+)$", re.IGNORECASE,
    )

    def route(self, user_id: str, message: str, project_id: str | None = None) -> ActionCommand | None:
        text = message.strip()
        if self._new_project.fullmatch(text):
            return ActionCommand(
                ActionType.CREATE_PROJECT, user_id, {"name": ""}, project_id,
            )
        match = self._project.match(text)
        if match:
            return ActionCommand(
                ActionType.CREATE_PROJECT, user_id,
                {"name": match.group(1).strip()}, project_id,
            )
        match = self._analyze.match(text)
        if match:
            return ActionCommand(
                ActionType.ANALYZE_PROJECT, user_id,
                {"name": match.group(1).strip()}, project_id,
            )
        match = self._memory.match(text)
        if match:
            return ActionCommand(
                ActionType.CREATE_MEMORY, user_id,
                {"content": match.group(1).strip()}, project_id,
            )
        match = self._task.match(text)
        if match:
            return ActionCommand(
                ActionType.CREATE_TASK, user_id,
                {"title": match.group(1).strip()}, project_id,
            )
        match = self._command.match(text)
        if match:
            command = match.group(1).strip()
            return ActionCommand(
                ActionType.EXECUTE_COMMAND, user_id,
                {"command": command}, project_id,
            )
        if text.lower().startswith(("approve ", "reject ")):
            operation, target = text.split(maxsplit=1)
            return ActionCommand(
                ActionType.APPROVAL, user_id,
                {"operation": operation.lower(), "target": target},
                project_id,
            )
        return None
