# OMNIS Dynamic Backend Port Discovery Architecture

**Version:** OMNIS RC2 (`1.0.0`)  
**Scope:** Eliminating hardcoded `127.0.0.1:8000` assumptions across backend launcher, Electron main/preload, and React renderer.

---

## 1. Problem Statement

Previously, `scripts/start_backend.py` hardcoded port `8000` and `desktop/electron/main.ts` hardcoded `http://127.0.0.1:8000`. On any Windows machine where port `8000` was already occupied by Python, FastAPI, Django, Docker, or another local AI service:

1. `omnis-backend.exe` exited with `WinError 10048` (`EADDRINUSE`).
2. Electron routed API calls to the unrelated service on port `8000`, producing `404` / `"backend unavailable"` errors in the desktop UI.

## 2. Architecture Overview

```text
Electron Main Process (desktop/electron/main.ts)
  ├── 1. Calls findFreeLocalPort() -> net.createServer().listen(0, "127.0.0.1")
  ├── 2. Spawns omnis-backend.exe with env:
  │        OMNIS_BACKEND_PORT=<freePort>
  │        OMNIS_BACKEND_HOST=127.0.0.1
  │        OMNIS_DATABASE_PATH=%APPDATA%\OMNIS\omnis.db
  │        OMNIS_PROJECTS_ROOT=%APPDATA%\OMNIS\projects
  ├── 3. Polls GET /health (status==="ok") AND GET /openapi.json (info.title==="OMNIS")
  │      (up to 30s; retries on a fresh free port up to 3x if exit code 48 / 10048)
  └── 4. Exposes active URL via synchronous IPC: omnis:get-backend-url
             │
             ▼
Electron Preload (desktop/electron/preload.ts)
  └── window.omnisDesktop.getBackendUrl() -> "http://127.0.0.1:<freePort>"
             │
             ▼
React Renderer (desktop/src/api/client.ts)
  └── getApiBaseUrl():
        1. window.omnisDesktop?.getBackendUrl?.()   (packaged & Electron dev)
        2. import.meta.env.VITE_API_URL             (Playwright / browser dev)
        3. "http://127.0.0.1:8000"                  (standalone browser fallback)
```

## 3. Component Contracts

| Component | File | Behavior |
|---|---|---|
| Backend Launcher | `scripts/start_backend.py` | Reads `--port` → `OMNIS_BACKEND_PORT` → `PORT` → `8000`. Validates `1..65535`. Exits with code `48` (`PORT_CONFLICT_EXIT_CODE`) on `WinError 10048` / `EADDRINUSE`. |
| Electron Main | `desktop/electron/main.ts` | Allocates a free localhost port via OS kernel (`port 0`), verifies OMNIS identity via `/health` + `/openapi.json`, routes all `omnis:request` and `omnis:stream` calls to `activeApiBase`, and serves `omnis:get-backend-url` synchronously before window creation. |
| Electron Preload | `desktop/electron/preload.ts` | Exposes `window.omnisDesktop.getBackendUrl()` and `window.omnisDesktop.getStartupDiagnostics()`. |
| Renderer Client | `desktop/src/api/client.ts` | Computes `apiBaseUrl = getApiBaseUrl()` at module load so every REST call, SSE `EventSource`, NDJSON stream, live preview URL, and OAuth callback hint uses the live port automatically. |

## 4. Compatibility Guarantees

- **Playwright E2E (`VITE_API_URL=http://127.0.0.1:8001`):** Unaffected (`window.omnisDesktop` is absent in Chromium browser tests, so `VITE_API_URL` takes precedence).
- **External Backend Override (`OMNIS_API_URL`):** Honored when explicitly set in environment.
- **SSE & NDJSON Streams:** `/events/stream`, `/experience/stream`, `/system/onboarding/scan`, and `/system/onboarding/models/install` all bind to `apiBaseUrl` dynamically.
- **Regression Tests:** `tests/test_dynamic_backend_port.py` (occupied-port conflict detection + live dynamic-port fallback) and `desktop/src/test/onboarding.test.tsx` (`getApiBaseUrl()` Electron bridge discovery).
