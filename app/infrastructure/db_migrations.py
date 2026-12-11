"""OMNIS v1.2 SQLite Integrity, Versioned Schema Migrations & Backup/Restore Engine.

Provides:
- Online atomic backups via SQLite's native backup API
- Safe restore with pre-restore integrity verification
- Corrupt database detection (`PRAGMA quick_check`) and non-destructive quarantine
- WAL mode + busy_timeout lock resilience + foreign key enforcement
- Versioned `schema_migrations` tracking with automatic pre-upgrade backups
"""
from __future__ import annotations

import logging
import shutil
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

logger = logging.getLogger("omnis.database")

LATEST_SCHEMA_VERSION = 2


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    apply: Callable[[sqlite3.Connection], None]


def _migration_v1_baseline(conn: sqlite3.Connection) -> None:
    """Record baseline v1.0/v1.1 schema marker cleanly."""
    conn.execute("PRAGMA foreign_keys = ON")


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    return {
        str(row[1])
        for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    }


def _migration_v2_reliability_indexes(conn: sqlite3.Connection) -> None:
    """Add idempotent performance & deduplication indexes on core tables when columns exist."""
    existing_tables = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    if "conversations" in existing_tables and {"user_id", "updated_at"} <= _table_columns(conn, "conversations"):
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_conversations_user_updated "
            "ON conversations(user_id, updated_at DESC)"
        )
    if "memories" in existing_tables and {"user_id", "project_id", "memory_timestamp"} <= _table_columns(conn, "memories"):
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_memories_user_project "
            "ON memories(user_id, project_id, memory_timestamp DESC)"
        )
    if "projects" in existing_tables and {"user_id", "updated_at"} <= _table_columns(conn, "projects"):
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_projects_user_updated "
            "ON projects(user_id, updated_at DESC)"
        )


MIGRATIONS: tuple[Migration, ...] = (
    Migration(version=1, name="baseline_schema_v1", apply=_migration_v1_baseline),
    Migration(version=2, name="reliability_indexes_v1_2", apply=_migration_v2_reliability_indexes),
)


def configure_sqlite_connection(conn: sqlite3.Connection, db_path: Path | str) -> None:
    """Apply production SQLite pragmas: foreign keys, busy timeout, and WAL mode."""
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    if str(db_path) != ":memory:":
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
        except sqlite3.DatabaseError:
            # Some virtual/read-only filesystems disallow WAL; keep default safely.
            pass


def check_database_integrity(conn: sqlite3.Connection) -> tuple[bool, str]:
    """Run SQLite PRAGMA quick_check and return (is_ok, detail)."""
    try:
        rows = conn.execute("PRAGMA quick_check").fetchall()
        messages = [str(row[0]) for row in rows if row]
        ok = len(messages) == 1 and messages[0].lower() == "ok"
        return ok, "; ".join(messages) or "empty quick_check"
    except sqlite3.DatabaseError as exc:
        return False, str(exc)


def quarantine_corrupt_database(db_path: Path) -> Path:
    """Move a corrupt SQLite file aside non-destructively so OMNIS can recover cleanly."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    quarantine_path = db_path.with_name(f"{db_path.name}.corrupt-{stamp}.bak")
    if db_path.exists():
        shutil.move(str(db_path), str(quarantine_path))
    for sidecar_suffix in ("-wal", "-shm"):
        sidecar = Path(f"{db_path}{sidecar_suffix}")
        if sidecar.exists():
            try:
                sidecar.unlink()
            except OSError:
                pass
    logger.warning("Quarantined corrupt SQLite database %s -> %s", db_path, quarantine_path)
    return quarantine_path


def backup_database(
    source_path: Path,
    backup_dir: Path | None = None,
    *,
    label: str = "auto",
) -> Path:
    """Create and integrity-verify an online backup of a SQLite database."""
    if not source_path.is_file():
        raise FileNotFoundError(f"Database file not found: {source_path}")
    target_dir = backup_dir or (source_path.parent / "backups")
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
    dest = target_dir / f"{source_path.stem}-{label}-{stamp}.db"
    src_conn = sqlite3.connect(source_path, timeout=15.0)
    dst_conn = sqlite3.connect(dest, timeout=15.0)
    try:
        src_conn.backup(dst_conn)
        ok, detail = check_database_integrity(dst_conn)
        if not ok:
            raise RuntimeError(f"Created backup failed integrity check: {detail}")
    except Exception:
        dst_conn.close()
        src_conn.close()
        if dest.exists():
            try:
                dest.unlink()
            except OSError:
                pass
        raise
    else:
        dst_conn.close()
        src_conn.close()
    return dest


def restore_database(backup_path: Path, target_path: Path) -> None:
    """Verify backup integrity and perform a rollback-protected replacement of target_path."""
    if not backup_path.is_file():
        raise FileNotFoundError(f"Backup file not found: {backup_path}")
    check_conn = sqlite3.connect(backup_path, timeout=10.0)
    try:
        ok, detail = check_database_integrity(check_conn)
        if not ok:
            raise ValueError(f"Refusing to restore corrupt backup {backup_path}: {detail}")
    finally:
        check_conn.close()

    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_restore = target_path.with_suffix(".restoring")
    prev_copy = target_path.with_suffix(".pre-restore.bak")
    shutil.copy2(backup_path, tmp_restore)

    # Verify temporary copy before touching the live database
    tmp_conn = sqlite3.connect(tmp_restore, timeout=10.0)
    try:
        ok, detail = check_database_integrity(tmp_conn)
        if not ok:
            raise ValueError(f"Staged restore copy failed integrity check: {detail}")
    finally:
        tmp_conn.close()

    had_existing = target_path.is_file()
    if had_existing:
        shutil.copy2(target_path, prev_copy)

    try:
        for sidecar_suffix in ("-wal", "-shm"):
            sidecar = Path(f"{target_path}{sidecar_suffix}")
            if sidecar.exists():
                sidecar.unlink()
        shutil.move(str(tmp_restore), str(target_path))

        # Post-replace integrity verification
        post_conn = sqlite3.connect(target_path, timeout=10.0)
        try:
            ok, detail = check_database_integrity(post_conn)
            if not ok:
                raise RuntimeError(f"Restored database failed post-replace check: {detail}")
        finally:
            post_conn.close()
    except Exception:
        # Roll back previous database copy if replacement or verification failed
        if had_existing and prev_copy.is_file():
            shutil.move(str(prev_copy), str(target_path))
        if tmp_restore.exists():
            try:
                tmp_restore.unlink()
            except OSError:
                pass
        raise
    else:
        if prev_copy.exists():
            try:
                prev_copy.unlink()
            except OSError:
                pass


def _database_has_existing_user_data(conn: sqlite3.Connection) -> bool:
    """Detect whether an existing (including legacy v0) database contains user rows."""
    existing_tables = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    for table in ("conversations", "projects", "memories", "missions", "tasks", "autonomous_workflows"):
        if table in existing_tables:
            row = conn.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
            if row is not None:
                return True
    return False


def ensure_migrations_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        )
        """
    )


def get_schema_version(conn: sqlite3.Connection) -> int:
    ensure_migrations_table(conn)
    row = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()
    return int(row[0]) if row else 0


def apply_migrations(conn: sqlite3.Connection, db_path: Path | str) -> list[int]:
    """Apply all pending versioned migrations transactionally with mandatory verified backup."""
    ensure_migrations_table(conn)
    current_version = get_schema_version(conn)
    pending = [m for m in MIGRATIONS if m.version > current_version]
    if not pending:
        return []

    # Finding 05: Mandatory verified pre-migration backup for any existing DB with data (including legacy v0)
    path_obj = Path(db_path) if str(db_path) != ":memory:" else None
    needs_backup = (
        path_obj is not None
        and path_obj.is_file()
        and path_obj.stat().st_size > 0
        and (current_version > 0 or _database_has_existing_user_data(conn))
    )
    if needs_backup and path_obj is not None:
        try:
            backup_database(path_obj, label=f"pre-v{pending[-1].version}")
        except Exception as exc:
            raise RuntimeError(
                f"Aborting database migration: mandatory pre-migration backup failed: {exc}"
            ) from exc

    applied: list[int] = []
    now_iso = datetime.now(UTC).isoformat(timespec="seconds")
    for migration in pending:
        with conn:
            migration.apply(conn)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                (migration.version, migration.name, now_iso),
            )
        applied.append(migration.version)
    return applied
