# OMNIS Rollback, Backup & Recovery Guide

This guide explains how OMNIS protects your projects and database during upgrades, crashes, or failed AI edits — and how to recover manually if needed.

---

## 1. Where Your Data Lives
OMNIS stores your data locally and **never** deletes user projects when you uninstall or upgrade:
- **Database:** `%APPDATA%\OMNIS\omnis.db` (dev mode: `data/omnis.db`)
- **Automatic Backups:** `%APPDATA%\OMNIS\backups\`
- **Generated Projects:** `%APPDATA%\OMNIS\projects\` (or your configured `OMNIS_PROJECTS_ROOT`)
- **Desktop Logs:** `%APPDATA%\OMNIS\logs\backend.log` (automatically rotated at 5 MB; credentials redacted)

---

## 2. Automatic Corrupt Database Recovery
On every launch, OMNIS runs SQLite `PRAGMA quick_check`:
- If `omnis.db` is healthy, OMNIS applies any pending versioned `schema_migrations` (taking an automatic pre-upgrade backup first).
- If `omnis.db` is corrupted (e.g., sudden power loss mid-write), OMNIS **quarantines** the damaged file as `omnis.db.corrupt-<timestamp>.bak` (never deleting it) and boots cleanly with a fresh database.
- To restore a previous backup:
  1. Close OMNIS completely (right-click system tray icon → **Quit OMNIS**).
  2. Copy the latest healthy `.db` file from `%APPDATA%\OMNIS\backups\` over `%APPDATA%\OMNIS\omnis.db`.
  3. Delete any stale `omnis.db-wal` / `omnis.db-shm` files if present and relaunch OMNIS.

---

## 3. Transactional Workspace Rollback (Generated Projects)
Before every automated repair attempt, OMNIS snapshots your workspace into `workspace_manifest.json` (recording every file path, SHA-256 hash, and directory):
- If a repair introduces more failures or attempts to touch immutable acceptance tests (`tests/test_domain.py`, `tests/test_app.py`), OMNIS automatically rolls back modified files, restores deleted files, and deletes any newly created files.
- Every generated project is also an independent local folder you can copy, inspect, or run outside OMNIS with `uvicorn backend.server:app`.

---

## 4. Upgrading & Uninstalling Safely
- **Upgrading from v1.0 / v1.1 → v1.2:** Run the new `OMNIS-1.2.0-x64.exe` installer directly. Your database is backed up automatically before schema migrations run, and all existing projects remain untouched.
- **Uninstalling:** The Windows NSIS uninstaller sets `deleteAppDataOnUninstall: false`, so uninstalling OMNIS removes only the program binaries — your `%APPDATA%\OMNIS\` projects and database remain safe unless you delete them manually.
- **Rolling back to an older version:** Uninstall the newer version, restore your pre-upgrade backup from `%APPDATA%\OMNIS\backups\`, and install the previous release binary from GitHub Releases.

---

## 5. Recovering Stuck Ollama / Model Downloads
- If a model download is interrupted (network drop or laptop sleep), reopen OMNIS — pending jobs resume cleanly via Ollama's layer cache.
- If Ollama itself is unresponsive, open **System Setup** (`/setup`) and click **Re-check**, or restart Ollama from the Windows Start Menu.
