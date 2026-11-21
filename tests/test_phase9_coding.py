from pathlib import Path

import pytest

from app.coding.models import CodingActionState, CodingSessionState
from app.coding.repositories import SQLiteCodingRepository
from app.coding.services import CodingAgent, CodingWorkflowError
from app.domain.services import AuthorizationService
from app.infrastructure.memory import InMemoryVectorStore
from app.infrastructure.sqlite import SQLiteDatabase
from app.memory.repositories import SQLiteMemoryRepository
from app.memory.service import MemoryService
from app.mutations.repositories import SQLiteChangeSetRepository
from app.mutations.service import FileMutationService
from app.planning.repositories import SQLitePlanRepository
from app.planning.service import PlanningService
from app.projects.analyzer import FilesystemProjectAnalyzer
from app.projects.repositories import SQLiteProjectRepository
from app.projects.service import ProjectService
from app.terminal.repositories import SQLiteTerminalExecutionRepository
from app.terminal.service import TerminalExecutionService


@pytest.fixture
def coding_context(tmp_path: Path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "main.py").write_text("print('old')\n", encoding="utf-8")
    database = SQLiteDatabase(tmp_path / "omnis.db")
    database.initialize()
    memory = MemoryService(SQLiteMemoryRepository(database), InMemoryVectorStore())
    projects = ProjectService(SQLiteProjectRepository(database), FilesystemProjectAnalyzer(), memory)
    project = projects.register("user-1", str(root))
    authorization = AuthorizationService()
    mutations = FileMutationService(
        SQLiteChangeSetRepository(database), projects, authorization, database,
    )
    terminal = TerminalExecutionService(
        SQLiteTerminalExecutionRepository(database), projects, authorization, database,
    )
    planning = PlanningService(SQLitePlanRepository(database), projects, authorization)
    agent = CodingAgent(
        SQLiteCodingRepository(database), projects, planning, mutations, terminal,
        memory, authorization,
    )
    yield agent, project.id, mutations, database, root
    database.close()


def approve_session(agent, session_id):
    agent.analyze(session_id, "user-1")
    agent.plan(session_id, "user-1")
    agent.submit(session_id, "user-1")
    return agent.approve(session_id, "user-1")


def test_coding_workflow_requires_approvals_and_executes(coding_context):
    agent, project_id, _, _, root = coding_context
    session = agent.create(project_id, "user-1", "Fix output")
    approved = approve_session(agent, session.id)
    assert approved.state == CodingSessionState.APPROVED

    action = agent.propose_refactor(
        session.id, "user-1", "main.py", "old", "new",
    )
    assert action.state == CodingActionState.PROPOSED
    with pytest.raises(CodingWorkflowError):
        agent.execute(session.id, "user-1")

    approved_action = agent.approve_action(action.id, "user-1")
    assert approved_action.state == CodingActionState.APPROVED
    completed = agent.execute(session.id, "user-1")
    assert completed.state == CodingSessionState.COMPLETED
    assert (root / "main.py").read_text(encoding="utf-8") == "print('new')\n"


def test_rollback_restores_files(coding_context):
    agent, project_id, _, _, root = coding_context
    session = agent.create(project_id, "user-1", "Fix output")
    approve_session(agent, session.id)
    action = agent.propose_refactor(
        session.id, "user-1", "main.py", "old", "new",
    )
    agent.approve_action(action.id, "user-1")
    agent.execute(session.id, "user-1")
    rolled_back = agent.rollback(session.id, "user-1")
    assert rolled_back.state == CodingSessionState.REJECTED
    assert (root / "main.py").read_text(encoding="utf-8") == "print('old')\n"


def test_analysis_is_project_scoped(coding_context):
    agent, project_id, _, _, _ = coding_context
    session = agent.create(project_id, "user-1", "understand project")
    analyzed = agent.analyze(session.id, "user-1")
    assert analyzed.analysis is not None
    assert "main.py" in analyzed.analysis["files"]


def test_approved_generated_site_files_are_run_and_verified(coding_context):
    agent, project_id, _, database, root = coding_context
    session = agent.create(project_id, "user-1", "Build a responsive portfolio site")
    approve_session(agent, session.id)
    generated_files = {
        "generated/index.html": (
            "<!doctype html><html><body><main><h1>Portfolio</h1>"
            "<section id='projects'>Projects</section>"
            "<section id='contact'>Contact</section></main>"
            "<script src='app.js'></script></body></html>"
        ),
        "generated/styles.css": (
            "body { font-family: sans-serif; } "
            "@media (max-width: 700px) { main { padding: 1rem; } }"
        ),
        "generated/app.js": (
            "document.querySelector('#contact').setAttribute('aria-label', 'Contact');"
        ),
        "generated/tests/verify_portfolio.py": (
            "from pathlib import Path\n"
            "root = Path(__file__).parents[1]\n"
            "html = (root / 'index.html').read_text(encoding='utf-8')\n"
            "css = (root / 'styles.css').read_text(encoding='utf-8')\n"
            "js = (root / 'app.js').read_text(encoding='utf-8')\n"
            "assert 'id=\\'projects\\'' in html\n"
            "assert 'id=\\'contact\\'' in html\n"
            "assert '@media' in css\n"
            "assert 'aria-label' in js\n"
            "print('portfolio site checks passed')\n"
        ),
    }
    for path, content in generated_files.items():
        action = agent.propose_file_change(session.id, "user-1", path, content)
        agent.approve_action(action.id, "user-1")

    verification = agent.propose_verification(
        session.id, "user-1",
        ["python", "generated/tests/verify_portfolio.py"],
    )
    agent.approve_action(verification.id, "user-1")
    completed = agent.execute(session.id, "user-1")

    assert completed.state == CodingSessionState.COMPLETED
    assert all((root / path).is_file() for path in generated_files)
    executed_verification = database.get_terminal_execution(
        agent.actions(session.id, "user-1")[-1].terminal_execution_id, "user-1",
    )
    assert executed_verification is not None
    assert executed_verification.exit_code == 0
    assert "portfolio site checks passed" in executed_verification.stdout
