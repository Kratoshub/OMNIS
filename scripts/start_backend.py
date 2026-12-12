"""OMNIS local backend launcher with dynamic port support and explicit conflict reporting."""
from __future__ import annotations

import argparse
import asyncio
import errno
import os
import sys

PORT_CONFLICT_EXIT_CODE = 48


def resolve_bind_port(cli_port: int | None = None) -> int:
    if cli_port is not None:
        port = cli_port
    else:
        raw = (
            os.environ.get("OMNIS_BACKEND_PORT")
            or os.environ.get("PORT")
            or "8000"
        ).strip()
        try:
            port = int(raw)
        except ValueError as exc:
            raise ValueError(f"Invalid OMNIS_BACKEND_PORT value: {raw!r}") from exc
    if not (1 <= port <= 65535):
        raise ValueError(f"OMNIS_BACKEND_PORT must be between 1 and 65535, got {port}")
    return port


def _is_port_in_use_error(exc: BaseException) -> bool:
    if isinstance(exc, OSError):
        winerror = getattr(exc, "winerror", None)
        if exc.errno in {errno.EADDRINUSE, 10048} or winerror == 10048:
            return True
    return "10048" in str(exc) or "address already in use" in str(exc).lower()


def run(port: int, host: str = "127.0.0.1") -> None:
    from pathlib import Path

    import uvicorn

    if not getattr(sys, "frozen", False):
        repo_root = str(Path(__file__).resolve().parent.parent)
        if sys.path[:1] != [repo_root]:
            if repo_root in sys.path:
                sys.path.remove(repo_root)
            sys.path.insert(0, repo_root)

    print(f"[omnis-backend] starting on http://{host}:{port}", flush=True)
    config = uvicorn.Config(
        "app.main:app",
        host=host,
        port=port,
        loop="none",
    )
    server = uvicorn.Server(config)
    try:
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            runner.run(server.serve())
    except KeyboardInterrupt:
        print("[omnis-backend] stopped cleanly.", flush=True)
        return
    except SystemExit as exc:
        if exc.code not in (0, None):
            sys.stderr.write(f"[omnis-backend] server exited with code {exc.code}\n")
            sys.stderr.flush()
        raise
    except BaseException as exc:
        if _is_port_in_use_error(exc):
            sys.stderr.write(
                f"[omnis-backend] PORT_CONFLICT: {host}:{port} is already in use ({exc})\n",
            )
            sys.stderr.flush()
            raise SystemExit(PORT_CONFLICT_EXIT_CODE) from exc
        raise


def run_generated_app(app_dir: str, port: int, host: str = "127.0.0.1") -> None:
    """Run a generated full-stack FastAPI workspace using bundled uvicorn/FastAPI."""
    from pathlib import Path

    import uvicorn

    root = Path(app_dir).resolve()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    os.chdir(str(root))
    print(f"[omnis-app-runner] starting {root} on http://{host}:{port}", flush=True)
    config = uvicorn.Config(
        "backend.server:app",
        host=host,
        port=port,
        loop="none",
    )
    server = uvicorn.Server(config)
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(server.serve())


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Start the local OMNIS FastAPI backend.")
    parser.add_argument("--port", type=int, default=None, help="Localhost port to bind.")
    parser.add_argument(
        "--host",
        default=os.environ.get("OMNIS_BACKEND_HOST", "127.0.0.1"),
        help="Host address to bind (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--run-app",
        default=None,
        help="Run a generated full-stack FastAPI workspace directory instead of OMNIS core.",
    )
    args = parser.parse_args(argv)
    port = resolve_bind_port(args.port)
    if args.run_app:
        run_generated_app(args.run_app, port, host=args.host)
        return
    run(port, host=args.host)


if __name__ == "__main__":
    main()
