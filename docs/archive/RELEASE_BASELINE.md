# OMNIS RC1 Release Baseline

**Candidate name:** OMNIS RC1
**Baseline status:** **NO-GO — not ready for release**
**Validation date:** 2026-12-05

## Source identity

| Item | Value |
|---|---|
| Source commit used for backend/frontend/Playwright validation | `0ccac8839edbb293c42681d2f81f7c90ef6cea0c` |
| Branch | `release-candidate/omnis-rc1` |
| Branch HEAD at this report refresh | `0452649ac939ce2c46ad7ae3255862dc49661f37` (documentation-only baseline commit) |
| Product version | `1.0.0` (`desktop/package.json`, `pyproject.toml`) |
| Release tag | None |
| Worktree at test time and report refresh | Clean (`git status --porcelain` empty) |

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
`0ccac8839edbb293c42681d2f81f7c90ef6cea0c` had the hashes below. After the
documentation-only commit `0452649`, `npm run build` was run again on that
HEAD; the outputs had the same hashes.

| Output | SHA-256 |
|---|---|
| `desktop/dist/index.html` | `8E0506F05DA157F0249EEDD937CE1C4E7D405C7F79E4ACB921C369F514A4CF72` |
| `desktop/dist/assets/index-Po7WWTJq.css` | `392E3F40217216F335B0FF90A53937207E0F05BE122759802058D349AE6BF918` |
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

## Current repository and release state

This section is an update to the original baseline. At the start of this
refresh, the checked-out branch was `release-candidate/omnis-rc1`, HEAD was
`0452649ac939ce2c46ad7ae3255862dc49661f37`, and `git status --porcelain`
reported zero entries. HEAD contains the report-only commit
`docs(release): record OMNIS RC1 baseline`; the tested application source
remains the parent source snapshot `0ccac8839edbb293c42681d2f81f7c90ef6cea0c`.
The working tree was not reset or cleaned destructively.

No tag exists. The branch is a clean validation branch, not an approved RC1
release. No code fixes from the preserved worktree were brought into this
branch. A green run previously reported on the dirty worktree (448 backend
passes, 75 Playwright passes, and 4 live-model passes) is not evidence for the
clean source commit above.

### Validation environment and unavailable certification hosts

The host reported Python 3.14.6 system-wide and Python 3.14.3 in `.venv`,
Node.js v26.3.0, and npm 11.8.0. Python 3.11 is installed and was tested, but
its compile/import checks fail as documented below. At this report refresh,
`docker`, `vmrun`, and the Hyper-V `Get-VM` command were unavailable. This
environment therefore did not provide a clean Windows VM for installer,
upgrade, or uninstall certification. Those items are unverified, not passed.

## Work preserved outside the RC branch

Two stashes preserve the prior uncommitted state:

| Stash | Contents |
|---|---|
| `stash@{1}` — `pre-RC1 worktree snapshot 2026-12-05` | Previous source, tests, configuration and reports; stash summary: 236 files changed, 38,664 insertions, 498 deletions. |
| `stash@{0}` — `pre-RC1 generated backend output snapshot` | PyInstaller backend bundle and its dependency files; stash summary includes 398 files. This is generated output, not proof of an artifact built from the RC source commit. |

The earlier cleanup-plan inventory, prior reports and uncommitted source/test
files were included in the preserved worktree snapshot. Notable added
deliverables in that snapshot:

```text
BLOCKER_ANALYSIS.md
CANONICAL_FLOW.md
CLEAN_INSTALL_REPORT.md
DATABASE_MIGRATION_PLAN.md
DETERMINISTIC_TEST_REPORT.md
FAILURE_ANALYSIS.md
FINAL_GO_DECISION.md
FINAL_RELEASE_CERTIFICATION.md
FIX_REPORT.md
GO_LIVE_CHECKLIST.md
INSTALLATION_VALIDATION.md
LIVE_MODEL_CERTIFICATION.md
MEMORY_SCALING_PLAN.md
MODEL_DOWNLOAD_CERTIFICATION.md
PERSISTENCE_REPORT.md
RELEASE_BLOCKERS.md
RELEASE_CERTIFICATION.md
RELEASE_PROVENANCE.md
RELIABILITY_FIX_REPORT.md
REPOSITORY_CLEANUP_PLAN.md
SECURITY_AUDIT.md
UNINSTALL_VALIDATION.md
UPGRADE_REPORT.md
```

Three notable untracked source/tool files in that snapshot were
`desktop/e2e/chat-pdf-workflows-projects.spec.ts`,
`desktop/scripts/build-backend.ps1`, and
`tests/test_chat_attachments_and_os_sync.py`. The snapshot also contained
tracked production/test/config edits; see the preserved cleanup-plan inventory
before restoring or staging any of them. Do not apply either stash wholesale
to the RC branch.

For recovery, the local patch and status inventory were saved outside the
repository at:

```text
C:\Users\OMEN\AppData\Local\Temp\omnis-rc1-prep.patch
C:\Users\OMEN\AppData\Local\Temp\omnis-rc1-prep-status.txt
```

## Generated files and artifacts currently present

| Path / files | Current state | Provenance |
|---|---|---|
| `RELEASE_BASELINE.md` | Tracked in the report-only baseline commit | Requested release report |
| `desktop/dist/index.html` | Present, 461 bytes | Rebuilt from clean branch HEAD; SHA-256 above |
| `desktop/dist/assets/index-Po7WWTJq.css` | Present, 87,401 bytes | Rebuilt from clean branch HEAD; SHA-256 above |
| `desktop/dist/assets/index-xRWt3_6s.js` | Present, 609,538 bytes | Rebuilt from clean branch HEAD; SHA-256 above |
| `desktop/dist-electron/main.js` | Present, 15,189 bytes | Rebuilt from clean branch HEAD; SHA-256 above |
| `desktop/dist-electron/preload.js` | Present, 1,353 bytes | Rebuilt from clean branch HEAD; SHA-256 above |
| `desktop/test-results/` | 11 files, including `.last-run.json` and `19-page-live-audit.json` | Generated by the failed full Playwright run; ignored |
| `desktop/backend-dist/` | Old backend bundle remains locally; `omnis-backend.exe` is 9,718,810 bytes, timestamp 2026-12-04 18:44:44, SHA-256 `AB477A08A7A292F652BB19EE3F144784E6DDA5A90A05F330E6ABADB7DEDCBB7F` | Pre-existing output from the dirty worktree; not built from current HEAD |
| `desktop/release/` | 504 files, including old 0.1.0 and 1.0.0 package outputs and unpacked application | Pre-existing ignored output; not an RC1 build |
| `build/lib/app/projects/` | 8 copied files remain locally | Old generated package copy; ignored by the broad `projects/` rule and not an RC artifact |

The existing v1.0.0 installers remain untrusted for RC1:

| Existing file | Size | Last modified | SHA-256 | Signature |
|---|---:|---|---|---|
| `desktop/release/OMNIS-1.0.0-x64.exe` | 136,160,172 bytes | 2026-12-04 18:56:36 | `0A6A9895F991A909085B5CE66AAC0F7A582547D8C0ABAEAEA29AD7F21E9330F6` | Not signed |
| `desktop/release/OMNIS-1.0.0-portable-x64.exe` | 123,178,416 bytes | 2026-12-04 18:59:13 | `8912C310E22256C239A3854B5E7B274EC34C9ED8186EC2EA4A03CF945381E460` | Not signed |

Those timestamps precede the clean-HEAD build. They must not be renamed or
promoted as RC1 artifacts. The existing backend bundle and installer files
were not rebuilt or altered during this report refresh.

## Detailed remaining work

### P0 — source correctness and test gates

1. **Python 3.11 syntax:** repair the f-string expression in
   `app/plugins/core_plugins.py:1068` that prevents `compileall` from
   completing.
2. **Python 3.11 import/runtime compatibility:** correct the `MissionService`
   annotation failure at `app/missions/service.py:37`; the class method named
   `list` shadows the built-in type used by `list[Goal]` on this interpreter.
3. **Backend suite:** investigate and fix the two runtime route failures and
   five autonomous acceptance scenarios. Rerun the complete suite on Python
   3.11, not only the newer interpreter.
4. **Playwright:** resolve all eight failures listed above, then rerun the
   complete suite with exit code 0. The four default skips are gated
   live-model scenarios; rerun the live-model suite on the same candidate
   source and record its exit code.
5. **Lint:** resolve the 215 Ruff findings and rerun the repository's CI lint
   command. Ensure the CI dependency installation actually installs Ruff
   from the committed dependency groups.

### P1 — build and release provenance

6. Add and review a committed backend build recipe and packaging resource
   configuration. Current HEAD's Electron startup expects a bundled backend,
   but its package metadata does not declare the backend resource, and the
   backend build script exists only in the stash.
7. Build the backend, unpacked app, NSIS installer and portable package from
   one reviewed source commit in a clean output location. Record hashes and
   verify that each artifact contains the expected backend executable.
8. Run packaged startup and installation checks on a clean Windows machine.
   The existing local bundle does not replace this check.
9. Verify Ollama detection, model availability/download/recovery, and
   user-data persistence across restart and upgrade. Verify documented
   uninstall behavior.
10. Establish release provenance and signing availability. Create a tag only
    after the source and artifact hashes correspond and every required gate
    is green.

### P2 — closeout and maintainability

11. Reconcile historical reports with the eventual candidate evidence. Keep
    older snapshots identifiable as history; do not merge their green counts
    with results from another commit.
12. Review the broad ignore patterns, including the root `build/` output,
    ignored Pyright configuration, and `projects/` matching the generated
    `build/lib/app/projects/` subtree.
13. After all source changes are reviewed, selectively restore from the
    stashes, commit only approved source/test/config/report files, rerun the
    full gates at that commit, and verify a clean worktree before tagging.

## Final status

**OMNIS RC1 remains NO-GO.** Repository cleanliness is satisfied on the
validation branch, and the renderer/Electron build is reproducible. The
backend, Python 3.11, Ruff and complete Playwright gates are red; no
source-linked backend executable or installer has been produced. Stashed work
is preserved for selective review, and no release tag has been created.
