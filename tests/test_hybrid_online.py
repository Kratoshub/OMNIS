import asyncio
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.domain.ports import ModelRequest
from app.intelligence.hybrid import HybridOnlineService, PrivacyRouter
from app.main import app


def test_privacy_router_redacts_secrets_emails_and_paths():
    router = PrivacyRouter()
    raw = (
        "My key is sk-proj1234567890abcdefghij and email is user@example.com "
        "in C:\\Users\\OMEN\\Documents\\secret.txt"
    )
    res = router.redact(raw)
    assert res.redacted_count == 3
    assert "sk-proj" not in res.sanitized_text
    assert "user@example.com" not in res.sanitized_text
    assert "C:\\Users\\OMEN" not in res.sanitized_text
    assert "[REDACTED:SECRET_KEY]" in res.sanitized_text
    assert "[REDACTED:EMAIL]" in res.sanitized_text
    assert "[REDACTED:WINDOWS_PATH]" in res.sanitized_text


def test_hybrid_online_blocks_unconsented_or_disabled_requests_and_audits():
    service = HybridOnlineService()
    req = ModelRequest(prompt="Contact user@example.com", model="gpt-4o-mini")

    # Blocked when disabled
    with pytest.raises(PermissionError, match="disabled"):
        asyncio.run(service.generate_with_consent(req, consented=True))

    # Blocked when enabled without consent
    service.configure(online_enabled=True, api_key="sk-test1234567890123456")
    with pytest.raises(PermissionError, match="consent"):
        asyncio.run(service.generate_with_consent(req, consented=False))

    status = service.status()
    assert status["unconsented_outbound_count"] == 0
    assert status["masked_api_key"] == "sk-...3456"

    # Consented call sends only redacted text over the wire
    captured_payload = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_payload.update(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Sanitized online reply"}}]},
        )

    reply = asyncio.run(
        service.generate_with_consent(
            req, consented=True, transport=httpx.MockTransport(handler),
        ),
    )
    assert reply.text == "Sanitized online reply"
    sent_text = captured_payload["messages"][0]["content"]
    assert "user@example.com" not in sent_text
    assert "[REDACTED:EMAIL]" in sent_text


def test_hybrid_api_endpoints(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "hybrid.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            status = client.get("/system/hybrid").json()
            assert status["online_enabled"] is False

            updated = client.put(
                "/system/hybrid",
                json={
                    "online_enabled": True,
                    "provider_url": "https://api.openai.com/v1",
                    "model": "gpt-4o-mini",
                    "api_key": "sk-1234567890abcdefghij",
                },
            ).json()
            assert updated["online_enabled"] is True
            assert updated["has_api_key"] is True
            assert updated["masked_api_key"] == "sk-...ghij"

            preview = client.post(
                "/system/hybrid/preview-redaction",
                json={"prompt": "Email me at alice@domain.org"},
            ).json()
            assert preview["redacted_count"] == 1
            assert "[REDACTED:EMAIL]" in preview["sanitized_text"]
    finally:
        get_settings.cache_clear()
