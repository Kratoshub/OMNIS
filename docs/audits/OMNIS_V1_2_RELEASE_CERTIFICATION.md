# OMNIS v1.2.0 — Release & Reliability Certification Report

**Release:** `v1.2.0`  
**Date:** `2026-12-09`  
**Certification Verdict:** **CERTIFIED FOR PUBLIC RELEASE (with documented external-QA caveats & limitations)**  
**Critical Blockers Remaining:** `0`

---

## 1. Real Measured Benchmarks (`scripts/benchmark_models.py`)

Measured on `2026-12-09` on a real Windows 11 machine (`Intel Core Ultra 9 285H`, `16 threads`, `31.4 GB RAM`, `NVIDIA GeForce RTX 5070 Laptop GPU 8 GB VRAM`). **Zero estimated values.**

| Subsystem / Metric | Measured Result | Status |
| :--- | :--- | :---: |
| **Backend Cold Start** (`scripts/start_backend.py` → `/health` 200 OK) | `3,272.6 ms` | Pass |
| **Backend Warm `/health` Latency** (20 samples) | p50: `0.91 ms` · p95: `1.27 ms` | Pass |
| **SQLite Schema Init & v2 Migrations** (`WAL` + `busy_timeout=10000`) | `10.06 ms` (`schema_version=2`, `quick_check=ok`) | Pass |
| **SQLite 200 Conversation Writes / 200 Reads** | `27.37 ms` write · `0.56 ms` read | Pass |
| **SQLite Online Atomic Backup** (`784 KB`) | `7.42 ms` | Pass |
| **Full-Stack Workspace Synthesis** | `17.28 ms` | Pass |
| **LiveAppRunner Cold Boot → `/health` 200 OK** | `713.8 ms` | Pass |
| **LiveAppRunner Process-Tree Stop** (`taskkill /T /F`) | `253.9 ms` | Pass |
| **Local Ollama `qwen2.5-coder:14b`** (JSON + Python syntax) | JSON: **PASS** (`11.97 s`) · Python: **PASS** (`3.54 s`) | Pass |
| **Local Ollama `deepseek-r1:14b`** (JSON + Python syntax) | JSON: **PASS** (`46.43 s`) · Python: **PASS** (`44.42 s`) | Pass |

---

## 2. Category Scorecard (Honest Assessment)

| Category | Score | Verified Evidence |
| :--- | :---: | :--- |
| **Installation & First-Run** | **8.5 / 10** | Automatic Windows Ollama install/start, automatic missing/partial model pulls, NSIS `deleteAppDataOnUninstall: false`, packaged `OMNIS.exe` smoke test. *(External fresh Windows 10 QA pending)* |
| **Application Stability** | **8.5 / 10** | Electron `uncaughtException` & `unhandledRejection` guards, React error boundary, process-tree cleanup, concurrent WAL write stress verified. *(Multi-hour soak test pending external QA)* |
| **AI & Ollama Reliability** | **9.0 / 10** | Bounded per-stage/global deadlines (`TIMED_OUT`), user cancellation, honest Offline Scaffold Mode, measured local Ollama JSON & Python syntax benchmarks. |
| **Workflow & App Generation** | **9.0 / 10** | Immutable acceptance tests (`requirements_manifest.json`), transactional rollback (`workspace_manifest.json`), verified stop→restart SQLite data persistence on live generated apps. |
| **Security & Privacy** | **8.5 / 10** | Minimal env allowlist, symlink-safe workspace containment, Electron `sandbox: true` + IPC allowlist, `<untrusted_data>` prompt-injection delimiters, automatic log secret redaction. |
| **Database Integrity & Recovery** | **9.0 / 10** | Versioned `schema_migrations`, `WAL` + `busy_timeout`, atomic online backup/restore, non-destructive corrupt-DB quarantine (`.corrupt-*.bak`), pre-restore corruption rejection. |
| **Performance** | **8.5 / 10** | Sub-millisecond warm API, ~3.3s backend cold start, ~0.71s generated app boot, repeatable `scripts/benchmark_models.py` profiler. |
| **UI / UX Consistency** | **8.5 / 10** | Per-page `? Guide` tours, local-timezone notifications, live download telemetry, 64/64 Vitest UI tests passing. |
| **Documentation & Delivery** | **9.0 / 10** | Updated `README.md`, `SECURITY.md`, `CHANGELOG.md`, `docs/RECOVERY_GUIDE.md`, `docs/audits/OMNIS_V1_2_DEFECT_REGISTER.md`, SHA-256 checksums, zero stale version refs. |
| **Testing & QA** | **9.0 / 10** | Automated backend unit/integration/security/recovery suite, 64 Vitest desktop tests, 4 Playwright E2E specs, 0 Ruff lint errors, green GitHub Actions CI. |

---

## 3. Honest Caveats & Remaining External QA

1. **Fresh Windows 10 Testing:** Verified locally on Windows 11 (AMD64); fresh Windows 10 installation remains pending an external Windows 10 test machine.
2. **Multi-Hour Soak Sessions:** Rapid concurrent write/restart stress cycles passed locally; multi-hour unattended soak testing is recommended during community RC testing.
3. **OS-Level Process Isolation:** Generated apps run under the current unprivileged desktop user with a minimal allowlisted environment and strict workspace entrypoint checks, not inside a Docker container or VM.
4. **Windows Code Signing:** Installers remain unsigned until a signing certificate is provisioned; SHA-256 checksums are published with every release.
