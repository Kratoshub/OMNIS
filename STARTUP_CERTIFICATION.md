# OMNIS Startup Certification

**Certification date:** 2026-12-05
**Startup-path decision:** **PASS**
**Target:** Windows unpacked desktop package on the current workstation

## Certified Startup Path

| Stage | Result | Evidence |
|---|---|---|
| Electron launch | PASS | Packaged `OMNIS.exe` launched with an isolated user-data root |
| Backend start | PASS | Packaged `omnis-backend.exe` started; in a held-open run, listener PID 8676 resolved to the expected executable path |
| Database initialization | PASS | Isolated `data\omnis.db` was created; SQLite inspection confirmed `schema_migrations`, `conversations`, `memories`, and `tasks` tables |
| Health readiness | PASS | `GET http://127.0.0.1:8000/health` returned HTTP 200; a high-frequency smoke probe observed it 1,343 ms after launch |
| UI startup | PASS | Electron creates the window only after backend readiness; smoke mode exited 0 through its `did-finish-load` path. A held-open run also observed renderer PID 36516 |
| Shutdown and cleanup | PASS | Smoke test exited successfully; the backend listener and test process were absent afterward |
| Port-conflict protection | PASS | Smoke harness rejects an occupied port before launching Electron |

The backend artifact tested was:

```text
C:\OMINS\desktop\release\win-unpacked\resources\backend\omnis-backend.exe
SHA-256: AB477A08A7A292F652BB19EE3F144784E6DDA5A90A05F330E6ABADB7DEDCBB7F
```

The complete isolated Electron smoke run passed with HTTP 200 and a validated SQLite schema. The test data was stored under a unique temporary directory and the listener was gone after the run.

## Smoke-Test Finding

The previous smoke check missed readiness because the app's `--smoke-test` mode exits immediately after renderer load and stops its backend during `before-quit`. A 500 ms polling interval combined with a process-owner lookup could miss that brief window. The harness now probes health every 50 ms, fixes the test API URL explicitly, preflights port 8000, and validates the isolated database and smoke exit.

Detailed evidence and reasoning are in [ELECTRON_STARTUP_ROOT_CAUSE.md](./ELECTRON_STARTUP_ROOT_CAUSE.md).

## Certification Boundary

This certifies startup for the **unpacked package on this Windows workstation**. It does not certify:

- A clean-machine VM installation.
- NSIS installer or portable package behavior.
- Upgrade/uninstall data preservation.
- A complete user chat/API workflow beyond startup health and renderer loading.

**Conclusion:** The Electron-to-backend startup path is **PASS** for the tested unpacked package. This result is not a full release GO decision.
