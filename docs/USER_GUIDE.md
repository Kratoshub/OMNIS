# OMNIS User Guide

Welcome to **OMNIS** — your offline-first Personal Intelligence & Autonomous Full-Stack Synthesis OS.

---

## 1. Installation & First Run
1. Download **OMNIS-1.0.0-x64.exe** (NSIS Installer) or **OMNIS-1.0.0-portable-x64.exe** (Portable) from GitHub Releases and verify its checksum against `SHA256SUMS.txt`.
2. Launch OMNIS. On first boot, the **Guided Onboarding Wizard** walks you through:
   - **Owner Profile** (local display name & preferences)
   - **Hardware Scan** (real CPU, RAM, GPU/VRAM, and free disk probe)
   - **Tier Selection** (`Lite`, `Standard`, `Plus`, `Workstation`, or `Custom`)
   - **Automatic Model Pull** (resumable Ollama download with real byte progress & ETA)
   - **Direct Handoff to Chat**

> Every major page in OMNIS also includes a **`? Guide`** button in the top-right header with an interactive, dismissible walkthrough.

---

## 2. Chat (`Converse`)
- Ask general technical, architecture, or codebase questions using your local Ollama models.
- Attach **PDFs, DOCX, Markdown, CSV, JSON, code files, or screenshots** directly in the composer.
- Ask to build an app (e.g. *"Build a CRM for my agency"*) to see a **Launch Workflow Center →** handoff banner with your Project Name and Project Brief pre-filled.

---

## 3. Workflow Center Studio
1. Enter a clean **Project Name** (e.g., `FoundryOS`, `QuestForge`, `CampusHub`) — used strictly for product branding.
2. Enter a **Project Brief** describing your users, modules, workflows, and preferred views (Timeline, Kanban, Cards, Charts).
3. *(Optional)* Click **📎 Attach Files** to upload PRDs, specs, CSV schemas, or wireframe mockups.
4. Click **Execute Until Complete**. OMNIS runs:
   - Domain Expert Interview (`domain_expert_profile.json`)
   - Relational SQLAlchemy 2.0 Schema & `DATABASE_BLUEPRINT.md`
   - FastAPI Multi-Entity CRUD Backend + Computed `/api/stats`
   - Universal SaaS Design System + Offline Chart.js Dashboard + 1-Click Lifecycle Transitions
   - FastAPI `TestClient` CRUD, Foreign Key & `ON DELETE CASCADE` verification
5. Click **🚀 Open Live App ↗** to launch the generated app on a dynamic localhost port.

---

## 4. Projects & Managed Live App Runner
- Browse all generated and imported workspaces with stack tags, domain scores, and live server status.
- Click **Open Live App ↗** to start/open any full-stack app, **Restart** / **Stop** to manage its server, or **Iterate in Chat** to evolve it conversationally.

---

## 5. Memory
- OMNIS stores persistent semantic memories locally in SQLite using local embeddings (`mxbai-embed-large`).
- Search, add, or delete memories at any time — nothing leaves your device.

---

## 6. Google Suite (Optional)
- Disabled by default for 100% offline operation.
- Connect your own Google OAuth credentials in Settings to query Gmail, Calendar, Drive, Docs, and Maps with explicit approval gates.

---

## 7. System Setup & Model Manager
- Inspect Ollama reachability, installed models, and hardware tier.
- Install or switch local coding and reasoning models at any time without leaving the app.

---

## 8. Troubleshooting
- **Windows SmartScreen prompt on unsigned EXE:** Click **More info → Run anyway** after verifying the hash in `SHA256SUMS.txt`.
- **Offline Scaffold Mode shown in Workflow Center:** Install a coding model (e.g., `qwen2.5-coder:14b` or `qwen2.5-coder:7b`) via the one-click **Install Recommended Models** button in Workflow Center or System Setup.
- **Inspecting runtime logs:** Backend logs live at `%APPDATA%\OMNIS\logs\backend.log`; generated app server logs live at `<project-workspace>\data\live_runner.log`.
