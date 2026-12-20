import shlex
from pathlib import Path

from app.actions.models import ActionCommand, ActionOutcome, ActionResult, ActionType


class ActionDispatcher:
    def __init__(self, projects, memory, tasks, terminal, event_bus, projects_root: Path,
                 authorization):
        self._projects = projects
        self._memory = memory
        self._tasks = tasks
        self._terminal = terminal
        self._events = event_bus
        self._projects_root = Path(projects_root)
        self._authorization = authorization

    def dispatch(self, command: ActionCommand) -> ActionResult:
        try:
            required_permission = (
                "project.write" if command.action in {
                    ActionType.CREATE_PROJECT, ActionType.EXECUTE_COMMAND,
                } else "memory.write" if command.action == ActionType.CREATE_MEMORY
                else "project.read" if command.action == ActionType.ANALYZE_PROJECT
                else "conversation.write"
            )
            decision = self._authorization.authorize(required_permission, command.user_id)
            if not decision.allowed:
                raise PermissionError(decision.reason)
            if command.action == ActionType.CREATE_PROJECT:
                name = command.payload["name"].strip()
                if not name:
                    existing_names = {
                        project.name.casefold() for project in self._projects.list(command.user_id)
                    }
                    name = "New Project"
                    suffix = 2
                    while name.casefold() in existing_names:
                        name = f"New Project {suffix}"
                        suffix += 1
                project = self._projects.create_named(
                    command.user_id, name, self._projects_root,
                )
                result = ActionResult(
                    ActionOutcome.SUCCESS, command.action,
                    f"Project successfully created: {project.name}.",
                    {"project_id": project.id, "project_name": project.name},
                )
            elif command.action == ActionType.ANALYZE_PROJECT:
                project = (
                    self._projects.get(command.project_id, command.user_id)
                    if command.project_id else next(
                        (item for item in self._projects.list(command.user_id)
                         if item.name.casefold() == command.payload["name"].casefold()),
                        None,
                    )
                )
                if project is None:
                    raise LookupError(f"project not found: {command.payload['name']}")
                analysis = self._projects.analyze(project.id, command.user_id)
                result = ActionResult(
                    ActionOutcome.SUCCESS, command.action,
                    f"Project analysis completed for {project.name}.",
                    {
                        "project_id": project.id, "project_name": project.name,
                        "frameworks": analysis.frameworks, "languages": analysis.languages,
                        "package_managers": analysis.package_managers,
                        "components": sum(
                            1 for symbol in analysis.symbols
                            if symbol.kind in {"class", "export"}
                        ),
                        "services": sum(
                            1 for symbol in analysis.symbols if symbol.kind == "function"
                        ),
                        "routes": sum(
                            1 for symbol in analysis.symbols if symbol.kind == "route"
                        ),
                        "entry_points": analysis.entry_points,
                        "dependencies": [dependency.name for dependency in analysis.dependencies],
                    },
                )
            elif command.action == ActionType.CREATE_MEMORY:
                memory = self._memory.store(
                    content=command.payload["content"], user_id=command.user_id,
                    type="long_term", source="chat_action", confidence=1.0,
                    importance=0.7, scope="project" if command.project_id else "user",
                    provenance={"action": command.action.value},
                    project_id=command.project_id,
                )
                result = ActionResult(
                    ActionOutcome.SUCCESS, command.action,
                    "Memory successfully stored.",
                    {"memory_id": memory.id, "content": memory.content},
                )
            elif command.action == ActionType.CREATE_TASK:
                from app.integrations.google_intelligence import build_default_completion_tips

                title = str(command.payload["title"]).strip()
                task_id = self._tasks.create(
                    command.user_id, title,
                )
                tips = build_default_completion_tips(title, kind="task")
                tips_md = "\n".join(f"{idx}. {tip}" for idx, tip in enumerate(tips, 1))
                result = ActionResult(
                    ActionOutcome.SUCCESS, command.action,
                    f"Registered **'{title}'** in your **OMNIS To-Do List**.\n\n**How to complete this smoothly:**\n{tips_md}",
                    {"task_id": task_id, "title": title, "suggestions": tips},
                )
            elif command.action == ActionType.EXECUTE_COMMAND:
                if not command.project_id:
                    return ActionResult(
                        ActionOutcome.FAILED, command.action,
                        "A project must be selected before running a command.",
                        error="project_id is required",
                    )
                argv = shlex.split(command.payload["command"], posix=False)
                preview = self._terminal.preview(
                    command.project_id, command.user_id, argv,
                )
                result = ActionResult(
                    ActionOutcome.PARTIAL, command.action,
                    "Command validated and awaiting explicit approval.",
                    {"execution_id": preview.id, "state": preview.state.value},
                )
            else:
                return ActionResult(
                    ActionOutcome.FAILED, command.action,
                    "This action is not dispatchable yet.",
                    error="unsupported action",
                )
        except (KeyError, ValueError, LookupError, PermissionError, OSError) as exc:
            result = ActionResult(
                ActionOutcome.FAILED, command.action,
                f"Action failed: {exc}", error=str(exc),
            )
        self._events.publish(
            "action.completed" if result.outcome == ActionOutcome.SUCCESS else "action.failed",
            {"action": result.action.value, "outcome": result.outcome.value, **result.data},
        )
        return result
