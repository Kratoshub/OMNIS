import asyncio

from scripts import start_backend


def test_backend_launcher_uses_a_scoped_selector_loop(monkeypatch):
    selected_factories = []
    ran = []

    class FakeRunner:
        def __init__(self, *, loop_factory):
            selected_factories.append(loop_factory)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def run(self, awaitable):
            awaitable.close()
            ran.append(True)

    class FakeConfig:
        def __init__(self, *args, **kwargs):
            self.options = (args, kwargs)

    class FakeServer:
        def __init__(self, config):
            self.config = config

        async def serve(self):
            return None

    class FakeUvicorn:
        Config = FakeConfig
        Server = FakeServer

    monkeypatch.setattr(start_backend.asyncio, "Runner", FakeRunner)
    monkeypatch.setitem(__import__("sys").modules, "uvicorn", FakeUvicorn)

    start_backend.run(8000)

    assert selected_factories == [asyncio.SelectorEventLoop]
    assert ran == [True]
