"""OMNIS Managed Live App Runner (Phase 5).

Launches generated full-stack FastAPI applications on a dynamically allocated
free localhost port, monitors process health, supports restart/stop/diagnostics,
works in both dev Python and frozen PyInstaller omnis-backend.exe, and broadcasts
real-time state changes over EventBus SSE so every UI page stays synchronized.
"""
from __future__ import annotations

import os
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


@dataclass
class ManagedAppInstance:
    project_id: str
    root_path: Path
    port: int
    url: str
    process: subprocess.Popen[str]
    started_at: str
    log_path: Path
    last_error: str = ""
    restarts: int = 0


def find_free_localhost_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class LiveAppRunner:
    """Lifecycle manager for generated full-stack FastAPI workspaces."""

    def __init__(self, event_bus: Any = None) -> None:
        self._event_bus = event_bus
        self._instances: dict[str, ManagedAppInstance] = {}
        self._lock = threading.RLock()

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
                inst.last_error = inst.last_error or f"Process exited with code {exit_code}"
            return {
                "project_id": project_id,
                "running": alive,
                "status": "running" if alive else "crashed",
                "port": inst.port,
                "url": inst.url if alive else None,
                "pid": inst.process.pid if alive else None,
                "started_at": inst.started_at,
                "restarts": inst.restarts,
                "log_path": str(inst.log_path),
                "last_error": inst.last_error,
            }

    def list_statuses(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            return {pid: self.status(pid) for pid in list(self._instances)}

    def start(self, project_id: str, root_path: str | Path, *, restart: bool = False) -> dict[str, Any]:
        root = Path(root_path).resolve()
        if not self.is_fullstack_workspace(root):
            raise ValueError(f"Workspace {root} does not contain backend/server.py")

        with self._lock:
            existing = self._instances.get(project_id)
            prev_restarts = existing.restarts if existing else 0
            if existing is not None and existing.process.poll() is None:
                if not restart:
                    return self.status(project_id)
                self.stop(project_id)
                prev_restarts += 1

            port = find_free_localhost_port()
            url = f"http://127.0.0.1:{port}"
            logs_dir = root / "data"
            logs_dir.mkdir(parents=True, exist_ok=True)
            log_path = logs_dir / "live_runner.log"
            env = os.environ.copy()
            env["PORT"] = str(port)
            env["APP_PORT"] = str(port)
            env["PYTHONPATH"] = str(root) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
            cmd = self._build_launch_command(root, port)

            log_file = log_path.open("a", encoding="utf-8")
            log_file.write(f"\n[{datetime.now(UTC).isoformat(timespec='seconds')}] Launching: {' '.join(cmd)}\n")
            log_file.flush()

            proc = subprocess.Popen(
                cmd,
                cwd=str(root),
                env=env,
                stdout=log_file,
                stderr=log_file,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            inst = ManagedAppInstance(
                project_id=project_id,
                root_path=root,
                port=port,
                url=url,
                process=proc,
                started_at=datetime.now(UTC).isoformat(timespec="seconds"),
                log_path=log_path,
                restarts=prev_restarts,
            )
            self._instances[project_id] = inst

        # Wait up to 15s for /health to become ready
        ready = False
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            if inst.process.poll() is not None:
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

        if not ready and inst.process.poll() is None:
            inst.last_error = f"Server did not respond on {url}/health within 15s"

        st = self.status(project_id)
        self._broadcast(project_id, st)
        return st

    def stop(self, project_id: str) -> dict[str, Any]:
        with self._lock:
            inst = self._instances.pop(project_id, None)
        if inst is not None and inst.process.poll() is None:
            inst.process.terminate()
            try:
                inst.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                inst.process.kill()
        st = self.status(project_id)
        self._broadcast(project_id, st)
        return st

    def close(self) -> None:
        with self._lock:
            pids = list(self._instances)
        for pid in pids:
            self.stop(pid)
