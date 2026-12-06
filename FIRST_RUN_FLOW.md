# OMNIS RC2 First-Run User Flow (`FIRST_RUN_FLOW.md`)

**Objective:** Deliver a futuristic, AI-OS-grade first launch that takes a user from double-clicking `OMNIS.exe` to their first personalized, model-backed conversation in under 90 seconds (excluding optional model download time), with **zero fake progress bars** and **100% real system telemetry**.

---

## End-to-End Flow Diagram

```text
  [App Launch]
       │
       ▼
  GET /system/onboarding/status
       │
       ├── completed / existing DB / dismissed ──► Standard OMNIS Shell (/)
       │
       ▼ (first launch OR resumable in_progress)
  ┌─────────────────────────────────────────────────────────────────────┐
  │ STEP 1 · AWAKENING (Real Backend & Local Runtime Handshake)         │
  │   • Animated OMNIS Core Orb + subtle radial field                   │
  │   • Live checklist driven by real /health + /openapi.json calls     │
  │   • Generates / displays durable local Installation ID              │
  └──────────────────────────────┬──────────────────────────────────────┘
                                 ▼
  ┌─────────────────────────────────────────────────────────────────────┐
  │ STEP 2 · OWNER PROFILE (Local Identity & Operating Style)           │
  │   • Display Name (required), Primary Role, Communication Style,     │
  │     Primary Focus / Goal (optional)                                 │
  │   • Persisted locally via PUT /system/onboarding/owner              │
  └──────────────────────────────┬──────────────────────────────────────┘
                                 ▼
  ┌─────────────────────────────────────────────────────────────────────┐
  │ STEP 3 · LIVE HARDWARE SCAN (Real OS Telemetry Stream)              │
  │   • Streams 5 real probes via POST /system/onboarding/scan          │
  │     [1] OS & CPU   [2] System RAM   [3] GPU & VRAM                  │
  │     [4] Free Disk  [5] Ollama Daemon & Installed Weights            │
  │   • Renders real Hardware Capability Card + Recommended Tier        │
  └──────────────────────────────┬──────────────────────────────────────┘
                                 ▼
  ┌─────────────────────────────────────────────────────────────────────┐
  │ STEP 4 · AI MODEL SETUP & AUTO-INSTALL (Presets + Custom Tier)      │
  │   • Shows Recommended Tier + Lite/Standard/Plus/Workstation/Custom  │
  │   • Custom Tier lets power users specify exact Ollama model tags    │
  │   • Per-model status: Installed ✓ | Missing (exact size)            │
  │   • Real streamed byte progress, MB/s, ETA, Pause/Resume recovery   │
  └──────────────────────────────┬──────────────────────────────────────┘
                                 ▼
  ┌─────────────────────────────────────────────────────────────────────┐
  │ STEP 5 · MEMORY & WORKSPACE INITIALIZATION                          │
  │   • Real POST /system/onboarding/initialize steps:                  │
  │     1. Lock selected model tier & role bindings                     │
  │     2. Seed grounded Owner Profile memories in SQLite               │
  │     3. Create initial personalized Conversation                     │
  │   • Immediately navigates to /chat with active first conversation   │
  └─────────────────────────────────────────────────────────────────────┘
```

---

## Step-by-Step UX Specification

### Step 1: OMNIS Awakening
- **Visual:** Full-viewport dark obsidian canvas (`--bg: #08111f` with subtle radial glow), centered OMNIS `.orb` scaled to `124px` with slow concentric cyan/indigo pulse (disabled automatically when `prefers-reduced-motion: reduce`), crisp wordmark `O · M · N · I · S`, and subtitle *"Personal Intelligence Operating System · Local-First Runtime"*.
- **Real Telemetry (No Fake Progress):**
  - Displays 2 real live checks:
    1. `Local Core Engine` — polls `GET /health` and `GET /openapi.json` (`v1.0.0`).
    2. `SQLite Memory Store` — confirmed ready by `/system/onboarding/status`.
- **Actions:** Primary CTA **"Initialize System →"** (enabled immediately once `/health` returns `ok`), plus subtle **"Skip setup"** link in top-right corner.

### Step 2: Animated Live Hardware Scan
- **Visual:** 5-row telemetry console card (`.panel`) with subtle cyan scan-line accent. Each row starts in `SCANNING` state and snaps to `VERIFIED` the exact millisecond its real NDJSON probe event arrives from `POST /system/onboarding/scan`:
  1. **Operating System & Processor:** e.g. `Windows 11 (x64) · 16 logical cores · Intel Core i7 / AMD Ryzen`
  2. **System Memory (RAM):** e.g. `16.0 GB total (9.4 GB available)`
  3. **Graphics & Accelerator (GPU):** e.g. `NVIDIA GeForce RTX 4060 · 8.0 GB VRAM` *(or `Integrated / No NVIDIA GPU detected — CPU inference mode`)*
  4. **Local Storage (Model Volume):** e.g. `142.6 GB free on C:\` *(with amber warning if `< 15 GB` free)*
  5. **Local AI Engine (Ollama):** e.g. `Ollama reachable at 127.0.0.1:11434 · 3 model(s) installed` *(or `Ollama not detected`)*
- **Output:** Displays the generated **Hardware Capability Profile** summary card (tier badge: `Lite` / `Standard` / `Plus` / `Workstation`, rationale sentence explaining *why* that tier fits this exact machine).
- **Actions:** **"Re-scan"**, **"Continue →"**.

### Step 3: Owner Profile Creation
- **Purpose:** Gives OMNIS genuine first-party context about who owns this workspace so every future chat, mission, and briefing is grounded in real owner facts rather than guesses.
- **Fields (clean, single-screen form, ≤ 30 seconds):**
  - **What should OMNIS call you?** *(required, text input, e.g. "Siva")*
  - **Primary Role** *(selectable pill cards: `Software Engineer`, `Founder / Builder`, `Student`, `Researcher`, `Creator / Operator`, `General`)*
  - **Response Style** *(3-way segmented control: `Concise & Direct`, `Balanced`, `Deep Technical`)*
  - **Current Focus (optional)** *(single-line input, e.g. "Building local-first AI desktop apps")*
- **Persistence:** `PUT /system/onboarding/owner` writes `owner_profiles` and records verified first-party traits in `personal_profile`.
- **Actions:** **"← Back"**, **"Save & Continue →"**.

### Step 4: AI Model Recommendation & Automatic Ollama Installation
- **Visual:** Shows the 4 model tiers (`Lite`, `Standard`, `Plus`, `Workstation`) with the hardware-matched tier highlighted (`Recommended for your hardware`). Users can accept the recommendation or pick another tier (if they pick a tier exceeding their RAM/VRAM/disk, an honest amber warning explains expected swap/slowness).
- **Per-Model Breakdown:** Lists each required role (`General & Reasoning`, `Coding & App Synthesis`, `Embeddings`), exact Ollama tag, approximate disk footprint, and live status badge (`Installed ✓` or `Download required`).
- **Automatic Installation & Recovery Controls:**
  - **If Ollama is reachable and models are missing:**
    - Primary button: **"Install Recommended Models"** → calls `POST /system/onboarding/models/install` and streams real Ollama NDJSON progress:
      - Real status line from Ollama (`pulling manifest`, `pulling <digest>`, `verifying sha256 digest`, `writing manifest`, `success`)
      - Real progress bar computed strictly from `completed_bytes / total_bytes` (shows indeterminate pulse only during `pulling manifest` / `verifying sha256 digest` when `total_bytes === 0`)
      - Real throughput (`MB/s`), downloaded/total (`2.14 GB / 4.90 GB`), and calculated ETA
      - **"Pause"** / **"Cancel"** button per active download
  - **Download Recovery (Network drop, Ollama restart, or App close):**
    - If a download fails or the user reopens OMNIS mid-download, `GET /system/onboarding/status` restores the exact `model_download_jobs` list showing `Paused` / `Interrupted` with bytes already downloaded.
    - Clicking **"Resume Download"** re-invokes Ollama `POST /api/pull`; Ollama natively resumes from its partial layer blobs on disk without re-downloading completed layers.
  - **If Ollama is NOT installed/running:**
    - Shows clear local instructions (link to `ollama.com`, `ollama serve` check) + **"Re-check Ollama"** button + **"Continue without models (configure later in Setup)"** so the user is never trapped.
  - **If all required models are already installed:**
    - Immediately shows green **"All recommended models are ready locally"** state with **"Initialize OMNIS →"**.

### Step 5: Initialize Memory, Settings & Launch First Conversation
- **Real Execution Checklist** (triggered by `POST /system/onboarding/initialize`):
  1. Apply selected tier & active model role bindings (`OMNIS` runtime settings).
  2. Seed initial grounded Owner Profile memories into `MemoryService`.
  3. Create first persistent `Conversation` in `ConversationManager` titled `"Welcome, <DisplayName>"`.
  4. Mark `onboarding_state.status = 'completed'`.
- **Direct Handoff to `/chat`:**
  - Automatically selects the newly created `first_conversation_id` in `useAppStore` and navigates directly to `/chat`.
  - Displays a crisp, grounded opening assistant message addressing the owner by name, confirming their active hardware tier and ready local models, and offering 3 role-tailored quick-start actions (e.g., for Engineer: *"Analyze a repository"*, *"Build an app autonomously"*, *"Plan a technical milestone"*).

---

## Accessibility & Keyboard Navigation
- Every step is 100% keyboard operable (`Tab`, `Enter`, `Escape` on secondary dialogs) with `aria-live="polite"` status announcements for hardware probe completions and download progress updates.
- Meets WCAG 2.2 AA contrast (`≥ 4.5:1`) using existing OMNIS palette tokens and respects `prefers-reduced-motion: reduce`.
