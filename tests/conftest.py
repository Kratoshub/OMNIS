import pytest

pytest_plugins = ("autonomous_workflow_acceptance_support",)


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "live_ollama: test intentionally talks to a real local Ollama server",
    )


OFFLINE_OLLAMA_URL = "http://ollama.offline.invalid:11434"
_PROVIDER_METHODS = (
    "generate", "generate_stream", "available_models", "inspect_model",
    "embed", "embed_sync", "embed_many_sync",
)


def _offline_guard(original):
    """Fail instantly for the sentinel URL; pass through for anything else (e.g. local fakes)."""
    import functools
    import inspect

    import httpx

    def blocked(self):
        return str(self._base_url).startswith(OFFLINE_OLLAMA_URL)

    if inspect.isasyncgenfunction(original):
        @functools.wraps(original)
        async def wrapper(self, *args, **kwargs):
            if blocked(self):
                raise httpx.ConnectError("Ollama is offline in tests")
            async for item in original(self, *args, **kwargs):
                yield item
    elif inspect.iscoroutinefunction(original):
        @functools.wraps(original)
        async def wrapper(self, *args, **kwargs):
            if blocked(self):
                raise httpx.ConnectError("Ollama is offline in tests")
            return await original(self, *args, **kwargs)
    else:
        @functools.wraps(original)
        def wrapper(self, *args, **kwargs):
            if blocked(self):
                raise httpx.ConnectError("Ollama is offline in tests")
            return original(self, *args, **kwargs)
    return wrapper


@pytest.fixture(autouse=True)
def _isolate_from_live_ollama(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch):
    """Keep the suite hermetic: no test may reach a developer's real Ollama by accident.

    The app is pointed at a sentinel URL and calls to it fail instantly (no real network, no
    Windows connection-retry delays), exactly like an offline machine or CI.
    Tests that need a real server must opt in with ``@pytest.mark.live_ollama``.
    """
    if request.node.get_closest_marker("live_ollama"):
        yield
        return
    from app.config import get_settings
    from app.infrastructure.ollama import OllamaModelProvider

    for name in _PROVIDER_METHODS:
        monkeypatch.setattr(OllamaModelProvider, name,
                            _offline_guard(getattr(OllamaModelProvider, name)))
    monkeypatch.setenv("OMNIS_OLLAMA_BASE_URL", OFFLINE_OLLAMA_URL)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
