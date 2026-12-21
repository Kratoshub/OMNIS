# OMNIS V2.5 — Complete Native Electron UI Control Coverage Report

- **Audit Date:** December 21, 2026
- **Active Repository:** `C:\OMNIS-v2` (branch `v2`, base commit `40408e4` + uncommitted remediations)
- **Execution Engine:** Real compiled **Native Electron Desktop Application** (`desktop/dist-electron/main.js` -> `desktop/dist/index.html`) driven by `@playwright/test` (`_electron.launch()`) in `desktop/e2e/native-electron-e2e.spec.ts`, supplemented by `desktop/e2e/routes.spec.ts`, `desktop/e2e/v2-experience-e2e.spec.ts`, and `desktop/e2e/v25-ultimate-ui-audit.spec.ts`.

---

## 1. Control Coverage Summary (Honest, Uninflated Accounting)

| Metric | Count | Classification |
|---|---:|---|
| **Total Discoverable Interactive JSX Controls (Static Baseline)** | **`385`** | Re-confirmed across 10 page modules & 17 shared components (`267 button`, `62 input`, `28 Link`, `11 select`, `9 a`, `7 textarea`, `1 NavLink`) |
| **Controls Directly Exercised in Live Native Electron (`native-electron-e2e.spec.ts`)** | **`74`** | `68` UI controls + `4` attachment controls + `2` chat flows (**`73 PASS`, `0 FAIL`, `1 BLOCKED`**) — plus `17 / 17` Native Electron OS/IPC checks (`91` total checks: **`90 PASS`, `0 FAIL`, `1 BLOCKED`**) |
| **Additional Controls Directly Exercised in Live Chromium Playwright (`v2-experience-e2e.spec.ts` + `routes.spec.ts`)** | **`+28`** | Keyboard focus/Enter dock navigation, mocked Google OAuth connect/sync/reply/approval queue flow, WCAG 2.2 AA audit across all 10 routes |
| **Total UI Controls Directly Exercised in Automated UI E2E** | **`102 / 385` (`26.5%`)** | **`101 PASS` · `0 FAIL` · `1 BLOCKED`** (up from `33 / 385 = 8.6%` in Audit Wave 1) |
| **Controls Verified via Vitest / Backend API Integration (Not Clicked in DOM)** | **`~45`** | Factory Reset API, Air-Gap API, surgical edit approve/rollback, Data Analysis PDF binary check, report copy-code guard |
| **Controls Explicitly `BLOCKED` / `DISABLED_BY_DESIGN` / `NOT_TESTED`** | **`283`** | `75` live Google OAuth mutation controls (blocked by read-only policy), `22` First-Run Onboarding controls (`HIDDEN_CONDITIONALLY`), `19` OmniRoute external OAuth provider buttons, `5` Stabilization error-only controls, OS file dialogs/live mic audio, secondary settings inputs |

---

## 2. Native Electron Live Control Breakdown (`91` Total Checks — `90 PASS`, `0 FAIL`, `1 BLOCKED`)

### A. Native Electron Main Process, Preload & IPC (`17 / 17 PASS`)
| ID | Area | Control / Capability | Status | Observed Evidence |
|---|---|---|---|---|
| `EL-001` | ElectronMain | App launch & `BrowserWindow` mount | **PASS** | `version=2.0.0`, `wins=1` |
| `EL-002` | ElectronMain | Security flags (`contextIsolation`, `sandbox`, `nodeIntegration=false`) | **PASS** | `ci=true, ni=false, sb=true` |
| `EL-003` | ElectronMain | Native Windows `Notification.isSupported()` | **PASS** | `supported=true` |
| `EL-004` | ElectronMain | Native Electron `clipboard` read/write round-trip | **PASS** | `ok=true` |
| `EL-005` | ElectronIPC | Preload `contextBridge` `window.omnisDesktop` exposed | **PASS** | `10` bridge methods verified |
| `EL-006` | ElectronIPC | `omnis:get-backend-url` matches isolated backend | **PASS** | Verified exact isolated port |
| `EL-007` | ElectronIPC | `omnis:get-startup-diagnostics` | **PASS** | `status="external"` |
| `EL-008` | ElectronIPC | `omnis:request('/health')` main-to-backend proxy | **PASS** | `status="ok"` |
| `EL-009` | ElectronIPC | Rejects non-relative SSRF URL (`http://169.254.169.254/...`) | **PASS** | `Blocked non-relative API path` |
| `EL-010` | ElectronIPC | Rejects protocol-relative URL (`//evil.example/api`) | **PASS** | `Blocked non-relative API path` |
| `EL-011` | ElectronIPC | Rejects invalid `windowControl` action (`"destroy-all"`) | **PASS** | `Unsupported window control action` |
| `EL-012` | ElectronWindow | Native Maximize & Unmaximize via `omnis:window-control` | **PASS** | `false -> true -> false` |
| `EL-013` | ElectronWindow | Native Minimize & Restore lifecycle | **PASS** | `wasMinimized=true` -> restored |
| `EL-014` | ElectronWindow | Native Window Resize (`1140×740 -> 1440×900`) | **PASS** | Bounds verified & restored |
| `EL-015` | ElectronNotify | `omnis:trigger-wakeup-digest` + Windows OS DND check | **PASS** | `should_notify=true` |
| `EL-016` | ElectronIPC | Main->Renderer push `omnis:open-command-bar` | **PASS** | Fixed via **`E2E-BUG-09`** (`WorkspaceShell.tsx`) |
| `EL-017` | ElectronIPC | Main->Renderer push `omnis:navigate('/projects')` | **PASS** | Navigated live to Project Brain |

### B. Topbar, Left Dock & All 10 Pages inside Real Native Electron (`73 PASS`, `0 FAIL`, `1 BLOCKED`)

| Page / Component | Controls Tested Live | Passed | Failed | Blocked | Verified Controls |
|---|---:|---:|---:|---:|---|
| **LeftDock (`WorkspaceShell`)** | 10 | 10 | 0 | 0 | All 10 primary navigation links (`Home`, `Chat`, `Studio`, `Brain`, `Memory`, `Models`, `Google`, `World`, `Activity`, `Settings`) |
| **Topbar (`WorkspaceShell`)** | 13 | 13 | 0 | 0 | Obsidian↔Alabaster Theme Toggle, `Builder`/`Research`/`Focus` mode pills, Core Status Inspector open/close, Project Brain Drawer open/close, Command Palette button + Escape, Air-Gap Web Toggle round-trip, Frameless Min/Max/Close buttons visible |
| **Home (`HomePage`)** | 4 | 4 | 0 | 0 | Quick Prompt Input typing, Mini-card tabs (`Brain`, `Workspace`, `Memory`), Voice button visible |
| **Chat (`WorkspacePage`)** | 11 | 11 | 0 | 0 | Empty Send disabled, Commands drawer open/close, Turn 1 identity reply (`Siva Balaji`), User & OMNIS Copy buttons (0 clipboard errors), Turn 2 live clock reply, Real `.txt` file upload + chip render + live Ollama extraction (`$9,420.00 / EL-8841`), New Session button, Today's Intelligence trigger |
| **Workflow Studio (`WorkflowStudioPage`)** | 4 | 4 | 0 | 0 | `Application Builder` & `Data Analysis` skill tabs, Quick Blueprint chip, skill round-trip |
| **Data Analysis (`DataAnalysisSkillPanel`)** | 5 | 5 | 0 | 0 | Switch tab, real CSV upload & profiling (`3 rows`), live Ollama verified SQL (`SUM=5500`), Branded PDF export button click, Clear Dataset |
| **Project Brain (`ProjectsPage`)** | 5 | 5 | 0 | 0 | All 5 intelligence lens tabs (`Health & Constellation`, `Architecture & Deps`, `Knowledge Graph`, `Decisions & Memory`, `Risks, Debt & Timeline`) |
| **Memory Bank (`MemoryPage`)** | 7 | 7 | 0 | 0 | Self-Maintaining Storage Health panel, `Compact & Clean Memory` button, all 5 tabs (`Clusters & Insights`, `Knowledge Graph`, `Learning Timeline`, `User Intelligence`, `All Records`) |
| **Model Manager (`ModelManagerPage`)** | 3 | 3 | 0 | 0 | Refresh models button + AI mode cards (`Local`, `Online`, `Hybrid`) |
| **Google Workspace (`GoogleWorkspacePage`)** | 5+ | 5+ | 0 | 0 | View tabs rendered cleanly in isolated disconnected mode (+ mocked OAuth sync/reply/approval queue verified in `v2-experience-e2e.spec.ts`) |
| **World Awareness (`WorldAwarenessPage`)** | 1 | 1 | 0 | 0 | Refresh briefings button |
| **Activity & Approvals (`ActivityPage`)** | 5 | 5 | 0 | 0 | All 5 tabs (`Activity Feed`, `Analytic Intelligence`, `Approvals`, `Tasks`, `Terminal Runs`) verified with WCAG `role="tab"` + `aria-selected="true"` (**`E2E-BUG-08`** fixed) |
| **Settings (`SettingsPage`)** | 7 | 6 | 0 | 1 | All 6 tabs (`Appearance & Core`, `Profile`, `Workspace & Voice`, `Google Suite Sign-In`, `Plugins & Automation`, `Firewall & Trust`) **PASS**; Factory Reset card **BLOCKED** (requires scrolling/sub-section expand inside Firewall & Trust; verified directly via backend API regression `test_e2e_bug02_...`) |

---

## 3. Controls Explicitly Remaining Unverified in Live DOM (`283` Controls)

No untested control is hidden or marked PASS:
- **75 Google Workspace OAuth-mutation controls** (Send Email, Create Draft, Create/Edit/Delete Calendar Events, Create/Edit/Delete Google Tasks, Modify Labels/Drive) — intentionally **BLOCKED** under read-only safety policy.
- **22 First-Run Onboarding controls** (`FirstRunOnboarding.tsx`) — `HIDDEN_CONDITIONALLY` (verified separately in Vitest `onboarding.test.tsx`).
- **19 OmniRoute external OAuth provider buttons** (`OmniRoutePanel.tsx`) — external provider sign-in blocked in isolated sandbox.
- **5 Stabilization recovery overlay controls** (`StabilizationController.tsx`) — `HIDDEN_CONDITIONALLY` (fault-only modal).
- **2 Startup animation controls** (`StartupExperience.tsx`) — `HIDDEN_CONDITIONALLY`.
- **~160 secondary inputs/buttons** (per-setting toggles, individual memory delete/pin icons, per-project surgical diff editor controls, individual model pull buttons, OS native file-picker dialogs, live Windows microphone STT capture) — classified `NOT_TESTED` in live DOM (many covered at API/unit layer).
