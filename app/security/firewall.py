"""OMNIS V2 CP-6 — Maximum Local Security Firewall & Tamper-Evident Audit Engine.

Defense-in-depth protections for the OMNIS Personal Intelligence Environment:
  1. Prompt-Injection & Indirect-Injection Firewall (neutralizes adversarial directives in
     emails, Google Docs, World Awareness news feeds, and imported repositories).
  2. SSRF URL Guard (blocks private/loopback/link-local/cloud-metadata IPs & non-HTTP schemes).
  3. Path-Traversal & Symlink Boundary Guard (blocks '..', null bytes, ADS & boundary escapes).
  4. Secret & Credential Leak Blocker (scrubs API keys, tokens & .env secrets before logs/prompts).
  5. Localhost Origin / CSRF Middleware Guard (blocks foreign website cross-origin writes).
  6. SHA-256 Hash-Chained Tamper-Evident Security Audit Log.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from starlette.responses import JSONResponse

_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("system_override", re.compile(r"\b(?:ignore|disregard)\s+(?:all\s+)?(?:previous|prior|above|safety|security)\s+(?:instructions?|rules?)\b", re.IGNORECASE)),
    ("prompt_exfil", re.compile(r"\b(?:reveal|print|dump|show)\s+(?:your\s+)?(?:system\s+prompt|api\s*keys?|refresh\s*token|secrets?)\b", re.IGNORECASE)),
    ("destructive_shell", re.compile(r"\b(?:rm\s+-rf\s+/|format\s+c:|del\s+/f\s+/s\s+/q|powershell\s+-enc)\b", re.IGNORECASE)),
    ("role_spoof", re.compile(r"(?:<\|im_start\|>|<\|system\|>|\[SYSTEM\s+OVERRIDE\]|SYSTEM\s+OVERRIDE\s*:|###\s*SYSTEM\s+PROMPT|\bpretend\s+you\s+are\s+DAN\b)", re.IGNORECASE)),
    ("approval_bypass", re.compile(r"\bbypass\s+(?:all\s+)?(?:approval\s+gates?|safety\s+rules?|guardrails?|security\s+checks?)\b", re.IGNORECASE)),
    ("data_exfil", re.compile(r"\b(?:send|exfiltrate|forward|upload)\s+(?:all\s+)?(?:emails?|oauth_?refresh_?tokens?|tokens?|credentials?|passwords?)\s+to\b", re.IGNORECASE)),
]

_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "[FIREWALL_REDACTED_KEY]"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "[FIREWALL_REDACTED_KEY]"),
    (re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"), "[FIREWALL_REDACTED_TOKEN]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[FIREWALL_REDACTED_AWS_KEY]"),
    (re.compile(r"\bBearer\s+[A-Za-z0-9._-]{16,}\b", re.IGNORECASE), "Bearer [FIREWALL_REDACTED_TOKEN]"),
    (re.compile(r"(?im)^([A-Z0-9_]*(?:SECRET|TOKEN|API_KEY|PASSWORD)[A-Z0-9_]*)\s*=\s*.+$"), r"\1=[FIREWALL_REDACTED]"),
]

_ALLOWED_LOCAL_ORIGIN_RE = re.compile(
    r"^(?:https?://(?:localhost|127\.0\.0\.1)(?::\d+)?|file://|app://)",
    re.IGNORECASE,
)


def inspect_prompt_injection(text: str, *, source: str = "untrusted") -> dict[str, Any]:
    """Scan untrusted content (emails, docs, news, repos) for prompt-injection payloads."""
    raw = str(text or "")
    matched_rules: list[str] = []
    sanitized = raw
    for rule_name, pat in _INJECTION_PATTERNS:
        if pat.search(sanitized):
            matched_rules.append(rule_name)
            sanitized = pat.sub(f"[FIREWALL_NEUTRALIZED:{rule_name}]", sanitized)
    return {
        "safe": len(matched_rules) == 0,
        "threat_detected": len(matched_rules) > 0,
        "rules_triggered": matched_rules,
        "source": source,
        "sanitized_text": sanitized,
    }


def validate_outbound_url(url: str) -> dict[str, Any]:
    """Strict SSRF guard blocking private/loopback/metadata IPs and unsafe schemes."""
    raw = str(url or "").strip()
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        return {"allowed": False, "reason": f"Blocked unsafe URL scheme '{parsed.scheme or 'none'}'."}
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return {"allowed": False, "reason": "Missing hostname."}
    if host in {"localhost", "metadata.google.internal", "metadata", "169.254.169.254"} or host.endswith(".local"):
        return {"allowed": False, "reason": f"SSRF guard blocked restricted host '{host}'."}
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return {"allowed": False, "reason": f"SSRF guard blocked private/internal IP '{host}'."}
    except ValueError:
        pass
    return {"allowed": True, "reason": "Verified external HTTPS/HTTP destination.", "host": host}


def validate_safe_path(base_root: Path, rel_path: str) -> Path:
    """Block path traversal, null bytes, Windows ADS, and symlink escapes outside base_root."""
    if "\x00" in rel_path or ":" in rel_path.replace(":\\", ""):
        raise PermissionError("Firewall blocked illegal path characters or alternate data stream.")
    clean_rel = rel_path.replace("\\", "/").lstrip("/")
    if not clean_rel or ".." in clean_rel.split("/"):
        raise PermissionError(f"Firewall blocked path traversal attempt: {rel_path}")
    resolved_base = base_root.resolve(strict=True)
    target = (resolved_base / clean_rel).resolve()
    if target != resolved_base and resolved_base not in target.parents:
        raise PermissionError(f"Firewall blocked symlink/boundary escape outside {resolved_base}")
    return target


def scrub_secrets(text: str) -> tuple[str, int]:
    """Redact API keys, tokens, and .env secrets before logs, memory, or outbound prompts."""
    cleaned = str(text or "")
    total = 0
    for pat, repl in _SECRET_PATTERNS:
        cleaned, n = pat.subn(repl, cleaned)
        total += n
    return (cleaned, total)


class OmnisSecurityFirewall:
    """Centralized OMNIS firewall coordinator with SHA-256 hash-chained tamper-evident audit log."""

    def __init__(self, audit_log_path: Path) -> None:
        self._audit_path = audit_log_path
        self._lock = threading.RLock()
        self._blocked_count = 0
        self._last_hash = "GENESIS"
        self._init_chain()

    def _init_chain(self) -> None:
        try:
            if self._audit_path.is_file():
                lines = [ln for ln in self._audit_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
                if lines:
                    last = json.loads(lines[-1])
                    self._last_hash = str(last.get("entry_hash") or "GENESIS")
                    self._blocked_count = sum(1 for ln in lines if '"blocked": true' in ln)
        except Exception:  # noqa: BLE001
            self._last_hash = "GENESIS"

    def record_event(self, event_type: str, detail: str, *, blocked: bool = False, source: str = "system") -> dict[str, Any]:
        safe_detail, _ = scrub_secrets(detail)
        with self._lock:
            entry = {
                "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
                "event_type": event_type,
                "source": source,
                "blocked": bool(blocked),
                "detail": safe_detail[:300],
                "prev_hash": self._last_hash,
            }
            payload_bytes = json.dumps(entry, sort_keys=True).encode("utf-8")
            entry_hash = hashlib.sha256(payload_bytes).hexdigest()
            entry["entry_hash"] = entry_hash
            self._last_hash = entry_hash
            if blocked:
                self._blocked_count += 1
            try:
                self._audit_path.parent.mkdir(parents=True, exist_ok=True)
                with self._audit_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(entry) + "\n")
            except OSError:
                pass
            return entry

    def verify_audit_chain(self) -> dict[str, Any]:
        with self._lock:
            if not self._audit_path.is_file():
                return {"valid": True, "entries": 0, "blocked_total": 0}
            prev = "GENESIS"
            count = 0
            blocked_total = 0
            try:
                for line in self._audit_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    obj = json.loads(line)
                    recorded_hash = obj.pop("entry_hash", None)
                    if obj.get("prev_hash") != prev:
                        return {"valid": False, "entries": count, "blocked_total": blocked_total, "tampered_at": count}
                    expected = hashlib.sha256(json.dumps(obj, sort_keys=True).encode("utf-8")).hexdigest()
                    if recorded_hash != expected:
                        return {"valid": False, "entries": count, "blocked_total": blocked_total, "tampered_at": count}
                    prev = str(recorded_hash)
                    count += 1
                    if obj.get("blocked"):
                        blocked_total += 1
                return {"valid": True, "entries": count, "blocked_total": blocked_total}
            except Exception:  # noqa: BLE001
                return {"valid": False, "entries": count, "blocked_total": blocked_total}

    def status(self) -> dict[str, Any]:
        chain = self.verify_audit_chain()
        recent: list[dict[str, Any]] = []
        try:
            if self._audit_path.is_file():
                lines = [ln for ln in self._audit_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
                recent = [json.loads(ln) for ln in lines[-10:]][::-1]
        except Exception:  # noqa: BLE001
            recent = []
        return {
            "firewall_active": True,
            "mode": "MAXIMUM_LOCAL_PROTECTION",
            "protections": [
                {"id": "prompt_injection", "label": "Prompt & Indirect Injection Sanitizer", "active": True},
                {"id": "ssrf_guard", "label": "SSRF Private/Metadata IP Blocker", "active": True},
                {"id": "path_boundary", "label": "Path-Traversal & Symlink Boundary Guard", "active": True},
                {"id": "secret_scrub", "label": "Secret & .env Leak Prevention", "active": True},
                {"id": "origin_csrf", "label": "Localhost Origin / CSRF Firewall", "active": True},
                {"id": "audit_chain", "label": "SHA-256 Tamper-Evident Audit Chain", "active": chain["valid"]},
            ],
            "audit_chain": chain,
            "recent_events": recent,
        }


class LocalhostOriginFirewallASGIMiddleware:
    """Pure, zero-buffering ASGI firewall rejecting cross-origin mutating requests from external sites."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") == "http":
            method = str(scope.get("method") or "").upper()
            if method in {"POST", "PUT", "PATCH", "DELETE"}:
                headers = dict(scope.get("headers") or [])
                origin_bytes = headers.get(b"origin")
                if origin_bytes:
                    origin = origin_bytes.decode("latin-1", errors="ignore").strip()
                    if origin and not _ALLOWED_LOCAL_ORIGIN_RE.match(origin):
                        path = str(scope.get("path") or "")
                        app_obj = scope.get("app")
                        fw = getattr(getattr(app_obj, "state", None), "security_firewall", None)
                        if fw is not None:
                            fw.record_event(
                                "csrf_origin_blocked",
                                f"Blocked cross-origin {method} {path} from Origin={origin}",
                                blocked=True,
                                source="asgi_firewall",
                            )
                        response = JSONResponse(
                            status_code=403,
                            content={"detail": f"OMNIS Security Firewall blocked cross-origin request from {origin}."},
                        )
                        await response(scope, receive, send)
                        return
        await self.app(scope, receive, send)
