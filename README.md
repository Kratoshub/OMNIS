<p align="center">
  <img src="assets/brand/omnis-logo-official-1024.png" alt="OMNIS Logo" width="132" height="132" />
</p>

<h1 align="center">OMNIS V2</h1>

<p align="center">
  <strong>A Local-First Personal Intelligence Operating System</strong><br />
  <sub>Your projects · Your memory · Your workspace · Your AI models — unified in one permanent local environment.</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Release-v2.1.0-d4af37.svg" alt="OMNIS V2.1.0" />
  <img src="https://img.shields.io/badge/Platforms-Windows_%7C_macOS_(Apple_Silicon_%26_Intel)-38bdf8.svg" alt="Windows & macOS" />
  <img src="https://img.shields.io/badge/License-Apache_2.0-22d3ee.svg" alt="License: Apache-2.0" />
  <img src="https://img.shields.io/github/downloads/Kratoshub/OMNIS/total?color=22c55e&label=Downloads" alt="GitHub Downloads" />
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB.svg" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/Electron-React_18_%7C_TypeScript-47848F.svg" alt="Electron + React + TypeScript" />
  <img src="https://img.shields.io/badge/AI_Modes-Local_%7C_Online_Free_%7C_Hybrid-10b981.svg" alt="3-Mode AI Routing" />
  <img src="https://img.shields.io/badge/Privacy-Local_First_%C2%B7_Zero_Telemetry-d4af37.svg" alt="Local-First Privacy" />
</p>

<p align="center">
  <img src="assets/screenshots/v2/01_home_living_core.png" alt="OMNIS V2 Living Core Home Hub" width="960" />
</p>

---

## Vision — What OMNIS Is

**OMNIS V2** is not another stateless AI chatbot, coding wrapper, or cloud SaaS tab.

It is a **Local-First Personal Intelligence Operating System** that installs permanently on your machine and sits between you, your repositories, your long-term decisions, your workspace data, your workflows, and your AI models.

Most AI tools forget your architecture the moment you close a tab. OMNIS stays on your workstation, maps your codebases via real AST analysis, remembers architectural decisions across months, cross-references your optional Google Workspace against your Project Brain to catch contradictions before you ship, and works whether you are **100% offline** or routed across **free online frontier tiers**.

> **Local-First Architecture & Clear Privacy Boundaries:**  
> All OMNIS databases, project indexes, and encrypted credentials live locally on your machine behind a `127.0.0.1` localhost firewall with zero OMNIS telemetry. **In Local Mode (Ollama) or Air-Gap Mode, 0 bytes leave your machine.** When you opt into Online or Hybrid modes, prompts are sent to your chosen external AI provider under that provider's terms after best-effort, pattern-based PII redaction.

---

## Why OMNIS

| How People Work Today (Why It Breaks) | How OMNIS V2 Changes the Workflow |
| :--- | :--- |
| Context scattered across IDE, Gmail, Docs, notes, and 4 stateless chatbot tabs | **One persistent local OS** unifying Project Brain, Second Brain Memory, Workspace & Workflows |
| RAG apps retrieve 200 noisy chunks and models still hallucinate or ignore evidence | **Evidence-First Pipeline:** Relevance Heuristic → Project Isolation → Conflict Detection → Insight Graph → Confidence Heuristic |
| Generic chat snippets you have to wire and debug manually | **Workflow Studio + Smart Live App Runner:** Full-stack synthesis, local stdlib + SQLite Data Analysis (optional DuckDB for Parquet), and 1-click localhost launch for generated *and* imported repos |
| Blind edits on unfamiliar repositories break hidden dependents | **Deep Repository Intelligence:** Multi-language AST graph, Blast-Radius (*"what breaks if I edit X?"*), and approval-gated surgical diffs with atomic rollback |
| Locked into expensive monthly cloud AI subscriptions | **3-Mode OmniRoute + Ponytail:** Run 100% offline (Ollama), free online frontier models (OmniRoute), or paid BYOK keys — sharing one unified context window |
| Cluttered AI dashboards competing for your attention | **Focus Mode by Default:** 70%+ calm conversation surface; diagnostics progressively disclosed inside **Investigation Mode** only when needed |

---

## System Architecture

```mermaid
flowchart TD
    User["User (Focus Mode · Voice · Command Palette)"] --> Router["BrainIntentRouter (8 Isolated Domains)"]

    Router --> D1["1. OMNIS Identity & System Clock (<15ms)"]
    Router --> D2["2. Session & Live Briefing (<30ms)"]
    Router --> D3["3. Project Brain (AST · Blast Radius · Git Debt)"]
    Router --> D4["4. Google Workspace (DPAPI Local Cache)"]
    Router --> D5["5. Second Brain Memory (Decisions & User Intel)"]
    Router --> D6["6. Workflow Studio (App Build · Verified SQL Data)"]
    Router --> D7["7. Document Context (PDF · PPTX · DOCX · XLSX)"]
    Router --> D8["8. General Intelligence & Live Web Grounding"]

    D3 & D4 & D5 & D6 & D7 & D8 --> Agg["EvidenceAggregator"]
    Agg --> Rel["RelevanceEngine (0.0 - 1.0 Heuristic) + ProjectIsolationLayer"]
    Rel --> Conf["ConflictEngine + InsightGraph (2+ Source Corroboration)"]
    Conf --> Act["ActionEngine + Confidence Heuristic"]

    Act --> Routing["3-Mode AI Router + Ponytail (PII Redaction · Compression · Shared Context Envelope)"]
    Routing --> Local["Local Offline (Ollama 7B/14B)"]
    Routing --> Online["Online Free Frontier (OmniRoute :20128)"]
    Routing --> Hybrid["Hybrid Paid BYOK (OpenAI · Claude · Gemini)"]

    D3 & D6 --> Runner["Smart Live App Runner (FastAPI · Vite · React · Next · Flask · Streamlit)"]
    D6 --> Panic["Core Panic Button & Stabilization (Freeze · Snapshot · Safe Resume)"]
```

---

## Key Capabilities

### 1. `BrainIntentRouter` — 8 Isolated Cognitive Domains
Every prompt is routed *before* heavy subsystems activate — eliminating wasted latency and cross-domain bleed:
- **Deterministic Fast Paths (`< 15ms`, zero LLM):** OMNIS Identity, Live OS Briefing counters, and exact Local System Clock.
- **Strict Partition Isolation:** `Project Brain`, `Google Workspace`, `Second Brain Memory`, `Document Context`, `Workflow Studio`, and `General Intelligence` stay isolated unless explicitly bridged.
- **Multi-Domain Bridge:** Cross-domain prompts wake *only* the 2–3 referenced partitions (never all 8 at once).

### 2. Evidence-First Intelligence Engine
Instead of `Prompt → LLM → Guess`, OMNIS enforces **Evidence First, Model Second**:
- **`RelevanceEngine`:** Scores candidate evidence (`0.0–1.0`) so only the top 8–15 project-relevant items enter reasoning.
- **`ProjectIsolationLayer`:** Prevents memories, chats, or specs from Project A from leaking into Project B.
- **`ConflictEngine`:** Actively flags contradictions across your repository, Google Docs, Gmail, and Memory (e.g., *SQLite in code vs. PostgreSQL 16 required in spec*).
- **`InsightGraph` & `ActionEngine`:** Synthesizes insights requiring 2+ independent sources into prioritized actions with *Why*, *Evidence Used*, and *Expected Impact*.
- **Confidence Heuristic & Missing-Source Disclosure:** Computes a deterministic multi-factor confidence heuristic from evidence coverage, freshness, and conflicts (not a statistically calibrated probability curve — empirical calibration curves are planned). Missing or disconnected sources are reported explicitly.
- **Online Live Web & Browser Grounding:** In Online/Hybrid modes, OMNIS searches live web sources, reads public pages (with strict SSRF protection), and attaches verifiable source URLs.

### 3. Project Brain — Deep Repository Intelligence
Import any existing local repository for 100% disk-grounded engineering analysis:
- **Multi-Language AST & Dependency Mapping:** Python `ast` + TS/JS/JSX/TSX import graphs, forward dependencies, and reverse dependents.
- **Blast-Radius Impact Analysis:** Instantly see every file affected if you modify a core module.
- **Extension-Aware Subsystem Localization & Git Debt Scoring:** Maps Auth/Security, Database, API, UI, State, and Testing subsystems alongside uncommitted Git drift, oversized files, and unresolved `TODO`/`FIXME` markers.
- **Approval-Gated Surgical Edits:** Every edit renders a Unified Diff Preview, waits for explicit user approval, and writes an atomic rollback snapshot before touching disk.

### 4. Workflow Studio, Data Analysis & Core Stabilization
- **Autonomous Full-Stack Synthesis:** Multi-stage planning, architecture, backend/frontend code generation, verification, live stopwatch, task-aware ETA, and pause/resume.
- **Smart Live App Runner:** Auto-detects and launches **FastAPI, Flask, Streamlit, Vite, React, Next.js, Express, and Static Web Apps** on dynamically allocated free localhost ports — for both OMNIS-built and imported repos.
- **Local Data Analysis Skill:** Drop any `.csv`, `.tsv`, `.json`, or `.xlsx` file (or synced Google Sheet) directly into Workflow Studio for pure-stdlib parsing and in-memory **SQLite** verified read-only SQL queries, anomaly detection, and Obsidian-glass charts — plus optional **DuckDB** support for `.parquet` files.
- **Core Panic Button & Stabilization System:** Instantly freezes runaway or stalled workflows, snapshots reasoning/project state, diagnoses the bottleneck, and offers **Safe Resume** without losing work.

### 5. 3-Mode AI Flexibility (`OmniRoute` + `Ponytail`)
Never get locked into a single AI vendor:
- **Local Offline Mode:** 100% private inference via local [Ollama](https://ollama.com) (`qwen2.5-coder:14b`, `llama3.1:8b`, `mxbai-embed-large`).
- **Online Mode (Optional External Gateway):** Connects to the third-party open-source [OmniRoute](https://www.npmjs.com/package/omniroute) local gateway (`:20128`) so users can route requests through their own eligible provider API keys (e.g., Google AI Studio) or accounts with automatic local Ollama fallback. *Users are responsible for complying with their chosen AI provider's Terms of Service; official API keys or Local Ollama are recommended for reliability.*
- **Hybrid Paid Mode (BYOK):** Bring your own OpenAI, Anthropic, or Gemini API keys (stored locally with Windows DPAPI on Windows or a `0600` authenticated local vault on macOS).
- **Ponytail Engine (Built-In):** OMNIS's own best-effort, pattern-based PII redaction, prompt token compression, and **Canonical Shared Context Envelope** for cross-model continuity. *(Pattern-based redaction reduces accidental leakage but is not a cryptographic guarantee — use Local Mode for sensitive data.)*

### 6. Second Brain, Google Workspace, World Awareness, Voice & Analytics
- **Second Brain & Transparent User Intelligence:** Long-term architectural decision memory plus visible, editable local engineering preferences (never a hidden black box).
- **Google Workspace Intelligence *(Opt-In)*:** Local OAuth loopback sign-in with OS-backed local token encryption for Gmail, Calendar (1-hour native OS meeting alerts), Drive, Docs, Sheets, Tasks, and Forms — every write action requires explicit approval.
- **World Awareness Layer:** Live, mission-aligned tech & engineering signal radar directly in the left rail and Home HUD.
- **Voice Interaction:** Local offline speech synthesis (`System.Speech` on Windows, native `say` + `afconvert` on macOS) and voice input across all modes.
- **OMNIS Analytic Intelligence:** Tracks real usage, workflows, memory growth, and Ponytail token savings from your install date, with **Branded Obsidian & Gold PDF Export**.

---

## Screenshots Showcase (OMNIS V2 — Captured at 4K)

### Focus Mode Chat & Executive Intelligence Report
> Calm 70%+ conversation-first workspace with progressive disclosure (`Show Analysis →` reveals routing & evidence).

![OMNIS V2 Focus Mode Chat](assets/screenshots/v2/02_focus_mode_chat.png)

### Cross-Domain Conflict Detection (Project Brain + Google Docs + Gmail + Memory)
> Catches database and spec contradictions across disconnected domains with calibrated confidence and prioritized actions.

![OMNIS V2 Conflict Detection](assets/screenshots/v2/05_conflict_detection.png)

### Project Brain — AST Dependencies, Subsystems & Blast-Radius Impact
> 100% real filesystem AST metrics, health grade, subsystem localization, and *"What breaks if I edit X?"* impact mapping.

![OMNIS V2 Project Brain AST](assets/screenshots/v2/07_project_brain_ast.png)

### Investigation Mode — Expanded Diagnostics & Neural Constellation Rail
> Power-user progressive disclosure revealing `BrainIntentRouter` domains, Project Constellation, active workflow telemetry, and latency.

![OMNIS V2 Investigation Mode](assets/screenshots/v2/04_investigation_mode.png)

### Workflow Studio & Local Data Analysis Skill
> Multi-stage full-stack synthesis with live progress, 1-click Live App Runner, and built-in pure-stdlib + SQLite verified SQL dataset profiling (optional DuckDB for Parquet).

![OMNIS V2 Workflow Studio](assets/screenshots/v2/10_workflow_studio.png)

### OMNIS Analytic Intelligence & 3-Mode OmniRoute + Ponytail Privacy
> Real-time local environment telemetry with branded PDF export alongside zero-lock-in 3-mode routing and PII redaction.

![OMNIS V2 Analytic Intelligence](assets/screenshots/v2/13_analytics_dashboard.png)

![OMNIS V2 OmniRoute & Ponytail](assets/screenshots/v2/14_omniroute_3mode.png)

<details>
<summary><strong>More V2 Screens & Synthesized Full-Stack Apps</strong> (Google Workspace, World Awareness, Voice & Live Apps)</summary>

- **Google Workspace Intelligence:** ![Google Workspace](assets/screenshots/v2/11_google_workspace.png)
- **World Awareness Layer:** ![World Awareness](assets/screenshots/v2/12_world_awareness.png)
- **Synthesized Apps (Live Local FastAPI + SQLAlchemy):** [CampusHub](assets/screenshots/university.png) · [FoundryOS](assets/screenshots/startup-os.png) · [NovaStore](assets/screenshots/ecommerce.png) · [QuestForge](assets/screenshots/questforge.png) · [MedFlow](assets/screenshots/hospital.png)

</details>

---

## Privacy Model & Local-First Philosophy

OMNIS V2 is engineered from the ground up around **permanent local ownership** and **verifiable security boundaries**:

1. **Permanent Ownership:** Your database (`SQLite WAL`), architectural decisions, memories, and project indexes live permanently on your own disk — never locked behind a monthly SaaS subscription.
2. **Zero Surveillance:** Zero telemetry, zero hidden cloud sync, zero external analytics. Nobody can inspect your work.
3. **Strict Localhost Firewall:** Embedded FastAPI binds strictly to `127.0.0.1` with `LocalhostOriginFirewallASGIMiddleware`, constant-time per-session API token authentication (`hmac.compare_digest`), and Electron `sandbox: true` + `contextIsolation: true` + `nodeIntegration: false`.
4. **Outbound Boundary Controls:** Local Offline mode transmits **0 bytes** off-machine. Optional Online/Hybrid modes pass prompts through **Ponytail PII Redaction** first, and Google Workspace OAuth tokens are encrypted via **Windows DPAPI**.
5. **Mandatory Approval Gates & Atomic Rollbacks:** No file mutation, terminal execution, or external Google write action executes without explicit approval.
6. **1-Click Full Data Wipe:** Reset all personal OMNIS data cleanly from **Settings → Profile** while preserving your downloaded local AI models.

---

## Installation

### macOS Desktop (`.dmg` — Apple Silicon & Intel)
Download the native macOS disk image from [GitHub Releases](https://github.com/Kratoshub/OMNIS/releases) and verify with `SHA256SUMS.txt` (`shasum -a 256 -c SHA256SUMS.txt`):
- **Apple Silicon (M1 / M2 / M3 / M4):** **`OMNIS-2.1.0-mac-arm64.dmg`**
- **Intel Macs (x86_64):** **`OMNIS-2.1.0-mac-x64.dmg`**

1. Open the `.dmg` and drag **OMNIS.app** into your **Applications** folder.
2. **macOS Gatekeeper Note:** Because this open-source community release is not yet Apple Developer notarized, macOS may show *"OMNIS cannot be opened because the developer cannot be verified"* on first launch. Either **Control-click (Right-click) `OMNIS.app` → Open**, or run once in Terminal:
   ```bash
   xattr -dr com.apple.quarantine /Applications/OMNIS.app
   ```
3. **Zero prerequisites for Online Mode:** OMNIS bundles its native Python FastAPI sidecar inside `OMNIS.app` and auto-bootstraps portable Node.js for 1-click OmniRoute setup. For 100% offline **Local Mode**, install [Ollama for macOS](https://ollama.com/download/mac) (`brew install --cask ollama`) — OMNIS automatically detects Apple Silicon Unified Memory (Metal) for hardware tier sizing.

### Windows 1-Click Installer (`.exe` — Zero Prerequisites)
Download **`OMNIS-2.1.0-x64.exe`** (or portable **`OMNIS-2.1.0-portable-x64.exe`**) from [GitHub Releases](https://github.com/Kratoshub/OMNIS/releases) and verify with `SHA256SUMS.txt`:
- **No Python, Node.js, or Ollama required upfront** — OMNIS bundles its embedded intelligence engine and automatically bootstraps portable Node.js for 1-click OmniRoute setup, or lets you install Local Ollama tiers directly inside the app.
- **Windows SmartScreen Note:** Because this open-source community release is not EV code-signed yet, Windows Defender SmartScreen may display *"Windows protected your PC"* on first run. Click **More info → Run anyway**, verify the SHA-256 hash against `SHA256SUMS.txt`, or build directly from source below.

### Developer Setup (From Source — Branch `v2`)
**Prerequisites:** Python `3.11+`, Node.js `22.12+`, and [Ollama](https://ollama.com) *(optional if using Online Free-Tier Mode)*.

**macOS / Linux:**
```bash
git clone -b v2 https://github.com/Kratoshub/OMNIS.git
cd OMNIS

python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,test]"
cp .env.example .env

cd desktop && npm install && npm run build && cd ..

# Terminal 1: Embedded FastAPI Intelligence Core
python3 scripts/start_backend.py

# Terminal 2: OMNIS V2 Electron Desktop Shell
cd desktop && VITE_DEV_SERVER_URL=http://localhost:5173 npm run dev
```

**Windows (PowerShell):**
```powershell
git clone -b v2 https://github.com/Kratoshub/OMNIS.git
cd OMNIS

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev,test]"
Copy-Item .env.example .env

cd desktop
npm install
npm run build
cd ..

# Terminal 1: Embedded FastAPI Intelligence Core
python scripts/start_backend.py

# Terminal 2: OMNIS V2 Electron Desktop Shell
cd desktop
npm run dev
```

### Recommended Disk & Hardware Footprint
| Mode | Disk Space | Requirements |
| :--- | :---: | :--- |
| **Online-First (OmniRoute Free Tiers)** | **~1 GB** | Any Windows or macOS laptop · 0 GB local models needed |
| **Balanced Local + Online (Recommended)** | **~6 GB** | 16 GB RAM (or 16 GB Apple Silicon Unified Memory) · 1× 7B/8B Ollama model |
| **Power-User Workstation** | **15–22 GB** | 24–32 GB RAM / 12 GB+ VRAM (or 24 GB+ Apple Silicon) · `qwen2.5-coder:14b` + embeddings |

*(OMNIS V2.1.0 Windows `.exe` and macOS `.dmg` binaries are built and verified via GitHub Actions for [GitHub Releases](https://github.com/Kratoshub/OMNIS/releases). Support: `omnisossupport@gmail.com`.)*

---

## Built vs. Integrated & Attribution

OMNIS combines original application systems with established open-source runtimes:

| Component | Origin | Role in OMNIS V2 |
| :--- | :--- | :--- |
| **`BrainIntentRouter`, Evidence & Conflict Engine, AST Project Brain, Workflow Studio, Second Brain SQLite Store, `Ponytail` Redaction/Compression, Living Core UI** | **Built in OMNIS** | Core local-first desktop OS, AST/dependency mapping, approval-gated diffs, stdlib+SQLite data engine, PDF generation |
| **[Ollama](https://ollama.com)** | External integration | Optional local LLM inference runtime for 100% offline mode |
| **[OmniRoute](https://www.npmjs.com/package/omniroute)** | External integration | Optional local OpenAI-compatible multi-provider gateway (`:20128`) |
| **FastAPI, SQLAlchemy, Electron, React 18, Vite, Pillow, DuckDB (optional)** | Open-source libraries | Embedded backend, desktop shell, UI rendering, PDF export, optional Parquet reader |

---

## Roadmap, Verification & Known Limitations

### OMNIS V2.0.0 — Delivered Engineering Scope
- [x] `BrainIntentRouter` (8 isolated domains + Multi-Domain Bridge + deterministic fast paths)
- [x] Evidence-First Intelligence (`RelevanceEngine`, `ConflictEngine`, `InsightGraph`, `ActionEngine`, multi-factor confidence heuristic)
- [x] Project Brain (`AST` dependency graph, Blast Radius, Subsystem Localization, Surgical Diffs + Rollback, Smart Live App Runner)
- [x] 3-Mode AI Routing (Local Ollama, optional external OmniRoute gateway with portable Node.js bootstrap & SQLite status sync, Hybrid BYOK) + `Ponytail` pattern-based PII redaction & Shared Context Envelope
- [x] Focus Mode vs. Investigation Mode + 12-Step Spotlight Tutorial + Core Panic Button & Stabilization
- [x] Google Workspace Intelligence (BYO Desktop OAuth, DPAPI-encrypted local cache, Calendar 1-hr OS alerts, approval-gated writes)
- [x] Local Data Analysis Skill (pure-stdlib + SQLite verified SQL for CSV/TSV/JSON/XLSX; optional DuckDB for Parquet) + `.pptx`/`.pdf` Attachments + 200-DPI Branded PDF Export
- [x] World Awareness Layer + Live Web Grounding + Local Windows Voice STT/TTS + 1-click Air-Gap Mode
- [x] **Cross-Platform Desktop Releases (`v2.1.0`):** Native **macOS `.dmg` & `.zip` (Apple Silicon `arm64` + Intel `x64`)** alongside Windows `.exe` NSIS & portable builds, with Apple Silicon Metal unified-memory detection, native macOS traffic-light chrome & `⌘` menus, offline macOS `say` voice synthesis, Homebrew/Finder `PATH` augmentation, and CI-verified DMG + sidecar smoke tests

### Known Limitations & Planned Engineering Work (`v2.2` / `v3.0`)
- **OMNIS Mobile Companion (`v2.2` — Next):** QR-paired live workspace sync (LAN & Tailscale), mobile approvals, and PC ↔ Phone file bridge for Android & iOS.
- **Benchmarks are internal regression suites:** The `220/220` conversational suite and `12/12` workflow suite validate internal routing and stability regressions rather than external leaderboard accuracy. A structured **cross-model app-generation pass-rate benchmark** (comparing `3B` / `7B` / `14B` local models vs. cloud models on real builds) is planned next.
- **Confidence scoring is a heuristic:** Current confidence values are deterministic heuristics based on evidence coverage, freshness, and conflicts — not yet empirically calibrated via a reliability curve.
- **Legacy backend modularization:** V2 hardened security boundaries (`LocalhostOriginFirewallASGIMiddleware`, constant-time `X-OMNIS-Session` token auth, and split `app/api/system.py` & `app/api/attachments.py`), while decomposing the remaining monolithic `app/api/routes.py` and consolidating legacy `/search/*` endpoints remains tracked for modular cleanup.
- **Provider Terms of Service:** Online routing via OmniRoute is optional; users are responsible for complying with their chosen provider's Terms of Service (official API keys or Local Ollama are recommended).

> [!IMPORTANT]
> ### Autonomous Computer Use Agent (CUA) — Deferred to V3.0
> Safe **Autonomous Desktop Control (CUA)** — enabling OMNIS to open desktop applications and complete multi-step cross-app workflows — is planned for **V3.0** once cross-platform desktop and mobile companion sync are battle-tested.
>
> Because desktop control carries the highest trust blast radius, it is being architected from day one around:
> - Hybrid **Windows UI Automation (UIA) + Vision Grounding** closed-loop verification
> - **Granular User Approval Gates** separating read-only navigation from write/send/delete actions
> - **Hard App Blocklists** (banking, password managers, UAC/system tools) & complete action audit logs
> - **Instant Global Hardware Kill Switch** to freeze control immediately at any millisecond

---

## Documentation & Security

- [ARCHITECTURE_OVERVIEW.md](ARCHITECTURE_OVERVIEW.md) — Detailed system topology & runtime flows
- [docs/OMNIS_V2_Complete_User_Guide.pdf](docs/OMNIS_V2_Complete_User_Guide.pdf) — Official 4-page illustrated User Handbook (install, all capabilities, Google Workspace BYO OAuth & Hybrid BYOK keys)
- [docs/OMNIS_V2_OmniRoute_Setup_Guide.pdf](docs/OMNIS_V2_OmniRoute_Setup_Guide.pdf) — Illustrated 4-page visual guide for OmniRoute Free-Tier AI setup & troubleshooting
- [docs/USER_GUIDE.md](docs/USER_GUIDE.md) — End-user handbook
- [docs/RECOVERY_GUIDE.md](docs/RECOVERY_GUIDE.md) — Backup, rollback & recovery procedures
- [SECURITY.md](SECURITY.md) — Threat model, firewall boundaries & vulnerability reporting
- [CONTRIBUTING.md](CONTRIBUTING.md) — Contribution guidelines

---

## License

Copyright 2026 **Siva Balaji Pilla (`sivabalajipilla`)**. Licensed under the [Apache License 2.0](LICENSE).
