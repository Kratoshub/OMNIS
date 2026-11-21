from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.actions.dispatcher import ActionDispatcher
from app.actions.models import ActionCommand, ActionOutcome, ActionType
from app.actions.router import IntentRouter
from app.domain.services import AuthorizationDecision
from app.main import app


class _FakeAuthorization:
    def __init__(self, allowed=True):
        self.allowed = allowed

    def authorize(self, action, user_id):
        return AuthorizationDecision(self.allowed, "allowed" if self.allowed else "denied")


class _FakeProjects:
    def __init__(self):
        self.items = []

    def create_named(self, user_id, name, root):
        project = SimpleNamespace(id=f"project-{len(self.items) + 1}", name=name)
        self.items.append(project)
        return project

    def list(self, user_id):
        return list(self.items)

    def get(self, project_id, user_id):
        for item in self.items:
            if item.id == project_id:
                return item
        raise LookupError(project_id)

    def analyze(self, project_id, user_id):
        return SimpleNamespace(
            frameworks=["fastapi"],
            languages=["python"],
            package_managers=["pip"],
            symbols=[
                SimpleNamespace(kind="class"),
                SimpleNamespace(kind="function"),
                SimpleNamespace(kind="route"),
            ],
            entry_points=["main.py"],
            dependencies=[SimpleNamespace(name="fastapi")],
        )


class _FakeMemory:
    def store(self, **kwargs):
        return SimpleNamespace(id="memory-1", content=kwargs["content"])


class _FakeTasks:
    def create(self, user_id, title):
        return "task-1"


class _FakeTerminal:
    def preview(self, project_id, user_id, argv):
        return SimpleNamespace(id="preview-1", state=SimpleNamespace(value="pending"))


class _FakeEventBus:
    def __init__(self):
        self.events = []

    def publish(self, name, payload):
        self.events.append((name, payload))


def test_intent_router_extracts_project_action():
    command = IntentRouter().route("user", "Create a project called Portfolio")
    assert command is not None
    assert command.action == ActionType.CREATE_PROJECT
    assert command.payload["name"] == "Portfolio"


def test_intent_router_routes_unnamed_new_project_request():
    command = IntentRouter().route("user", "Create a new project")

    assert command is not None
    assert command.action == ActionType.CREATE_PROJECT
    assert command.payload["name"] == ""


def test_chat_project_action_is_persisted(tmp_path: Path, monkeypatch):
    database_path = tmp_path / "actions.db"
    projects_root = tmp_path / "projects"
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(projects_root))
    from app.config import get_settings
    get_settings.cache_clear()

    with TestClient(app) as client:
        response = client.post(
            "/experience/requests",
            json={"user_id": "action-test", "message": "Create a project called Portfolio"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == ActionOutcome.SUCCESS
        assert body["data"]["action"] == ActionType.CREATE_PROJECT
        projects = client.get("/projects?user_id=action-test").json()
        assert [project["name"] for project in projects] == ["Portfolio"]

    get_settings.cache_clear()


def test_chat_unnamed_project_action_creates_unique_default_names(tmp_path: Path, monkeypatch):
    database_path = tmp_path / "unnamed-actions.db"
    projects_root = tmp_path / "projects"
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(projects_root))
    from app.config import get_settings
    get_settings.cache_clear()

    with TestClient(app) as client:
        for expected_name in ("New Project", "New Project 2"):
            response = client.post(
                "/experience/requests",
                json={"user_id": "unnamed-action-test", "message": "Create a new project"},
            )
            assert response.status_code == 200
            body = response.json()
            assert body["status"] == ActionOutcome.SUCCESS
            assert body["data"]["action"] == ActionType.CREATE_PROJECT
            projects = client.get("/projects?user_id=unnamed-action-test").json()
            assert projects[-1]["name"] == expected_name

    get_settings.cache_clear()


def test_action_dispatcher_successfully_creates_and_analyzes_projects():
    projects = _FakeProjects()
    dispatcher = ActionDispatcher(
        projects,
        _FakeMemory(),
        _FakeTasks(),
        _FakeTerminal(),
        _FakeEventBus(),
        Path("/tmp/omnis-projects"),
        _FakeAuthorization(),
    )

    created = dispatcher.dispatch(ActionCommand(
        ActionType.CREATE_PROJECT,
        "user-1",
        {"name": "Portfolio"},
    ))
    assert created.outcome == ActionOutcome.SUCCESS
    assert created.data["project_name"] == "Portfolio"

    analyzed = dispatcher.dispatch(ActionCommand(
        ActionType.ANALYZE_PROJECT,
        "user-2",
        {"name": "Portfolio"},
        project_id="project-1",
    ))
    assert analyzed.outcome == ActionOutcome.SUCCESS
    assert analyzed.data["frameworks"] == ["fastapi"]

    memory = dispatcher.dispatch(ActionCommand(
        ActionType.CREATE_MEMORY,
        "user-3",
        {"content": "remember this"},
        project_id="project-1",
    ))
    assert memory.outcome == ActionOutcome.SUCCESS
    assert memory.data["content"] == "remember this"

    task = dispatcher.dispatch(ActionCommand(
        ActionType.CREATE_TASK,
        "user-4",
        {"title": "Ship v1"},
    ))
    assert task.outcome == ActionOutcome.SUCCESS
    assert task.data["task_id"] == "task-1"

    command = dispatcher.dispatch(ActionCommand(
        ActionType.EXECUTE_COMMAND,
        "user-5",
        {"command": "pytest -q"},
        project_id="project-1",
    ))
    assert command.outcome == ActionOutcome.PARTIAL
    assert command.data["execution_id"] == "preview-1"


def test_action_dispatcher_rejects_permission_and_unsupported_actions():
    dispatcher = ActionDispatcher(
        _FakeProjects(),
        _FakeMemory(),
        _FakeTasks(),
        _FakeTerminal(),
        _FakeEventBus(),
        Path("/tmp/omnis-projects"),
        _FakeAuthorization(allowed=False),
    )

    denied = dispatcher.dispatch(ActionCommand(
        ActionType.CREATE_PROJECT,
        "user-1",
        {"name": "Denied"},
    ))
    assert denied.outcome == ActionOutcome.FAILED
    assert denied.error == "denied"

    valid_dispatcher = ActionDispatcher(
        _FakeProjects(),
        _FakeMemory(),
        _FakeTasks(),
        _FakeTerminal(),
        _FakeEventBus(),
        Path("/tmp/omnis-projects"),
        _FakeAuthorization(),
    )
    missing_project = valid_dispatcher.dispatch(ActionCommand(
        ActionType.EXECUTE_COMMAND,
        "user-1",
        {"command": "ls"},
    ))
    assert missing_project.outcome == ActionOutcome.FAILED
    assert missing_project.error is not None
    assert "project_id is required" in missing_project.error

    unsupported = valid_dispatcher.dispatch(ActionCommand(
        ActionType.APPROVAL,
        "user-1",
        {"operation": "approve", "target": "run-1"},
    ))
    assert unsupported.outcome == ActionOutcome.FAILED
    assert unsupported.error == "unsupported action"
