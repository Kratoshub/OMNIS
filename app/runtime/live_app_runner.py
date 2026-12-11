"""OMNIS Managed Live App Runner (v1.1 Hardened Sandbox & Process Tree Manager).

Launches generated full-stack FastAPI applications on a dynamically allocated
free localhost port with:
- Strict minimal environment allowlist (blocks host secrets, tokens, and OMNIS internals)
- Workspace & symlink boundary enforcement (server entrypoint must reside inside workspace)
- Full process-tree lifecycle cleanup (Windows taskkill /T + POSIX process groups/killpg)
- Real-time health monitoring and EventBus SSE synchronization
"""
from __future__ import annotations

import atexit
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

# Phase 4: Strict minimal environment allowlist for generated apps
_ALLOWED_HOST_ENV_KEYS: frozenset[str] = frozenset({
    "PATH",
    "SYSTEMROOT",
    "TEMP",
    "TMP",
    "PATHEXT",
    "WINDIR",
    "HOME",
    "LANG",
    "LC_ALL",
})

# Path to OMNIS's own source tree — generated apps must NEVER launch from or escape into it
_OMNIS_REPO_APP_DIR: Path = Path(__file__).resolve().parents[1]


def build_sandboxed_env(root: Path, port: int) -> dict[str, str]:
    """Build a minimal allowlisted environment for a generated application subprocess.

    Blocks all host secrets, API keys, OAuth tokens, and OMNIS internal configuration.
    """
    resolved_root = root.resolve()
    env: dict[str, str] = {}
    for key, value in os.environ.items():
        if key.upper() in _ALLOWED_HOST_ENV_KEYS:
            env[key] = value
    env["PORT"] = str(port)
    env["APP_PORT"] = str(port)
    env["APP_DATABASE_PATH"] = str(resolved_root / "data" / "app.db")
    # Strictly scope PYTHONPATH to the generated workspace ONLY (never inherit OMNIS PYTHONPATH)
    env["PYTHONPATH"] = str(resolved_root)
    return env


def validate_workspace_boundary(
    root_path: str | Path,
    *,
    allowed_projects_root: Path | None = None,
) -> Path:
    """Enforce that a generated workspace and its entrypoint stay strictly inside allowed boundaries."""
    raw = Path(root_path)
    if not raw.exists() or not raw.is_dir():
        raise PermissionError(f"Workspace does not exist: {root_path}")
    root = raw.resolve(strict=True)

    # Reject launching OMNIS's own source tree as a generated app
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

    entrypoint = root / "backend" / "server.py"
    if not entrypoint.is_file():
        raise ValueError(f"Workspace {root} does not contain backend/server.py")

    resolved_entry = entrypoint.resolve(strict=True)
    if root not in resolved_entry.parents:
        raise PermissionError(
            f"Symlink boundary violation: {entrypoint} resolves outside workspace {root}"
        )
    return root


def terminate_process_tree(proc: subprocess.Popen[Any], *, timeout: float = 5.0) -> None:
    """Phase 5: Terminate a managed process AND all of its child/descendant processes."""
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
    health_state: str = "starting"
    last_error: str = ""
    restarts: int = 0


def find_free_localhost_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class LiveAppRunner:
    """Lifecycle manager for generated full-stack FastAPI workspaces."""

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
        except Exception:  # noqa: BLE001, S110
            pass

    @staticmethod
    def _build_launch_command(root: Path, port: int) -> list[str]:
        if getattr(sys, "frozen", False):
            # Inside packaged omnis-backend.exe: delegate via --run-app so no system Python is needed!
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

    @staticmethod
    def is_fullstack_workspace(root: Path) -> bool:
        return (root / "backend" / "server.py").is_file()

    def status(self, project_id: str) -> dict[str, Any]:
        with self._lock:
            inst = self._instances.get(project_id)
            if inst is None:
                return {
                    "project_id": project_id,
                    "running": False,
                    "status": "stopped",
                    "health_state": "stopped",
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
                    "port": inst.port,
                    "url": None,
                    "pid": None,
                    "started_at": inst.started_at,
                    "restarts": inst.restarts,
                    "log_path": str(inst.log_path),
                    "last_error": inst.last_error,
                }
            is_healthy = inst.health_state == "healthy"
            status_label = (
                "running"
                if is_healthy
                else inst.health_state
            )
            return {
                "project_id": project_id,
                "running": is_healthy,
                "status": status_label,
                "health_state": inst.health_state,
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

        with self._lock:
            existing = self._instances.get(project_id)
            prev_restarts = existing.restarts if existing else 0
            if existing is not None and existing.process.poll() is None:
                if not restart:
                    return self.status(project_id)
                self.stop(project_id)
                prev_restarts += 1

        # Finding 08: Retry up to 3 times with fresh free ports if a port-bind race occurs
        logs_dir = root / "data"
        logs_dir.mkdir(parents=True, exist_ok=True)
        log_path = logs_dir / "live_runner.log"
        inst: ManagedAppInstance | None = None

        for attempt in range(1, 4):
            port = find_free_localhost_port()
            url = f"http://127.0.0.1:{port}"
            # Managed Execution Environment: minimal allowlisted env (blocks host secrets/tokens)
            env = build_sandboxed_env(root, port)
            cmd = self._build_launch_command(root, port)

            log_file = log_path.open("a", encoding="utf-8")
            log_file.write(
                f"\n[{datetime.now(UTC).isoformat(timespec='seconds')}] "
                f"Launching (attempt {attempt}/3): {' '.join(cmd)}\n"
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
                health_state="starting",
                restarts=prev_restarts,
            )
            with self._lock:
                self._instances[project_id] = inst

            # Wait up to 15s for /health to become ready
            ready = False
            exited_early = False
            deadline = time.monotonic() + 15.0
            while time.monotonic() < deadline:
                if inst.process.poll() is not None:
                    exited_early = True
                    inst.last_error = f"Generated server exited early with code {inst.process.returncode}"
                    break
                try:
                    resp = httpx.get(f"{url}/health", timeout=1.0)
                    if resp.status_code == 200:
                        ready = True
                        break
                except httpx.HTTPError:
                    pass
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
                if "address already in use" in tail or "10048" in tail:
                    continue

            if inst.process.poll() is None:
                inst.health_state = "unhealthy"
                inst.last_error = f"Server did not respond on {url}/health within 15s"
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
        st = self.status(project_id)
        self._broadcast(project_id, st)
        return st

    def close(self) -> None:
        with self._lock:
            pids = list(self._instances)
        for pid in pids:
            self.stop(pid)
