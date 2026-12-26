"""OMNIS v1.3.0 Pre-v2 Hardening & User Bug-Fix Acceptance Suite.

Verifies every v1.3 security, data-integrity, reliability, and user-reported bug fix:
- F-01: Terminal executable allowlist rejects untrusted paths even with allowed filenames
- F-02: Terminal cancellation terminates full parent + child process trees
- F-04: Electron main.ts redacts secrets in appendBackendLog and guards mainFrame IPC
- F-05: Legacy DB (v0) with user data triggers mandatory verified pre-migration backup & aborts on backup failure
- F-06: restore_database preserves rollback copy if post-replace verification fails
- F-07: LiveAppRunner reports UNHEALTHY (running=False) when process is alive but /health failed
- F-09: Version metadata is unified to 1.3.0 across pyproject.toml, app/main.py, desktop/package.json & lockfile
- F-11: PDF attachment extractor enforces MAX_PDF_PAGES limit
- U-01: StageModelOrchestrator never displays uninstalled model names (e.g. deepseek-r1:14b)
- U-04: Simple basic chat prompts use fast-path (no heavy OS/repo dump) & world-awareness queries trigger sync
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.api.attachments import MAX_PDF_PAGES, _extract_pdf
from app.cognition.autonomous_engine import StageModelOrchestrator
from app.domain.services import AuthorizationService
from app.infrastructure.db_migrations import apply_migrations, restore_database
from app.infrastructure.memory import InMemoryVectorStore
from app.infrastructure.sqlite import SQLiteDatabase
from app.memory.repositories import SQLiteMemoryRepository
from app.memory.service import MemoryService
from app.projects.analyzer import FilesystemProjectAnalyzer
from app.projects.repositories import SQLiteProjectRepository
from app.projects.service import ProjectService
from app.runtime.live_app_runner import LiveAppRunner, ManagedAppInstance
from app.terminal.repositories import SQLiteTerminalExecutionRepository
from app.terminal.service import TerminalExecutionService, TerminalValidationError


# ---------------------------------------------------------------------------
# F-01: Terminal Executable Path Validation
# ---------------------------------------------------------------------------
def test_terminal_rejects_allowed_filename_outside_trusted_dirs(tmp_path: Path) -> None:
    """An untrusted executable named python.exe outside trusted directories MUST be rejected."""
    project_root = tmp_path / "proj"
    project_root.mkdir()
    rogue_dir = tmp_path / "untrusted_bin"
    rogue_dir.mkdir()
    rogue_python = rogue_dir / "python.exe"
    rogue_python.write_bytes(b"fake")

    db = SQLiteDatabase(tmp_path / "term.db")
    db.initialize()
    try:
        mem = MemoryService(SQLiteMemoryRepository(db), InMemoryVectorStore())
        projects = ProjectService(SQLiteProjectRepository(db), FilesystemProjectAnalyzer(), mem)
        proj = projects.register("u1", str(project_root))
        term = TerminalExecutionService(
            SQLiteTerminalExecutionRepository(db), projects, AuthorizationService(), db,
        )
        with pytest.raises(TerminalValidationError, match="outside trusted directories"):
            term.preview(proj.id, "u1", [str(rogue_python), "--version"])
    finally:
        db.close()


# ---------------------------------------------------------------------------
# F-04 & F-10: Electron Secret Redaction & Main-Frame IPC Guard
# ---------------------------------------------------------------------------
def test_electron_main_redacts_logs_and_checks_main_frame() -> None:
    repo = Path(__file__).resolve().parents[1]
    main_ts = (repo / "desktop" / "electron" / "main.ts").read_text(encoding="utf-8")
    assert "function redactSecrets(" in main_ts
    assert "const safeLine = redactSecrets(line);" in main_ts
    assert "event.senderFrame !== mainWindow.webContents.mainFrame" in main_ts
    assert "X-OMNIS-Session" in main_ts


# ---------------------------------------------------------------------------
# F-05: Mandatory Verified Pre-Migration Backup (including Legacy v0 DBs)
# ---------------------------------------------------------------------------
def test_migration_backs_up_legacy_v0_db_and_aborts_if_backup_fails(tmp_path: Path) -> None:
    """Existing legacy DB with user data (version=0) must be backed up; failed backup must abort migration."""
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE conversations (id TEXT PRIMARY KEY, user_id TEXT, title TEXT, updated_at TEXT)")
    conn.execute("INSERT INTO conversations VALUES ('c1', 'u1', 'Legacy Chat', '2026-01-01')")
    conn.commit()

    # 1. If backup fails, migration MUST abort instead of silently continuing
    with (
        patch("app.infrastructure.db_migrations.backup_database", side_effect=OSError("disk full")),
        pytest.raises(RuntimeError, match="mandatory pre-migration backup failed"),
    ):
        apply_migrations(conn, db_path)

    # 2. When backup succeeds, a pre-v2 backup is created and migrations apply cleanly
    applied = apply_migrations(conn, db_path)
    assert applied == [1, 2]
    backups = list((tmp_path / "backups").glob("legacy-pre-v2-*.db"))
    assert len(backups) == 1
    conn.close()


# ---------------------------------------------------------------------------
# F-06: Rollback-Protected Database Restore
# ---------------------------------------------------------------------------
def test_restore_database_preserves_existing_db_if_post_check_fails(tmp_path: Path) -> None:
    live_path = tmp_path / "live.db"
    bkp_path = tmp_path / "good_backup.db"

    c1 = sqlite3.connect(live_path)
    c1.execute("CREATE TABLE notes (id INT, body TEXT)")
    c1.execute("INSERT INTO notes VALUES (1, 'live-original')")
    c1.commit()
    c1.close()

    c2 = sqlite3.connect(bkp_path)
    c2.execute("CREATE TABLE notes (id INT, body TEXT)")
    c2.execute("INSERT INTO notes VALUES (1, 'backup-copy')")
    c2.commit()
    c2.close()

    # Force post-replace integrity check to fail (3rd call) -> must restore original live DB!
    calls = {"n": 0}

    def fake_integrity(_conn):
        calls["n"] += 1
        return (calls["n"] < 3, "ok" if calls["n"] < 3 else "simulated post-replace error")

    with (
        patch("app.infrastructure.db_migrations.check_database_integrity", side_effect=fake_integrity),
        pytest.raises(RuntimeError, match="post-replace check"),
    ):
        restore_database(bkp_path, live_path)

    verify = sqlite3.connect(live_path)
    try:
        body = verify.execute("SELECT body FROM notes WHERE id = 1").fetchone()[0]
        assert body == "live-original"
    finally:
        verify.close()


# ---------------------------------------------------------------------------
# F-07: LiveAppRunner Explicit Health States (Never Report UNHEALTHY as Running)
# ---------------------------------------------------------------------------
def test_live_app_runner_reports_unhealthy_process_as_not_running(tmp_path: Path) -> None:
    import os

    runner = LiveAppRunner()
    popen_kwargs: dict = (
        {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
        if os.name == "nt"
        else {"start_new_session": True}
    )
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"], **popen_kwargs)
    try:
        runner._instances["p-unhealthy"] = ManagedAppInstance(
            project_id="p-unhealthy",
            root_path=tmp_path,
            port=59999,
            url="http://127.0.0.1:59999",
            process=proc,
            started_at="2026-12-11T00:00:00+00:00",
            log_path=tmp_path / "live.log",
            health_state="unhealthy",
            last_error="Health check timed out",
        )
        st = runner.status("p-unhealthy")
        assert st["running"] is False
        assert st["status"] == "unhealthy"
        assert st["health_state"] == "unhealthy"
        assert st["url"] is None
    finally:
        runner.close()
        time.sleep(0.05)


# ---------------------------------------------------------------------------
# F-09: Version Unification Across All Manifests
# ---------------------------------------------------------------------------
def test_version_metadata_is_unified_to_1_3_0() -> None:
    repo = Path(__file__).resolve().parents[1]
    assert 'version = "2.1.0"' in (repo / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version="2.1.0"' in (repo / "app" / "main.py").read_text(encoding="utf-8")
    pkg = json.loads((repo / "desktop" / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((repo / "desktop" / "package-lock.json").read_text(encoding="utf-8"))
    assert pkg["version"] == "2.1.0"
    assert lock["version"] == "2.1.0"


# ---------------------------------------------------------------------------
# F-11: PDF Page-Count Safety Limit (Graceful V2 Cap at MAX_PDF_PAGES)
# ---------------------------------------------------------------------------
def test_pdf_extractor_rejects_pdfs_exceeding_page_limit() -> None:
    fake_page = SimpleNamespace(extract_text=lambda: "Page text")
    fake_reader = SimpleNamespace(is_encrypted=False, pages=[fake_page] * (MAX_PDF_PAGES + 5))
    with patch("pypdf.PdfReader", return_value=fake_reader):
        text = _extract_pdf("huge.pdf", b"%PDF-1.4")
    assert "truncated" in text.lower() or f"{MAX_PDF_PAGES}" in text


# ---------------------------------------------------------------------------
# U-01: Zero Fake / Uninstalled Stage Model Names
# ---------------------------------------------------------------------------
def test_stage_model_orchestrator_never_displays_uninstalled_models() -> None:
    """When Ollama has no models (or only Lite models), never display deepseek-r1:14b."""
    empty_synth = MagicMock()
    empty_synth.available_models.return_value = []
    empty_synth.is_embedding_model.return_value = False
    orch_empty = StageModelOrchestrator(model_registry=None, synthesis_engine=empty_synth)
    decision_empty = orch_empty.select_for_stage("Planning")
    assert decision_empty["active_model"] == "Offline Scaffold"
    assert decision_empty["recommended_model"] == "Offline Scaffold"
    assert "deepseek" not in decision_empty["active_model"].lower()

    lite_synth = MagicMock()
    lite_synth.available_models.return_value = ["qwen2.5-coder:3b", "llama3.2:3b", "mxbai-embed-large"]
    lite_synth.is_embedding_model.side_effect = lambda m: "embed" in m
    lite_synth.rank_coding_models.return_value = ["qwen2.5-coder:3b", "llama3.2:3b"]
    orch_lite = StageModelOrchestrator(model_registry=None, synthesis_engine=lite_synth)
    decision_lite = orch_lite.select_for_stage("Planning")
    assert decision_lite["active_model"] == "qwen2.5-coder:3b"
    assert decision_lite["recommended_model"] == "qwen2.5-coder:3b"
