"""E2E tests for OMNIS v2 Smart Live App Runner (multi-stack imported repos + OMNIS workspaces)."""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from app.runtime.live_app_runner import (
    LiveAppRunner,
    build_sandboxed_env,
    detect_workspace_runtime,
    validate_workspace_boundary,
)


def test_detects_all_supported_runtimes(tmp_path: Path) -> None:
    # 1. OMNIS Full-Stack FastAPI
    ws_omnis = tmp_path / "omnis_app"
    (ws_omnis / "backend").mkdir(parents=True)
    (ws_omnis / "backend" / "server.py").write_text("from fastapi import FastAPI\napp = FastAPI()\n", encoding="utf-8")
    p_omnis = detect_workspace_runtime(ws_omnis)
    assert p_omnis.runtime_type == "omnis_fullstack"

    # 2. Vite / React
    ws_vite = tmp_path / "vite_app"
    ws_vite.mkdir()
    (ws_vite / "package.json").write_text(
        json.dumps({"name": "demo", "scripts": {"dev": "vite"}, "devDependencies": {"vite": "^6.0.0"}}),
        encoding="utf-8",
    )
    p_vite = detect_workspace_runtime(ws_vite)
    assert p_vite.runtime_type == "node_vite"
    assert p_vite.npm_script == "dev"

    # 3. Next.js
    ws_next = tmp_path / "next_app"
    ws_next.mkdir()
    (ws_next / "package.json").write_text(
        json.dumps({"name": "demo", "scripts": {"dev": "next dev"}, "dependencies": {"next": "^15.0.0"}}),
        encoding="utf-8",
    )
    assert detect_workspace_runtime(ws_next).runtime_type == "node_next"

    # 4. Standalone Python FastAPI
    ws_py = tmp_path / "py_fastapi"
    ws_py.mkdir()
    (ws_py / "main.py").write_text("from fastapi import FastAPI\napp = FastAPI()\n", encoding="utf-8")
    p_py = detect_workspace_runtime(ws_py)
    assert p_py.runtime_type == "python_fastapi"
    assert p_py.python_module == "main:app"

    # 5. Static Web App
    ws_static = tmp_path / "static_app"
    ws_static.mkdir()
    (ws_static / "index.html").write_text("<!doctype html><h1>Hello Static</h1>", encoding="utf-8")
    p_static = detect_workspace_runtime(ws_static)
    assert p_static.runtime_type == "static_web"

    # 6. Empty workspace raises ValueError
    ws_empty = tmp_path / "empty"
    ws_empty.mkdir()
    with pytest.raises(ValueError, match="no detectable runnable entrypoint"):
        validate_workspace_boundary(ws_empty)


def test_static_web_app_launches_and_stops_cleanly(tmp_path: Path) -> None:
    ws = tmp_path / "my_static_site"
    ws.mkdir()
    (ws / "index.html").write_text("<!doctype html><html><body>OMNIS_STATIC_OK</body></html>", encoding="utf-8")

    runner = LiveAppRunner()
    try:
        st = runner.start("static-test-1", ws)
        assert st["running"] is True, f"Static web app failed to start: {st}"
        assert st["runtime_type"] == "static_web"
        assert st["url"] is not None
        resp = httpx.get(st["url"], timeout=3.0)
        assert resp.status_code == 200
        assert "OMNIS_STATIC_OK" in resp.text
        # Must NOT create data/live_runner.log inside imported repo
        assert not (ws / "data").exists()
    finally:
        stopped = runner.stop("static-test-1")
        assert stopped["running"] is False
        assert stopped["runtime_type"] == "static_web"


def test_real_travelloop_vite_repo_launches_if_present() -> None:
    travelloop = Path(r"C:\Travelloop")
    if not (travelloop / "package.json").is_file() or not (travelloop / "node_modules").is_dir():
        pytest.skip("C:\\Travelloop not present on this machine")

    runner = LiveAppRunner()
    try:
        idle = runner.status("travelloop-e2e", root_path=travelloop)
        assert idle["running"] is False
        assert idle["runtime_type"] == "node_vite"
        assert idle["runtime_label"] == "Vite / React Dev Server"

        live = runner.start("travelloop-e2e", travelloop)
        assert live["running"] is True, f"Failed to start Travelloop: {live}"
        assert live["url"] is not None
        resp = httpx.get(live["url"], timeout=5.0)
        assert resp.status_code == 200
        assert "<html" in resp.text.lower() or "<!doctype html" in resp.text.lower()
        assert not (travelloop / "data" / "live_runner.log").exists()
    finally:
        stopped = runner.stop("travelloop-e2e")
        assert stopped["running"] is False


def test_sandboxed_env_blocks_secrets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OMNIS_API_TOKEN", "secret-token")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret")
    env = build_sandboxed_env(tmp_path, 8765)
    assert env["PORT"] == "8765"
    assert env["HOST"] == "127.0.0.1"
    assert env["BROWSER"] == "none"
    assert "OMNIS_API_TOKEN" not in env
    assert "OPENAI_API_KEY" not in env
