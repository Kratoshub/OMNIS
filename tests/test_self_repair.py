from pathlib import Path

from app.infrastructure.sqlite import SQLiteDatabase
from app.projects.models import Project
from app.repair.models import ErrorCategory
from app.repair.service import SelfRepairEngine


def test_repair_classification_and_ranking(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "repair.db")
    database.initialize()
    project = Project(
        "project-1", "user-1", "Repair", str(tmp_path), str(tmp_path),
        [], [], [], False,
    )
    database.insert_project(project)
    engine = SelfRepairEngine(database, None)
    assert engine.classify("ModuleNotFoundError: No module named requests") == ErrorCategory.DEPENDENCY
    assert engine.classify("SyntaxError: invalid syntax") == ErrorCategory.SYNTAX
    assert engine.classify("ImportError: cannot import name AuthService") == ErrorCategory.IMPORT
    assert engine.classify("invalid configuration value") == ErrorCategory.CONFIGURATION
    assert engine.suggest("SyntaxError: invalid syntax")
    assert engine.suggest("ImportError: cannot import name AuthService")
    assert engine.suggest("invalid configuration value")
    suggestions = engine.suggest("pytest failed: AssertionError", ["pytest", "-q"])
    assert suggestions[0].category == ErrorCategory.TEST
    assert suggestions[0].confidence > 0
    database.close()


def test_repair_history_and_success_rate(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "repair.db")
    database.initialize()
    project = Project(
        "project-1", "user-1", "Repair", str(tmp_path), str(tmp_path),
        [], [], [], False,
    )
    database.insert_project(project)
    engine = SelfRepairEngine(database, None)
    record = engine.record("project-1", "user-1", "mypy failed", "fix annotation", "SUCCESS", 0.9)
    assert engine.history("project-1", "user-1")[0].id == record.id
    assert engine.success_rate("project-1", "user-1") == 1.0
    database.close()
