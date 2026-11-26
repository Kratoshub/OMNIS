"""Run the OMNIS benchmark against a local Ollama model.

    python scripts/run_benchmark.py --model llama3:8b
    python scripts/run_benchmark.py --model qwen2.5-coder:7b --categories coding tool_call

Writes reports/benchmarks/<model>-<timestamp>.{json,md}.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.benchmarks import load_tasks, run_benchmark  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.infrastructure.ollama import OllamaModelProvider  # noqa: E402


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="Ollama model tag, e.g. llama3:8b")
    parser.add_argument("--categories", nargs="*", help="limit to these categories")
    parser.add_argument("--tiers", nargs="*", default=["standard", "hard"],
                        help="task tiers to run (standard, hard)")
    parser.add_argument("--max-tokens", type=int, default=512)
    args = parser.parse_args()

    settings = get_settings()
    provider = OllamaModelProvider(settings.ollama_base_url, settings.ollama_timeout_seconds)
    try:
        available = await provider.available_models()
    except Exception as exc:  # noqa: BLE001
        print(f"Cannot reach Ollama at {settings.ollama_base_url}: {exc}", file=sys.stderr)
        return 2
    if args.model not in available:
        print(f"Model {args.model!r} is not pulled. Available: {sorted(available)}", file=sys.stderr)
        return 2

    tasks = load_tasks(
        categories=set(args.categories) if args.categories else None, tiers=set(args.tiers),
    )
    print(f"Running {len(tasks)} tasks on {args.model} ...")
    report = await run_benchmark(provider, args.model, tasks, args.max_tokens)

    out_dir = ROOT / "reports" / "benchmarks"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{re.sub(r'[^A-Za-z0-9._-]+', '_', args.model)}-{datetime.now():%Y%m%d-%H%M%S}"
    (out_dir / f"{stem}.json").write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
    (out_dir / f"{stem}.md").write_text(report.to_markdown(), encoding="utf-8")
    print(report.to_markdown())
    print(f"Saved to {out_dir / stem}.(json|md)")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
