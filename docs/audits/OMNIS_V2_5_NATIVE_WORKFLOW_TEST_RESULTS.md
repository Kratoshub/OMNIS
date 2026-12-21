# OMNIS V2.5 — Sample Workflows & Multi-Format Attachment E2E Results

- **Audit Date:** December 21, 2026
- **Execution Script:** `scratch/run_phase8_workflows_and_attachments.py` (strictly isolated disposable SQLite DB & temp projects root; zero real user data or real Google records mutated)
- **Overall Result:** **`12 / 12` Sample Workflows PASSED (`100.0%`)** · **`10 / 10` Attachment Formats & Edge Cases PASSED (`100.0%`)**

---

## 1. Phase 8 — Sample Workflow Validation (`12 / 12 PASSED`)

| Workflow ID | Scenario | Verification Tier | Status | Verified Output & Evidence |
|---|---|---|---|---|
| **WF-01** | Disposable Portfolio Application registration & mission plan | `ACTUAL BACKEND INTEGRATION` | **PASS** | `POST /projects -> 201`, `POST /missions -> 201` (isolated disposable repo) |
| **WF-02** | Disposable Task Dashboard registration & mission plan | `ACTUAL BACKEND INTEGRATION` | **PASS** | `POST /projects -> 201`, `POST /missions -> 201` (isolated disposable repo) |
| **WF-03** | Disposable Data Visualization App registration & mission plan | `ACTUAL BACKEND INTEGRATION` | **PASS** | `POST /projects -> 201`, `POST /missions -> 201` (isolated disposable repo) |
| **WF-04** | Synthetic 100-row Sales CSV analysis | `ACTUAL BACKEND INTEGRATION` | **PASS** | `100` rows profiled; verified read-only SQL `SUM(Revenue) = 126,250`, `AVG = 1,262.5` |
| **WF-05** | Sample PDF upload -> extract -> live LLM Q&A | `LIVE MODEL TEST` | **PASS** | `POST /experience/requests` (`qwen2.5-coder:7b`, `1,490.8ms`) extracted exact `Invoice Number: #WF-7701`, `Total Amount: $18,450.00`, `Due Date: 2027-02-28` |
| **WF-06** | Live Read-Only Google Workspace attention summary | `LIVE READ-ONLY GOOGLE` | **PASS** | Verified in Harness A (`25` synced emails, `162` Drive docs, `5` unified tasks, `0` real writes, `0` public search leaks) |
| **WF-07** | Local email reply draft WITHOUT sending | `ACTUAL BACKEND INTEGRATION` | **PASS** | Generated `Re: Sprint Demo Sign-Off` draft locally (`requires_approval=True`, `0` emails sent) |
| **WF-08** | Actionable email detection -> unapproved To-Do proposal | `ACTUAL BACKEND INTEGRATION` | **PASS** | Extracted `1` unapproved proposal for Friday assignment deadline while filtering promotional newsletter noise |
| **WF-09** | Model/mode switch mid-conversation preserving context | `ACTUAL BACKEND INTEGRATION` | **PASS** | `ContextWindowManager` preserved `Project Apollo` & `PostgreSQL` across mode transition |
| **WF-10** | Pause & Resume disposable application workflow | `ACTUAL BACKEND INTEGRATION` | **PASS** | `POST /system/workflows/{id}/pause -> 200`, `POST /system/workflows/{id}/resume -> 200` |
| **WF-11** | Post-completion upgrade on disposable completed workflow | `ACTUAL BACKEND INTEGRATION` | **PASS** | Initial run exposed **`E2E-BUG-12`** (`HTTP 500 AttributeError`); post-fix returned `HTTP 200 {"status": "UPGRADED"}` and updated project files cleanly |
| **WF-12** | Export Branded 200-DPI Data Analysis PDF report | `ACTUAL BACKEND INTEGRATION` | **PASS** | Generated valid multi-page branded `%PDF` (`371,691 bytes`) with timestamps & KPI charts |

*Scope note on WF-01..WF-03:* Per bounded execution discipline, WF-01..WF-03 verified disposable project workspace creation, registration, and mission planning without running 3 separate 15-minute live autonomous multi-stage codegen loops back-to-back; full workflow pause/resume (`WF-10`) and post-completion iterative code upgrade (`WF-11`) were exercised directly on `autonomous_engine`.

---

## 2. Phase 9 — Multi-Format Attachment & PDF Intelligence Validation (`10 / 10 PASSED`)

| # | Attachment Format / Edge Case | Status | Verified Result |
|---:|---|---|---|
| 1 | Normal text PDF (`normal.pdf`) | **PASS** | Extracted exact `Invoice #WF-7701 Total: $18,450.00 Due: 2027-02-28` |
| 2 | Multi-page PDF (15 pages) | **PASS** | Preserved page-12 `CRITICAL DEADLINE: 2027-03-15` (`366 chars`) |
| 3 | Large PDF (50 pages) | **PASS** | Clean bounded extraction preserving records (`1,540 chars`) |
| 4 | Scanned / image-only empty PDF | **PASS** | Returned honest `[PDF Attached: scanned.pdf (1 page(s)) — no selectable text layer was found]` (zero fabricated OCR) |
| 5 | Owner-locked PDF | **PASS** | Auto-decrypted cleanly (`Owner Locked Spec: Budget $42,000`) |
| 6 | Password-protected PDF | **PASS** | Clean `ValueError` (`File has not been decrypted`) — no crash |
| 7 | Corrupted / malformed PDF | **PASS** | Clean `ValueError` (`Stream has ended unexpectedly`) — no crash |
| 8 | Multi-attachment bundle (`CSV` + `JSON` + `.py`) | **PASS** | `extract_attachments()` parsed all 3 files cleanly (`233 bytes`) |
| 9 | Excel (`.xlsx`) via pure-stdlib XML parser (`xlsx_native`) | **PASS** | Profiled `2` rows without `openpyxl` and computed exact SQL `SUM(Revenue) = 10,000` |
| 10 | Unsupported binary file (`payload.bin`) | **PASS** | Cleanly rejected (`payload.bin: unsupported attachment type`, zero `500` crash) |
