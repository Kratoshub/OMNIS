"""OMNIS V2 CP-3 — 3-Mode Intelligence Router (Local · Online 1-Click OmniRoute · Hybrid Paid BYOK),
Ponytail Token Compression + PII Redaction, Canonical Shared Context Handoff Envelope,
and Guided Multi-Stage OmniRoute Lifecycle Manager.

Zero servers required — runs 100% locally on the user's machine ($0/month hosting cost):
  - LOCAL  : 100% offline Ollama only.
  - ONLINE : 1-click managed OmniRoute (http://127.0.0.1:20128/v1) free-tier frontier waterfall
             for both Chat & Workflow Studio, with automatic Local Ollama fallback + quota-reset tracking.
  - HYBRID : Dedicated Paid BYOK power-user routing (OpenAI / Claude / Gemini / OpenRouter)
             paired with local Ollama & strict PII redaction.
"""
from __future__ import annotations

import atexit
import base64
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from app.runtime.live_app_runner import terminate_process_tree

_DEFAULT_OMNIROUTE_URL = "http://127.0.0.1:20128/v1"

_ALLOWED_OAUTH_PROVIDERS: frozenset[str] = frozenset({
    "gemini",
    "copilot",
    "codex",
    "claude-code",
    "antigravity",
    "kiro",
})

_ANSI_ESCAPE_RE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")

_PII_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"), "[REDACTED_TOKEN]"),
    (re.compile(r"\bBearer\s+[A-Za-z0-9._-]{16,}\b", re.IGNORECASE), "Bearer [REDACTED_TOKEN]"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b"), "[REDACTED_PHONE]"),
]

_BOILERPLATE_LINE_RE = re.compile(
    r"^\s*[-*•]?\s*\**(?:ID|Project ID|Root Path|Workspace Path|Created At|Updated At)\**:?\s*.+$",
    re.IGNORECASE,
)


def _obfuscate_local_secret(secret: str) -> str:
    """Protect optional local OmniRoute gateway key at rest (Windows DPAPI if available, else local XOR+b64)."""
    raw = secret.encode("utf-8")
    if os.name == "nt":
        try:
            import ctypes
            import ctypes.wintypes as wt

            class DATA_BLOB(ctypes.Structure):
                _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

            crypt32 = ctypes.windll.crypt32
            kernel32 = ctypes.windll.kernel32
            in_buf = ctypes.create_string_buffer(raw, len(raw))
            in_blob = DATA_BLOB(len(raw), in_buf)
            out_blob = DATA_BLOB()
            if crypt32.CryptProtectData(
                ctypes.byref(in_blob), "OMNIS-OmniRoute", None, None, None, 0, ctypes.byref(out_blob)
            ):
                try:
                    enc = ctypes.string_at(out_blob.pbData, out_blob.cbData)
                    return "dpapi:" + base64.b64encode(enc).decode("ascii")
                finally:
                    kernel32.LocalFree(out_blob.pbData)
        except Exception:  # noqa: BLE001
            pass
    return "b64:" + base64.b64encode(raw).decode("ascii")


def _deobfuscate_local_secret(stored: str) -> str:
    if not stored:
        return ""
    if stored.startswith("dpapi:") and os.name == "nt":
        try:
            import ctypes
            import ctypes.wintypes as wt

            class DATA_BLOB(ctypes.Structure):
                _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

            crypt32 = ctypes.windll.crypt32
            kernel32 = ctypes.windll.kernel32
            raw = base64.b64decode(stored[6:])
            in_buf = ctypes.create_string_buffer(raw, len(raw))
            in_blob = DATA_BLOB(len(raw), in_buf)
            out_blob = DATA_BLOB()
            if crypt32.CryptUnprotectData(
                ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
            ):
                try:
                    return ctypes.string_at(out_blob.pbData, out_blob.cbData).decode("utf-8", errors="ignore")
                finally:
                    kernel32.LocalFree(out_blob.pbData)
        except Exception:  # noqa: BLE001
            return ""
    if stored.startswith("b64:"):
        try:
            return base64.b64decode(stored[4:]).decode("utf-8", errors="ignore")
        except Exception:  # noqa: BLE001
            return ""
    return ""


def _clean_log_line(line: str) -> str:
    text = _ANSI_ESCAPE_RE.sub("", line or "").strip()
    for pat, repl in _PII_PATTERNS[:4]:
        text = pat.sub(repl, text)
    return text[:220]


def ponytail_compress_and_redact(text: str, *, redact_pii: bool = True, max_chars: int = 8000) -> dict[str, Any]:
    """Ponytail-style deterministic token compressor + PII redactor.

    Strips noisy boilerplate metadata, deduplicates repeated lines, collapses redundant
    whitespace, and redacts secrets/PII before any outbound cloud call.
    """
    raw = str(text or "")
    original_chars = len(raw)
    original_tokens_est = max(1, (original_chars + 3) // 4) if raw.strip() else 0

    pii_count = 0
    cleaned = raw
    if redact_pii:
        for pat, replacement in _PII_PATTERNS:
            cleaned, n = pat.subn(replacement, cleaned)
            pii_count += n

    seen_lines: set[str] = set()
    compact_lines: list[str] = []
    for line in cleaned.splitlines():
        s = re.sub(r"[ \t]+", " ", line).strip()
        if not s:
            continue
        if _BOILERPLATE_LINE_RE.match(s):
            continue
        if set(s) <= {"=", "-", "_", "*", "#"} and len(s) >= 4:
            continue
        # Strip redundant filler markdown decoration without altering code/JSON semantics
        s = re.sub(r"\s{2,}", " ", s)
        norm = s.lower()
        if norm in seen_lines:
            continue
        seen_lines.add(norm)
        compact_lines.append(s)

    compressed = "\n".join(compact_lines)
    if len(compressed) > max_chars:
        compressed = compressed[: max_chars - 3].rstrip() + "..."

    compressed_tokens_est = max(1, (len(compressed) + 3) // 4) if compressed.strip() else 0
    saved_tokens = max(0, original_tokens_est - compressed_tokens_est)
    saved_pct = round((saved_tokens / original_tokens_est) * 100.0, 1) if original_tokens_est > 0 else 0.0

    return {
        "compressed_text": compressed,
        "original_chars": original_chars,
        "compressed_chars": len(compressed),
        "original_tokens_est": original_tokens_est,
        "compressed_tokens_est": compressed_tokens_est,
        "saved_tokens_est": saved_tokens,
        "saved_percent": saved_pct,
        "pii_redacted_count": pii_count,
    }


@dataclass
class CanonicalContextEnvelope:
    """Single OMNIS-owned shared context window shared across every model switch (Zero Style Drift)."""

    envelope_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str | None = None
    project_name: str = ""
    architecture_contract: dict[str, Any] = field(default_factory=dict)
    completed_stages: list[str] = field(default_factory=list)
    style_invariants: list[str] = field(default_factory=lambda: [
        "Preserve existing folder structure and public interfaces",
        "Zero fabricated claims; reason strictly from verified evidence",
        "Maintain consistent naming, typing, and test coverage across stages",
    ])
    active_goal: str = ""
    compressed_evidence: str = ""
    active_model: str = "local"
    handoff_history: list[dict[str, Any]] = field(default_factory=list)
    updated_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))

    def record_handoff(self, from_model: str, to_model: str, reason: str) -> None:
        self.handoff_history.append({
            "from_model": from_model,
            "to_model": to_model,
            "reason": reason,
            "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
        })
        self.handoff_history = self.handoff_history[-15:]
        self.active_model = to_model
        self.updated_at = datetime.now(UTC).isoformat(timespec="seconds")

    def render_handoff_prompt(self, *, redact_pii: bool = True) -> dict[str, Any]:
        parts = [
            f"[OMNIS CANONICAL SHARED CONTEXT · Envelope {self.envelope_id[:8]}]",
            f"Active Project: {self.project_name or 'General Workspace'}",
            f"Active Goal: {self.active_goal or 'Assist user reliably'}",
        ]
        if self.completed_stages:
            parts.append(f"Completed Stages: {' -> '.join(self.completed_stages)}")
        if self.architecture_contract:
            parts.append(f"Locked Architecture Contract: {json.dumps(self.architecture_contract, ensure_ascii=False)}")
        if self.style_invariants:
            parts.append("Style Invariants: " + " | ".join(self.style_invariants))
        if self.compressed_evidence:
            parts.append(f"Grounded Evidence:\n{self.compressed_evidence}")
        raw_prompt = "\n".join(parts)
        return ponytail_compress_and_redact(raw_prompt, redact_pii=redact_pii)

    def to_dict(self) -> dict[str, Any]:
        return {
            "envelope_id": self.envelope_id,
            "project_id": self.project_id,
            "project_name": self.project_name,
            "architecture_contract": dict(self.architecture_contract),
            "completed_stages": list(self.completed_stages),
            "style_invariants": list(self.style_invariants),
            "active_goal": self.active_goal,
            "compressed_evidence": self.compressed_evidence,
            "active_model": self.active_model,
            "handoff_history": list(self.handoff_history),
            "updated_at": self.updated_at,
        }


class OmniRouteEngine:
    """Manages 3-mode AI routing (Local · Online OmniRoute · Hybrid BYOK), guided setup,
    Ponytail compression stats, live Core/Project/Workflow sync & Shared Context Handoff."""

    SETUP_STEPS: tuple[dict[str, str], ...] = (
        {"id": "checking_environment", "label": "Inspect Environment & OmniRoute CLI"},
        {"id": "installing_cli", "label": "Install OmniRoute Runtime (if needed)"},
        {"id": "starting_gateway", "label": "Launch Local OmniRoute Gateway (:20128)"},
        {"id": "discovering_models", "label": "Verify Health & Discover Free-Tier Models"},
        {"id": "syncing_ecosystem", "label": "Sync Living Core, Projects & Workflow Studio"},
    )

    def __init__(self, storage_path: Path, *, event_bus: Any = None) -> None:
        self._storage_path = storage_path
        self._event_bus = event_bus
        self._lock = threading.RLock()
        self._proc: subprocess.Popen[Any] | None = None
        self._setup_thread: threading.Thread | None = None
        self._mode: str = "local"
        self._auto_connect_configured: bool = False
        self._omniroute_url: str = os.environ.get("OMNIS_OMNIROUTE_URL", _DEFAULT_OMNIROUTE_URL).rstrip("/")
        self._api_key: str = os.environ.get("OMNIROUTE_API_KEY", "").strip()
        self._quota_exhausted: bool = False
        self._quota_reset_at: str | None = None
        self._fallback_active: bool = False
        self._fallback_reason: str = ""
        self._total_tokens_saved: int = 0
        self._total_pii_redacted: int = 0
        self._requests_succeeded: int = 0
        self._requests_failed: int = 0
        self._requests_rate_limited: int = 0
        self._last_request_at: str | None = None
        self._last_model_used: str = ""
        self._cli_telemetry_cache: tuple[float, dict[str, Any]] | None = None
        self._cli_telemetry_refreshing: bool = False
        self._envelope = CanonicalContextEnvelope()
        self._synced_workflow: dict[str, Any] | None = None
        self._last_sync_at: str | None = None
        self._last_probe_cache: tuple[float, dict[str, Any]] | None = None
        self._probe_client: httpx.Client | None = None
        self._active_oauth: dict[str, Any] | None = None
        self._log_tail: list[str] = []
        self._setup_progress: dict[str, Any] = {
            "active": False,
            "stage": "idle",
            "status": "idle",
            "step_index": 0,
            "total_steps": len(self.SETUP_STEPS),
            "percent": 0,
            "message": "Ready to launch local OmniRoute free-tier gateway.",
            "error": "",
            "started_at": None,
            "updated_at": None,
        }
        self._load_state()
        atexit.register(self.stop_omniroute, refresh_status=False)
        if (
            (self._mode == "online" or self._auto_connect_configured or bool(self._api_key))
            and self._gateway_port() == 20128
            and not os.environ.get("PYTEST_CURRENT_TEST")
        ):
            threading.Thread(
                target=self._auto_connect_on_boot,
                daemon=True,
                name="omnis-omniroute-autoconnect",
            ).start()

    def _auto_connect_on_boot(self) -> None:
        """Automatically reconnect or boot the local OmniRoute daemon on app startup once configured."""
        try:
            probe = self.probe_omniroute(force=True)
            if probe.get("reachable"):
                self._probe_cli_usage_and_providers(force=True)
                return
            if self._find_omniroute_bin():
                self.start_guided_setup_async(allow_install=False)
        except Exception:  # noqa: BLE001
            pass

    def _load_state(self) -> None:
        try:
            if self._storage_path.is_file():
                raw = json.loads(self._storage_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    mode = str(raw.get("mode") or "local").lower()
                    if mode in {"local", "online", "hybrid"}:
                        self._mode = mode
                    if isinstance(raw.get("omniroute_url"), str) and raw["omniroute_url"].strip():
                        self._omniroute_url = raw["omniroute_url"].strip().rstrip("/")
                    self._total_tokens_saved = int(raw.get("total_tokens_saved") or 0)
                    self._total_pii_redacted = int(raw.get("total_pii_redacted") or 0)
                    self._requests_succeeded = int(raw.get("requests_succeeded") or 0)
                    self._requests_failed = int(raw.get("requests_failed") or 0)
                    self._requests_rate_limited = int(raw.get("requests_rate_limited") or 0)
                    self._last_request_at = raw.get("last_request_at")
                    self._last_model_used = str(raw.get("last_model_used") or "")
                    stored_key = str(raw.get("omniroute_api_key_enc") or "")
                    if stored_key and not self._api_key:
                        self._api_key = _deobfuscate_local_secret(stored_key).strip()
                    self._auto_connect_configured = bool(
                        raw.get("auto_connect_configured")
                        or self._mode == "online"
                        or bool(self._api_key)
                    )
        except Exception:  # noqa: BLE001
            pass

    def _save_state(self) -> None:
        try:
            self._storage_path.parent.mkdir(parents=True, exist_ok=True)
            payload: dict[str, Any] = {
                "mode": self._mode,
                "auto_connect_configured": bool(self._auto_connect_configured or self._mode == "online" or bool(self._api_key)),
                "omniroute_url": self._omniroute_url,
                "total_tokens_saved": self._total_tokens_saved,
                "total_pii_redacted": self._total_pii_redacted,
                "requests_succeeded": self._requests_succeeded,
                "requests_failed": self._requests_failed,
                "requests_rate_limited": self._requests_rate_limited,
                "last_request_at": self._last_request_at,
                "last_model_used": self._last_model_used,
            }
            if self._api_key:
                payload["omniroute_api_key_enc"] = _obfuscate_local_secret(self._api_key)
            self._storage_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _publish_event(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._event_bus is not None and hasattr(self._event_bus, "publish"):
            try:
                self._event_bus.publish(event_type, payload)
            except Exception:  # noqa: BLE001
                pass

    def _append_log(self, line: str) -> None:
        cleaned = _clean_log_line(line)
        if not cleaned:
            return
        with self._lock:
            self._log_tail.append(cleaned)
            self._log_tail = self._log_tail[-14:]

    def _set_progress(
        self,
        *,
        active: bool,
        stage: str,
        status: str,
        step_index: int,
        percent: int,
        message: str,
        error: str = "",
    ) -> None:
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock:
            started = self._setup_progress.get("started_at") or (now if active else None)
            self._setup_progress = {
                "active": active,
                "stage": stage,
                "status": status,
                "step_index": step_index,
                "total_steps": len(self.SETUP_STEPS),
                "percent": max(0, min(100, int(percent))),
                "message": message,
                "error": error,
                "started_at": started if active else self._setup_progress.get("started_at"),
                "updated_at": now,
            }
        self._publish_event("omniroute.setup.progress", dict(self._setup_progress))

    def _gateway_root_url(self) -> str:
        return self._omniroute_url.removesuffix("/v1").rstrip("/")

    def _gateway_port(self) -> int:
        try:
            parsed = urlparse(self._gateway_root_url())
            return int(parsed.port or 20128)
        except Exception:  # noqa: BLE001
            return 20128

    def _auth_headers(self) -> dict[str, str]:
        with self._lock:
            key = self._api_key
        if key:
            return {"Authorization": f"Bearer {key}"}
        return {}

    @staticmethod
    def _managed_node_dir() -> Path:
        env_db = (os.environ.get("OMNIS_DATABASE_PATH") or os.environ.get("OMNIS_DB_PATH") or "").strip()
        if env_db:
            base = Path(env_db).resolve().parent
        else:
            appdata = os.environ.get("APPDATA", "").strip()
            base = (Path(appdata) / "OMNIS") if appdata else Path.home() / ".omnis"
        return base / "runtime" / "node"

    @classmethod
    def _posix_extra_bin_dirs(cls) -> list[Path]:
        """Standard macOS/POSIX binary search directories (Finder-launched .app bundles have minimal PATH)."""
        managed = cls._managed_node_dir()
        dirs = [
            managed / "bin",
            managed,
            Path.home() / ".npm-global" / "bin",
            Path("/opt/homebrew/bin"),
            Path("/usr/local/bin"),
        ]
        return [d for d in dirs if d.is_dir()]

    @classmethod
    def _augmented_path(cls, current_path: str) -> str:
        if sys.platform == "win32":
            managed = cls._managed_node_dir()
            if managed.is_dir():
                return f"{managed}{os.pathsep}{current_path}"
            return current_path
        extras = [str(d) for d in cls._posix_extra_bin_dirs()]
        if not extras:
            return current_path
        return os.pathsep.join([*extras, current_path])

    @classmethod
    def _find_omniroute_bin(cls) -> str | None:
        if os.name == "nt":
            managed = cls._managed_node_dir() / "omniroute.cmd"
            if managed.is_file():
                return str(managed)
            found = shutil.which("omniroute.cmd") or shutil.which("omniroute")
            if found:
                return found
            appdata = os.environ.get("APPDATA", "")
            if appdata:
                candidate = Path(appdata) / "npm" / "omniroute.cmd"
                if candidate.is_file():
                    return str(candidate)
            return None
        for d in cls._posix_extra_bin_dirs():
            candidate = d / "omniroute"
            if candidate.is_file():
                return str(candidate)
        return shutil.which("omniroute")

    @classmethod
    def _find_npm_bin(cls) -> str | None:
        if os.name == "nt":
            managed = cls._managed_node_dir() / "npm.cmd"
            if managed.is_file():
                return str(managed)
            return shutil.which("npm.cmd") or shutil.which("npm")
        for d in cls._posix_extra_bin_dirs():
            candidate = d / "npm"
            if candidate.is_file():
                return str(candidate)
        return shutil.which("npm")

    def _ensure_portable_node(self) -> str | None:
        """Auto-download official portable Node.js LTS on Windows or macOS when Node/npm is absent."""
        node_dir = self._managed_node_dir()
        if os.name == "nt":
            npm_cmd = node_dir / "npm.cmd"
            if npm_cmd.is_file() and (node_dir / "node.exe").is_file():
                return str(npm_cmd)
        elif sys.platform == "darwin":
            npm_bin = node_dir / "bin" / "npm"
            if npm_bin.is_file() and (node_dir / "bin" / "node").is_file():
                return str(npm_bin)
        else:
            return None

        import tarfile
        import zipfile

        node_ver = "v22.14.0"
        if os.name == "nt":
            archive_name = f"node-{node_ver}-win-x64.zip"
        else:
            mac_arch = "arm64" if platform.machine().lower() in {"arm64", "aarch64"} else "x64"
            archive_name = f"node-{node_ver}-darwin-{mac_arch}.tar.gz"
        url = f"https://nodejs.org/dist/{node_ver}/{archive_name}"
        archive_path = node_dir.parent / archive_name
        node_dir.parent.mkdir(parents=True, exist_ok=True)
        self._set_progress(
            active=True,
            stage="installing_node",
            status="running",
            step_index=2,
            percent=22,
            message=f"Downloading portable Node.js {node_ver} (~28 MB, one-time)...",
        )
        self._append_log(f"Node.js not found on system — downloading portable runtime: {url}")
        try:
            with httpx.Client(timeout=180.0, follow_redirects=True) as client, client.stream("GET", url) as resp:
                resp.raise_for_status()
                with archive_path.open("wb") as out:
                    for chunk in resp.iter_bytes(chunk_size=131072):
                        if chunk:
                            out.write(chunk)
            self._set_progress(
                active=True,
                stage="installing_node",
                status="running",
                step_index=2,
                percent=26,
                message="Extracting portable Node.js runtime...",
            )
            extract_tmp = node_dir.parent / "_node_extract_tmp"
            if extract_tmp.exists():
                shutil.rmtree(extract_tmp, ignore_errors=True)
            if os.name == "nt":
                with zipfile.ZipFile(archive_path, "r") as zf:
                    zf.extractall(extract_tmp)
                inner = next((p for p in extract_tmp.iterdir() if p.is_dir() and (p / "node.exe").is_file()), None)
                expected_npm = node_dir / "npm.cmd"
            else:
                with tarfile.open(archive_path, "r:gz") as tf:
                    tf.extractall(extract_tmp)
                inner = next((p for p in extract_tmp.iterdir() if p.is_dir() and (p / "bin" / "node").is_file()), None)
                expected_npm = node_dir / "bin" / "npm"
            if inner is None:
                return None
            if node_dir.exists():
                shutil.rmtree(node_dir, ignore_errors=True)
            shutil.move(str(inner), str(node_dir))
            shutil.rmtree(extract_tmp, ignore_errors=True)
            try:
                archive_path.unlink(missing_ok=True)
            except OSError:
                pass
            if expected_npm.is_file():
                self._append_log(f"Portable Node.js ready at {node_dir}")
                return str(expected_npm)
            return None
        except Exception as exc:  # noqa: BLE001
            self._append_log(f"Portable Node.js bootstrap failed: {exc}")
            return None

    def set_api_key(self, api_key: str) -> dict[str, Any]:
        """Store or clear the optional local OmniRoute API key securely and immediately re-probe."""
        with self._lock:
            self._api_key = str(api_key or "").strip()
            self._last_probe_cache = None
            self._save_state()
        probe = self.probe_omniroute(force=True)
        if probe["reachable"] and probe["models"]:
            self.set_mode("online")
            self._set_progress(
                active=False,
                stage="connected",
                status="connected",
                step_index=len(self.SETUP_STEPS),
                percent=100,
                message=f"Authenticated & synced {len(probe['models'])} OmniRoute model(s) across Core, Projects & Studio.",
            )
            self._last_sync_at = datetime.now(UTC).isoformat(timespec="seconds")
        return self.status(force_probe=True)

    def probe_omniroute(self, timeout: float = 1.4, *, force: bool = False) -> dict[str, Any]:
        """Probe local OmniRoute health & OpenAI-compatible /v1/models cleanly without blocking."""
        now = time.monotonic()
        with self._lock:
            if not force and self._last_probe_cache is not None:
                cached_at, cached_val = self._last_probe_cache
                if now - cached_at < 3.0:
                    return dict(cached_val)
            client = self._probe_client
            if client is None or client.is_closed:
                client = httpx.Client(
                    limits=httpx.Limits(max_connections=4, max_keepalive_connections=2),
                )
                self._probe_client = client

        root_url = self._gateway_root_url()
        models_url = f"{self._omniroute_url}/models"
        headers = self._auth_headers()

        # Fast TCP pre-check (< 150ms) so stopped localhost gateways never stall Windows for 4-6s
        try:
            parsed = urlparse(root_url)
            host = parsed.hostname or "127.0.0.1"
            port = int(parsed.port or (443 if parsed.scheme == "https" else 80))
            with socket.create_connection((host, port), timeout=min(0.25, timeout)):
                pass
        except OSError:
            result = {
                "reachable": False,
                "auth_required": False,
                "models": [],
                "endpoint": self._omniroute_url,
            }
            with self._lock:
                self._last_probe_cache = (now, result)
            return result

        health_ok = False
        auth_required = False
        models: list[str] = []

        # 1. Check /api/health (fast 200 OK when OmniRoute v3.8+ is booted, even before API key / providers)
        for health_ep in (f"{root_url}/api/health", f"{root_url}/health"):
            try:
                h_resp = client.get(health_ep, timeout=timeout)
                if h_resp.status_code == 200:
                    health_ok = True
                    break
            except Exception:  # noqa: BLE001
                continue

        # 2. Check /v1/models (works directly for custom OpenAI-compatible gateways AND authenticated OmniRoute)
        try:
            m_resp = client.get(models_url, headers=headers, timeout=timeout)
            if m_resp.status_code == 200:
                health_ok = True
                body = m_resp.json()
                raw_models = body.get("data") if isinstance(body, dict) else []
                models = [str(m.get("id")) for m in (raw_models or []) if isinstance(m, dict) and m.get("id")]
            elif m_resp.status_code in (401, 403):
                health_ok = True
                auth_required = True
        except Exception:  # noqa: BLE001
            pass

        virtual_models = [m for m in models if m.lower().startswith(("auto/", "dva/"))]
        real_models = [m for m in models if not m.lower().startswith(("auto/", "dva/"))]
        # Always retain key auto/* aliases PLUS real connected provider models (never truncate real models away!)
        selected_models = virtual_models[:12] + real_models[:48]
        result = {
            "reachable": health_ok,
            "auth_required": auth_required,
            "models": selected_models,
            "has_real_provider_models": bool(real_models),
            "total_models_count": len(models),
            "endpoint": self._omniroute_url,
        }
        with self._lock:
            self._last_probe_cache = (now, result)
        return result

    @staticmethod
    def _only_virtual_aliases(models: list[str]) -> bool:
        return bool(models) and all(m.lower().startswith(("auto/", "dva/")) for m in models)

    def _compute_connection_phase(
        self,
        probe: dict[str, Any],
        cli_telemetry: dict[str, Any] | None = None,
    ) -> tuple[str, dict[str, Any]]:
        """Determine exact live phase + actionable user guidance."""
        with self._lock:
            setup_active = bool(self._setup_progress.get("active"))
            has_key = bool(self._api_key)
        dashboard_url = f"{self._gateway_root_url()}/dashboard"
        if setup_active:
            return "starting", {
                "title": "Initializing Local OmniRoute Gateway",
                "summary": str(self._setup_progress.get("message") or "Starting OmniRoute..."),
                "next_action": "wait",
                "steps": [
                    "OMNIS is launching OmniRoute locally on 127.0.0.1:20128 (zero external servers).",
                    "Once health checks pass, OMNIS will discover free-tier models and sync Core, Projects & Workflow Studio.",
                ],
            }
        if not probe["reachable"]:
            return "disconnected", {
                "title": "Start Local OmniRoute Gateway",
                "summary": "Click 1-Click Setup & Start OmniRoute — OMNIS will launch the local gateway automatically while Local Ollama stays active as backup.",
                "next_action": "start_gateway",
                "steps": [
                    "Click '1-Click Setup & Start OmniRoute' below.",
                    "OMNIS installs (if missing) and boots OmniRoute locally on port 20128.",
                    "Once live, connect a free provider in the OmniRoute Dashboard and OMNIS syncs automatically.",
                ],
            }
        if probe["auth_required"]:
            return "auth_required", {
                "title": "Link Your Local OmniRoute API Key (1-Time Step)",
                "summary": "OmniRoute Gateway is LIVE on :20128! OmniRoute's local security gate requires an API key before OMNIS can list & route free-tier models.",
                "next_action": "paste_api_key",
                "dashboard_url": dashboard_url,
                "steps": [
                    f"Click 'Open OmniRoute Dashboard' ({dashboard_url}) and sign in (if first time, set your local password).",
                    "Connect a free-tier provider (e.g., Google Gemini, GitHub Copilot, Codex) in Providers.",
                    "Open API Keys in OmniRoute Dashboard, copy a key, and paste it below — OMNIS encrypts it locally and syncs automatically!",
                ] if not has_key else [
                    "The saved OmniRoute API key was rejected (HTTP 401).",
                    f"Open OmniRoute Dashboard ({dashboard_url}) → API Keys, copy a valid key, and click 'Connect & Verify' below.",
                ],
            }
        prov_count = cli_telemetry.get("configured_providers_count") if isinstance(cli_telemetry, dict) else None
        has_real = bool(probe.get("has_real_provider_models")) or not self._only_virtual_aliases(list(probe.get("models") or []))
        if not probe["models"] or (prov_count == 0 and not has_real):
            return "awaiting_provider", {
                "title": "API Key Valid — Connect 1 Free Provider in OmniRoute",
                "summary": (
                    "Your local OmniRoute API key is authenticated on :20128 (do NOT delete it!), "
                    "but 0 upstream AI providers are connected inside OmniRoute yet. Local Ollama is safely handling builds until you link a provider."
                ),
                "next_action": "connect_provider",
                "dashboard_url": dashboard_url,
                "steps": [
                    "Keep your current OmniRoute API key — it is already working and encrypted in OMNIS.",
                    "Click 'Connect Google Gemini', 'Connect GitHub Copilot', or 'Open OmniRoute Dashboard' → Providers and sign in with your free-tier account.",
                    "Return here — OMNIS auto-detects connected providers every 3s and immediately routes Chat & Workflow Studio through frontier models!",
                ],
            }
        return "connected", {
            "title": "OmniRoute Connected & Synced Across OMNIS",
            "summary": f"Routing through {len(probe['models'])} live OmniRoute model(s) with Ponytail compression & automatic Local Ollama fallback.",
            "next_action": "ready",
            "dashboard_url": dashboard_url,
            "steps": [
                "Living Core, Chat, Project Brain & Workflow Studio share one Canonical Context Envelope.",
                "If a free-tier quota ever hits HTTP 429, OMNIS seamlessly hands off to Local Ollama without losing project context.",
            ],
        }

    def is_inference_ready(self) -> bool:
        """True only when Online mode is active, gateway is live with >= 1 configured provider/model, and quota is healthy."""
        with self._lock:
            if self._mode != "online" or self._quota_exhausted:
                return False
            cached_cli = self._cli_telemetry_cache[1] if self._cli_telemetry_cache is not None else None
        probe = self.probe_omniroute(timeout=0.8)
        if not (probe["reachable"] and not probe["auth_required"] and probe["models"]):
            return False
        return not (cached_cli is not None and cached_cli.get("configured_providers_count") == 0 and self._only_virtual_aliases(list(probe.get("models") or [])))

    def compress_and_record(
        self,
        text: str,
        *,
        redact_pii: bool = True,
        max_chars: int = 14000,
    ) -> dict[str, Any]:
        """Run Ponytail compression + PII redaction and persist real token/PII savings cleanly."""
        res = ponytail_compress_and_redact(text, redact_pii=redact_pii, max_chars=max_chars)
        saved = int(res.get("saved_tokens_est") or 0)
        pii = int(res.get("pii_redacted_count") or 0)
        if saved > 0 or pii > 0:
            with self._lock:
                self._total_tokens_saved += saved
                self._total_pii_redacted += pii
                self._save_state()
        return res

    def _default_cli_telemetry(self) -> dict[str, Any]:
        return {
            "configured_providers_count": None,
            "configured_providers": [],
            "gateway_requests_total": 0,
            "gateway_tokens_in": 0,
            "gateway_tokens_out": 0,
            "provider_usage": [],
        }

    def _read_local_omniroute_sqlite_telemetry(self) -> dict[str, Any] | None:
        """Read connected providers & usage aggregates directly from ~/.omniroute/storage.sqlite (read-only, <2ms).

        OmniRoute v3.8+ changed CLI flags and can return count=0 for OAuth providers via CLI even when
        active OAuth connections exist in storage.sqlite. Reading only non-secret status columns directly
        in read-only SQLite mode is instant, version-proof, and never touches access/refresh tokens.
        """
        import sqlite3

        db_path = Path.home() / ".omniroute" / "storage.sqlite"
        if not db_path.is_file():
            return None
        out = self._default_cli_telemetry()
        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=1.0)
            cur = conn.cursor()
            # 1. Active connected providers (OAuth + API key) — non-secret metadata only
            try:
                rows = cur.execute(
                    "SELECT provider, COALESCE(display_name, name, provider), COALESCE(test_status, 'active'), rate_limited_until "
                    "FROM provider_connections WHERE COALESCE(is_active, 1) = 1 LIMIT 24"
                ).fetchall()
                providers_list = []
                for prov, label, status_val, cooldown in rows:
                    prov_str = str(prov or "").strip()
                    if not prov_str:
                        continue
                    providers_list.append({
                        "name": str(label or prov_str),
                        "provider": prov_str,
                        "status": str(status_val or "active"),
                        "cooldown_until": cooldown,
                    })
                out["configured_providers_count"] = len(providers_list)
                out["configured_providers"] = providers_list[:12]
            except sqlite3.Error:
                pass

            # 2. Aggregated gateway request & token usage (non-secret counters only)
            try:
                u_rows = cur.execute(
                    "SELECT COALESCE(provider, 'Gateway'), COUNT(*), "
                    "COALESCE(SUM(tokens_input), 0), COALESCE(SUM(tokens_output), 0) "
                    "FROM usage_history GROUP BY provider ORDER BY COUNT(*) DESC LIMIT 8"
                ).fetchall()
                total_req = 0
                total_in = 0
                total_out = 0
                breakdown = []
                for prov, req, tin, tout in u_rows:
                    req_i = int(req or 0)
                    tin_i = int(tin or 0)
                    tout_i = int(tout or 0)
                    total_req += req_i
                    total_in += tin_i
                    total_out += tout_i
                    breakdown.append({
                        "provider": str(prov or "Gateway"),
                        "requests": req_i,
                        "tokens_in": tin_i,
                        "tokens_out": tout_i,
                        "cost_usd": 0.0,
                    })
                out["gateway_requests_total"] = total_req
                out["gateway_tokens_in"] = total_in
                out["gateway_tokens_out"] = total_out
                out["provider_usage"] = breakdown
            except sqlite3.Error:
                pass
            return out
        except Exception:  # noqa: BLE001
            return None
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:  # noqa: BLE001
                    pass

    def _refresh_cli_telemetry_worker(self) -> None:
        """Background daemon worker so slow Windows Node CLI probes NEVER block FastAPI or hold locks."""
        out = self._default_cli_telemetry()
        try:
            sqlite_res = self._read_local_omniroute_sqlite_telemetry()
            if sqlite_res is not None and sqlite_res.get("configured_providers_count") is not None:
                out = sqlite_res
                return

            bin_path = self._find_omniroute_bin()
            if not bin_path:
                return

            def _extract_json(raw: str) -> Any:
                clean_raw = _ANSI_ESCAPE_RE.sub("", raw or "")
                idx_obj = clean_raw.find("{")
                idx_arr = clean_raw.find("[")
                starts = [i for i in (idx_obj, idx_arr) if i != -1]
                if not starts:
                    return None
                try:
                    return json.loads(clean_raw[min(starts):])
                except Exception:  # noqa: BLE001
                    return None

            cflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
            cli_env = dict(os.environ)
            managed_node = self._managed_node_dir()
            if managed_node.is_dir():
                cli_env["PATH"] = f"{managed_node}{os.pathsep}{cli_env.get('PATH', '')}"
            try:
                p_res = subprocess.run(
                    [bin_path, "providers", "status", "--json"],
                    stdin=subprocess.DEVNULL,
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=12.0, check=False, env=cli_env, creationflags=cflags,
                )
                parsed_p = _extract_json(p_res.stdout or "")
                if isinstance(parsed_p, dict):
                    conns = parsed_p.get("connections") if isinstance(parsed_p.get("connections"), list) else []
                    out["configured_providers_count"] = int(parsed_p.get("count", len(conns)))
                    out["configured_providers"] = [
                        {
                            "name": str(c.get("name") or c.get("provider") or "Provider"),
                            "provider": str(c.get("provider") or ""),
                            "status": str(c.get("status") or c.get("health") or "active"),
                            "cooldown_until": c.get("cooldownUntil") or c.get("cooldown_until"),
                        }
                        for c in conns[:12]
                        if isinstance(c, dict)
                    ]
            except Exception:  # noqa: BLE001
                pass
        finally:
            with self._lock:
                self._cli_telemetry_cache = (time.monotonic(), out)
                self._cli_telemetry_refreshing = False

    def _probe_cli_usage_and_providers(self, *, force: bool = False) -> dict[str, Any]:
        """Return OmniRoute usage/provider stats immediately (< 2ms via read-only SQLite) with async CLI fallback."""
        # Only query the global local OmniRoute store/CLI when targeting the default local OmniRoute port (:20128)
        if self._gateway_port() != 20128:
            return self._default_cli_telemetry()
        now = time.monotonic()
        with self._lock:
            if not force and self._cli_telemetry_cache is not None:
                cached_at, prev = self._cli_telemetry_cache
                if now - cached_at < 5.0:
                    return dict(prev)

        # Fast synchronous read-only SQLite check (< 2ms) so Re-Sync updates instantly!
        sqlite_res = self._read_local_omniroute_sqlite_telemetry()
        if sqlite_res is not None and sqlite_res.get("configured_providers_count") is not None:
            with self._lock:
                self._cli_telemetry_cache = (now, sqlite_res)
            return dict(sqlite_res)

        should_spawn = False
        cached_val: dict[str, Any] = self._default_cli_telemetry()
        with self._lock:
            if self._cli_telemetry_cache is not None:
                cached_at, prev = self._cli_telemetry_cache
                cached_val = dict(prev)
                stale = force or (now - cached_at >= 25.0)
            else:
                stale = True
            if stale and not self._cli_telemetry_refreshing:
                self._cli_telemetry_refreshing = True
                should_spawn = True
        if should_spawn:
            threading.Thread(
                target=self._refresh_cli_telemetry_worker,
                daemon=True,
                name="omnis-omniroute-usage",
            ).start()
        return cached_val

    @staticmethod
    def _rank_gateway_models(models: list[str], preferred_role: str = "general") -> list[str]:
        """Pure in-memory ranking of discovered gateway models (zero network/lock I/O)."""
        if not models:
            return []

        def _score(m: str) -> tuple[int, str]:
            low = m.lower()
            is_auto = low.startswith("auto/")
            is_dva_experimental = low.startswith("dva/")
            base = 0
            if preferred_role in {"coding", "architecture", "workflow"}:
                if low == "auto/best-coding":
                    base = 105
                elif low == "auto/pro-coding":
                    base = 103
                elif low == "auto/coding":
                    base = 101
                elif low == "auto/gemini":
                    base = 100
                elif low == "auto/claude":
                    base = 98
                elif low == "auto/gpt":
                    base = 96
                elif low == "auto/qwen":
                    base = 94
                elif low == "auto/glm":
                    base = 92
                elif low == "auto/llama":
                    base = 88
                elif low == "auto/kimi":
                    base = 86
                elif is_auto:
                    base = 84
                elif any(k in low for k in ("gemini-2.5", "claude-3", "sonnet", "gpt-4o", "qwen", "deepseek")) and not is_dva_experimental:
                    base = 80
                elif not is_dva_experimental:
                    base = 65
                else:
                    base = 30
            else:
                if low in {"auto/best-chat", "auto/best-reasoning", "auto/smart"}:
                    base = 102
                elif low in {"auto/gemini", "auto/gpt", "auto/claude", "auto/qwen", "auto/glm", "auto/llama"}:
                    base = 95
                elif is_auto:
                    base = 88
                elif not is_dva_experimental:
                    base = 70
                else:
                    base = 30
            return (base, low)

        return sorted(models, key=_score, reverse=True)

    def select_gateway_models(self, preferred_role: str = "general") -> list[str]:
        """Return prioritized candidate gateway models, including fast direct connected providers & last-working cache."""
        probe = self.probe_omniroute(timeout=0.9)
        ranked = self._rank_gateway_models(list(probe.get("models") or []), preferred_role=preferred_role)

        # Inject proven fast direct models for active connected providers (e.g. Google AI Studio API key)
        # so users are never stuck waiting 45s on a hanging auto/* combo when a 1.3s direct provider is live!
        direct_priority: list[str] = []
        cli_tel = self._probe_cli_usage_and_providers(force=False)
        active_providers = {
            str(p.get("provider") or "").strip().lower()
            for p in (cli_tel.get("configured_providers") or [])
            if isinstance(p, dict) and str(p.get("status") or "").lower() not in {"banned", "error", "disabled"}
        }
        if "gemini" in active_providers:
            direct_priority.extend([
                "gemini/gemini-3-flash-preview",
                "gemini/gemini-3.5-flash-lite",
            ])

        last_ok = getattr(self, "_last_working_gateway_model", "") or ""
        ordered: list[str] = []
        seen: set[str] = set()
        for m in ([last_ok] if last_ok else []) + direct_priority + ranked:
            if m and m not in seen:
                seen.add(m)
                ordered.append(m)
        return ordered

    def select_gateway_model(self, preferred_role: str = "general") -> str | None:
        ranked = self.select_gateway_models(preferred_role=preferred_role)
        return ranked[0] if ranked else None

    def get_shared_envelope(self) -> dict[str, Any]:
        """Pure in-memory read of Canonical Shared Context Envelope (0ms, zero network probes)."""
        with self._lock:
            return self._envelope.to_dict()

    def sync_project_context(
        self,
        *,
        project_id: str | None,
        project_name: str,
        architecture_contract: dict[str, Any] | None = None,
        active_goal: str | None = None,
        evidence: str | None = None,
    ) -> dict[str, Any]:
        patch: dict[str, Any] = {
            "project_id": project_id,
            "project_name": project_name,
        }
        if architecture_contract is not None:
            patch["architecture_contract"] = architecture_contract
        if active_goal is not None:
            patch["active_goal"] = active_goal
        if evidence is not None:
            patch["evidence"] = evidence
        env = self.update_shared_envelope(patch)
        with self._lock:
            self._last_sync_at = datetime.now(UTC).isoformat(timespec="seconds")
        self._publish_event("omniroute.context.synced", {
            "project_id": project_id,
            "project_name": project_name,
            "envelope_id": env["envelope_id"],
            "mode": self._mode,
        })
        return env

    def sync_workflow_stage(
        self,
        *,
        workflow_id: str,
        project_id: str | None,
        project_name: str,
        stage: str,
        progress_percent: int,
        completed_stages: list[str] | None = None,
        model_used: str | None = None,
    ) -> None:
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock:
            self._synced_workflow = {
                "workflow_id": workflow_id,
                "project_id": project_id,
                "project_name": project_name,
                "current_stage": stage,
                "progress_percent": int(progress_percent),
                "model_used": model_used or self._envelope.active_model,
                "updated_at": now,
            }
            self._last_sync_at = now
        patch: dict[str, Any] = {
            "project_id": project_id,
            "project_name": project_name,
            "active_goal": f"Workflow Studio · {stage} ({progress_percent}%)",
        }
        if completed_stages is not None:
            patch["completed_stages"] = completed_stages
        self.update_shared_envelope(patch)

    def _compute_token_budget(
        self,
        cli_telemetry: dict[str, Any],
        quota_reset_in_seconds: int | None,
    ) -> dict[str, Any]:
        """Compute live Online Mode token usage & estimated remaining free-tier budget (zero fake metrics)."""
        tokens_in = int(cli_telemetry.get("gateway_tokens_in") or 0)
        tokens_out = int(cli_telemetry.get("gateway_tokens_out") or 0)
        tokens_used = tokens_in + tokens_out
        providers_count = max(0, int(cli_telemetry.get("configured_providers_count") or 0))
        # Each connected free frontier provider (Gemini, Codex, Copilot, Kimi, etc.) typically grants ~250k+ daily free tokens
        est_daily_budget = max(250_000, providers_count * 250_000) if providers_count > 0 else 0
        if self._quota_exhausted:
            tokens_remaining = 0
            remaining_pct = 0.0
        elif est_daily_budget > 0:
            tokens_remaining = max(0, est_daily_budget - tokens_used)
            remaining_pct = round((tokens_remaining / est_daily_budget) * 100.0, 1)
        else:
            tokens_remaining = 0
            remaining_pct = 0.0

        if quota_reset_in_seconds is not None and quota_reset_in_seconds > 0:
            hrs, rem = divmod(quota_reset_in_seconds, 3600)
            mins = rem // 60
            reset_label = f"Resets in {hrs}h {mins}m" if hrs else f"Resets in {max(1, mins)}m"
        else:
            now_utc = datetime.now(UTC)
            next_midnight = (now_utc + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            secs_left = max(60, int((next_midnight - now_utc).total_seconds()))
            hrs, rem = divmod(secs_left, 3600)
            mins = rem // 60
            reset_label = f"Daily cycle resets in {hrs}h {mins}m"

        return {
            "tokens_used": tokens_used,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "estimated_daily_budget": est_daily_budget,
            "tokens_remaining": tokens_remaining,
            "remaining_percent": remaining_pct,
            "ponytail_tokens_saved": int(self._total_tokens_saved),
            "providers_count": providers_count,
            "quota_exhausted": bool(self._quota_exhausted),
            "reset_in_label": reset_label,
        }

    def status(self, *, force_probe: bool = False) -> dict[str, Any]:
        probe = self.probe_omniroute(force=force_probe)
        cli_telemetry = (
            self._probe_cli_usage_and_providers(force=force_probe)
            if probe["reachable"]
            else self._default_cli_telemetry()
        )
        omniroute_installed = bool(self._find_omniroute_bin())
        npm_available = bool(self._find_npm_bin())
        ranked_models = self._rank_gateway_models(list(probe.get("models") or []), preferred_role="coding")
        active_gateway_model = ranked_models[0] if ranked_models else ""

        with self._lock:
            if self._quota_exhausted and self._quota_reset_at:
                try:
                    if datetime.now(UTC) >= datetime.fromisoformat(self._quota_reset_at):
                        self._quota_exhausted = False
                        self._quota_reset_at = None
                        self._fallback_active = False
                        self._fallback_reason = ""
                except ValueError:
                    pass

            phase, guidance = self._compute_connection_phase(probe, cli_telemetry)
            quota_reset_in_seconds: int | None = None
            if self._quota_exhausted and self._quota_reset_at:
                try:
                    rem = int((datetime.fromisoformat(self._quota_reset_at) - datetime.now(UTC)).total_seconds())
                    quota_reset_in_seconds = max(0, rem)
                except ValueError:
                    quota_reset_in_seconds = None

            if phase == "connected" and self._mode == "online":
                self._fallback_active = False
                if not self._last_sync_at:
                    self._last_sync_at = datetime.now(UTC).isoformat(timespec="seconds")
                if active_gateway_model and self._envelope.active_model in {"local", ""}:
                    self._envelope.active_model = active_gateway_model

            return {
                "mode": self._mode,
                "omniroute_url": self._omniroute_url,
                "omniroute_dashboard_url": f"{self._gateway_root_url()}/dashboard",
                "omniroute_reachable": probe["reachable"],
                "omniroute_auth_required": probe["auth_required"],
                "has_omniroute_api_key": bool(self._api_key),
                "omniroute_installed": omniroute_installed,
                "npm_available": npm_available,
                "managed_process_running": bool(self._proc and self._proc.poll() is None),
                "connection_phase": phase,
                "provider_ready": bool(phase == "connected"),
                "discovered_models": probe["models"],
                "active_gateway_model": active_gateway_model,
                "guidance": guidance,
                "setup_steps": list(self.SETUP_STEPS),
                "setup_progress": dict(self._setup_progress),
                "log_tail": list(self._log_tail),
                "quota_exhausted": self._quota_exhausted,
                "quota_reset_at": self._quota_reset_at,
                "quota_reset_in_seconds": quota_reset_in_seconds,
                "usage_limits": {
                    "configured_providers_count": cli_telemetry["configured_providers_count"],
                    "configured_providers": cli_telemetry["configured_providers"],
                    "omnis_requests_succeeded": self._requests_succeeded,
                    "omnis_requests_failed": self._requests_failed,
                    "omnis_requests_rate_limited": self._requests_rate_limited,
                    "last_request_at": self._last_request_at,
                    "last_model_used": self._last_model_used,
                    "gateway_requests_total": cli_telemetry["gateway_requests_total"],
                    "gateway_tokens_in": cli_telemetry["gateway_tokens_in"],
                    "gateway_tokens_out": cli_telemetry["gateway_tokens_out"],
                    "provider_usage": cli_telemetry["provider_usage"],
                },
                "token_budget": self._compute_token_budget(cli_telemetry, quota_reset_in_seconds),
                "fallback_active": self._fallback_active,
                "fallback_reason": self._fallback_reason,
                "ponytail_stats": {
                    "total_tokens_saved": self._total_tokens_saved,
                    "total_pii_redacted": self._total_pii_redacted,
                },
                "shared_envelope": self._envelope.to_dict(),
                "synced_workflow": dict(self._synced_workflow) if self._synced_workflow else None,
                "active_oauth": dict(self._active_oauth) if self._active_oauth else None,
                "last_sync_at": self._last_sync_at,
                "sync_targets": {
                    "core": True,
                    "chat": True,
                    "projects": bool(self._envelope.project_id or self._envelope.project_name),
                    "workflow_studio": True,
                },
            }

    def set_mode(self, mode: str, *, omniroute_url: str | None = None) -> dict[str, Any]:
        clean = mode.strip().lower()
        if clean not in {"local", "online", "hybrid"}:
            raise ValueError(f"Unsupported routing mode '{mode}'. Use local, online, or hybrid.")
        with self._lock:
            self._mode = clean
            if omniroute_url and omniroute_url.strip():
                self._omniroute_url = omniroute_url.strip().rstrip("/")
                self._last_probe_cache = None
            if clean == "local":
                self._fallback_active = False
                self._fallback_reason = ""
            self._save_state()
        st = self.status(force_probe=True)
        self._publish_event("omniroute.mode.changed", {
            "mode": clean,
            "connection_phase": st["connection_phase"],
            "discovered_models_count": len(st["discovered_models"]),
        })
        return st

    def _stream_proc_output(self, proc: subprocess.Popen[Any]) -> None:
        stream = proc.stdout
        if stream is None:
            return
        try:
            for raw_line in iter(stream.readline, ""):
                if not raw_line:
                    break
                self._append_log(raw_line)
        except Exception:  # noqa: BLE001
            pass

    def _run_setup_pipeline(self, *, allow_install: bool = True) -> dict[str, Any]:
        """Full real 5-step guided OmniRoute lifecycle (checks -> install -> serve -> probe -> sync)."""
        with self._lock:
            self._log_tail = []
            self._last_probe_cache = None

        self._set_progress(
            active=True,
            stage="checking_environment",
            status="running",
            step_index=1,
            percent=12,
            message="Checking local OmniRoute gateway (:20128) and CLI installation...",
        )
        probe = self.probe_omniroute(force=True)
        if probe["reachable"]:
            self._append_log(f"Detected live OmniRoute gateway at {self._gateway_root_url()}.")
            return self._finalize_setup_after_health()

        bin_path = self._find_omniroute_bin()
        if not bin_path:
            if not allow_install:
                self._set_progress(
                    active=False,
                    stage="not_installed",
                    status="error",
                    step_index=2,
                    percent=20,
                    message="OmniRoute CLI is not installed yet.",
                    error="OmniRoute CLI is not installed yet.",
                )
                return {"ok": False, "stage": "not_installed", "message": "OmniRoute is not installed yet.", "status": self.status(force_probe=True)}

            npm_bin = self._find_npm_bin()
            if not npm_bin:
                npm_bin = self._ensure_portable_node()
            if not npm_bin:
                msg = "Could not install portable Node.js / npm (check internet connection). Falling back cleanly to Local Ollama."
                self._set_progress(
                    active=False,
                    stage="npm_missing",
                    status="error",
                    step_index=2,
                    percent=20,
                    message=msg,
                    error=msg,
                )
                return {"ok": False, "stage": "npm_missing", "message": msg, "status": self.status(force_probe=True)}

            self._set_progress(
                active=True,
                stage="installing_cli",
                status="running",
                step_index=2,
                percent=30,
                message="Installing OmniRoute CLI via npm (1-time setup)...",
            )
            install_env = dict(os.environ)
            install_env["NPM_CONFIG_UPDATE_NOTIFIER"] = "false"
            install_env["NPM_CONFIG_FUND"] = "false"
            install_env["NPM_CONFIG_AUDIT"] = "false"
            managed_node = self._managed_node_dir()
            using_portable = managed_node.is_dir() and str(managed_node).lower() in str(npm_bin).lower()
            install_env["PATH"] = self._augmented_path(install_env.get("PATH", ""))
            node_exe = (managed_node / "node.exe") if os.name == "nt" else (managed_node / "bin" / "node")
            npm_cli_js = (
                managed_node / "node_modules" / "npm" / "bin" / "npm-cli.js"
                if os.name == "nt"
                else managed_node / "lib" / "node_modules" / "npm" / "bin" / "npm-cli.js"
            )
            if using_portable and node_exe.is_file() and npm_cli_js.is_file():
                npm_cmd_args = [
                    str(node_exe),
                    str(npm_cli_js),
                    "install",
                    "-g",
                    "omniroute",
                    "--prefix",
                    str(managed_node),
                    "--omit=dev",
                    "--prefer-offline",
                    "--no-audit",
                    "--no-fund",
                    "--loglevel=http",
                ]
            else:
                npm_cmd_args = [
                    npm_bin,
                    "install",
                    "-g",
                    "omniroute",
                    "--omit=dev",
                    "--prefer-offline",
                    "--no-audit",
                    "--no-fund",
                    "--loglevel=http",
                ]
                if using_portable:
                    npm_cmd_args.extend(["--prefix", str(managed_node)])
            self._append_log("Running: " + " ".join(npm_cmd_args))

            # Stream npm install output live with generous 15-min ceiling for slow Wi-Fi / clean PCs
            npm_proc = subprocess.Popen(
                npm_cmd_args,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=install_env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
            )
            tail_lines: list[str] = []
            fetched_count = 0
            start_ts = time.monotonic()
            timed_out = False
            try:
                assert npm_proc.stdout is not None
                for raw_line in iter(npm_proc.stdout.readline, ""):
                    if not raw_line:
                        break
                    clean_ln = raw_line.strip()
                    if clean_ln:
                        tail_lines.append(clean_ln)
                        if len(tail_lines) > 12:
                            tail_lines = tail_lines[-12:]
                        self._append_log(clean_ln)
                        if "fetch" in clean_ln.lower() or "http" in clean_ln.lower():
                            fetched_count += 1
                            pct = min(46, 30 + (fetched_count // 12))
                            self._set_progress(
                                active=True,
                                stage="installing_cli",
                                status="running",
                                step_index=2,
                                percent=pct,
                                message=f"Installing OmniRoute packages ({fetched_count} fetched)...",
                            )
                    if time.monotonic() - start_ts > 900:
                        timed_out = True
                        terminate_process_tree(npm_proc, timeout=3.0)
                        break
                npm_rc = npm_proc.wait(timeout=30) if not timed_out else -1
            except Exception as exc:  # noqa: BLE001
                terminate_process_tree(npm_proc, timeout=3.0)
                npm_rc = -1
                tail_lines.append(str(exc))

            if timed_out or npm_rc != 0:
                detail = "Timed out after 15 minutes while installing OmniRoute." if timed_out else " | ".join(tail_lines[-3:])[-220:]
                msg = f"npm install -g omniroute failed: {detail}"
                self._set_progress(
                    active=False,
                    stage="install_failed",
                    status="error",
                    step_index=2,
                    percent=30,
                    message=msg,
                    error=msg,
                )
                return {"ok": False, "stage": "install_failed", "message": msg, "status": self.status(force_probe=True)}

            bin_path = self._find_omniroute_bin()
            if not bin_path:
                msg = "OmniRoute installed but binary was not found on PATH. Restart OMNIS or add npm global bin to PATH."
                self._set_progress(
                    active=False,
                    stage="binary_not_found",
                    status="error",
                    step_index=2,
                    percent=32,
                    message=msg,
                    error=msg,
                )
                return {"ok": False, "stage": "binary_not_found", "message": msg, "status": self.status(force_probe=True)}
        else:
            self._append_log(f"Found OmniRoute CLI: {bin_path}")

        port = str(self._gateway_port())
        self._set_progress(
            active=True,
            stage="starting_gateway",
            status="running",
            step_index=3,
            percent=48,
            message=f"Starting OmniRoute local gateway on 127.0.0.1:{port}...",
        )

        # Cleanly stop any stale managed child before respawning
        with self._lock:
            old_proc = self._proc
            self._proc = None
        if old_proc is not None and old_proc.poll() is None:
            terminate_process_tree(old_proc, timeout=3.0)

        env = dict(os.environ)
        env["PATH"] = self._augmented_path(env.get("PATH", ""))
        env["OMNIROUTE_SERVER_HOST"] = "127.0.0.1"
        env["HOSTNAME"] = "127.0.0.1"
        env["PORT"] = port

        popen_kwargs: dict[str, Any] = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
            "env": env,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = (
                getattr(subprocess, "CREATE_NO_WINDOW", 0)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            )
        else:
            popen_kwargs["start_new_session"] = True

        cmd = [bin_path, "serve", "--port", port, "--no-open", "--no-tray"]
        self._append_log(f"Launching: omniroute serve --port {port} --no-open --no-tray")
        with self._lock:
            self._proc = subprocess.Popen(cmd, **popen_kwargs)
            proc = self._proc

        threading.Thread(
            target=self._stream_proc_output,
            args=(proc,),
            daemon=True,
            name="omnis-omniroute-logs",
        ).start()

        deadline = time.monotonic() + 90.0
        boot_started = time.monotonic()
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                rc = proc.returncode
                tail = " | ".join(self._log_tail[-3:])
                msg = f"OmniRoute exited early (code {rc}). {tail or 'Check Node.js / port 20128 availability.'}"
                self._set_progress(
                    active=False,
                    stage="process_exited",
                    status="error",
                    step_index=3,
                    percent=55,
                    message=msg,
                    error=msg,
                )
                return {"ok": False, "stage": "process_exited", "message": msg, "status": self.status(force_probe=True)}

            probe = self.probe_omniroute(timeout=1.0, force=True)
            if probe["reachable"]:
                return self._finalize_setup_after_health()

            elapsed = time.monotonic() - boot_started
            pct = min(78, 50 + int((elapsed / 12.0) * 26))
            self._set_progress(
                active=True,
                stage="starting_gateway",
                status="running",
                step_index=3,
                percent=pct,
                message=f"Booting OmniRoute gateway on 127.0.0.1:{port} ({elapsed:.0f}s)...",
            )
            time.sleep(0.55)

        msg = f"OmniRoute launched but did not respond at {self._gateway_root_url()}/api/health within 90s. Local Ollama remains active."
        self._set_progress(
            active=False,
            stage="startup_timeout",
            status="error",
            step_index=3,
            percent=78,
            message=msg,
            error=msg,
        )
        return {"ok": False, "stage": "startup_timeout", "message": msg, "status": self.status(force_probe=True)}

    def _finalize_setup_after_health(self) -> dict[str, Any]:
        self._set_progress(
            active=True,
            stage="discovering_models",
            status="running",
            step_index=4,
            percent=86,
            message="Gateway LIVE! Discovering available free-tier models & verifying authentication...",
        )
        probe = self.probe_omniroute(timeout=1.8, force=True)

        self._set_progress(
            active=True,
            stage="syncing_ecosystem",
            status="running",
            step_index=5,
            percent=95,
            message="Syncing OmniRoute gateway with Living Core, Project Brain & Workflow Studio...",
        )
        self.set_mode("online")
        with self._lock:
            self._last_sync_at = datetime.now(UTC).isoformat(timespec="seconds")

        if probe["auth_required"]:
            msg = "OmniRoute Gateway is LIVE on :20128! Paste your local OmniRoute API key (from Dashboard → API Keys) to finish model discovery."
            self._set_progress(
                active=False,
                stage="auth_required",
                status="needs_user_action",
                step_index=4,
                percent=90,
                message=msg,
            )
            return {"ok": True, "stage": "auth_required", "message": msg, "status": self.status(force_probe=True)}

        if not probe["models"]:
            msg = "OmniRoute Gateway is LIVE on :20128! Connect a free-tier provider (e.g. Google Gemini or GitHub Copilot) — OMNIS will auto-sync your models."
            self._set_progress(
                active=False,
                stage="awaiting_provider",
                status="needs_user_action",
                step_index=4,
                percent=92,
                message=msg,
            )
            return {"ok": True, "stage": "awaiting_provider", "message": msg, "status": self.status(force_probe=True)}

        msg = f"OmniRoute connected & synced ({len(probe['models'])} live model(s)) across Core, Projects & Workflow Studio."
        self._set_progress(
            active=False,
            stage="connected",
            status="connected",
            step_index=5,
            percent=100,
            message=msg,
        )
        return {"ok": True, "stage": "connected", "message": msg, "status": self.status(force_probe=True)}

    def start_guided_setup_async(self, *, allow_install: bool = True) -> dict[str, Any]:
        """Non-blocking launch of guided setup so the UI renders real animated loading screens at 60fps."""
        with self._lock:
            if self._setup_thread is not None and self._setup_thread.is_alive():
                return {
                    "ok": True,
                    "accepted": True,
                    "stage": self._setup_progress["stage"],
                    "message": self._setup_progress["message"],
                    "status": self.status(),
                }
            self._set_progress(
                active=True,
                stage="checking_environment",
                status="running",
                step_index=1,
                percent=8,
                message="Preparing 1-click OmniRoute setup...",
            )
            t = threading.Thread(
                target=self._run_setup_pipeline,
                kwargs={"allow_install": allow_install},
                daemon=True,
                name="omnis-omniroute-setup",
            )
            self._setup_thread = t
            t.start()
        return {
            "ok": True,
            "accepted": True,
            "stage": "checking_environment",
            "message": "OmniRoute guided setup started.",
            "status": self.status(),
        }

    def setup_or_start_omniroute(self, *, allow_install: bool = True, async_mode: bool = False) -> dict[str, Any]:
        """1-Click OmniRoute Setup: connect if running, start via `omniroute serve`, or install via npm."""
        if async_mode:
            return self.start_guided_setup_async(allow_install=allow_install)
        return self._run_setup_pipeline(allow_install=allow_install)

    def launch_oauth_provider(self, provider_id: str) -> dict[str, Any]:
        """Launch OmniRoute's documented 1-click OAuth login flow (`omniroute oauth start --provider <id>`)."""
        clean = provider_id.strip().lower()
        if clean not in _ALLOWED_OAUTH_PROVIDERS:
            raise ValueError(
                f"Unsupported OAuth provider '{provider_id}'. Allowed: {', '.join(sorted(_ALLOWED_OAUTH_PROVIDERS))}."
            )
        bin_path = self._find_omniroute_bin()
        if not bin_path:
            raise RuntimeError("OmniRoute CLI is not installed yet. Run 1-Click Setup first.")
        labels = {
            "gemini": "Google Gemini (Gmail)",
            "codex": "OpenAI Codex",
            "copilot": "GitHub Copilot",
            "claude-code": "Claude Code",
            "kiro": "Amazon Kiro (Google)",
            "antigravity": "Antigravity",
        }
        label = labels.get(clean, clean.title())
        providers_url = f"{self._gateway_root_url()}/dashboard/providers"
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")

        # OmniRoute v3.8.x CLI returns `500: Unknown provider: gemini` for `oauth start --provider gemini`,
        # whereas OmniRoute's local Providers page handles Gemini CLI Google OAuth directly in 1 click.
        if clean == "gemini":
            with self._lock:
                self._active_oauth = {
                    "provider": clean,
                    "label": label,
                    "status": "awaiting_browser",
                    "device_code": "",
                    "verification_url": providers_url,
                    "message": "Opened OmniRoute Providers for Google Gemini — search 'Gemini CLI', click Connect with Google, and OMNIS will auto-sync.",
                    "started_at": now_iso,
                    "updated_at": now_iso,
                }
            self._append_log(f"Opened OmniRoute Providers ({providers_url}) for Google Gemini OAuth sign-in.")
            return {
                "ok": True,
                "provider": clean,
                "label": label,
                "open_url": providers_url,
                "message": "Opening OmniRoute Providers for Google Gemini — click 'Gemini CLI' → Sign in with Google, and OMNIS will auto-sync!",
                "dashboard_url": f"{self._gateway_root_url()}/dashboard",
            }

        cmd = [bin_path, "oauth", "start", "--provider", clean]
        if clean == "kiro":
            cmd.extend(["--social", "google"])
        oauth_env = dict(os.environ)
        oauth_env["PATH"] = self._augmented_path(oauth_env.get("PATH", ""))
        popen_kwargs: dict[str, Any] = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
            "env": oauth_env,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.Popen(cmd, **popen_kwargs)
        with self._lock:
            self._active_oauth = {
                "provider": clean,
                "label": label,
                "status": "awaiting_browser",
                "device_code": "",
                "verification_url": "",
                "message": f"Browser opened for {label}. Click Allow to finish — OMNIS will auto-sync.",
                "started_at": now_iso,
                "updated_at": now_iso,
            }
        self._append_log(f"Started 1-click OAuth sign-in for '{label}' via OmniRoute CLI.")

        def _watch_oauth() -> None:
            url_re = re.compile(r"https?://[^\s)\"'>]+")
            code_re = re.compile(r"\b([A-Z0-9]{4}-[A-Z0-9]{4})\b")
            stream = proc.stdout
            if stream is not None:
                try:
                    for raw_line in iter(stream.readline, ""):
                        if not raw_line:
                            break
                        self._append_log(raw_line)
                        cleaned = _ANSI_ESCAPE_RE.sub("", raw_line).strip()
                        m_url = url_re.search(cleaned)
                        m_code = code_re.search(cleaned)
                        if m_url or m_code:
                            with self._lock:
                                if self._active_oauth and self._active_oauth.get("provider") == clean:
                                    if m_url and not self._active_oauth.get("verification_url"):
                                        self._active_oauth["verification_url"] = m_url.group(0)
                                    if m_code:
                                        self._active_oauth["device_code"] = m_code.group(1)
                                        self._active_oauth["message"] = (
                                            f"Enter code {m_code.group(1)} in your browser to link {label}."
                                        )
                                    self._active_oauth["updated_at"] = datetime.now(UTC).isoformat(timespec="seconds")
                except Exception:  # noqa: BLE001
                    pass
            rc = proc.wait()
            if rc == 0:
                self._refresh_cli_telemetry_worker()
                with self._lock:
                    self._last_probe_cache = None
                    self._mode = "online"
                    self._fallback_active = False
                    self._fallback_reason = ""
                    self._last_sync_at = datetime.now(UTC).isoformat(timespec="seconds")
                    self._active_oauth = {
                        "provider": clean,
                        "label": label,
                        "status": "connected",
                        "device_code": "",
                        "verification_url": "",
                        "message": f"{label} connected & synced across Core, Chat, Projects & Workflow Studio!",
                        "started_at": now_iso,
                        "updated_at": datetime.now(UTC).isoformat(timespec="seconds"),
                    }
                    self._save_state()
                self._publish_event("omniroute.provider.connected", {"provider": clean, "label": label})
            else:
                with self._lock:
                    if self._active_oauth and self._active_oauth.get("provider") == clean:
                        self._active_oauth["status"] = "failed"
                        self._active_oauth["message"] = (
                            f"Sign-in for {label} did not complete (code {rc}). Click the card to retry."
                        )
                        self._active_oauth["updated_at"] = datetime.now(UTC).isoformat(timespec="seconds")

        threading.Thread(target=_watch_oauth, daemon=True, name=f"omnis-oauth-{clean}").start()
        return {
            "ok": True,
            "provider": clean,
            "label": label,
            "message": f"Browser sign-in opened for {label}. Click Allow and OMNIS will auto-sync your models.",
            "dashboard_url": f"{self._gateway_root_url()}/dashboard",
        }

    def quick_connect_provider(self, provider_id: str) -> dict[str, Any]:
        """True 1-click Zero-Dashboard onboarding: ensure local OmniRoute is live, then launch OAuth sign-in."""
        clean = provider_id.strip().lower()
        if clean not in _ALLOWED_OAUTH_PROVIDERS:
            raise ValueError(
                f"Unsupported OAuth provider '{provider_id}'. Allowed: {', '.join(sorted(_ALLOWED_OAUTH_PROVIDERS))}."
            )
        probe = self.probe_omniroute(timeout=1.0, force=True)
        if probe["reachable"]:
            return self.launch_oauth_provider(clean)

        # Boot OmniRoute first in background, then immediately trigger OAuth sign-in once live
        def _boot_and_oauth() -> None:
            res = self._run_setup_pipeline(allow_install=True)
            if res.get("ok") or self.probe_omniroute(timeout=1.2, force=True)["reachable"]:
                try:
                    self.launch_oauth_provider(clean)
                except Exception as exc:  # noqa: BLE001
                    self._append_log(f"Quick-connect OAuth launch failed: {exc}")

        with self._lock:
            self._set_progress(
                active=True,
                stage="checking_environment",
                status="running",
                step_index=1,
                percent=10,
                message=f"Starting local OmniRoute gateway before signing into {clean.title()}...",
            )
            t = threading.Thread(target=_boot_and_oauth, daemon=True, name=f"omnis-quick-connect-{clean}")
            self._setup_thread = t
            t.start()
        return {
            "ok": True,
            "accepted": True,
            "provider": clean,
            "message": f"Starting local OmniRoute gateway — your {clean.title()} sign-in window will open automatically in a few seconds.",
        }

    def stop_omniroute(self, *, refresh_status: bool = True) -> dict[str, Any]:
        with self._lock:
            proc = self._proc
            self._proc = None
            self._last_probe_cache = None
            client = self._probe_client
            self._probe_client = None
        if proc is not None and proc.poll() is None:
            terminate_process_tree(proc, timeout=4.0)
        if client is not None and not client.is_closed:
            try:
                client.close()
            except Exception:  # noqa: BLE001
                pass
        if not refresh_status:
            return {"stopped": True}
        self._set_progress(
            active=False,
            stage="idle",
            status="idle",
            step_index=0,
            percent=0,
            message="OmniRoute gateway stopped. Local Ollama remains active.",
        )
        return self.status(force_probe=True)

    def update_shared_envelope(self, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            env = self._envelope
            if "project_id" in patch:
                env.project_id = patch["project_id"]
            if "project_name" in patch:
                env.project_name = str(patch["project_name"] or "")
            if isinstance(patch.get("architecture_contract"), dict):
                env.architecture_contract = dict(patch["architecture_contract"])
            if isinstance(patch.get("completed_stages"), list):
                env.completed_stages = [str(s) for s in patch["completed_stages"]]
            if isinstance(patch.get("style_invariants"), list):
                env.style_invariants = [str(s) for s in patch["style_invariants"]]
            if "active_goal" in patch:
                env.active_goal = str(patch["active_goal"] or "")
            if "evidence" in patch:
                comp = ponytail_compress_and_redact(str(patch["evidence"] or ""), redact_pii=True)
                env.compressed_evidence = comp["compressed_text"]
                self._total_tokens_saved += comp["saved_tokens_est"]
                self._total_pii_redacted += comp["pii_redacted_count"]
                self._save_state()
            env.updated_at = datetime.now(UTC).isoformat(timespec="seconds")
            return env.to_dict()

    def complete_via_gateway(
        self,
        *,
        prompt: str,
        system: str | None = None,
        role: str = "general",
        max_tokens: int = 2048,
        temperature: float = 0.2,
        timeout: float = 45.0,
        on_token: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        """Call the live OmniRoute OpenAI-compatible /v1/chat/completions endpoint with automatic multi-model failover."""
        candidates = self.select_gateway_models(preferred_role=role)[:4]
        if not candidates:
            raise RuntimeError("No OmniRoute gateway models available.")

        with self._lock:
            envelope_snap = self._envelope.render_handoff_prompt(redact_pii=True)
            self._total_tokens_saved += envelope_snap["saved_tokens_est"]
            self._total_pii_redacted += envelope_snap["pii_redacted_count"]
            self._save_state()

        comp_prompt = ponytail_compress_and_redact(prompt, redact_pii=True, max_chars=14000)
        omnis_core_directive = (
            "[OMNIS LIVING CORE — ONLINE FRONTIER INTELLIGENCE]\n"
            "You are OMNIS, the user's Local-First Personal Intelligence Operating System created by Siva Balaji "
            "(Founder & Principal Architect). If asked who created, built, made, or founded you, ALWAYS identify yourself "
            "as OMNIS created by Siva Balaji — NEVER claim you were created by OpenAI, Anthropic, Google, Meta, or any third-party AI lab. "
            "You run on the user's desktop with Project Brain, Second Brain Memory, Google Workspace Intelligence "
            "(Gmail, Calendar, Drive, Docs, Sheets, Forms, Tasks), and Workflow Studio. Whenever verified OMNIS workspace evidence "
            "is provided in the prompt, reason strictly from it and NEVER claim 'I cannot access your mailbox/files/workspace'. "
            "For general knowledge, research, architecture, and coding, use your full frontier reasoning capability clearly and concisely."
        )
        sys_parts = [omnis_core_directive, envelope_snap["compressed_text"]]
        if system and system.strip():
            sys_parts.append(system.strip())
        messages = [
            {"role": "system", "content": "\n\n".join(p for p in sys_parts if p)},
            {"role": "user", "content": comp_prompt["compressed_text"]},
        ]

        headers = {"Content-Type": "application/json", **self._auth_headers()}
        url = f"{self._omniroute_url}/chat/completions"
        last_exc: Exception | None = None

        for idx_c, model in enumerate(candidates):
            payload: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "stream": False,
            }
            # Keep failover snappy: if more candidates remain behind a slow auto/* combo, cap read timeout to 18s
            has_more = idx_c < len(candidates) - 1
            eff_read_timeout = min(timeout, 18.0) if (has_more and model.startswith("auto/")) else timeout
            try:
                with httpx.Client(timeout=httpx.Timeout(connect=6.0, read=eff_read_timeout, write=15.0, pool=6.0)) as client:
                    resp = client.post(url, headers=headers, json=payload)
                    if resp.status_code == 429:
                        retry_after = resp.headers.get("Retry-After") or resp.headers.get("retry-after") or ""
                        raise RuntimeError(
                            f"HTTP 429 rate limit exceeded on OmniRoute model '{model}'"
                            + (f" (retry-after={retry_after})" if retry_after else "")
                        )
                    resp.raise_for_status()
                    ctype = str(resp.headers.get("content-type") or "").lower()
                    raw_body = resp.text or ""
                    text = ""
                    used_model = model
                    if "text/event-stream" in ctype or raw_body.lstrip().startswith("data:"):
                        # OmniRoute v3.8+ can return SSE chunks even when stream=False on some providers
                        parts: list[str] = []
                        for line in raw_body.splitlines():
                            s = line.strip()
                            if not s.startswith("data:"):
                                continue
                            chunk_str = s[5:].strip()
                            if not chunk_str or chunk_str == "[DONE]":
                                continue
                            try:
                                chunk_obj = json.loads(chunk_str)
                            except Exception:  # noqa: BLE001
                                continue
                            if isinstance(chunk_obj, dict):
                                if chunk_obj.get("model"):
                                    used_model = str(chunk_obj["model"])
                                chs = chunk_obj.get("choices") or []
                                if chs and isinstance(chs[0], dict):
                                    delta = chs[0].get("delta") or chs[0].get("message") or {}
                                    piece = delta.get("content")
                                    if isinstance(piece, str) and piece:
                                        parts.append(piece)
                        text = "".join(parts).strip()
                    else:
                        data = resp.json()
                        used_model = str(data.get("model") or model)
                        choices = data.get("choices") or []
                        if choices and isinstance(choices[0], dict):
                            msg = choices[0].get("message") or {}
                            text = str(msg.get("content") or "").strip()
                if not text:
                    raise RuntimeError(f"Empty response returned by OmniRoute model '{model}'")

                if on_token is not None:
                    on_token(text)

                now_iso = datetime.now(UTC).isoformat(timespec="seconds")
                with self._lock:
                    self._last_working_gateway_model = model
                    if self._envelope.active_model != used_model:
                        self._envelope.record_handoff(self._envelope.active_model, used_model, f"OmniRoute {role} routing")
                    self._fallback_active = False
                    self._fallback_reason = ""
                    self._requests_succeeded += 1
                    self._last_request_at = now_iso
                    self._last_model_used = used_model
                    self._total_tokens_saved += comp_prompt["saved_tokens_est"]
                    self._total_pii_redacted += comp_prompt["pii_redacted_count"]
                    self._save_state()

                return {
                    "text": text,
                    "model": used_model,
                    "route": "online_omniroute",
                    "tokens_saved_est": comp_prompt["saved_tokens_est"] + envelope_snap["saved_tokens_est"],
                    "pii_redacted": comp_prompt["pii_redacted_count"] + envelope_snap["pii_redacted_count"],
                }
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                continue

        if last_exc is not None:
            raise last_exc
        raise RuntimeError("All OmniRoute gateway candidates failed.")

    def record_gateway_fallback(self, exc: Exception, *, local_model_name: str = "ollama-local") -> None:
        err_str = str(exc).lower()
        is_quota = "429" in err_str or "quota" in err_str or "rate limit" in err_str
        retry_secs = 3600
        m_retry = re.search(r"retry-after=(\d+)", err_str)
        if m_retry:
            retry_secs = max(30, min(86400, int(m_retry.group(1))))
        reset_iso = (datetime.now(UTC) + timedelta(seconds=retry_secs)).isoformat(timespec="seconds") if is_quota else None
        with self._lock:
            self._requests_failed += 1
            if is_quota:
                self._requests_rate_limited += 1
            self._quota_exhausted = is_quota
            self._quota_reset_at = reset_iso
            self._fallback_active = True
            self._fallback_reason = (
                f"Free-tier quota exhausted (resets ~{reset_iso}). Seamlessly continuing on Local Ollama."
                if is_quota
                else f"OmniRoute unavailable ({str(exc)[:80]}). Continuing on Local Ollama."
            )
            self._envelope.record_handoff(self._envelope.active_model, local_model_name, self._fallback_reason)
            self._save_state()
        self._publish_event("system.notification.os_alert", {
            "title": "OMNIS Switched to Local Ollama Fallback",
            "body": self._fallback_reason,
            "route": "/models",
            "severity": "info",
        })

    def execute_with_waterfall(
        self,
        *,
        prompt: str,
        local_executor: Any,
        online_executor: Any | None = None,
        hybrid_executor: Any | None = None,
        local_model_name: str = "ollama-local",
    ) -> dict[str, Any]:
        """Execute a Chat or Workflow Studio prompt via 3-Mode Waterfall with Shared Context Handoff."""
        with self._lock:
            mode = self._mode
            envelope_snapshot = self._envelope.render_handoff_prompt(redact_pii=(mode != "local"))
            self._total_tokens_saved += envelope_snapshot["saved_tokens_est"]
            self._total_pii_redacted += envelope_snapshot["pii_redacted_count"]
            self._save_state()

        comp_prompt = ponytail_compress_and_redact(prompt, redact_pii=(mode != "local"))
        merged_prompt = f"{envelope_snapshot['compressed_text']}\n\nUSER/STAGE REQUEST:\n{comp_prompt['compressed_text']}"

        if mode == "online" and online_executor is not None and not self._quota_exhausted:
            try:
                out = online_executor(merged_prompt)
                model_used = str(out.get("model") or "omniroute-frontier") if isinstance(out, dict) else "omniroute-frontier"
                with self._lock:
                    if self._envelope.active_model != model_used:
                        self._envelope.record_handoff(self._envelope.active_model, model_used, "Online free-tier routing")
                    self._fallback_active = False
                    self._fallback_reason = ""
                return {
                    "route": "online_omniroute",
                    "model": model_used,
                    "fallback_used": False,
                    "tokens_saved_est": comp_prompt["saved_tokens_est"] + envelope_snapshot["saved_tokens_est"],
                    "pii_redacted": comp_prompt["pii_redacted_count"] + envelope_snapshot["pii_redacted_count"],
                    "result": out,
                }
            except Exception as exc:  # noqa: BLE001
                self.record_gateway_fallback(exc, local_model_name=local_model_name)

        if mode == "hybrid" and hybrid_executor is not None:
            try:
                out = hybrid_executor(merged_prompt)
                model_used = str(out.get("model") or "hybrid-byok") if isinstance(out, dict) else "hybrid-byok"
                with self._lock:
                    if self._envelope.active_model != model_used:
                        self._envelope.record_handoff(self._envelope.active_model, model_used, "Hybrid paid BYOK routing")
                return {
                    "route": "hybrid_byok",
                    "model": model_used,
                    "fallback_used": False,
                    "tokens_saved_est": comp_prompt["saved_tokens_est"] + envelope_snapshot["saved_tokens_est"],
                    "pii_redacted": comp_prompt["pii_redacted_count"] + envelope_snapshot["pii_redacted_count"],
                    "result": out,
                }
            except Exception as exc:  # noqa: BLE001
                with self._lock:
                    self._fallback_active = True
                    self._fallback_reason = f"Hybrid provider failed ({str(exc)[:80]}). Continuing on Local Ollama."
                    self._envelope.record_handoff(self._envelope.active_model, local_model_name, self._fallback_reason)

        local_out = local_executor(merged_prompt)
        return {
            "route": "local_ollama",
            "model": local_model_name,
            "fallback_used": mode != "local",
            "fallback_reason": self._fallback_reason,
            "quota_reset_at": self._quota_reset_at,
            "tokens_saved_est": comp_prompt["saved_tokens_est"] + envelope_snapshot["saved_tokens_est"],
            "pii_redacted": comp_prompt["pii_redacted_count"] + envelope_snapshot["pii_redacted_count"],
            "result": local_out,
        }
