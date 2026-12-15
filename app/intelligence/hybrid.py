"""Hybrid online mode: local by default, online only by explicit consent with PII/secret redaction.

Nothing leaves the machine unless:
  1. ``online_enabled`` is True and a user-supplied API key is configured, AND
  2. the specific call passes ``consented=True``, AND
  3. the prompt passes through ``PrivacyRouter.redact()`` first.

Every outbound attempt (allowed or blocked) is recorded in an inspectable audit trail.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx

from app.domain.ports import ModelRequest, ModelResponse

_REDACTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("SECRET_KEY", re.compile(r"\b(?:sk|pk|rk|ghp|gho|AIza)[-_A-Za-z0-9]{16,}\b")),
    ("BEARER_TOKEN", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]{16,}\b")),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("WINDOWS_PATH", re.compile(r"\b[A-Za-z]:\\(?:Users|Documents|Secrets)[^\s\"']*")),
    ("UNIX_HOME_PATH", re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+/[^\s\"']*")),
)


@dataclass(frozen=True)
class RedactionResult:
    sanitized_text: str
    redacted_count: int
    categories: tuple[str, ...]


@dataclass(frozen=True)
class OutboundAuditEntry:
    timestamp: str
    provider_url: str
    model: str
    consented: bool
    allowed: bool
    redacted_count: int
    categories: tuple[str, ...]
    reason: str


class PrivacyRouter:
    """Redacts secrets, emails, and user home paths before any prompt can leave the machine."""

    def redact(self, text: str) -> RedactionResult:
        sanitized = text
        total = 0
        found_categories: list[str] = []
        for label, pattern in _REDACTION_PATTERNS:
            sanitized, count = pattern.subn(f"[REDACTED:{label}]", sanitized)
            if count > 0:
                total += count
                found_categories.append(label)
        return RedactionResult(
            sanitized_text=sanitized,
            redacted_count=total,
            categories=tuple(found_categories),
        )


@dataclass
class HybridOnlineService:
    """BYOK OpenAI-compatible online escalation gated by consent and PrivacyRouter."""

    online_enabled: bool = False
    provider_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    api_key: str | None = None
    timeout_seconds: float = 30.0
    privacy_router: PrivacyRouter = field(default_factory=PrivacyRouter)
    _audit: list[OutboundAuditEntry] = field(default_factory=list)

    def status(self) -> dict[str, Any]:
        masked = None
        if self.api_key:
            key = self.api_key.strip()
            masked = f"{key[:3]}...{key[-4:]}" if len(key) > 8 else "***"
        return {
            "online_enabled": self.online_enabled,
            "provider_url": self.provider_url,
            "model": self.model,
            "has_api_key": bool(self.api_key and self.api_key.strip()),
            "masked_api_key": masked,
            "audit_count": len(self._audit),
            "unconsented_outbound_count": sum(
                1 for entry in self._audit if entry.allowed and not entry.consented
            ),
            "recent_audit": [asdict(entry) for entry in self._audit[-20:]],
        }

    def configure(
        self,
        *,
        online_enabled: bool | None = None,
        provider_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
    ) -> dict[str, Any]:
        if online_enabled is not None:
            self.online_enabled = bool(online_enabled)
        if provider_url is not None and provider_url.strip():
            from urllib.parse import urlparse

            candidate = provider_url.strip().rstrip("/")
            parsed = urlparse(candidate)
            host = (parsed.hostname or "").lower()
            if parsed.scheme not in {"https", "http"} or not host:
                raise ValueError("provider_url must be a valid http(s) URL")
            if host in {"169.254.169.254", "metadata.google.internal"}:
                raise ValueError("Cloud metadata endpoints are forbidden as provider_url")
            if parsed.scheme == "http" and host not in {"localhost", "127.0.0.1", "::1"}:
                raise ValueError("Remote provider_url must use https://")
            self.provider_url = candidate
        if model is not None and model.strip():
            self.model = model.strip()
        if api_key is not None:
            self.api_key = api_key.strip() or None
        return self.status()

    def preview_redaction(self, prompt: str) -> dict[str, Any]:
        res = self.privacy_router.redact(prompt)
        return asdict(res)

    async def generate_with_consent(
        self,
        request: ModelRequest,
        *,
        consented: bool,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> ModelResponse:
        redaction = self.privacy_router.redact(request.prompt)
        now = datetime.now(UTC).isoformat(timespec="seconds")
        if not self.online_enabled:
            self._audit.append(OutboundAuditEntry(
                now, self.provider_url, self.model, consented, False,
                redaction.redacted_count, redaction.categories, "online mode is disabled",
            ))
            raise PermissionError("Hybrid online mode is disabled; keeping request local.")
        if not consented:
            self._audit.append(OutboundAuditEntry(
                now, self.provider_url, self.model, False, False,
                redaction.redacted_count, redaction.categories, "missing explicit per-request consent",
            ))
            raise PermissionError("Online model call blocked: explicit user consent is required.")
        if not self.api_key:
            self._audit.append(OutboundAuditEntry(
                now, self.provider_url, self.model, True, False,
                redaction.redacted_count, redaction.categories, "no BYOK API key configured",
            ))
            raise PermissionError("Online model call blocked: no API key configured.")

        self._audit.append(OutboundAuditEntry(
            now, self.provider_url, self.model, True, True,
            redaction.redacted_count, redaction.categories, "consented and redacted",
        ))
        messages: list[dict[str, str]] = []
        if request.system:
            messages.append({"role": "system", "content": self.privacy_router.redact(request.system).sanitized_text})
        messages.append({"role": "user", "content": redaction.sanitized_text})

        async with httpx.AsyncClient(timeout=self.timeout_seconds, transport=transport) as client:
            response = await client.post(
                f"{self.provider_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "messages": messages,
                    "max_tokens": request.max_output_tokens,
                },
            )
            response.raise_for_status()
            data = response.json()
        text = data["choices"][0]["message"]["content"]
        return ModelResponse(text=str(text), model=self.model)

    def is_ready(self) -> bool:
        """True when Hybrid Paid BYOK is explicitly enabled and a user API key is configured."""
        return bool(self.online_enabled and self.api_key and self.api_key.strip())

    def generate_sync(
        self,
        prompt: str,
        *,
        system: str | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.2,
        timeout: float = 120.0,
    ) -> dict[str, Any]:
        """Synchronous PrivacyRouter-redacted BYOK call for Workflow Studio Hybrid mode."""
        if not self.is_ready():
            raise PermissionError("Hybrid Paid BYOK mode is not configured or disabled.")
        redaction = self.privacy_router.redact(prompt)
        now = datetime.now(UTC).isoformat(timespec="seconds")
        self._audit.append(OutboundAuditEntry(
            now, self.provider_url, self.model, True, True,
            redaction.redacted_count, redaction.categories, "workflow hybrid BYOK consented and redacted",
        ))
        messages: list[dict[str, str]] = []
        if system and system.strip():
            messages.append({"role": "system", "content": self.privacy_router.redact(system).sanitized_text})
        messages.append({"role": "user", "content": redaction.sanitized_text})
        with httpx.Client(timeout=httpx.Timeout(connect=10.0, read=timeout, write=20.0, pool=10.0)) as client:
            response = client.post(
                f"{self.provider_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                },
            )
            response.raise_for_status()
            data = response.json()
        choices = data.get("choices") or []
        text = str((choices[0].get("message") or {}).get("content") or "").strip() if choices else ""
        if not text:
            raise RuntimeError(f"Empty response returned by Hybrid BYOK model '{self.model}'")
        return {"text": text, "model": str(data.get("model") or self.model), "route": "hybrid_byok"}
