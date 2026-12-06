# OMNIS Backend Startup Hardening Report

**Version:** OMNIS RC2 (`1.0.0`)  
**Files:** `scripts/start_backend.py`, `desktop/electron/main.ts`, `desktop/electron/preload.ts`, `desktop/src/vite-env.d.ts`

---

## 1. Hardening Measures Implemented

### A. Increased Cold-Start Tolerance
- Raised Electron health polling from `25 × 300ms` (7.5s) to **`100 × 300ms` (30.0s)** to accommodate cold Windows Defender / SmartScreen scans of unsigned PyInstaller binaries on first launch.
- Early-exit detection stops waiting immediately if the child process exits or fails to spawn, rather than hanging for 30s.

### B. Explicit Failure Classification
Electron classifies startup outcomes into structured states in `BackendStartupDiagnostics`:
- `ready` — Managed backend bound a free port and passed both `/health` (`status === "ok"`) and `/openapi.json` (`info.title === "OMNIS"`).
- `external` — Connected to a verified external backend via `OMNIS_API_URL`.
- `port_conflict` — Detected exit code `48` or `10048` / `address already in use`; automatically allocates a fresh port and retries (up to **3 attempts**).
- `crashed` — Child exited unexpectedly or failed health checks within 30s.
- `launch_failed` — Executable missing (e.g., antivirus quarantine) or `spawn()` error.

### C. Persistent Structured Logging
- All launcher lifecycle events, chosen port, PID, health check timing, and child `stdout` / `stderr` are written to:
  ```text
  %APPDATA%\OMNIS\logs\backend.log
  ```
- Automatic log rotation at `5 MB` prevents unbounded disk growth.
- Last 40 log lines are retained in memory for instant support diagnostics.

### D. Support Diagnostics Exposure
- Exposed IPC channel `omnis:get-startup-diagnostics` via `window.omnisDesktop.getStartupDiagnostics()` returning `{ status, backendUrl, port, pid, logPath, attempts, startupMs, exitCode, lastError, recentLogLines }`.
- When backend requests fail in Electron, error messages now include both the exact active `backendUrl`, the recorded `lastError`, and the exact `backend.log` path for immediate troubleshooting.
- Writable user data paths (`%APPDATA%\OMNIS\omnis.db` and `%APPDATA%\OMNIS\projects\`) are automatically created and passed to `omnis-backend.exe`.
