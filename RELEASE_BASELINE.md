# OMNIS RC1 Release Baseline

**Candidate name:** OMNIS RC1
**Baseline status:** **NO-GO — not ready for release**
**Validation date:** 2026-12-05

## Source identity

| Item | Value |
|---|---|
| Source commit used for validation and fresh renderer/Electron build | `0ccac8839edbb293c42681d2f81f7c90ef6cea0c` |
| Branch | `release-candidate/omnis-rc1` |
| Product version | `1.0.0` (`desktop/package.json`, `pyproject.toml`) |
| Release tag | None |
| Worktree at test/build time | Clean (`git status --porcelain` empty) |

The pre-existing worktree was preserved in Git stashes before this validation:
`pre-RC1 worktree snapshot 2026-12-05` and `pre-RC1 generated backend output
snapshot`. These snapshots are not part of this source baseline.

## Test results

| Suite / check | Command | Result |
|---|---|---|
| Backend, local Python 3.14.3 environment | `.venv\Scripts\python.exe -m pytest -q` | **FAIL**, exit 1 — 419 passed, 7 failed, 1 warning |
| Backend on Python 3.11 | `py -3.11 -m pytest -q` | **FAIL before test execution** — `TypeError: 'function' object is not subscriptable` in `app/missions/service.py` while evaluating `list[Goal]` |
| Python 3.11 compile check | `py -3.11 -m compileall -q app tests scripts` | **FAIL**, exit 1 — `SyntaxError: f-string expression part cannot include a backslash` in `app/plugins/core_plugins.py:1068` |
| Frontend unit tests | `npm test -- --run` from `desktop` | **PASS**, exit 0 — 59 passed |
| Full Playwright suite | `npm run test:e2e -- --workers=1` from `desktop` | **FAIL**, exit 1 — 66 passed, 8 failed, 4 skipped |
| Ruff | `.venv\Scripts\ruff.exe check app tests scripts` | **FAIL**, exit 1 — 215 reported issues |

Backend failures on Python 3.14:

- `test_runtime_execute_route_requires_approval_and_handles_missing_runtime`
- `test_runtime_tick_route_prepares_and_executes_sessions`
- `test_autonomous_build_workflows` for portfolio, todo, blog, dashboard, and
  REST API scenarios

The failed acceptance scenarios report missing persisted mission/project
context, generated actions/files, approval records, and verification state.

Playwright failures:

- `exhaustive-stress.spec.ts` — proactive-nudge expectation mismatch
- `persona-simulation.spec.ts` — starter prompt locator timeout
- `proactive-simulation.spec.ts` — dismissed nudge reappears after reload
- `projects.spec.ts` — two failures: expected project heading and task row absent
- `routes.spec.ts` — backend-connected indicator absent
- `tasks-approvals.spec.ts` — two failures: task/approval rows absent

## Build results and artifact provenance

| Build | Result |
|---|---|
| Renderer and Electron TypeScript | **PASS**, `npm run build`, exit 0, on Node `v26.3.0` |
| Vite renderer | 498 modules built; emits a chunk-size warning (609.54 kB JS chunk) |
| Python backend executable | **NOT BUILT from this HEAD** |
| NSIS and portable installers | **NOT BUILT from this HEAD** |

Fresh outputs produced by `npm run build` from source commit
`0ccac8839edbb293c42681d2f81f7c90ef6cea0c`:

| Output | SHA-256 |
|---|---|
| `desktop/dist/index.html` | `8E0506F05DA157F0249EEDD937CE1C4E7D405C7F79E4ACB921C369F514A4CF72` |
| `desktop/dist/assets/index-xRWt3_6s.js` | `5A3F31A1AE8CE4AF4E72D52E182B49DED14EF4E3CA8090F5865155998FC029DF` |
| `desktop/dist-electron/main.js` | `AB9EE2EC71009934B0AC5A7159FDBA38242D9AA74B43CAE0F2E3A9E34F55BBA9` |
| `desktop/dist-electron/preload.js` | `64D2240A1FEE32C04374DACA6529674954D12FFB213594E6ED02461EE2DFE970` |

The current committed HEAD does not contain
`desktop/scripts/build-backend.ps1`, a `build:backend` package script, or an
`extraResources` declaration for the backend executable. Therefore no
source-linked installer or bundled-backend artifact can be certified from
this revision. Existing v1.0.0 files under `desktop/release/` are older,
pre-existing ignored outputs and must not be represented as RC1 artifacts.

## Release decision

**OMNIS RC1 is not prepared for release.** The clean source branch has
reproducible renderer/Electron outputs, but the backend suite, Python 3.11
compatibility, Ruff, and full Playwright suite fail. Backend packaging and
installer provenance are also unverified. Do not tag or distribute this
baseline.

The RC gate can be reconsidered only after the Python 3.11 failures, backend
failures, lint issues, and Playwright failures are resolved in reviewed source
commits, then all suites and packaging are rerun from the resulting HEAD.
