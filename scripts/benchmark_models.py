"""OMNIS v1.2 Real Performance Profiler & Local Ollama Benchmark Suite.

Measures actual runtime metrics (zero estimates):
1. Hardware profile (OS, CPU, RAM, VRAM, free disk)
2. Backend cold-start time + warm /health latency (p50/p95)
3. SQLite 200-write/read + online backup + quick_check latency
4. Full-stack workspace synthesis + LiveAppRunner cold start/stop latency
5. Local Ollama model JSON & Python syntax benchmark (when Ollama is running)

Usage:
    python scripts/benchmark_models.py
    python scripts/benchmark_models.py --json-out docs/audits/v1_2_benchmark_results.json
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.cognition.fullstack_synthesis import synthesize_fullstack_workspace
from app.cognition.project_synthesis import OmnisProjectSynthesisEngine
from app.hardware import detect_hardware_profile
from app.infrastructure.sqlite import SQLiteDatabase
from app.runtime.live_app_runner import LiveAppRunner, terminate_process_tree


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def benchmark_backend_startup(tmp_dir: Path) -> dict[str, Any]:
    port = _free_port()
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT)
    env["OMNIS_BACKEND_PORT"] = str(port)
    env["OMNIS_DATABASE_PATH"] = str(tmp_dir / "bench_omnis.db")
    env["OMNIS_PROJECTS_ROOT"] = str(tmp_dir / "projects")
    env["OMNIS_MEMORY_VECTOR_BACKEND"] = "in_memory"
    env["OMNIS_OLLAMA_BASE_URL"] = "http://127.0.0.1:19999"

    t0 = time.perf_counter()
    proc = subprocess.Popen(
        [sys.executable, str(REPO_ROOT / "scripts" / "start_backend.py")],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    cold_ms: float | None = None
    warm_samples: list[float] = []
    try:
        deadline = time.monotonic() + 25.0
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                break
            try:
                r = httpx.get(f"http://127.0.0.1:{port}/health", timeout=1.0)
                if r.status_code == 200:
                    cold_ms = (time.perf_counter() - t0) * 1000.0
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.05)

        if cold_ms is not None:
            with httpx.Client(timeout=2.0) as client:
                for _ in range(20):
                    ts = time.perf_counter()
                    r = client.get(f"http://127.0.0.1:{port}/health")
                    if r.status_code == 200:
                        warm_samples.append((time.perf_counter() - ts) * 1000.0)
    finally:
        terminate_process_tree(proc, timeout=5.0)

    warm_sorted = sorted(warm_samples)
    return {
        "cold_start_ms": round(cold_ms, 1) if cold_ms is not None else None,
        "warm_health_p50_ms": round(statistics.median(warm_sorted), 2) if warm_sorted else None,
        "warm_health_p95_ms": round(warm_sorted[int(len(warm_sorted) * 0.95) - 1], 2) if warm_sorted else None,
        "samples": len(warm_sorted),
    }


def benchmark_sqlite(tmp_dir: Path) -> dict[str, Any]:
    db_path = tmp_dir / "sqlite_bench.db"
    db = SQLiteDatabase(db_path)
    t_init = time.perf_counter()
    db.initialize()
    init_ms = (time.perf_counter() - t_init) * 1000.0

    t_w = time.perf_counter()
    for i in range(200):
        db.create_conversation(f"bench-{i}", "bench-user", f"Benchmark Conversation {i}")
    writes_ms = (time.perf_counter() - t_w) * 1000.0

    t_r = time.perf_counter()
    rows = db.list_conversations("bench-user")
    read_ms = (time.perf_counter() - t_r) * 1000.0

    t_b = time.perf_counter()
    bkp = db.create_backup(label="bench")
    backup_ms = (time.perf_counter() - t_b) * 1000.0

    ok, detail = db.integrity_check()
    version = db.schema_version()
    db.close()
    return {
        "schema_version": version,
        "integrity_ok": ok,
        "integrity_detail": detail,
        "initialize_ms": round(init_ms, 2),
        "writes_200_ms": round(writes_ms, 2),
        "list_200_ms": round(read_ms, 2),
        "rows_verified": len(rows),
        "online_backup_ms": round(backup_ms, 2),
        "backup_size_kb": round(bkp.stat().st_size / 1024.0, 1),
    }


def benchmark_fullstack_and_runner(tmp_dir: Path) -> dict[str, Any]:
    ws = tmp_dir / "bench-app"
    ws.mkdir()
    t_synth = time.perf_counter()
    synthesize_fullstack_workspace(
        ws,
        project_name="BenchFlow ERP",
        objective="Build an inventory and order management platform with suppliers and invoices",
        model_used="benchmark-deterministic",
    )
    synth_ms = (time.perf_counter() - t_synth) * 1000.0

    runner = LiveAppRunner(allowed_projects_root=tmp_dir)
    try:
        t_start = time.perf_counter()
        st = runner.start("bench-proj", ws)
        boot_ms = (time.perf_counter() - t_start) * 1000.0
        health_ok = False
        if st.get("running") and st.get("url"):
            r = httpx.get(f"{st['url']}/health", timeout=2.0)
            health_ok = r.status_code == 200
        t_stop = time.perf_counter()
        runner.stop("bench-proj")
        stop_ms = (time.perf_counter() - t_stop) * 1000.0
    finally:
        runner.close()

    return {
        "synthesis_ms": round(synth_ms, 2),
        "runner_boot_ms": round(boot_ms, 1),
        "runner_health_ok": health_ok,
        "runner_stop_ms": round(stop_ms, 1),
    }


def benchmark_local_ollama(max_models: int = 2) -> dict[str, Any]:
    engine = OmnisProjectSynthesisEngine()
    installed = engine.available_models(force_refresh=True)
    coding_models = [m for m in installed if not engine.is_embedding_model(m)]
    if not engine._last_ollama_reachable or not coding_models:
        return {
            "ollama_reachable": engine._last_ollama_reachable,
            "installed_models": installed,
            "tested": [],
        }

    ranked = engine.rank_coding_models(coding_models)[:max_models]
    tested: list[dict[str, Any]] = []
    for model in ranked:
        # Task 1: Structured JSON response
        t0 = time.perf_counter()
        json_ok = False
        json_err = ""
        try:
            raw_json = engine._call_ollama(
                model=model,
                prompt='Return ONLY a JSON object with keys "app_name" and "entities" (array of 2 strings) for a library tracker.',
                json_mode=True,
                max_tokens=160,
                temperature=0.0,
                stage="planning",
                read_timeout=45.0,
            )
            parsed = json.loads(raw_json)
            json_ok = isinstance(parsed, dict) and "app_name" in parsed
        except Exception as exc:  # noqa: BLE001
            json_err = str(exc)[:140]
        json_ms = (time.perf_counter() - t0) * 1000.0

        # Task 2: Valid Python function generation
        t1 = time.perf_counter()
        py_ok = False
        py_err = ""
        try:
            raw_py = engine._call_ollama(
                model=model,
                prompt="Output ONLY valid Python code (no markdown fences) defining `def add_tax(amount: float, rate: float = 0.1) -> float:`.",
                max_tokens=160,
                temperature=0.0,
                stage="generation",
                read_timeout=45.0,
            )
            cleaned = raw_py.strip()
            if cleaned.startswith("```"):
                cleaned = "\n".join(ln for ln in cleaned.splitlines() if not ln.strip().startswith("```"))
            ast.parse(cleaned)
            py_ok = "def add_tax" in cleaned
        except Exception as exc:  # noqa: BLE001
            py_err = str(exc)[:140]
        py_ms = (time.perf_counter() - t1) * 1000.0

        tested.append({
            "model": model,
            "json_task_ok": json_ok,
            "json_latency_ms": round(json_ms, 1),
            "json_error": json_err,
            "python_task_ok": py_ok,
            "python_latency_ms": round(py_ms, 1),
            "python_error": py_err,
        })

    return {
        "ollama_reachable": True,
        "installed_models": installed,
        "tested": tested,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="OMNIS v1.2 real performance & model benchmark")
    parser.add_argument("--skip-ollama", action="store_true", help="Skip live Ollama model calls")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional JSON output file")
    args = parser.parse_args()

    hw = detect_hardware_profile()
    with tempfile.TemporaryDirectory(prefix="omnis-bench-") as td:
        tmp_path = Path(td)
        report = {
            "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "hardware": hw.as_dict(),
            "backend": benchmark_backend_startup(tmp_path),
            "sqlite": benchmark_sqlite(tmp_path),
            "fullstack_runner": benchmark_fullstack_and_runner(tmp_path),
            "ollama": (
                {"skipped": True} if args.skip_ollama else benchmark_local_ollama(max_models=2)
            ),
        }

    rendered = json.dumps(report, indent=2)
    print(rendered)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(rendered + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
