"""OMNIS Smart Managed Live App Runner (v2.0 Multi-Stack Sandbox & Process Tree Manager).

Auto-detects and launches both OMNIS-generated full-stack workspaces and imported
repositories on a dynamically allocated free localhost port:
- OMNIS Full-Stack FastAPI (backend/server.py)
- Node.js / Vite / Next.js / React / Express (package.json)
- Standalone Python FastAPI / Flask / Streamlit (main.py, app.py, server.py, app/main.py)
- Static Web Applications (index.html, dist/index.html, public/index.html)

Security & reliability guarantees preserved from v1.x:
- Strict minimal environment allowlist (blocks host secrets, tokens, and OMNIS internals)
- Workspace & symlink boundary enforcement (entrypoint must reside strictly inside workspace)
- Full process-tree lifecycle cleanup (Windows taskkill /T + POSIX process groups/killpg)
- Real-time health monitoring and EventBus SSE synchronization
"""
from __future__ import annotations

import atexit
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

# Strict minimal environment allowlist for managed app subprocesses
_ALLOWED_HOST_ENV_KEYS: frozenset[str] = frozenset({
    "PATH",
    "SYSTEMROOT",
    "TEMP",
    "TMP",
    "TMPDIR",
    "PATHEXT",
    "WINDIR",
    "COMSPEC",
    "HOME",
    "USERPROFILE",
    "APPDATA",
    "LOCALAPPDATA",
    "LANG",
    "LC_ALL",
})

# Path to OMNIS's own source tree — managed apps must NEVER launch from or escape into it
_OMNIS_REPO_APP_DIR: Path = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class RuntimeProfile:
    runtime_type: str
    label: str
    entrypoint: Path
    health_paths: tuple[str, ...]
    startup_timeout: float = 15.0
    static_dir: Path | None = None
    python_module: str | None = None
    npm_script: str | None = None


def _ensure_within_workspace(root: Path, candidate: Path) -> Path:
    resolved = candidate.resolve(strict=True)
    if resolved != root and root not in resolved.parents:
        raise PermissionError(
            f"Symlink boundary violation: {candidate} resolves outside workspace {root}"
        )
    return resolved


def detect_workspace_runtime(root: Path) -> RuntimeProfile:
    """Auto-detect the best runnable runtime for a workspace or imported repository."""
    resolved_root = root.resolve(strict=True)

    # 1. OMNIS Generated Full-Stack FastAPI workspace
    omnis_entry = resolved_root / "backend" / "server.py"
    if omnis_entry.is_file():
        _ensure_within_workspace(resolved_root, omnis_entry)
        return RuntimeProfile(
            runtime_type="omnis_fullstack",
            label="FastAPI Full-Stack",
            entrypoint=omnis_entry,
            health_paths=("/health",),
            startup_timeout=15.0,
        )

    # 2. Node.js / Vite / Next.js / React / Express repository
    pkg_json = resolved_root / "package.json"
    if pkg_json.is_file():
        _ensure_within_workspace(resolved_root, pkg_json)
        try:
            pkg = json.loads(pkg_json.read_text(encoding="utf-8", errors="ignore"))
        except Exception:  # noqa: BLE001
            pkg = {}
        scripts = pkg.get("scripts") if isinstance(pkg.get("scripts"), dict) else {}
        deps = {}
        for dep_key in ("dependencies", "devDependencies"):
            block = pkg.get(dep_key)
            if isinstance(block, dict):
                deps.update(block)

        dev_cmd = str(scripts.get("dev") or "")
        str(scripts.get("start") or "")
        str(scripts.get("preview") or "")

        if "vite" in dev_cmd.lower() or ("vite" in deps and "dev" in scripts):
            return RuntimeProfile(
                runtime_type="node_vite",
                label="Vite / React Dev Server",
                entrypoint=pkg_json,
                health_paths=("/",),
                startup_timeout=25.0,
                npm_script="dev",
            )
        if "next" in dev_cmd.lower() or ("next" in deps and "dev" in scripts):
            return RuntimeProfile(
                runtime_type="node_next",
                label="Next.js Dev Server",
                entrypoint=pkg_json,
                health_paths=("/",),
                startup_timeout=30.0,
                npm_script="dev",
            )
        if "dev" in scripts:
            return RuntimeProfile(
                runtime_type="node_dev",
                label="Node.js Dev Server",
                entrypoint=pkg_json,
                health_paths=("/health", "/"),
                startup_timeout=25.0,
                npm_script="dev",
            )
        if "start" in scripts:
            return RuntimeProfile(
                runtime_type="node_start",
                label="Node.js App Server",
                entrypoint=pkg_json,
                health_paths=("/health", "/"),
                startup_timeout=25.0,
                npm_script="start",
            )
        if "preview" in scripts:
            return RuntimeProfile(
                runtime_type="node_vite",
                label="Vite Preview Server",
                entrypoint=pkg_json,
                health_paths=("/",),
                startup_timeout=20.0,
                npm_script="preview",
            )

    # 3. Standalone Python Web Server (FastAPI / Streamlit / Flask)
    python_candidates = (
        ("main.py", "main:app"),
        ("app.py", "app:app"),
        ("server.py", "server:app"),
        ("app/main.py", "app.main:app"),
    )
    for rel_path, module_ref in python_candidates:
        py_entry = resolved_root / rel_path
        if not py_entry.is_file():
            continue
        _ensure_within_workspace(resolved_root, py_entry)
        try:
            src_head = py_entry.read_text(encoding="utf-8", errors="ignore")[:4000]
        except OSError:
            src_head = ""
        if "FastAPI(" in src_head or "from fastapi" in src_head:
            return RuntimeProfile(
                runtime_type="python_fastapi",
                label="Python FastAPI",
                entrypoint=py_entry,
                health_paths=("/health", "/"),
                startup_timeout=18.0,
                python_module=module_ref,
            )
        if "import streamlit" in src_head or "from streamlit" in src_head:
            return RuntimeProfile(
                runtime_type="python_streamlit",
                label="Python Streamlit",
                entrypoint=py_entry,
                health_paths=("/_stcore/health", "/"),
                startup_timeout=25.0,
            )
        if "Flask(" in src_head or "from flask" in src_head:
            return RuntimeProfile(
                runtime_type="python_flask",
                label="Python Flask",
                entrypoint=py_entry,
                health_paths=("/health", "/"),
                startup_timeout=18.0,
            )

    # 4. Static Web Application (index.html / dist/index.html / public/index.html)
    for static_rel in (".", "dist", "build", "public"):
        static_dir = (resolved_root / static_rel).resolve() if static_rel != "." else resolved_root
        idx_file = static_dir / "index.html"
        if idx_file.is_file():
            _ensure_within_workspace(resolved_root, idx_file)
            return RuntimeProfile(
                runtime_type="static_web",
                label="Static Web App",
                entrypoint=idx_file,
                health_paths=("/",),
                startup_timeout=10.0,
                static_dir=static_dir,
            )

    raise ValueError(
        f"Workspace {resolved_root} has no detectable runnable entrypoint "
        "(expected backend/server.py, package.json, Python web app, or index.html)"
    )


def build_sandboxed_env(root: Path, port: int) -> dict[str, str]:
    """Build a minimal allowlisted environment for a managed application subprocess.

    Blocks all host secrets, API keys, OAuth tokens, and OMNIS internal configuration.
    """
    resolved_root = root.resolve()
    env: dict[str, str] = {}
    for key, value in os.environ.items():
        if key.upper() in _ALLOWED_HOST_ENV_KEYS:
            env[key] = value
    env["PORT"] = str(port)
    env["APP_PORT"] = str(port)
    env["HOST"] = "127.0.0.1"
    env["BROWSER"] = "none"
    env["FLASK_RUN_PORT"] = str(port)
    env["FLASK_RUN_HOST"] = "127.0.0.1"
    env["APP_DATABASE_PATH"] = str(resolved_root / "data" / "app.db")
    # Strictly scope PYTHONPATH to the workspace ONLY (never inherit OMNIS PYTHONPATH)
    env["PYTHONPATH"] = str(resolved_root)
    return env


def validate_workspace_boundary(
    root_path: str | Path,
    *,
    allowed_projects_root: Path | None = None,
) -> Path:
    """Enforce that a workspace and its detected entrypoint stay strictly inside allowed boundaries."""
    raw = Path(root_path)
    if not raw.exists() or not raw.is_dir():
        raise PermissionError(f"Workspace does not exist: {root_path}")
    root = raw.resolve(strict=True)

    # Reject launching OMNIS's own source tree as a managed app
    try:
        overlaps_omnis = (
            root == _OMNIS_REPO_APP_DIR
            or _OMNIS_REPO_APP_DIR in root.parents
            or root in _OMNIS_REPO_APP_DIR.parents
        )
        if overlaps_omnis and (
            root != _OMNIS_REPO_APP_DIR.parent or (root / "app" / "main.py").is_file()
        ):
            raise PermissionError("Generated workspace cannot overlap OMNIS source directory")
    except ValueError:
        pass

    if allowed_projects_root is not None:
        base = allowed_projects_root.resolve()
        if root != base and base not in root.parents:
            raise PermissionError(
                f"Workspace {root} escapes allowed projects root {base}"
            )

    # Validates both entrypoint existence and symlink boundary
    detect_workspace_runtime(root)
    return root


def terminate_process_tree(proc: subprocess.Popen[Any], *, timeout: float = 5.0) -> None:
    """Terminate a managed process AND all of its child/descendant processes."""
    if proc.poll() is not None:
        return
    pid = proc.pid
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception:  # noqa: BLE001
            try:
                proc.terminate()
            except OSError:
                pass
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
                proc.wait(timeout=2)
            except OSError:
                pass
    else:
        my_pgid = os.getpgrp()
        try:
            pgid = os.getpgid(pid)
            if pgid != my_pgid:
                os.killpg(pgid, signal.SIGTERM)
            else:
                proc.terminate()
        except (ProcessLookupError, PermissionError, OSError):
            try:
                proc.terminate()
            except OSError:
                pass
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                pgid = os.getpgid(pid)
                if pgid != my_pgid:
                    os.killpg(pgid, signal.SIGKILL)
                else:
                    proc.kill()
            except (ProcessLookupError, PermissionError, OSError):
                try:
                    proc.kill()
                except OSError:
                    pass
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass


@dataclass
class ManagedAppInstance:
    project_id: str
    root_path: Path
    port: int
    url: str
    process: subprocess.Popen[str]
    started_at: str
    log_path: Path
    runtime_type: str = "omnis_fullstack"
    runtime_label: str = "FastAPI Full-Stack"
    health_state: str = "starting"
    last_error: str = ""
    restarts: int = 0


def find_free_localhost_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _resolve_npm_executable() -> str:
    if os.name == "nt":
        found = shutil.which("npm.cmd") or shutil.which("npm")
    else:
        found = shutil.which("npm")
    if not found:
        raise ValueError("Node.js / npm is not installed on PATH. Install Node.js to launch this repository.")
    return found


class LiveAppRunner:
    """Lifecycle manager for OMNIS-generated workspaces and imported multi-stack repositories."""

    def __init__(self, event_bus: Any = None, *, allowed_projects_root: Path | None = None) -> None:
        self._event_bus = event_bus
        self._allowed_projects_root = allowed_projects_root
        self._instances: dict[str, ManagedAppInstance] = {}
        self._lock = threading.RLock()
        atexit.register(self.close)

    def _broadcast(self, project_id: str, payload: dict[str, Any]) -> None:
        if self._event_bus is None:
            return
        try:
            self._event_bus.publish("project.app_runner.updated", {"project_id": project_id, **payload})
        except Exception:  # noqa: BLE001
            pass

    @staticmethod
    def _build_launch_command(root: Path, port: int, profile: RuntimeProfile | None = None) -> list[str]:
        prof = profile or detect_workspace_runtime(root)

        if prof.runtime_type == "omnis_fullstack":
            if getattr(sys, "frozen", False):
                return [sys.executable, "--run-app", str(root), "--port", str(port)]
            return [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.server:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ]

        if prof.runtime_type in {"node_vite", "node_next", "node_dev", "node_start"}:
            if not (root / "node_modules").is_dir():
                raise ValueError(
                    f"Dependencies not installed in {root} (node_modules missing). "
                    "Run 'npm install' in the repository folder first."
                )
            npm_bin = _resolve_npm_executable()
            script = prof.npm_script or "dev"
            if prof.runtime_type == "node_vite":
                return [npm_bin, "run", script, "--", "--host", "127.0.0.1", "--port", str(port), "--strictPort"]
            if prof.runtime_type == "node_next":
                return [npm_bin, "run", script, "--", "-H", "127.0.0.1", "-p", str(port)]
            return [npm_bin, "run", script]

        if prof.runtime_type == "python_fastapi":
            return [
                sys.executable,
                "-m",
                "uvicorn",
                prof.python_module or "main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ]

        if prof.runtime_type == "python_streamlit":
            return [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                str(prof.entrypoint),
                "--server.address",
                "127.0.0.1",
                "--server.port",
                str(port),
                "--server.headless",
                "true",
            ]

        if prof.runtime_type == "python_flask":
            return [sys.executable, str(prof.entrypoint)]

        if prof.runtime_type == "static_web":
            serve_dir = str(prof.static_dir or root)
            # Use ThreadingTCPServer directly to avoid macOS HTTPServer.server_bind() reverse-DNS (getfqdn) stalls.
            static_srv_code = (
                "import functools, http.server, socketserver, sys\n"
                "class _S(socketserver.ThreadingTCPServer):\n"
                "    allow_reuse_address = True\n"
                "class _H(http.server.SimpleHTTPRequestHandler):\n"
                "    def address_string(self): return self.client_address[0]\n"
                "handler = functools.partial(_H, directory=sys.argv[2])\n"
                "with _S(('127.0.0.1', int(sys.argv[1])), handler) as srv:\n"
                "    srv.serve_forever()\n"
            )
            return [
                sys.executable,
                "-c",
                static_srv_code,
                str(port),
                serve_dir,
            ]

        raise ValueError(f"Unsupported runtime type: {prof.runtime_type}")

    @staticmethod
    def is_fullstack_workspace(root: Path) -> bool:
        return (root / "backend" / "server.py").is_file()

    @staticmethod
    def detect_runtime_info(root_path: str | Path | None) -> dict[str, Any]:
        """Safely inspect a project folder and return its detected runtime metadata without launching."""
        if not root_path:
            return {"detected": False, "runtime_type": None, "runtime_label": None}
        try:
            prof = detect_workspace_runtime(Path(root_path))
            return {
                "detected": True,
                "runtime_type": prof.runtime_type,
                "runtime_label": prof.label,
            }
        except Exception:  # noqa: BLE001
            return {"detected": False, "runtime_type": None, "runtime_label": None}

    def status(self, project_id: str, *, root_path: str | Path | None = None) -> dict[str, Any]:
        with self._lock:
            inst = self._instances.get(project_id)
            if inst is None:
                detected = self.detect_runtime_info(root_path)
                return {
                    "project_id": project_id,
                    "running": False,
                    "status": "stopped",
                    "health_state": "stopped",
                    "runtime_type": detected["runtime_type"],
                    "runtime_label": detected["runtime_label"],
                    "port": None,
                    "url": None,
                    "pid": None,
                    "started_at": None,
                    "restarts": 0,
                    "log_path": None,
                    "last_error": "",
                }
            alive = inst.process.poll() is None
            if not alive:
                exit_code = inst.process.returncode
                inst.health_state = "stopped"
                inst.last_error = inst.last_error or f"Process exited with code {exit_code}"
                return {
                    "project_id": project_id,
                    "running": False,
                    "status": "crashed",
                    "health_state": "stopped",
                    "runtime_type": inst.runtime_type,
                    "runtime_label": inst.runtime_label,
                    "port": inst.port,
                    "url": None,
                    "pid": None,
                    "started_at": inst.started_at,
                    "restarts": inst.restarts,
                    "log_path": str(inst.log_path),
                    "last_error": inst.last_error,
                }
            is_healthy = inst.health_state == "healthy"
            status_label = "running" if is_healthy else inst.health_state
            return {
                "project_id": project_id,
                "running": is_healthy,
                "status": status_label,
                "health_state": inst.health_state,
                "runtime_type": inst.runtime_type,
                "runtime_label": inst.runtime_label,
                "port": inst.port,
                "url": inst.url if is_healthy else None,
                "pid": inst.process.pid,
                "started_at": inst.started_at,
                "restarts": inst.restarts,
                "log_path": str(inst.log_path),
                "last_error": inst.last_error,
            }

    def list_statuses(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            return {pid: self.status(pid) for pid in list(self._instances)}

    def start(self, project_id: str, root_path: str | Path, *, restart: bool = False) -> dict[str, Any]:
        root = validate_workspace_boundary(
            root_path,
            allowed_projects_root=self._allowed_projects_root,
        )
        profile = detect_workspace_runtime(root)

        with self._lock:
            existing = self._instances.get(project_id)
            prev_restarts = existing.restarts if existing else 0
            if existing is not None and existing.process.poll() is None:
                if not restart:
                    return self.status(project_id)
                self.stop(project_id)
                prev_restarts += 1

        # Keep OMNIS-generated logs inside root/data; store imported repo logs in temp dir so we never dirty user git repos
        if profile.runtime_type == "omnis_fullstack":
            logs_dir = root / "data"
            logs_dir.mkdir(parents=True, exist_ok=True)
            log_path = logs_dir / "live_runner.log"
        else:
            logs_dir = Path(tempfile.gettempdir()) / "omnis_live_runner"
            logs_dir.mkdir(parents=True, exist_ok=True)
            safe_id = "".join(ch for ch in project_id if ch.isalnum() or ch in {"-", "_"}) or "app"
            log_path = logs_dir / f"{safe_id}.log"

        inst: ManagedAppInstance | None = None

        for attempt in range(1, 4):
            port = find_free_localhost_port()
            url = f"http://127.0.0.1:{port}"
            env = build_sandboxed_env(root, port)
            cmd = self._build_launch_command(root, port, profile)

            log_file = log_path.open("a", encoding="utf-8")
            log_file.write(
                f"\n[{datetime.now(UTC).isoformat(timespec='seconds')}] "
                f"Launching [{profile.label}] (attempt {attempt}/3): {' '.join(cmd)}\n"
            )
            log_file.flush()

            popen_kwargs: dict[str, Any] = {
                "cwd": str(root),
                "env": env,
                "stdout": log_file,
                "stderr": log_file,
                "text": True,
            }
            if os.name == "nt":
                popen_kwargs["creationflags"] = (
                    getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                )
            else:
                popen_kwargs["start_new_session"] = True

            proc = subprocess.Popen(cmd, **popen_kwargs)
            inst = ManagedAppInstance(
                project_id=project_id,
                root_path=root,
                port=port,
                url=url,
                process=proc,
                started_at=datetime.now(UTC).isoformat(timespec="seconds"),
                log_path=log_path,
                runtime_type=profile.runtime_type,
                runtime_label=profile.label,
                health_state="starting",
                restarts=prev_restarts,
            )
            with self._lock:
                self._instances[project_id] = inst

            ready = False
            exited_early = False
            deadline = time.monotonic() + profile.startup_timeout
            with httpx.Client(trust_env=False, timeout=1.5, follow_redirects=True) as health_client:
                while time.monotonic() < deadline:
                    if inst.process.poll() is not None:
                        exited_early = True
                        inst.last_error = f"{profile.label} exited early with code {inst.process.returncode}"
                        break
                    for health_path in profile.health_paths:
                        try:
                            resp = health_client.get(f"{url}{health_path}")
                            if resp.status_code < 400:
                                ready = True
                                break
                        except httpx.HTTPError:
                            pass
                    if ready:
                        break
                    time.sleep(0.25)

            if ready:
                inst.health_state = "healthy"
                inst.last_error = ""
                break

            if exited_early and attempt < 3:
                try:
                    tail = log_path.read_text(encoding="utf-8", errors="ignore")[-800:].lower()
                except OSError:
                    tail = ""
                if "address already in use" in tail or "10048" in tail or "eaddrinuse" in tail:
                    continue

            if inst.process.poll() is None:
                inst.health_state = "unhealthy"
                inst.last_error = (
                    f"{profile.label} did not respond on {url} within {int(profile.startup_timeout)}s"
                )
            else:
                inst.health_state = "stopped"
            break

        st = self.status(project_id)
        self._broadcast(project_id, st)
        return st

    def stop(self, project_id: str) -> dict[str, Any]:
        with self._lock:
            inst = self._instances.pop(project_id, None)
        if inst is not None and inst.process.poll() is None:
            terminate_process_tree(inst.process, timeout=5.0)
        st = self.status(project_id, root_path=inst.root_path if inst else None)
        self._broadcast(project_id, st)
        return st

    def close(self) -> None:
        with self._lock:
            pids = list(self._instances)
        for pid in pids:
            self.stop(pid)
