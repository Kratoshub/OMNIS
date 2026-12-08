# Packaged Backend Validation

**Validation date:** 2026-12-05
**Target:** Windows unpacked desktop package
**Scope:** Standalone packaged backend startup, isolated SQLite initialization, health endpoint ownership, and port-conflict protection

## Result

**Standalone packaged backend: PASS**

The bundled backend executable was started directly, outside Electron. It bound to `127.0.0.1:8000`, initialized an isolated SQLite database, and returned HTTP 200 from `/health`. The listening process image was verified as the bundled executable itself.

This does **not** certify Electron startup or a clean-machine installation; see Limitations.

## Packaged Artifact

| Item | Evidence |
|---|---|
| Desktop executable | `desktop\release\win-unpacked\OMNIS.exe` |
| Backend executable | `desktop\release\win-unpacked\resources\backend\omnis-backend.exe` |
| Backend size | 9,718,810 bytes |
| Backend SHA-256 | `AB477A08A7A292F652BB19EE3F144784E6DDA5A90A05F330E6ABADB7DEDCBB7F` |

## Port Conflict Protection

Before validation, port 8000 was occupied by PID 5136:

```text
C:\Python314\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

With user approval, that specific process was stopped. The listener was confirmed gone before starting the packaged backend. The response from the pre-existing process was not used as validation evidence.

Updated `desktop\scripts\smoke-packaged-app.ps1` to:

- Fail before launch if port 8000 already has a listener, reporting its owning process.
- Pin the smoke process to `http://127.0.0.1:8000` and poll health at 50 ms intervals to avoid missing the short smoke-mode lifetime.
- Verify the isolated database and successful smoke exit.

The conflict guard was exercised with a temporary local listener and correctly refused to proceed. Exact process-image ownership was verified in the standalone and held-open Electron runs. Port 8000 was free after the checks.

## Standalone Backend Evidence

The packaged executable was launched directly with isolated `OMNIS_DATABASE_PATH`, `OMNIS_PROJECTS_ROOT`, and `OMNIS_TOOL_ALLOWED_ROOTS` values.

| Check | Result |
|---|---|
| Packaged executable launched | PASS |
| Listener PID | `7456` |
| Listener executable path | `C:\OMINS\desktop\release\win-unpacked\resources\backend\omnis-backend.exe` |
| `GET http://127.0.0.1:8000/health` | HTTP 200 |
| Isolated database | `C:\Users\OMEN\AppData\Local\Temp\omnis-backend-validation-7b84816c129f45d2b8103bed632e3cc9\data\omnis.db` |
| Database size | 761,856 bytes |
| SQLite initialization | PASS |

SQLite inspection confirmed `schema_migrations`, `conversations`, `memories`, and `tasks` tables, along with the rest of the initialized application schema. The test process was stopped after validation, environment variables were restored, and port 8000 was confirmed free.

## Limitations

- The initial Electron-driven smoke failure was later traced to a test-observation race: smoke mode closes the backend shortly after renderer load, while the old harness polled every 500 ms and checked ownership before probing health. A high-frequency probe observed HTTP 200, and the corrected harness passed. See [ELECTRON_STARTUP_ROOT_CAUSE.md](./ELECTRON_STARTUP_ROOT_CAUSE.md) and [STARTUP_CERTIFICATION.md](./STARTUP_CERTIFICATION.md).
- No clean Windows VM, installer, portable package, or upgrade path was tested.

## Certification Summary

| Requirement | Status |
|---|---|
| Block port 8000 conflicts / prevent false health attribution | PASS |
| Verify bundled backend executable starts independently | PASS |
| Verify bundled database initializes | PASS |
| Verify health endpoint belongs to packaged backend | PASS |
| Verify Electron-to-backend packaged startup | PASS (unpacked package on this workstation; clean-machine install not tested) |
| Verify clean-machine installation | NOT TESTED |
