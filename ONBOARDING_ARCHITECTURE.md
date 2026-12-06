# OMNIS RC2 First-Run Onboarding Architecture

**Target Branch:** `release-candidate/omnis-rc1` (RC2)  
**Design Principles:** 100% Local-First · Zero Cloud Dependencies · Real System Telemetry Only (No Fake Progress) · Existing OMNIS Design System · Non-Destructive Additive Integration

---

## 1. Architectural Overview

The OMNIS First-Run Onboarding System introduces a durable, backend-authoritative onboarding lifecycle that detects a fresh installation, scans real host hardware, establishes an explicit `OwnerProfile`, recommends and installs local Ollama models with real streamed byte progress and interruption recovery, initializes OMNIS memory/preferences, and hands off seamlessly into the user's first live conversation in `/chat`.

It builds directly on existing OMNIS primitives without redesigning the application shell or adding external cloud services:

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                    React / Electron Desktop Shell                       │
│  App.tsx ──► OnboardingGate (checks /system/onboarding/status)          │
│                ├── incomplete ──► FirstRunOnboardingOverlay (/welcome)  │
│                │     1. Awakening (real backend /health handshake)      │
│                │     2. Owner Profile & Preferences                     │
│                │     3. Live Hardware Scan (SSE /system/onboarding/scan)│
│                │     4. Model Recommendation / Custom Tier & Install    │
│                │     5. Memory & Workspace Initialization               │
│                │     6. Launch directly into /chat (First Conversation) │
│                └── completed ───► Standard Shell + 19 OS Pages          │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    │ HTTP JSON + NDJSON Streaming
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      FastAPI Backend (app/)                             │
│  app/onboarding/                                                        │
│    ├── models.py        (OwnerProfile, OnboardingState, HardwareReport, │
│    │                     ModelDownloadJob, OnboardingInitResult)        │
│    ├── service.py       (OnboardingService: state machine, scan,        │
│    │                     owner profile, memory/settings init, complete) │
│    └── installer.py     (OllamaModelInstaller: real /api/pull NDJSON    │
│                          streaming, byte progress, pause/cancel/resume) │
│  app/hardware.py        (extended real host telemetry: RAM, GPU/VRAM,   │
│                          CPU name/cores, free disk GB, OS version,      │
│                          Workstation tier + Ollama binary/daemon probe) │
│  app/api/system.py      (/system/onboarding/* endpoints)                │
│  app/infrastructure/sqlite.py                                           │
│    ├── onboarding_state     (durable first-run & step completion)       │
│    ├── owner_profiles       (explicit owner identity & defaults)        │
│    └── model_download_jobs  (durable pull state for crash/net recovery) │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    │ Local Loopback Only (127.0.0.1:11434)
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                     Local Ollama Daemon (/api/*)                        │
│  GET  /api/tags  ── installed weights & sizes                           │
│  POST /api/pull  ── real streaming layer progress + native blob resume  │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 2. First-Launch Detection & Compatibility Contract

### 2.1 Authoritative Detection Rules
First-launch detection is **backend-authoritative** (stored in SQLite `onboarding_state`), never relying solely on `localStorage`:

1. On startup, `App.tsx` calls `GET /system/onboarding/status?user_id=<user_id>`.
2. `OnboardingService.get_status(user_id)` evaluates:
   - Row exists in `onboarding_state` with `completed_at IS NOT NULL` → **`is_first_run = false`**.
   - Row exists with `status = 'in_progress'` (e.g., user closed Electron mid-download) → **`is_first_run = true`, `resumable = true`, `current_step = <persisted_step>`**, plus any active/interrupted `model_download_jobs`.
   - No row exists, **but** the user already has existing conversations, projects, or memories in `data/omnis.db` (upgraded existing install) → auto-marks `onboarding_state` as `migrated_existing` (`is_first_run = false`) so existing users are never blocked on upgrade.
   - No row exists and DB has zero user conversations/projects/memories → **`is_first_run = true`, `current_step = 'awakening'`**.
3. **E2E & Developer Bypass Compatibility:**
   - Existing Playwright suites set `localStorage.setItem("omnis.onboarding_dismissed", "1")` (or `"true"`) and navigate directly to `/`, `/chat`, `/projects`, `/setup`, etc.
   - `OnboardingGate` respects `localStorage.getItem("omnis.onboarding_dismissed")` as a non-blocking bypass when `completed_at` is absent, **and** users can always re-open the full setup flow from `/setup` ("Run First-Run Setup Wizard") without wiping data.

---

## 3. Data Model & SQLite Persistence (`app/infrastructure/sqlite.py`)

Three additive tables are created idempotently inside `SQLiteDatabase.initialize()` (no destructive migrations to existing 65 tables):

### 3.1 `onboarding_state`
```sql
CREATE TABLE IF NOT EXISTS onboarding_state (
    user_id TEXT PRIMARY KEY,
    installation_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_started', -- not_started | in_progress | completed | skipped
    current_step TEXT NOT NULL DEFAULT 'awakening',
    selected_tier TEXT,                         -- lite | standard | plus | workstation | custom
    custom_models_json TEXT,                    -- JSON map of role -> model tag when selected_tier='custom'
    hardware_snapshot_json TEXT,
    first_conversation_id TEXT,
    started_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);
```

### 3.2 `owner_profiles`
```sql
CREATE TABLE IF NOT EXISTS owner_profiles (
    user_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    preferred_title TEXT DEFAULT '',
    primary_role TEXT NOT NULL,              -- engineer | founder | researcher | student | creator | general
    communication_style TEXT NOT NULL,       -- concise | balanced | deep_technical
    primary_focus TEXT DEFAULT '',           -- e.g. "Local AI systems & desktop apps"
    timezone TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
```

### 3.3 `model_download_jobs`
```sql
CREATE TABLE IF NOT EXISTS model_download_jobs (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    model_name TEXT NOT NULL,
    role TEXT NOT NULL,                      -- general | coding | reasoning | embeddings
    status TEXT NOT NULL,                    -- queued | pulling | paused | failed | completed | cancelled
    digest TEXT DEFAULT '',
    total_bytes INTEGER NOT NULL DEFAULT 0,
    completed_bytes INTEGER NOT NULL DEFAULT 0,
    status_detail TEXT DEFAULT '',
    error_message TEXT DEFAULT '',
    attempt_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);
```

---

## 4. Backend Service & API Contracts (`app/api/system.py`)

All endpoints live under `/system/onboarding/*` alongside existing `/system/profile` and `/system/profile/personal`:

| Method & Path | Purpose | Real Data / Behavior |
|---|---|---|
| `GET /system/onboarding/status` | First-run check & recovery state | Returns `is_first_run`, `status`, `current_step`, `owner_profile`, `hardware_snapshot`, `download_jobs`, and `ollama_status`. |
| `POST /system/onboarding/scan` | Real hardware & runtime probe (NDJSON stream) | Streams 5 real probe events (`os_cpu`, `memory`, `gpu`, `storage`, `ollama`) as each OS syscall / subprocess completes, then emits final `recommendation` payload. Zero artificial `sleep()` timers. |
| `PUT /system/onboarding/owner` | Save `OwnerProfile` | Persists `owner_profiles` row, syncs key traits (`owner_name`, `primary_role`, `communication_style`, `primary_focus`) into `personal_profile` & `memories`, and updates `onboarding_state.current_step`. |
| `POST /system/onboarding/models/install` | Start / resume Ollama pull (NDJSON stream) | Streams real `POST http://127.0.0.1:11434/api/pull` events (`model`, `status`, `digest`, `completed_bytes`, `total_bytes`, `speed_bps`, `eta_seconds`) and checkpoints `model_download_jobs` in SQLite. |
| `POST /system/onboarding/models/cancel` | Cancel active pull safely | Aborts the `httpx` stream, marks job `paused` (preserving Ollama's partial blobs on disk for instant resume). |
| `POST /system/onboarding/models/retry` | Recover failed/paused pull | Re-triggers `POST /api/pull` for incomplete jobs; Ollama automatically resumes from existing partial layer blobs. |
| `POST /system/onboarding/initialize` | Finalize memory, settings, & first conversation | Persists chosen `model_tier` + active model overrides, seeds initial grounded owner memories in `MemoryService`, creates the first `Conversation` in `ConversationManager` with a personalized, evidence-grounded welcome prompt, marks `onboarding_state.status = 'completed'`, and returns `{ conversation_id, redirect_url: "/chat" }`. |
| `POST /system/onboarding/skip` | Non-destructive skip | Marks `status = 'skipped'` (recoverable anytime from `/setup`) without erasing existing data. |

---

## 5. Design System & Component Integration

The onboarding UI strictly reuses OMNIS's existing dark obsidian-and-cyan design language from [desktop/src/styles.css](file:///C:/OMINS/desktop/src/styles.css) and [desktop/src/motion.ts](file:///C:/OMINS/desktop/src/motion.ts):

- **Color tokens:** `--bg: #08111f`, `--panel: #0d192a`, `--panel2: #101f33`, `--line: #1d3048`, `--muted: #8292a8`, `--accent: #7c9cff`, `--cyan: #5be3d3`, `--amber: #f1bd72`.
- **Visual motifs:** The existing `.orb` concentric cyan/indigo ring (scaled to a centerpiece Awakening Core), `.panel` glass borders, `.stat-card` telemetry readouts, `.tier-card` recommendation cards, `.primary-button` / `.secondary-button` controls, and `framer-motion` (`AnimatePresence` + `motion.div`) respecting `prefers-reduced-motion`.
- **No app redesign:** Existing 19 pages, sidebar navigation (`Shell.tsx`), and `SetupPage.tsx` remain untouched in layout; `SetupPage.tsx` gains a single secondary action button ("Re-run Onboarding Wizard") and shares the live model-pull progress widget.

---

## 6. Security, Privacy & Local-First Guarantees

- **Zero cloud telemetry or accounts:** `OwnerProfile` and hardware snapshots never leave `data/omnis.db`.
- **Strict loopback Ollama boundary:** `OllamaModelInstaller` only talks to the configured local `settings.ollama_base_url` (`127.0.0.1:11434` by default) and validates model names against a strict allowlist regex (`^[a-z0-9._/-]+(?::[a-z0-9._-]+)?$`) before invoking `/api/pull`.
- **Safe subprocesses:** All hardware probes (`nvidia-smi`, Windows `GlobalMemoryStatusEx`, `shutil.disk_usage`, `platform`) run with `shell=False` and bounded timeouts (≤ 3s).
- **Honest truthfulness:** Every percentage, byte count, GPU name, RAM size, and installed model badge shown in the UI is backed directly by a real OS call or Ollama API payload.
