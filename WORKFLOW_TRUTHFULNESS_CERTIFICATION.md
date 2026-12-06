# OMNIS Workflow Truthfulness Certification (Phases 1–7)

**Date:** 2026-12-07  
**Branch:** `release-candidate/omnis-rc1`  
**Core Principle:** *Honesty Over Simulation — No fake intelligence, no silent fallbacks, no hidden SaaS templates.*

---

## 1. Verification Results

| Test / Gate | Result |
|---|---|
| `py -3.11 -m compileall -q app tests scripts` | **PASS** (exit 0) |
| `.venv\Scripts\ruff.exe check app tests scripts` | **PASS** (**0 errors**) |
| Backend `pytest` (`454` tests including `tests/test_workflow_truthfulness.py`) | **PASS** (**454/454 passed**, 0 failed) |
| Desktop `Vitest` (`64` tests including `src/test/workflow-truthfulness.test.tsx`) | **PASS** (**64/64 passed**, 0 failed) |
| Playwright E2E (`autonomous-engine`, `iterative-upgrade`, `first-run-onboarding`) | **PASS** (**3/3 passed**, 0 failed) |
| Packaged `OMNIS.exe --smoke-test` (`#root` UI mount) | **PASS** (exit 0) |

## 2. Truthfulness Scenarios Verified

1. **No coding model installed** → `has_coding_model() == False`, `mode == "offline_scaffold"`, explicit **Offline Project Generation Mode** banner rendered in Workflow Center.
2. **Embedding-only models installed (`mxbai-embed-large`, `nomic-embed-text`)** → `has_embedding_model() == True`, `has_coding_model() == False`, `has_reasoning_model() == False`.
3. **Coding & vision models installed (`qwen2.5-coder:7b`, `deepseek-coder`, `codestral`, `llava`)** → `has_coding_model() == True`, `has_vision_model() == True`, `mode == "ai_synthesis"`, **AI Synthesis Mode** badge rendered and offline banner hidden.
4. **Domain-aware offline scaffolds verified with zero SaaS leakage** (`Expense Tracker`, `Task Manager`, `Portfolio`, `Blog`, `Calculator`, `Chat App`, `Inventory`) — every non-SaaS scaffold explicitly asserts `"Offline Scaffold Mode"` is present and `"Transparent Pricing"` / `"Start Free Trial"` are absent.
5. **One-click Model Installation Assistant** — Workflow Center displays recommended coding model name, download size, estimated storage, and triggers `POST /system/onboarding/models/install` on click.

## 3. Updated RC2 Distributables

- **Windows NSIS Installer:** `desktop/release/OMNIS-1.0.0-x64.exe` (`132.34 MB`)
  - **SHA-256:** `63308B4432A0AAACF6F2F869E390C8E38ED3C94A0AC5AE0D6D8F89A6BDA0BD5E`
- **Windows Portable Executable:** `desktop/release/OMNIS-1.0.0-portable-x64.exe` (`119.84 MB`)
  - **SHA-256:** `31D89EE74AD8D557660DAA932E8EAFBD2F508E7D4DF5AC4DC9E35C21A013A0AD`

**Verdict:** **CERTIFIED — 0 REGRESSIONS.**
