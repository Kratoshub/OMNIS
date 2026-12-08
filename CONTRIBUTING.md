# Contributing to OMNIS

Thank you for your interest in contributing to **OMNIS**! We welcome bug reports, documentation improvements, tests, and clean pull requests.

## 1. Local Development Setup

### Prerequisites
- **Python 3.11+**
- **Node.js 22.12+**
- **Ollama** (optional for offline/deterministic testing; recommended for live AI synthesis)

### Setup Commands
```powershell
git clone https://github.com/Kratoshub/OMNIS.git
cd OMNIS

# Python backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev,test]"
Copy-Item .env.example .env

# Desktop client
cd desktop
npm install
cd ..
```

## 2. Running Locally
```powershell
# Terminal 1 — FastAPI backend
python scripts/start_backend.py

# Terminal 2 — Electron + Vite desktop UI
cd desktop
npm run dev
```

## 3. Coding Standards & Verification

Before opening a pull request, all verification gates must pass with **0 regressions**:

```powershell
# Python 3.11 bytecode check + Ruff lint
py -3.11 -m compileall -q app tests scripts
ruff check app tests scripts

# Backend test suite
pytest -q

# Desktop unit & component tests
cd desktop
npm test -- --run

# Desktop E2E & WCAG 2.2 AA accessibility suite
npm run test:e2e
```

### Engineering Principles
- **Honesty Over Simulation:** Never hide template fallbacks or present simulated metrics as real runtime data.
- **Python 3.11+ Compatibility:** Avoid Python 3.12+-only syntax (e.g., nested same-quote f-strings).
- **Zero Secrets in Git:** Never commit `.env`, API keys, OAuth tokens, or local databases (`data/`).
- **Small, Focused PRs:** Keep changes scoped, well-tested, and documented.

## 4. Pull Request Process
1. Fork the repository and create a descriptive branch (`feat/...`, `fix/...`, `docs/...`).
2. Add or update unit/integration tests covering your changes.
3. Run the verification commands above and confirm zero regressions.
4. Fill out the Pull Request template clearly, linking any related issues.

## 5. Reporting Issues
Please use our [Bug Report](.github/ISSUE_TEMPLATE/BUG_REPORT.md) or [Feature Request](.github/ISSUE_TEMPLATE/FEATURE_REQUEST.md) templates and include OS version, installed Ollama models, and relevant logs from `%APPDATA%\OMNIS\logs\backend.log`.
