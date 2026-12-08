# Phase 6 — Project Structure Report

## Before vs. After (Repository Root)

- **Before:** 28 `.md` files + 17 untracked log/coverage/Pyright/scratch items directly in `C:\OMINS\`.
- **After:** Clean, predictable top-level layout matching production repository standards:

```text
C:\OMINS\
├── app/                       # Production Python 3.11+ backend (34 domain subpackages)
├── assets/                    # Static asset index (README.md -> app/omnis_ui/assets & desktop/build)
├── desktop/                   # Production Electron + React + TypeScript desktop client
├── docs/
│   ├── archive/               # 27 historical sprint/phase reports (moved with git mv)
│   └── audits/                # Production hardening & certification reports
├── scripts/                   # Entrypoints & automation (start_backend.py, acceptance, benchmark)
├── tests/                     # 88 Pytest suites + shared fixtures
├── .env.example               # Grouped, active-only configuration template
├── .gitignore                 # Hardened exclusions for secrets, logs, coverage & builds
├── ARCHITECTURE_OVERVIEW.md   # System topology, runtime flows & boundaries
├── pyproject.toml             # Python 3.11+ packaging, Ruff & Pytest configuration
└── README.md                  # Production onboarding, capabilities, setup & privacy guide
```

## Path Integrity
Updated `scripts/run_autonomous_workflow_acceptance.py` to write acceptance reports and failure logs into `docs/archive/` instead of re-cluttering the repository root.
