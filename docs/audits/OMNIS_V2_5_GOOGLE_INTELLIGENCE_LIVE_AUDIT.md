# OMNIS V2.5 — Live Google Intelligence Audit (Strict Read-Only)

- **Audit Date:** December 21, 2026
- **Active Repository:** `C:\OMNIS-v2` (branch `v2`, base commit `40408e4` + uncommitted remediations)
- **Execution Harness:** `scratch/run_live_google_readonly_audit.py` running against a **disposable mirror copy** of `C:\OMNIS-v2\data\omnis.db` (zero mutations to real `omnis.db`).
- **Privacy & Redaction:** All personal email addresses, message subjects, message bodies, document titles, contact names, and OAuth tokens are strictly redacted from this report.

---

## 1. Strict Read-Only Transport Guard Verification

A process-wide `httpx.Client.send` / `httpx.AsyncClient.send` policy interceptor was installed prior to loading OMNIS so **no outbound mutation request could physically leave the process**, regardless of OAuth scopes:

| Transport Guard Metric | Measured Count | Verification Result |
|---|---:|---|
| Outbound Google `GET` requests executed (read-only) | `290` | **ALLOWED (Read-Only)** |
| OAuth access-token refresh (`POST oauth2.googleapis.com/token`) | `1` | **ALLOWED (Auth Refresh Only)** |
| Outbound Google write attempts (`POST/PUT/PATCH/DELETE`) blocked by guard | `2` (synthetic guard tests) | **HARD-BLOCKED (`PermissionError`)** |
| Real emails sent | **`0`** | **VERIFIED** |
| Real Gmail drafts created on Google servers | **`0`** | **VERIFIED** |
| Real Calendar / Tasks / Drive / Docs / Sheets / Contacts records modified | **`0`** | **VERIFIED** |
| Public web search calls during private Google chat prompts | **`0`** (post `E2E-BUG-11` fix; was `2` pre-fix) | **VERIFIED ZERO LEAKAGE** |

### Explicit Write-Rejection Checks
1. **Gmail Send (`send_gmail_message`):** Rejected at transport boundary -> `OMNIS_READONLY_GUARD: Blocked Google write operation POST www.googleapis.com/gmail/v1/users/me/messages/send`.
2. **Google Doc Create (`create_google_doc`):** Rejected at transport boundary -> `OMNIS_READONLY_GUARD: Blocked Google write operation POST docs.googleapis.com/v1/documents`.
3. **Gmail Modify & Calendar Create:** Verified zero outbound write requests executed (`0` real mutations).

---

## 2. Live Service-by-Service Read-Only Audit Results

### Account & Live Sync Status
- **Connected Account:** `[REDACTED sha=da37510e]` (`signed_in: true`, `online: true`)
- **Granted Scopes Count:** `13`
- **Enabled Services:** `gmail`, `calendar`, `tasks`, `drive`, `docs`, `sheets`, `forms`, `contacts`, `maps`
- **Live Full Sync (`sync_all`):** **`PASS` in `5,844.9ms`**, `0` sync errors.
- **Workspace Health Score:** `80 / 100`

### Section A — Gmail (Live Read-Only)
| Check | Status | Measured Evidence |
|---|---|---|
| Authentication & live sync | **PASS** | `25` inbox messages synced cleanly |
| Newest-first message ordering | **PASS** | `newest_first_ordering_verified: true` across all synced timestamps |
| Unread & actionable counts | **PASS** | `13` unread · `13` actionable/high-priority |
| Intent classification distribution | **PASS** | `Notification: 12`, `Update: 10`, `Billing / Receipt: 1`, `Engineering: 1`, `Reply Needed: 1` |
| Local AI Smart Reply (`generate_smart_reply`, live `llama3:8b`) | **PASS** | `4,482.2ms` (`< 9.0s` REM-02 bound), `790 chars`, `generic_boilerplate_detected: false`, `requires_approval: true`, `0` emails sent |
| Mail-to-To-Do non-actionable noise filtering | **PASS** | `0` false-positive proposals on current synced inbox; disposable actionable email test (`WF-08`) generated `1` unapproved proposal & filtered promotional newsletter |

### Section B — Google Calendar (Live Read-Only)
| Check | Status | Measured Evidence |
|---|---|---|
| Live Calendar API v3 `GET /calendars/primary/events` | **PASS** | `HTTP 200 OK` (`0` upcoming events in current 30-day window) |
| Meeting conflict detection & reminder scheduler | **PASS** | `0` conflicts; reminder loop verified non-crashing on empty calendar |

### Section C — Google Tasks + Unified OMNIS Tasks (Live Read-Only)
| Check | Status | Measured Evidence |
|---|---|---|
| Live Google Tasks API `GET /tasks/v1/lists/@default/tasks` | **PASS** | `HTTP 200 OK`; `1` real Google Task retrieved |
| Unified Task List (Google + Local OMNIS) | **PASS** | `5` unified tasks (`1` Google Tasks + `4` OMNIS local tasks) |
| Task mutation safety | **PASS** | `0` real Google Tasks created, edited, or deleted |

### Section D & E — Google Drive, Docs, Sheets, Forms, Contacts, Meet
| Service | Read-Only Verification | Measured Live Count / Notes |
|---|---|---|
| **Google Drive** | **PASS** (`GET /drive/v3/files` paginated) | `162` total indexed documents |
| **Google Docs** | **PASS** (Drive mimeType filter) | `29` Google Docs indexed |
| **Google Sheets** | **PASS** (Drive + Sheets API v4 metadata) | `5` Drive Sheets / `7` sheet metadata items (`2` older non-native files gracefully returned `400` from Sheets API without crashing sync) |
| **Google Forms** | **PASS** (Drive filter) | `39` Google Forms indexed in Drive (`0` live form-response enrichment failures) |
| **PDFs & Slides in Drive** | **PASS** | `53` PDFs · `2` Google Slides · `34` generic Drive files |
| **Google Contacts** | **PASS** (`GET /v1/people/me/connections`) | `25` contacts synced cleanly |
| **Google Meet** | **PARTIAL (Read-Only via Calendar links)** | Extracted from Calendar conference metadata when events exist (`0` active meetings during window) |

---

## 3. Live Read-Only Google Chat Prompt Validation (`LIVE MODEL TEST`)

All 4 prompts executed end-to-end through `POST /experience/requests` with live local Ollama and real mirrored Google Workspace data:

| ID | Prompt | HTTP | Latency (ms) | Status | Public Web Leaks |
|---|---|---:|---:|---|---:|
| `GWS-CHAT-1` | *"How many emails do I have and summarize my latest inbox status?"* | 200 | `11,714.3` | **PASS** (`1,208 chars`) | `0` |
| `GWS-CHAT-2` | *"What meetings do I have today or upcoming this week?"* | 200 | `5,481.7` | **PASS** (`307 chars`) | `0` |
| `GWS-CHAT-3` | *"What tasks do I need to complete?"* | 200 | `12,480.0` (post-fix; was `39.2s` pre-fix) | **PASS** (`1,967 chars`) | **`0`** (fixed `E2E-BUG-11`) |
| `GWS-CHAT-4` | *"Find my most recently modified Google Drive documents."* | 200 | `4,925.6` | **PASS** (`496 chars`) | `0` |

---

## 4. Phase 7 — Real Multi-Source Synthesis Test (Google + Project Brain + Second Brain Memory)

- **Prompt Executed:** Exact 8-sentence Phase 7 executive attention prompt asking OMNIS to analyze connected Google Workspace, active project, Project Brain, and relevant long-term memories to identify top 3 actions, evidence, conflicts, deadlines, verified facts vs. assumptions, and next step without executing unapproved mutations.
- **Initial Run (Pre-Fix):** Retrieved all 3 domains (`google_workspace=188`, `project_brain=10`, `second_brain_memory=117`, `15` selected top evidence items), **but local `llama3:8b` collapsed into an 80-character 1-sentence stub** (`"It seems you have multiple projects and need to determine which one to focus on."`) dropping Google Workspace and Memory completely! Logged & fixed as **`E2E-BUG-10`**.
- **Post-Fix Run (After `E2E-BUG-10` Guardrail in `app/cognition/evidence_engine.py`):**
  - **Status:** `HTTP 200 ANSWERED` (`21,685.1ms`)
  - **Domains Retrieved & Synthesized:** `["google_workspace", "project_brain", "second_brain_memory"]`
  - **Calibrated Confidence:** `0.877` (`15` filtered top evidence items from `315` raw items across all 3 packages)
  - **Reply Length:** `1,911 chars` combining active missions, open tasks, Google Workspace signals, and project priorities (`multi_domain_balanced: true`).
  - **Permanent Regression Added:** `tests/test_rem_01_to_04_regressions.py::test_e2e_bug10_multi_domain_guardrail_prevents_shallow_single_project_collapse`.
