"""OMNIS v1.2 Secret & Credential Log Redaction Filter.

Ensures API keys, Bearer tokens, OAuth refresh/access tokens, and OMNIS API tokens
are automatically scrubbed before hitting stdout or disk logs.
"""
from __future__ import annotations

import logging
import re

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9\-._~+/]+=*"), r"\1[REDACTED]"),
    (re.compile(r"\bsk-(?:proj-|live-|ant-)?[A-Za-z0-9_\-]{12,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bya29\.[A-Za-z0-9_\-]{16,}\b"), "[REDACTED_OAUTH_TOKEN]"),
    (re.compile(r"\b1//[A-Za-z0-9_\-]{16,}\b"), "[REDACTED_REFRESH_TOKEN]"),
    (
        re.compile(
            r"(?i)\b(OMNIS_API_TOKEN|OPENAI_API_KEY|ANTHROPIC_API_KEY|GOOGLE_CLIENT_SECRET|client_secret|access_token|refresh_token|password)\s*([=:])\s*['\"]?[^\s,'\";}]+['\"]?"
        ),
        r"\1\2[REDACTED]",
    ),
)


def redact_secrets(text: str) -> str:
    """Scrub known credential/token patterns from log output."""
    if not text:
        return text
    cleaned = text
    for pattern, replacement in _SECRET_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


class SecretRedactingFilter(logging.Filter):
    """Logging filter that scrubs credentials from log record messages and args."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def install_log_redaction() -> None:
    """Attach SecretRedactingFilter to the root and omnis loggers idempotently."""
    for logger_name in ("", "omnis", "omnis.startup", "omnis.database", "uvicorn", "uvicorn.error"):
        target = logging.getLogger(logger_name)
        if not any(isinstance(f, SecretRedactingFilter) for f in target.filters):
            target.addFilter(SecretRedactingFilter())
