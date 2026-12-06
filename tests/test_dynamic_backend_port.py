"""Regression tests for dynamic backend port discovery and occupied-port conflict detection."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from scripts.start_backend import PORT_CONFLICT_EXIT_CODE, resolve_bind_port


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_resolve_bind_port_precedence_and_validation(monkeypatch) -> None:
    monkeypatch.delenv("OMNIS_BACKEND_PORT", raising=False)
    monkeypatch.delenv("PORT", raising=False)
    assert resolve_bind_port() == 8000

    monkeypatch.setenv("PORT", "9100")
    assert resolve_bind_port() == 9100

    monkeypatch.setenv("OMNIS_BACKEND_PORT", "43210")
    assert resolve_bind_port() == 43210
    assert resolve_bind_port(cli_port=51234) == 51234

    monkeypatch.setenv("OMNIS_BACKEND_PORT", "not-a-number")
    with pytest.raises(ValueError, match="Invalid OMNIS_BACKEND_PORT"):
        resolve_bind_port()

    with pytest.raises(ValueError, match="between 1 and 65535"):
        resolve_bind_port(cli_port=70000)


def test_start_backend_detects_occupied_port_and_succeeds_on_free_port(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    script_path = repo_root / "scripts" / "start_backend.py"

    # 1. Occupy a local port to simulate another Python/FastAPI service blocking port binding
    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    blocker.bind(("127.0.0.1", 0))
    blocker.listen(1)
    occupied_port = int(blocker.getsockname()[1])

    base_env = os.environ.copy()
    base_env["PYTHONPATH"] = str(repo_root)
    base_env["OMNIS_DATABASE_PATH"] = str(tmp_path / "dynamic_port.db")
    base_env["OMNIS_PROJECTS_ROOT"] = str(tmp_path / "projects")
    base_env["OMNIS_MEMORY_VECTOR_BACKEND"] = "in_memory"
    base_env["OMNIS_OLLAMA_BASE_URL"] = "http://127.0.0.1:19999"

    try:
        conflict_env = base_env.copy()
        conflict_env["OMNIS_BACKEND_PORT"] = str(occupied_port)
        result = subprocess.run(
            [sys.executable, str(script_path)],
            cwd=str(repo_root),
            env=conflict_env,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        assert result.returncode != 0
        combined = (result.stdout or "") + (result.stderr or "")
        assert (
            result.returncode == PORT_CONFLICT_EXIT_CODE
            or "10048" in combined
            or "address already in use" in combined.lower()
            or "PORT_CONFLICT" in combined
        )
    finally:
        blocker.close()

    # 2. Fallback to a dynamically allocated free port -> backend boots and passes /health + /openapi.json
    free_port = _find_free_port()
    fallback_env = base_env.copy()
    fallback_env["OMNIS_BACKEND_PORT"] = str(free_port)
    proc = subprocess.Popen(
        [sys.executable, str(script_path)],
        cwd=str(repo_root),
        env=fallback_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        ready = False
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                break
            try:
                resp = httpx.get(f"http://127.0.0.1:{free_port}/health", timeout=1.0)
                if resp.status_code == 200 and resp.json().get("status") == "ok":
                    spec = httpx.get(f"http://127.0.0.1:{free_port}/openapi.json", timeout=1.0)
                    assert spec.status_code == 200
                    assert spec.json()["info"]["title"] == "OMNIS"
                    ready = True
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.25)
        assert ready, f"Backend failed to start on dynamic port {free_port}"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
