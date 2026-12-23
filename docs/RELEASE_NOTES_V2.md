# OMNIS v2.0.0 — Release Notes

**Release Date:** December 25, 2026 (Christmas Release)  
**Tag:** `v2.0.0`  
**Positioning:** *A Local-First Personal Intelligence Operating System that understands your projects, workspace, decisions, memory, workflows, and AI models in one permanent, private environment.*

---

## What's New in OMNIS v2.0.0

### 1. Living Core & Calm Focus Mode UI
- Rebuilt desktop shell in **Obsidian Black + Brushed Gold + Intelligence Cyan** (with 1-click **Alabaster Light** theme), featuring the 3D/2D reactive **Living Core**, frameless ambient Home HUDs with morphing topbar clock, `Ctrl+K` Command Palette, Workspace Modes (`Focus` / `Builder` / `Research`), and fluid Obsidian Markdown chat with 1-click Copy on every message.
- **Core Panic Button & Stabilization (`Ctrl+Shift+Esc`):** Dual watchdogs and 4 safe recovery paths keep long workflows under your control.

### 2. Evidence-First Intelligence & 8-Domain `BrainIntentRouter`
- Every query is routed across **OMNIS Identity, Session & Briefing, Document Context, Project Brain, Google Workspace, Second Brain Memory, Workflow Studio, and General Intelligence** before synthesis.
- Multi-domain synthesis enforces evidence relevance filtering, conflict detection, calibrated confidence scoring, and honest missing-source disclosures when a service isn't connected yet.

### 3. 3-Mode AI Routing — Never Locked Into One Provider
- **Local Mode (100% Offline):** Local Ollama models (`qwen2.5-coder`, `llama3`, `mistral`, `deepseek`, `mxbai-embed-large`) with automatic startup recovery.
- **Online Mode (Free Frontier Routing):** Local OmniRoute gateway (`:20128`) with 1-click OAuth sign-in cards inside Model Manager, Ponytail compression + PII redaction, and live Soft Token Allowance visibility.
- **Hybrid BYOK Mode:** Bring your own API keys stored locally with Windows DPAPI encryption.

### 4. Project Brain & Workflow Studio (`SKILLS`)
- **Project Brain:** Multi-language AST + dependency graphs, strict cross-project memory isolation, surgical edit diff previews with mandatory approval gates and automatic rollback, and 1-click **Live App Runner**.
- **Application Builder Skill:** Bespoke unchained Frontier UI generation, real-time subtask telemetry, non-destructive Pause/Resume, and post-completion **`✦ Upgrade / Edit`** on completed apps.
- **Data Analysis Skill:** Local verified profiling and read-only NL-to-SQL for **CSV, TSV, JSON, Excel (`.xlsx`), Parquet, and Google Sheets**, row-slicing (`first N rows`, `last N rows`, `rows A to B`), executive AI breakdowns, and **200-DPI multi-page OMNIS-branded PDF exports**.

### 5. 9-Service Google Workspace Intelligence (Approval-Gated)
- 1-click PKCE OAuth with Windows DPAPI encryption for **Gmail, Calendar, Tasks, Drive, Docs, Sheets, Forms, Contacts, and Meet**.
- Newest-first Gmail sync, context-aware **Reply with OMNIS** (local draft generation with bounded cold-load timeout — **never sends automatically**), approval-gated **Mail → To-Do Proposals**, unified Google + OMNIS tasks, and 1-hour pre-meeting native OS alerts.

### 6. Universal Live Web Search, Video Links & 1-Click Air-Gap Privacy
- Zero-API-key live web & YouTube tutorial discovery across Local, Online, and Hybrid modes with an animated **Web Radar Card** and clickable citations.
- Strict personal-query privacy guard guarantees private Gmail/Calendar/Tasks/Drive/Project questions **never** leak to public search engines, and a 1-click topbar **Air-Gap** toggle locks OMNIS fully offline instantly.
- Authoritative release-version verification prevents small local models from presenting stale training-cutoff version numbers as live-verified.

### 7. Self-Maintaining Second Brain & Built-In Native Voice
- Automatic noise filtering, deduplication, pinned permanent memories, **Self-Maintaining Storage Health** + 1-click `Compact & Clean Memory`, and rolling long-chat auto-compaction.
- Native local Windows Speech-to-Text (`POST /system/voice/listen`) and Windows SAPI TTS with zero cloud voice keys.

---

## Privacy & Ownership Guarantees
- **Your System. Your Rules.** All databases, memories, project indices, and encrypted credentials live locally on your machine.
- **Approval-First Execution:** No email is sent, no file is modified, and no external mutation executes without your explicit approval.
- **Clean Factory Reset:** `Settings → Firewall & Trust → Delete OMNIS Data` (confirmation phrase `DELETE OMNIS DATA`) cleanly wipes local OMNIS SQLite + JSON state while preserving your downloaded Ollama models.

---

## Roadmap Notice — CUA (Autonomous Computer Use)
Safe Autonomous Device Control (CUA — hybrid Windows UI Automation + vision grounding + strict app allowlists + hardware kill switch) is **actively in R&D** for the next milestone and is intentionally excluded from `v2.0.0` until safety hardening is complete.

---

## Windows Release Artifacts (`v2.0.0` · Build `bc647ed`)
- **`OMNIS-2.0.0-x64.exe`** (`152.53 MB`) — Branded Obsidian-Gold Windows Installer (Valorant-style splash + dark setup wizard, zero Python/Node.js prerequisites)
  - SHA-256: `25909015a7741d5c50512c4c7a45e71475411475e708b40aebde7be7349408d5`
- **`OMNIS-2.0.0-portable-x64.exe`** (`136.91 MB`) — Standalone Portable Windows Executable
  - SHA-256: `9152a4edbbcd1bdcfc2a2ed4bca0e3c5137e6b01ecbf63805c284d53e29185d3`
- **`SHA256SUMS.txt`** — Verifiable checksums for both release binaries
- **`OMNIS_V2_Complete_User_Guide.pdf`** (`docs/OMNIS_V2_Complete_User_Guide.pdf`) — Official 4-page vector-searchable User Handbook (install, all capabilities, Google Workspace BYO OAuth, Hybrid BYOK keys & shortcuts)
- **`OMNIS_V2_OmniRoute_Setup_Guide_FINAL.pdf`** (`docs/OMNIS_V2_OmniRoute_Setup_Guide_FINAL.pdf`) — Hardened 4-page vector-searchable OmniRoute setup guide (`CHANGEME` security notice, free-tier Gemini Google AI Studio key, GitHub device-code flow, 10-scenario troubleshooting)

> **Windows SmartScreen Note:** Because this open-source release is not EV code-signed yet, Windows Defender SmartScreen may show *"Windows protected your PC"* on first launch. Click **More info → Run anyway** (or verify against `SHA256SUMS.txt` / build from source).  
> **Support & Bug Reports:** `omnisossupport@gmail.com` or GitHub Issues.

---

## Verification Summary (`v2.0.0` — Clean-Machine Certified)
- **Backend Pytest:** `550 / 550` passed (`0` failed)
- **Desktop Vitest:** `36 / 36` passed (`0` failed)
- **Native Electron Desktop E2E:** `90 / 91` passed (`17 / 17` native OS/IPC checks, `0` failed, `0` console/page/5xx errors)
- **Clean Windows 10 VM E2E (Zero Python / Zero Node.js / Zero Ollama):** **13 / 13 core checks + full-app E2E passed** (branded installer, dynamic backend auto-start, portable Node.js + OmniRoute SQLite provider sync, live Gemini frontier chat & web search, `.pptx`/`.json`/`.txt` attachments, live Workflow Studio 20-item full-stack build, Project Brain indexing, 352 KB frozen branded PDF, `0` developer leaks, `0` Python tracebacks)
- **WCAG 2.2 AA Route & Keyboard Audit (`routes.spec.ts`):** `3 / 3` passed (`0` critical violations across all 10 pages)
- **Conversational Intelligence Benchmark:** `220 / 220` passed (`100%`) + `10 / 10` live local Ollama E2E checks
- **Live Read-Only Google Workspace & Multi-Source Audit:** Verified (`0` unintended writes, `0` public search leaks)
- **Sample Workflows & Attachments:** `12 / 12` workflows passed · `10 / 10` attachment formats passed (including `.pptx` & `.xlsx`)
