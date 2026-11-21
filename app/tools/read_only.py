import subprocess
from pathlib import Path
from typing import Any

from app.projects.analyzer import FilesystemProjectAnalyzer

_IGNORED_DIRECTORIES = {".git", ".venv", "__pycache__", "node_modules"}
_MAX_FILE_BYTES = 1_048_576


def _root(input_data: dict[str, Any]) -> Path:
    return Path(input_data.get("path", ".")).expanduser().resolve()


def _ensure_directory(path: Path) -> None:
    if not path.exists() or not path.is_dir():
        raise ValueError(f"directory does not exist: {path}")


def file_discovery(input_data: dict[str, Any]) -> dict[str, Any]:
    root = _root(input_data)
    _ensure_directory(root)
    pattern = input_data.get("pattern", "*")
    recursive = bool(input_data.get("recursive", True))
    paths = root.rglob(pattern) if recursive else root.glob(pattern)
    files = sorted(
        path.relative_to(root).as_posix()
        for path in paths
        if path.is_file() and not any(part in _IGNORED_DIRECTORIES for part in path.parts)
    )
    return {"root": str(root), "pattern": pattern, "files": files[:1000], "truncated": len(files) > 1000}


def file_read(input_data: dict[str, Any]) -> dict[str, Any]:
    path = Path(input_data["path"]).expanduser().resolve()
    if not path.exists() or not path.is_file():
        raise ValueError(f"file does not exist: {path}")
    max_bytes = min(int(input_data.get("max_bytes", _MAX_FILE_BYTES)), _MAX_FILE_BYTES)
    if max_bytes < 1:
        raise ValueError("max_bytes must be positive")
    data = path.read_bytes()
    truncated = len(data) > max_bytes
    try:
        content = data[:max_bytes].decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("file is not valid UTF-8 text") from exc
    return {"path": str(path), "content": content, "bytes": len(data), "truncated": truncated}


def folder_discovery(input_data: dict[str, Any]) -> dict[str, Any]:
    root = _root(input_data)
    _ensure_directory(root)
    folders = sorted(
        child.name for child in root.iterdir()
        if child.is_dir() and child.name not in _IGNORED_DIRECTORIES
    )
    return {"root": str(root), "folders": folders}


def project_discovery(input_data: dict[str, Any]) -> dict[str, Any]:
    analysis = FilesystemProjectAnalyzer().analyze(str(_root(input_data)))
    return {
        "path": analysis.root_path,
        "repository_root": analysis.repository_root,
        "name": analysis.name,
        "languages": analysis.languages,
        "frameworks": analysis.frameworks,
        "package_managers": analysis.package_managers,
        "is_git_repository": analysis.is_git_repository,
    }


def git_status(input_data: dict[str, Any]) -> dict[str, Any]:
    root = _root(input_data)
    _ensure_directory(root)
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), "status", "--short", "--branch"],
            capture_output=True, text=True, timeout=10, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("git status could not be completed") from exc
    if completed.returncode != 0:
        raise ValueError(completed.stderr.strip() or "path is not a Git repository")
    lines = completed.stdout.splitlines()
    return {"path": str(root), "status": lines, "clean": len(lines) <= 1}


def repository_structure(input_data: dict[str, Any]) -> dict[str, Any]:
    root = _root(input_data)
    _ensure_directory(root)
    max_depth = int(input_data.get("max_depth", 3))
    if max_depth < 0 or max_depth > 10:
        raise ValueError("max_depth must be between 0 and 10")
    entries: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if len(relative.parts) > max_depth + 1 or any(part in _IGNORED_DIRECTORIES for part in relative.parts):
            continue
        entries.append({"path": str(relative), "kind": "directory" if path.is_dir() else "file"})
    return {"root": str(root), "max_depth": max_depth, "entries": entries[:2000],
            "truncated": len(entries) > 2000}
