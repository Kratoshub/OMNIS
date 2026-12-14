"""OMNIS V2 CP-3 — 3-Mode Intelligence Router (Local · Online 1-Click OmniRoute · Hybrid Paid BYOK),
Ponytail Token Compression + PII Redaction, & Canonical Shared Context Handoff Envelope.

Zero servers required — runs 100% locally on the user's machine ($0/month hosting cost):
  - LOCAL  : 100% offline Ollama only.
  - ONLINE : 1-click managed OmniRoute (http://127.0.0.1:20128/v1) free-tier frontier waterfall
             for both Chat & Workflow Studio, with automatic Local Ollama fallback + quota-reset tracking.
  - HYBRID : Dedicated Paid BYOK power-user routing (OpenAI / Claude / Gemini / OpenRouter)
             paired with local Ollama & strict PII redaction.
"""
from __future__ import annotations

import atexit
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from app.runtime.live_app_runner import terminate_process_tree

_DEFAULT_OMNIROUTE_URL = "http://127.0.0.1:20128/v1"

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

    # Strip boilerplate metadata lines & deduplicate repeated sentences/lines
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
    """Manages 3-mode AI routing (Local · Online OmniRoute · Hybrid BYOK), Ponytail stats & Handoff Envelope."""

    def __init__(self, storage_path: Path, *, event_bus: Any = None) -> None:
        self._storage_path = storage_path
        self._event_bus = event_bus
        self._lock = threading.RLock()
        self._proc: subprocess.Popen[Any] | None = None
        self._mode: str = "local"
        self._omniroute_url: str = os.environ.get("OMNIS_OMNIROUTE_URL", _DEFAULT_OMNIROUTE_URL).rstrip("/")
        self._quota_exhausted: bool = False
        self._quota_reset_at: str | None = None
        self._fallback_active: bool = False
        self._fallback_reason: str = ""
        self._total_tokens_saved: int = 0
        self._total_pii_redacted: int = 0
        self._envelope = CanonicalContextEnvelope()
        self._load_state()
        atexit.register(self.stop_omniroute)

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
        except Exception:  # noqa: BLE001
            pass

    def _save_state(self) -> None:
        try:
            self._storage_path.parent.mkdir(parents=True, exist_ok=True)
            self._storage_path.write_text(
                json.dumps({
                    "mode": self._mode,
                    "omniroute_url": self._omniroute_url,
                    "total_tokens_saved": self._total_tokens_saved,
                    "total_pii_redacted": self._total_pii_redacted,
                }, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    @staticmethod
    def _find_omniroute_bin() -> str | None:
        if os.name == "nt":
            return shutil.which("omniroute.cmd") or shutil.which("omniroute")
        return shutil.which("omniroute")

    @staticmethod
    def _find_npm_bin() -> str | None:
        if os.name == "nt":
            return shutil.which("npm.cmd") or shutil.which("npm")
        return shutil.which("npm")

    def probe_omniroute(self, timeout: float = 1.2) -> dict[str, Any]:
        """Probe local OmniRoute OpenAI-compatible gateway without blocking."""
        url = f"{self._omniroute_url}/models"
        try:
            resp = httpx.get(url, timeout=timeout)
            if resp.status_code == 200:
                body = resp.json()
                raw_models = body.get("data") if isinstance(body, dict) else []
                models = [str(m.get("id")) for m in (raw_models or []) if isinstance(m, dict) and m.get("id")]
                return {"reachable": True, "models": models[:30], "endpoint": self._omniroute_url}
        except Exception:  # noqa: BLE001
            pass
        return {"reachable": False, "models": [], "endpoint": self._omniroute_url}

    def status(self) -> dict[str, Any]:
        probe = self.probe_omniroute()
        with self._lock:
            # Clear expired quota window automatically
            if self._quota_exhausted and self._quota_reset_at:
                try:
                    if datetime.now(UTC) >= datetime.fromisoformat(self._quota_reset_at):
                        self._quota_exhausted = False
                        self._quota_reset_at = None
                        self._fallback_active = False
                        self._fallback_reason = ""
                except ValueError:
                    pass
            return {
                "mode": self._mode,
                "omniroute_url": self._omniroute_url,
                "omniroute_dashboard_url": self._omniroute_url.removesuffix("/v1"),
                "omniroute_reachable": probe["reachable"],
                "omniroute_installed": bool(self._find_omniroute_bin()),
                "npm_available": bool(self._find_npm_bin()),
                "managed_process_running": bool(self._proc and self._proc.poll() is None),
                "discovered_models": probe["models"],
                "quota_exhausted": self._quota_exhausted,
                "quota_reset_at": self._quota_reset_at,
                "fallback_active": self._fallback_active,
                "fallback_reason": self._fallback_reason,
                "ponytail_stats": {
                    "total_tokens_saved": self._total_tokens_saved,
                    "total_pii_redacted": self._total_pii_redacted,
                },
                "shared_envelope": self._envelope.to_dict(),
            }

    def set_mode(self, mode: str, *, omniroute_url: str | None = None) -> dict[str, Any]:
        clean = mode.strip().lower()
        if clean not in {"local", "online", "hybrid"}:
            raise ValueError(f"Unsupported routing mode '{mode}'. Use local, online, or hybrid.")
        with self._lock:
            self._mode = clean
            if omniroute_url and omniroute_url.strip():
                self._omniroute_url = omniroute_url.strip().rstrip("/")
            if clean == "local":
                self._fallback_active = False
                self._fallback_reason = ""
            self._save_state()
        return self.status()

    def setup_or_start_omniroute(self, *, allow_install: bool = True) -> dict[str, Any]:
        """1-Click OmniRoute Setup: connect if running, start if installed, or install via npm."""
        probe = self.probe_omniroute()
        if probe["reachable"]:
            self.set_mode("online")
            return {"ok": True, "stage": "connected", "message": "Connected to running OmniRoute gateway.", "status": self.status()}

        bin_path = self._find_omniroute_bin()
        if not bin_path:
            if not allow_install:
                return {
                    "ok": False,
                    "stage": "not_installed",
                    "message": "OmniRoute is not installed yet.",
                    "status": self.status(),
                }
            npm_bin = self._find_npm_bin()
            if not npm_bin:
                return {
                    "ok": False,
                    "stage": "npm_missing",
                    "message": "Node.js / npm is required for 1-click OmniRoute installation. Falling back cleanly to Local Ollama.",
                    "status": self.status(),
                }
            res = subprocess.run(
                [npm_bin, "install", "-g", "omniroute"],
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
            )
            if res.returncode != 0:
                return {
                    "ok": False,
                    "stage": "install_failed",
                    "message": f"npm install -g omniroute failed: {(res.stderr or res.stdout)[-240:].strip()}",
                    "status": self.status(),
                }
            bin_path = self._find_omniroute_bin()
            if not bin_path:
                return {
                    "ok": False,
                    "stage": "binary_not_found",
                    "message": "OmniRoute installed but binary was not found on PATH. Restart OMNIS or add npm global bin to PATH.",
                    "status": self.status(),
                }

        popen_kwargs: dict[str, Any] = {
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = (
                getattr(subprocess, "CREATE_NO_WINDOW", 0)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            )
        else:
            popen_kwargs["start_new_session"] = True

        with self._lock:
            self._proc = subprocess.Popen([bin_path, "run"], **popen_kwargs)

        deadline = time.monotonic() + 12.0
        while time.monotonic() < deadline:
            if self.probe_omniroute(timeout=1.0)["reachable"]:
                self.set_mode("online")
                return {
                    "ok": True,
                    "stage": "running",
                    "message": f"OmniRoute gateway launched cleanly at {self._omniroute_url}.",
                    "status": self.status(),
                }
            time.sleep(0.4)

        return {
            "ok": False,
            "stage": "startup_timeout",
            "message": f"OmniRoute launched but did not respond at {self._omniroute_url} within 12s. Local Ollama remains active.",
            "status": self.status(),
        }

    def stop_omniroute(self) -> dict[str, Any]:
        with self._lock:
            proc = self._proc
            self._proc = None
        if proc is not None and proc.poll() is None:
            terminate_process_tree(proc, timeout=4.0)
        return self.status()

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
                err_str = str(exc).lower()
                is_quota = "429" in err_str or "quota" in err_str or "rate limit" in err_str
                reset_iso = (datetime.now(UTC) + timedelta(hours=1)).isoformat(timespec="seconds") if is_quota else None
                with self._lock:
                    self._quota_exhausted = is_quota
                    self._quota_reset_at = reset_iso
                    self._fallback_active = True
                    self._fallback_reason = (
                        f"Free-tier quota exhausted (resets ~{reset_iso}). Seamlessly continuing on Local Ollama."
                        if is_quota
                        else f"OmniRoute unavailable ({str(exc)[:80]}). Continuing on Local Ollama."
                    )
                    self._envelope.record_handoff(self._envelope.active_model, local_model_name, self._fallback_reason)
                if self._event_bus is not None:
                    try:
                        self._event_bus.publish("system.notification.os_alert", {
                            "title": "OMNIS Switched to Local Ollama Fallback",
                            "body": self._fallback_reason,
                            "route": "/models",
                            "severity": "info",
                        })
                    except Exception:  # noqa: BLE001
                        pass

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

        # Unbreakable Local Ollama Execution (with the exact same Canonical Shared Context!)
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
