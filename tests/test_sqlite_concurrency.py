from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from app.infrastructure.sqlite import SQLiteDatabase
from app.projects.models import Project


def test_shared_database_serializes_concurrent_context_reads(tmp_path):
    database = SQLiteDatabase(tmp_path / "concurrent.db")
    database.initialize()
    database.insert_project(Project(
        id="project-1",
        user_id="user-1",
        name="Concurrent test project",
        root_path=str(tmp_path),
        repository_root=str(tmp_path),
        languages=["Python"],
        frameworks=[],
        package_managers=[],
        is_git_repository=False,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    ))

    def read_context(_):
        for _ in range(100):
            context = database.world_context("user-1")
            projects = database.list_projects("user-1")
            assert context["projects"][0]["id"] == "project-1"
            assert projects[0].id == "project-1"

    try:
        with ThreadPoolExecutor(max_workers=12) as executor:
            list(executor.map(read_context, range(12)))
    finally:
        database.close()
