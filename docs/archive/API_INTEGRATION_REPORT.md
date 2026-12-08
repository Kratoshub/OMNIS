# OMNIS Frontend ↔ Backend API Integration Report (Phase 4)

**File:** `app/cognition/fullstack_synthesis.py`

- Generates `frontend/api.js` exposing `window.AppApi` (`health`, `list`, `create`, `update`, `remove`, `stats`) backed by real `fetch("/api/...")` calls against the generated FastAPI server.
- All multi-page views (`dashboard.html`, `transactions.html`, `reports.html`, etc.) load live SQLite data from `/api/{resource}` and `/api/stats`, submit creates/deletes to FastAPI, and share a single-origin server (zero CORS/CSP issues, zero fake mock-only datasets).
