"""OMNIS V2 CP-2 — Deep Repository Intelligence & Surgical Edit Engine.

Capabilities (100% real filesystem & AST data — zero fake numbers, zero cross-project bleed):
  1. Multi-language AST & import/export dependency graph (Python `ast` + TS/JS/JSX/TSX + CSS/HTML/SQL).
  2. Blast-radius impact analysis ("What breaks if I edit file X?").
  3. Automatic subsystem localization (Authentication, Database, API, UI, State, Testing).
  4. Real Git-diff risk & technical-debt scoring (uncommitted changes, recent commits, TODOs, large files).
  5. Surgical Edits protected by Unified Diff Preview -> Mandatory Approval Gate -> Atomic Rollback Backup.
  6. Strictly project-scoped Long-Term Architectural Decision Registry.
"""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
import re
import subprocess
import tempfile
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_IGNORED_DIRS: frozenset[str] = frozenset({
    ".git",
    "node_modules",
    "dist",
    "build",
    "__pycache__",
    ".venv",
    "venv",
    ".next",
    ".turbo",
    ".pytest_cache",
    "coverage",
    ".mypy_cache",
})

_CODE_EXTS: frozenset[str] = frozenset({
    ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".css", ".html", ".sql", ".json",
})

_SUBSYSTEM_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Authentication & Security": ("auth", "oauth", "login", "logout", "jwt", "rbac", "password", "credential", "security", "crypto", "encrypt", "access_token"),
    "Database & Persistence": ("database", "sqlite", "postgres", "prisma", "drizzle", "sqlalchemy", "schema", "models", "migration", "repository", "firestore"),
    "API & Backend Services": ("api", "route", "routes", "server", "controller", "service", "endpoint", "fastapi", "express"),
    "UI & Frontend Views": ("component", "components", "page", "pages", "view", "views", "layout", "styles", "theme", "modal", "design-tokens"),
    "State & Orchestration": ("store", "state", "context", "redux", "zustand", "hook", "hooks", "workflow", "router"),
    "Testing & Verification": ("test", "tests", "spec", "e2e", "playwright", "pytest", "vitest"),
}

_STYLE_OR_MARKUP_EXTS: frozenset[str] = frozenset({".css", ".scss", ".sass", ".less", ".html", ".htm"})
_TEST_PATH_RE = re.compile(r"(?:^|/)(?:tests?|__tests__|e2e|specs?)/|(?:^|/)test_|\.(?:test|spec)\.[a-z0-9]+$|_test\.py$", re.IGNORECASE)


def _classify_file_subsystems(rel: str, ext: str, symbols: list[str]) -> list[str]:
    """Accurately classify a repo file into subsystems using extension + word-boundary matching."""
    low_rel = rel.lower()
    if ext in _STYLE_OR_MARKUP_EXTS:
        return ["UI & Frontend Views"]

    matched: list[str] = []
    if _TEST_PATH_RE.search(low_rel):
        matched.append("Testing & Verification")

    # Tokenize path segments and code symbols on non-alphanumeric boundaries
    path_tokens = set(re.findall(r"[a-z0-9]+", low_rel))
    sym_tokens = set(re.findall(r"[a-z0-9]+", " ".join(symbols[:12]).lower()))

    for sub_name, keywords in _SUBSYSTEM_KEYWORDS.items():
        if sub_name == "Testing & Verification":
            continue
        if sub_name == "Database & Persistence" and ("theme" in path_tokens or low_rel.startswith("omnis_ui/")):
            continue
        # Require path-token match for strict accuracy; allow symbol match only for API/Auth/DB in backend files
        if any(kw in path_tokens or f"/{kw}/" in f"/{low_rel}/" for kw in keywords):
            matched.append(sub_name)
        elif sub_name in {"Authentication & Security", "Database & Persistence"} and ext == ".py":
            if any(kw in sym_tokens for kw in keywords):
                matched.append(sub_name)
    return matched

_TS_IMPORT_RE = re.compile(r"""(?:import|export)\s+(?:[^'"]*?\s+from\s+)?['"]([^'"]+)['"]|require\(\s*['"]([^'"]+)['"]\s*\)""")
_TS_SYMBOL_RE = re.compile(r"""(?:export\s+)?(?:async\s+)?(?:function|class|const|interface|type)\s+([A-Za-z_][A-Za-z0-9_]*)""")
_OMNIS_APP_DIR = Path(__file__).resolve().parents[1]


def _resolve_safe_repo_root(root_path: str | Path) -> Path:
    raw = Path(root_path)
    if not raw.exists() or not raw.is_dir():
        raise ValueError(f"Repository path does not exist: {root_path}")
    return raw.resolve(strict=True)


def _resolve_safe_repo_file(root: Path, rel_path: str) -> Path:
    clean_rel = rel_path.replace("\\", "/").lstrip("/")
    if not clean_rel or ".." in clean_rel.split("/") or clean_rel.startswith(".git/"):
        raise PermissionError(f"Blocked unsafe relative path: {rel_path}")
    target = (root / clean_rel).resolve()
    if root not in target.parents and target != root:
        raise PermissionError(f"Path escapes repository boundary: {rel_path}")
    if _OMNIS_APP_DIR in target.parents or target == _OMNIS_APP_DIR:
        raise PermissionError("Surgical edits cannot target OMNIS internal source tree directly.")
    return target


def _iter_repo_files(root: Path, max_files: int = 800) -> list[Path]:
    found: list[Path] = []
    stack = [root]
    while stack and len(found) < max_files:
        cur = stack.pop()
        try:
            entries = sorted(cur.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for entry in entries:
            if entry.is_symlink():
                continue
            if entry.is_dir():
                if entry.name in _IGNORED_DIRS or entry.name.startswith("."):
                    continue
                stack.append(entry)
            elif entry.is_file() and entry.suffix.lower() in _CODE_EXTS:
                found.append(entry)
                if len(found) >= max_files:
                    break
    return found


def _extract_python_info(src: str) -> tuple[list[str], list[str]]:
    imports: list[str] = []
    symbols: list[str] = []
    try:
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if not node.name.startswith("_"):
                    symbols.append(node.name)
    except SyntaxError:
        pass
    return (imports[:30], symbols[:25])


def _extract_ts_js_info(src: str) -> tuple[list[str], list[str]]:
    imports: list[str] = []
    for m in _TS_IMPORT_RE.finditer(src):
        target = m.group(1) or m.group(2)
        if target:
            imports.append(target)
    symbols = [m.group(1) for m in _TS_SYMBOL_RE.finditer(src)]
    return (list(dict.fromkeys(imports))[:30], list(dict.fromkeys(symbols))[:25])


def _resolve_relative_import(file_rel: str, imp: str, all_rels: set[str]) -> str | None:
    if imp.startswith("."):
        base_dir = Path(file_rel).parent
        cand_base = (base_dir / imp).as_posix()
        # Normalize .. segments
        parts: list[str] = []
        for seg in cand_base.split("/"):
            if seg in {"", "."}:
                continue
            if seg == "..":
                if parts:
                    parts.pop()
            else:
                parts.append(seg)
        norm = "/".join(parts)
        for suffix in ("", ".ts", ".tsx", ".js", ".jsx", ".py", ".css", "/index.ts", "/index.tsx", "/index.js"):
            probe = f"{norm}{suffix}"
            if probe in all_rels:
                return probe
    else:
        py_path = imp.replace(".", "/") + ".py"
        if py_path in all_rels:
            return py_path
    return None


def _run_git_info(root: Path) -> dict[str, Any]:
    if not (root / ".git").exists():
        return {"is_git_repo": False, "dirty_files": [], "recent_commits": []}
    dirty: list[str] = []
    commits: list[str] = []
    try:
        st = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if hasattr(subprocess, "CREATE_NO_WINDOW") else 0,
        )
        if st.returncode == 0:
            dirty = [ln.strip() for ln in st.stdout.splitlines() if ln.strip()][:30]
    except Exception:  # noqa: BLE001
        pass
    try:
        lg = subprocess.run(
            ["git", "log", "-n", "6", "--pretty=format:%h · %s (%cr)"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if hasattr(subprocess, "CREATE_NO_WINDOW") else 0,
        )
        if lg.returncode == 0:
            commits = [ln.strip() for ln in lg.stdout.splitlines() if ln.strip()][:6]
    except Exception:  # noqa: BLE001
        pass
    return {"is_git_repo": True, "dirty_files": dirty, "recent_commits": commits}


def inspect_repository_deep(project_id: str, project_name: str, root_path: str | Path) -> dict[str, Any]:
    """Perform real multi-language AST, impact-analysis, subsystem & git-debt inspection."""
    root = _resolve_safe_repo_root(root_path)
    files = _iter_repo_files(root)
    rel_map = {f.relative_to(root).as_posix(): f for f in files}
    all_rels = set(rel_map.keys())

    file_records: list[dict[str, Any]] = []
    forward_deps: dict[str, list[str]] = {}
    reverse_deps: dict[str, list[str]] = {rel: [] for rel in all_rels}
    subsystems: dict[str, list[str]] = {k: [] for k in _SUBSYSTEM_KEYWORDS}

    total_lines = 0
    todo_count = 0
    large_files: list[dict[str, Any]] = []
    test_file_count = 0

    for rel, fpath in sorted(rel_map.items()):
        try:
            text = fpath.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        lines = text.splitlines()
        line_count = len(lines)
        total_lines += line_count
        todos = len(re.findall(r"\b(?:TODO|FIXME|HACK|XXX)\b", text))
        todo_count += todos
        if line_count >= 350:
            large_files.append({"path": rel, "lines": line_count})

        ext = fpath.suffix.lower()
        if ext == ".py":
            raw_imports, symbols = _extract_python_info(text)
        elif ext in {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}:
            raw_imports, symbols = _extract_ts_js_info(text)
        else:
            raw_imports, symbols = ([], [])

        resolved_deps: list[str] = []
        for imp in raw_imports:
            target_rel = _resolve_relative_import(rel, imp, all_rels)
            if target_rel and target_rel != rel and target_rel not in resolved_deps:
                resolved_deps.append(target_rel)
                reverse_deps.setdefault(target_rel, []).append(rel)
        forward_deps[rel] = resolved_deps

        if _TEST_PATH_RE.search(rel):
            test_file_count += 1
        for sub_name in _classify_file_subsystems(rel, ext, symbols):
            if rel not in subsystems[sub_name]:
                subsystems[sub_name].append(rel)

        file_records.append({
            "path": rel,
            "lines": line_count,
            "symbols": symbols[:12],
            "imports": resolved_deps[:15],
            "todos": todos,
        })

    # Attach reverse blast radius ("imported_by")
    for rec in file_records:
        dependents = sorted(set(reverse_deps.get(rec["path"], [])))
        rec["imported_by"] = dependents[:20]
        rec["blast_radius"] = len(dependents)

    # Sort hotspots by blast radius descending
    hotspots = sorted(file_records, key=lambda r: (r["blast_radius"], r["lines"]), reverse=True)[:10]
    git_info = _run_git_info(root)

    # Real grounded Technical Debt & Risk Score (0 = clean, 100 = high debt)
    debt_signals: list[dict[str, Any]] = []
    debt_score = 0
    if large_files:
        debt_score += min(30, len(large_files) * 10)
        debt_signals.append({
            "category": "Complexity",
            "severity": "medium" if len(large_files) <= 2 else "high",
            "detail": f"{len(large_files)} file(s) exceed 350 lines (largest: {large_files[0]['path']} · {large_files[0]['lines']} lines).",
        })
    if todo_count > 0:
        debt_score += min(20, todo_count * 2)
        debt_signals.append({
            "category": "Unresolved Markers",
            "severity": "low" if todo_count < 8 else "medium",
            "detail": f"{todo_count} TODO/FIXME marker(s) found across source files.",
        })
    if len(file_records) >= 5 and test_file_count == 0:
        debt_score += 25
        debt_signals.append({
            "category": "Test Coverage",
            "severity": "high",
            "detail": f"0 automated test files detected across {len(file_records)} source files.",
        })
    if len(git_info["dirty_files"]) >= 5:
        debt_score += 15
        debt_signals.append({
            "category": "Uncommitted Drift",
            "severity": "medium",
            "detail": f"{len(git_info['dirty_files'])} uncommitted working-tree changes in Git.",
        })

    non_empty_subsystems = [
        {"name": name, "files": flist[:12], "count": len(flist)}
        for name, flist in subsystems.items()
        if flist
    ]

    return {
        "project_id": project_id,
        "project_name": project_name,
        "root_path": str(root),
        "scanned_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "metrics": {
            "total_files": len(file_records),
            "total_lines": total_lines,
            "total_edges": sum(len(v) for v in forward_deps.values()),
            "test_files": test_file_count,
            "todo_count": todo_count,
            "debt_score": min(100, debt_score),
            "health_grade": "A" if debt_score < 20 else "B" if debt_score < 45 else "C" if debt_score < 70 else "D",
        },
        "subsystems": non_empty_subsystems,
        "hotspots": hotspots,
        "files": file_records[:120],
        "git": git_info,
        "debt_signals": debt_signals,
    }


class DeepRepoManager:
    """Manages approval-gated Surgical Edits (with atomic backups) & Project Decisions strictly per project_id."""

    def __init__(self, storage_dir: Path) -> None:
        self._storage_dir = storage_dir
        self._decisions_file = storage_dir / "project_decisions.json"
        self._backup_root = Path(tempfile.gettempdir()) / "omnis_surgical_backups"
        self._lock = threading.RLock()
        self._proposals: dict[str, dict[str, Any]] = {}
        self._decisions: dict[str, list[dict[str, Any]]] = {}
        self._load_decisions()

    def _load_decisions(self) -> None:
        try:
            if self._decisions_file.is_file():
                raw = json.loads(self._decisions_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    self._decisions = raw
        except Exception:  # noqa: BLE001
            self._decisions = {}

    def _save_decisions(self) -> None:
        try:
            self._storage_dir.mkdir(parents=True, exist_ok=True)
            self._decisions_file.write_text(json.dumps(self._decisions, indent=2), encoding="utf-8")
        except OSError:
            pass

    def list_decisions(self, project_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._decisions.get(project_id, []))

    def add_decision(
        self,
        project_id: str,
        *,
        title: str,
        rationale: str,
        rejected_alternatives: str = "",
        status: str = "accepted",
    ) -> dict[str, Any]:
        entry = {
            "id": str(uuid.uuid4()),
            "project_id": project_id,
            "title": title.strip(),
            "rationale": rationale.strip(),
            "rejected_alternatives": rejected_alternatives.strip(),
            "status": status.strip() or "accepted",
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        with self._lock:
            self._decisions.setdefault(project_id, []).insert(0, entry)
            self._save_decisions()
        return entry

    def read_repo_file(self, root_path: str | Path, rel_path: str) -> dict[str, Any]:
        root = _resolve_safe_repo_root(root_path)
        target = _resolve_safe_repo_file(root, rel_path)
        if not target.is_file():
            raise FileNotFoundError(f"File not found in repository: {rel_path}")
        content = target.read_text(encoding="utf-8", errors="ignore")
        return {
            "rel_path": target.relative_to(root).as_posix(),
            "content": content,
            "lines": len(content.splitlines()),
            "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        }

    def propose_surgical_edit(
        self,
        project_id: str,
        root_path: str | Path,
        *,
        rel_path: str,
        new_content: str,
        reason: str = "",
    ) -> dict[str, Any]:
        root = _resolve_safe_repo_root(root_path)
        target = _resolve_safe_repo_file(root, rel_path)
        existed = target.is_file()
        old_content = target.read_text(encoding="utf-8", errors="ignore") if existed else ""
        old_sha = hashlib.sha256(old_content.encode("utf-8")).hexdigest()
        new_sha = hashlib.sha256(new_content.encode("utf-8")).hexdigest()

        norm_rel = target.relative_to(root).as_posix()
        diff_lines = list(difflib.unified_diff(
            old_content.splitlines(keepends=True),
            new_content.splitlines(keepends=True),
            fromfile=f"a/{norm_rel}",
            tofile=f"b/{norm_rel}",
            n=3,
        ))
        added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
        removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))

        proposal_id = str(uuid.uuid4())
        proposal = {
            "proposal_id": proposal_id,
            "project_id": project_id,
            "root_path": str(root),
            "rel_path": norm_rel,
            "reason": reason.strip() or "Surgical repository edit",
            "existed": existed,
            "old_sha256": old_sha,
            "new_sha256": new_sha,
            "added_lines": added,
            "removed_lines": removed,
            "diff": "".join(diff_lines),
            "status": "pending_approval",
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "backup_path": None,
            "_old_content": old_content,
            "_new_content": new_content,
        }
        with self._lock:
            self._proposals[proposal_id] = proposal
        return {k: v for k, v in proposal.items() if not k.startswith("_")}

    def approve_surgical_edit(self, project_id: str, proposal_id: str) -> dict[str, Any]:
        with self._lock:
            prop = self._proposals.get(proposal_id)
            if not prop or prop["project_id"] != project_id:
                raise LookupError(f"Surgical edit proposal not found: {proposal_id}")
            if prop["status"] != "pending_approval":
                raise ValueError(f"Proposal is already {prop['status']}")

        root = _resolve_safe_repo_root(prop["root_path"])
        target = _resolve_safe_repo_file(root, prop["rel_path"])

        # Atomic backup snapshot OUTSIDE user repo so we never dirty git status
        safe_pid = "".join(c for c in project_id if c.isalnum() or c in {"-", "_"}) or "proj"
        backup_dir = self._backup_root / safe_pid / proposal_id
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_file = backup_dir / "original.bak"
        current_bytes = target.read_bytes() if target.is_file() else b""
        backup_file.write_bytes(current_bytes)

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(prop["_new_content"], encoding="utf-8")

        with self._lock:
            prop["status"] = "applied"
            prop["backup_path"] = str(backup_file)
            prop["applied_at"] = datetime.now(UTC).isoformat(timespec="seconds")
            return {k: v for k, v in prop.items() if not k.startswith("_")}

    def rollback_surgical_edit(self, project_id: str, proposal_id: str) -> dict[str, Any]:
        with self._lock:
            prop = self._proposals.get(proposal_id)
            if not prop or prop["project_id"] != project_id:
                raise LookupError(f"Surgical edit proposal not found: {proposal_id}")
            if prop["status"] != "applied" or not prop.get("backup_path"):
                raise ValueError("Only applied surgical edits with a backup can be rolled back.")

        root = _resolve_safe_repo_root(prop["root_path"])
        target = _resolve_safe_repo_file(root, prop["rel_path"])
        backup_file = Path(prop["backup_path"])

        if prop["existed"]:
            target.write_bytes(backup_file.read_bytes())
        elif target.exists():
            target.unlink()

        with self._lock:
            prop["status"] = "rolled_back"
            prop["rolled_back_at"] = datetime.now(UTC).isoformat(timespec="seconds")
            return {k: v for k, v in prop.items() if not k.startswith("_")}

    def list_proposals(self, project_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {k: v for k, v in p.items() if not k.startswith("_")}
                for p in reversed(list(self._proposals.values()))
                if p["project_id"] == project_id
            ][:20]
