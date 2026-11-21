import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings


def test_production_requires_authentication_and_token():
    with pytest.raises(ValidationError, match="require authentication"):
        Settings(environment="production")


def test_staging_rejects_empty_authentication_token():
    with pytest.raises(ValidationError, match="non-empty API token"):
        Settings(
            environment="staging",
            require_authentication=True,
            api_token="",
        )


def test_production_accepts_explicit_authentication_configuration():
    settings = Settings(
        environment="production",
        require_authentication=True,
        api_token="test-token",
    )

    assert settings.require_authentication is True


def test_development_keeps_loopback_development_defaults():
    settings = Settings(environment="development")

    assert settings.require_authentication is False
    assert settings.api_token is None


def test_authentication_middleware_requires_the_configured_token(monkeypatch):
    from app.main import app

    settings = Settings(
        environment="production",
        require_authentication=True,
        api_token="test-token",
    )
    monkeypatch.setattr("app.main.get_settings", lambda: settings)
    client = TestClient(app)
    try:
        assert client.get("/docs").status_code == 401
        assert client.get(
            "/docs",
            headers={"X-OMNIS-Token": "incorrect-token"},
        ).status_code == 401
        assert client.get(
            "/docs",
            headers={"X-OMNIS-Token": "test-token"},
        ).status_code == 200
        assert client.get("/health").status_code == 200
    finally:
        client.close()
