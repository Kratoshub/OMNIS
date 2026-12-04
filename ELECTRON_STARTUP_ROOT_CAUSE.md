# Electron Startup Root Cause

**Date:** 2026-12-05
**Finding:** The reported failure was a smoke-test observation race, not a packaged-backend startup failure.

## Root Cause

The Electron smoke mode intentionally shuts down immediately after the renderer finishes loading:

1. `app.whenReady()` awaits `ensureLocalBackendRunning()`.
2. The main process starts the packaged sidecar and waits for `/health`.
3. Only after readiness succeeds does it create the browser window.
4. With `--smoke-test`, the `did-finish-load` handler calls `app.quit()`.
5. `before-quit` calls `stopManagedBackend()`, which terminates the sidecar.

The prior smoke harness polled every 500 ms and queried listener ownership before probing HTTP. That observation sequence could run after the smoke window had closed the backend. In one rerun, reducing the delay still returned HTTP 200, but the subsequent listener lookup found that the short-lived listener had already closed. The harness consequently reported no healthy backend even though Electron had successfully passed its own startup health gate.

## Evidence

| Evidence | Result |
|---|---|
| High-frequency HTTP probe against packaged Electron in `--smoke-test` mode | HTTP 200 observed 1,343 ms after launch |
| Same Electron process | Exited with code 0 at 1,733 ms, about 390 ms after the observed health response |
| Isolated user-data directory | SQLite database created |
| Held-open Electron run (`--smoke-test-backend`, without auto-exit) | HTTP 200; listener PID 8676 resolved to the packaged `omnis-backend.exe`; renderer PID 36516 existed |
| Updated smoke harness | Passed with HTTP 200, database/schema checks, and port 8000 free after shutdown |

The packaged main-process code confirms that `createWindow()` follows backend readiness and that smoke mode quits on `did-finish-load`. A zero exit in that smoke run is therefore consistent with the expected renderer-load path. The held-open run independently demonstrated the backend image and renderer while both remained observable.

## What Was and Was Not at Fault

- **Root cause:** the test observer assumed the backend would remain available long enough for a slow, serial health-then-owner check. Smoke mode intentionally makes that lifetime brief.
- **Not a backend readiness defect:** the backend returned HTTP 200 in both the held-open Electron run and the high-frequency smoke probe.
- **Not port reuse:** the test preflight rejected an already occupied port; the verified run began with port 8000 free.
- **No IPC failure found:** Electron's startup health gate is a direct main-process HTTP request before the window is created. IPC is downstream of that gate.
- **No backend supervision defect found:** the backend is deliberately stopped by `before-quit` after smoke mode finishes loading.

## Corrective Action

Updated `desktop/scripts/smoke-packaged-app.ps1` to:

- Fail fast when port 8000 is already occupied.
- Set `OMNIS_API_URL` to the endpoint the harness probes and clear the auto-backend-disable override for the test process.
- Poll health at 50 ms intervals before checking the isolated database and successful smoke exit.
- Restore the inherited environment and clean up the Electron/backend processes.

Process-image ownership was verified separately while Electron was held open, when the listener could be inspected reliably. The smoke harness does not perform a delayed process-owner query after its short-lived smoke window has closed.

## Conclusion

The packaged Electron → backend → health → renderer startup path works in the tested unpacked package. The original failure was a false negative caused by the smoke harness observing a backend that smoke mode intentionally shuts down. See [STARTUP_CERTIFICATION.md](./STARTUP_CERTIFICATION.md) for the scope and certification boundary.
