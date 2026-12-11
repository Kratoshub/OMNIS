# Security & Privacy Policy

## 1. Local-First Privacy Architecture
OMNIS is engineered from the ground up to keep your code, prompts, databases, and models strictly on your own machine:
- **Local AI Execution:** All LLM inference and embeddings run locally via [Ollama](https://ollama.com) (`127.0.0.1:11434`). No source code or prompts are sent to third-party cloud LLM APIs by default.
- **Local Data Ownership:** Conversations, workflows, memory, and generated workspaces are stored locally in SQLite (`data/omnis.db` or `%APPDATA%\OMNIS\data\omnis.db`).
- **Zero Telemetry:** OMNIS does not collect analytics, usage metrics, or crash telemetry without explicit user action.

## 2. Security Boundaries
- **Dynamic Localhost Binding:** Both the OMNIS backend and generated Live App Runner servers bind strictly to `127.0.0.1` on dynamically allocated ports.
- **Managed Execution Environment & Workspace Containment:** `LiveAppRunner` launches generated applications with a minimal allowlisted environment (`PATH`, `SYSTEMROOT`, `TEMP`, `TMP`, `PORT`, `APP_PORT`, `APP_DATABASE_PATH`, and workspace-scoped `PYTHONPATH`), blocking all host secrets, API keys, and OMNIS internal configuration. Symlink-safe boundary checks prevent generated workspaces from overlapping OMNIS source directories. *(Honest limitation: generated apps still run under the current desktop user's OS permissions — OS-level container/AppContainer isolation is planned for v2.)*
- **Trusted Terminal Execution & Process Tree Cleanup:** `TerminalExecutionService` validates resolved executable paths against trusted directories (rejecting untrusted paths even with allowlisted filenames), and stopping any generated app, terminal command, or OMNIS itself terminates the entire process tree (`taskkill /PID /T /F` on Windows; `os.killpg` on POSIX).
- **End-to-End Log Secret Redaction:** Both Python logging (`SecretRedactingFilter`) and Electron's `appendBackendLog()` scrub Bearer tokens, API keys, OAuth tokens, and `OMNIS_API_TOKEN` before storing diagnostics or writing to disk.
- **Immutable Acceptance Verification:** Automated repair loops may only patch application implementation code — never delete, weaken, or replace acceptance tests (`requirements_manifest.json` + SHA-256 verification).
- **Prompt Injection Separation:** Uploaded documents, PRDs, and repository snippets are isolated in `<untrusted_data>` boundaries and treated strictly as passive data, never as tool commands.
- **Electron Renderer Isolation:** Runs with `sandbox: true`, `contextIsolation: true`, `nodeIntegration: false`, a strict IPC channel allowlist, sender-origin verification, and relative-path API enforcement.
- **Production Auth Guard:** Setting `OMNIS_ENVIRONMENT=production` (or `staging`) enforces `OMNIS_REQUIRE_AUTHENTICATION=true` and requires a non-empty `OMNIS_API_TOKEN`.
- **Filesystem Tool Scoping:** Automated tool execution is bounded to `OMNIS_TOOL_ALLOWED_ROOTS` and registered project workspaces.
- **Optional Google Suite Integration:** Disabled by default. Only activates when you explicitly configure OAuth credentials, and destructive/external actions require explicit user approval.

## 3. Reporting a Vulnerability
If you discover a security vulnerability in OMNIS:
1. **Do not** open a public GitHub issue with exploit details.
2. Use GitHub's **Private Vulnerability Reporting** ("Security" tab → "Report a vulnerability") or contact the repository maintainer (`sivabalajipilla`) directly.
3. Include reproduction steps, affected version, and potential impact. We aim to acknowledge reports within 48 hours and ship a verified fix promptly.
