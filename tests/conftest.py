import pytest

pytest_plugins = ("autonomous_workflow_acceptance_support",)


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "live_ollama: test intentionally talks to a real local Ollama server",
    )


@pytest.fixture(autouse=True)
def _isolate_from_live_ollama(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch):
    """Keep the suite hermetic: no test may reach a developer's real Ollama by accident.

    Calls fail fast (connection refused) exactly as on an offline machine or in CI.
    Tests that need a real server must opt in with ``@pytest.mark.live_ollama``.
    """
    if request.node.get_closest_marker("live_ollama"):
        yield
        return
    monkeypatch.setenv("OMNIS_OLLAMA_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("OMNIS_OLLAMA_TIMEOUT_SECONDS", "2")
    from app.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
