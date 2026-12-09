"""OMNIS v1.2 Reliability, Database Recovery, Log Redaction & Restart Persistence Suite."""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
from pathlib import Path

import httpx
import pytest

from app.cognition.fullstack_synthesis import synthesize_fullstack_workspace
from app.infrastructure.db_migrations import LATEST_SCHEMA_VERSION, backup_database
from app.infrastructure.log_redaction import SecretRedactingFilter, redact_secrets
from app.infrastructure.sqlite import SQLiteDatabase
from app.runtime.live_app_runner import LiveAppRunner


# ---------------------------------------------------------------------------
# Phase 7: Database Integrity, Versioned Migrations, Corrupt & Lock Recovery
# ---------------------------------------------------------------------------
def test_sqlite_versioned_migrations_and_backup_restore(tmp_path: Path) -> None:
    """Versioned schema_migrations upgrades cleanly and backup/restore preserves data."""
    db_path = tmp_path / "omnis.db"
    db = SQLiteDatabase(db_path)
    db.initialize()
    try:
        assert db.schema_version() == LATEST_SCHEMA_VERSION
        ok, detail = db.integrity_check()
        assert ok is True, detail

        # Insert real conversation data
        db.create_conversation("conv-1", "u1", "Important Project Chat")
        backup_path = db.create_backup(label="pre-upgrade")
        assert backup_path.is_file()

        # Simulate destructive overwrite/loss after backup
        with db._db() as conn:
            conn.execute("DELETE FROM conversations WHERE id = 'conv-1'")
        assert db.get_conversation("conv-1", "u1") is None

        # Restore from verified backup -> data returns intact
        db.restore_from_backup(backup_path)
        restored = db.get_conversation("conv-1", "u1")
        assert restored is not None
        assert restored["title"] == "Important Project Chat"
        assert db.schema_version() == LATEST_SCHEMA_VERSION
    finally:
        db.close()


def test_corrupt_sqlite_database_is_quarantined_and_recovered(tmp_path: Path) -> None:
    """A corrupted SQLite file must be quarantined (not deleted) and recovered cleanly."""
    db_path = tmp_path / "corrupt_omnis.db"
    db_path.write_bytes(b"THIS IS CORRUPTED GARBAGE BYTES NOT A SQLITE HEADER" * 20)

    db = SQLiteDatabase(db_path)
    db.initialize()
    try:
        assert db.last_recovery_backup is not None
        assert db.last_recovery_backup.is_file()
        assert ".corrupt-" in db.last_recovery_backup.name
        ok, detail = db.integrity_check()
        assert ok is True, detail
        assert db.schema_version() == LATEST_SCHEMA_VERSION
    finally:
        db.close()


def test_restore_refuses_corrupt_backup(tmp_path: Path) -> None:
    """restore_from_backup must refuse to overwrite a healthy DB with a corrupt backup."""
    db_path = tmp_path / "healthy.db"
    db = SQLiteDatabase(db_path)
    db.initialize()
    bad_backup = tmp_path / "bad_backup.db"
    bad_backup.write_bytes(b"CORRUPT BACKUP")
    try:
        with pytest.raises(ValueError, match="corrupt backup"):
            db.restore_from_backup(bad_backup)
    finally:
        db.close()


def test_sqlite_concurrent_writes_survive_wal_busy_timeout(tmp_path: Path) -> None:
    """Concurrent multi-threaded writes under WAL + busy_timeout must succeed without lock errors."""
    db_path = tmp_path / "concurrent.db"
    db = SQLiteDatabase(db_path)
    db.initialize()
    errors: list[Exception] = []

    def writer(worker_idx: int) -> None:
        try:
            for i in range(15):
                db.create_conversation(f"c-{worker_idx}-{i}", "stress-user", f"Chat {worker_idx}-{i}")
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(idx,)) for idx in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    try:
        assert errors == []
        convs = db.list_conversations("stress-user")
        assert len(convs) == 60
        # Verify online backup works while WAL is active
        bkp = backup_database(db_path, label="wal-test")
        check_conn = sqlite3.connect(bkp)
        try:
            count = check_conn.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
            assert count == 60
        finally:
            check_conn.close()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Phase 6: Log Secret Redaction
# ---------------------------------------------------------------------------
def test_log_redaction_scrubs_tokens_and_keys() -> None:
    """SecretRedactingFilter must scrub Bearer tokens, API keys, and OAuth secrets."""
    raw = (
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.secret "
        "OPENAI_API_KEY=sk-proj-abc1234567890xyz "
        "OMNIS_API_TOKEN=supersecret999 "
        "token=ya29.a0AfH6SMB_real_oauth_token_123456"
    )
    scrubbed = redact_secrets(raw)
    assert "eyJhbGciOiJIUzI1NiJ9" not in scrubbed
    assert "sk-proj-abc1234567890xyz" not in scrubbed
    assert "supersecret999" not in scrubbed
    assert "ya29.a0AfH6SMB" not in scrubbed
    assert "[REDACTED" in scrubbed

    filt = SecretRedactingFilter()
    rec = logging.LogRecord("omnis.test", logging.INFO, __file__, 1, "Key %s", ("sk-live-secret12345678",), None)
    assert filt.filter(rec) is True
    assert "sk-live-secret12345678" not in rec.getMessage()


# ---------------------------------------------------------------------------
# Phase 5: Generated Full-Stack App Survives Stop & Restart with Data Intact
# ---------------------------------------------------------------------------
def test_generated_fullstack_app_persists_data_across_stop_and_restart(tmp_path: Path) -> None:
    """A generated full-stack app must retain its SQLite records after being stopped and restarted."""
    ws = tmp_path / "restart-check-app"
    ws.mkdir()
    synthesize_fullstack_workspace(
        ws,
        project_name="MedTrack Clinic",
        objective="Build a hospital patient management platform with appointments and billing",
        model_used="test-local-model",
    )

    runner = LiveAppRunner(allowed_projects_root=tmp_path)
    try:
        st1 = runner.start("proj-restart-1", ws)
        assert st1["running"] is True, st1.get("last_error")
        url1 = st1["url"]

        # Discover first POST-capable entity endpoint from FastAPI /openapi.json
        openapi = httpx.get(f"{url1}/openapi.json", timeout=5.0).json()
        post_paths = [
            p
            for p, ops in (openapi.get("paths") or {}).items()
            if p.startswith("/api/") and "{" not in p and "post" in ops
        ]
        assert len(post_paths) >= 1, f"No POST /api/ routes found: {list((openapi.get('paths') or {}).keys())}"
        endpoint = post_paths[0]

        # Create a real record before stopping
        created = httpx.post(
            f"{url1}{endpoint}",
            json={
                "full_name": "Persistence Verification Record",
                "title": "Persistence Verification Record",
                "name": "Persistence Verification Record",
            },
            timeout=5.0,
        )
        assert created.status_code in (200, 201), created.text

        # Stop and restart on a fresh localhost port
        runner.stop("proj-restart-1")
        assert runner.status("proj-restart-1")["running"] is False

        st2 = runner.start("proj-restart-1", ws)
        assert st2["running"] is True, st2.get("last_error")
        url2 = st2["url"]

        # Verify record survived the restart
        listing = httpx.get(f"{url2}{endpoint}", timeout=5.0)
        assert listing.status_code == 200
        assert "Persistence Verification Record" in listing.text
    finally:
        runner.close()


# ---------------------------------------------------------------------------
# Phase 1 & 3: Desktop Crash Guards & Uninstaller Data-Safety Guard
# ---------------------------------------------------------------------------
def test_desktop_crash_guards_and_uninstaller_preserve_user_data() -> None:
    """Electron must guard uncaught errors and NSIS must never delete AppData user projects."""
    repo = Path(__file__).resolve().parents[1]
    main_ts = (repo / "desktop" / "electron" / "main.ts").read_text(encoding="utf-8")
    assert 'process.on("uncaughtException"' in main_ts
    assert 'process.on("unhandledRejection"' in main_ts

    pkg = json.loads((repo / "desktop" / "package.json").read_text(encoding="utf-8"))
    assert pkg["build"]["nsis"]["deleteAppDataOnUninstall"] is False
