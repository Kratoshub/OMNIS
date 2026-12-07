# OMNIS Managed Live App Runner Report (Phase 5)

**Files:** `app/runtime/live_app_runner.py`, `scripts/start_backend.py`, `app/api/system.py`

- **Dynamic Port Allocation:** `find_free_localhost_port()` assigns a free `127.0.0.1:<port>` for each generated app.
- **Frozen-EXE Compatible:** Added `--run-app <workspace> --port <port>` to `scripts/start_backend.py` so packaged `OMNIS.exe` users can run generated FastAPI servers with **zero system Python installed**.
- **Lifecycle APIs:**
  - `POST /system/projects/{project_id}/run` (supports `restart: true`)
  - `POST /system/projects/{project_id}/stop`
  - `GET /system/projects/{project_id}/runner-status`
- **Cross-Page SSE Sync:** Publishes `project.app_runner.updated` on `EventBus` and enriches both `GET /system/workflows` and `GET /projects` with live runner status; stopping or deleting a project immediately clears stale URLs across all pages.
