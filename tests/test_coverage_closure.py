import asyncio

import httpx
import pytest

from app.actions.events import EventBus
from app.experience.cli import run_cli
from app.experience.services import ContextWindowManager, RuntimeSessionController
from app.infrastructure.tools import ToolDefinition, ToolRegistry
from app.integration.services import IntegrationRequestError
from app.intelligence import ports as intelligence_ports
from app.intelligence.models import ModelDefinition, TaskCategory
from app.intelligence.services import ModelHealthService, StaticModelRegistry
from app.projects.parsing import SemanticParser, parser_capabilities


def test_semantic_parser_exposes_capabilities_and_fallback_parse():
    capabilities = parser_capabilities()
    assert isinstance(capabilities, dict)
    assert "tree_sitter" in capabilities
    assert "language_server_protocol" in capabilities

    parsed = SemanticParser().parse("src/main.py", "print('ok')")
    assert parsed["path"] == "src/main.py"
    assert parsed["parser"] == "ast-fallback"
    assert parsed["content_length"] == len("print('ok')")


def test_tool_registry_registers_executes_and_rejects_duplicates():
    registry = ToolRegistry()
    definition = ToolDefinition("hello", "Say hello", {"type": "object"})

    def handler(value: str):
        return f"hi {value}"

    registry.register(definition, handler)
    assert registry.get("hello").name == "hello"
    assert registry.list()[0].name == "hello"
    assert registry.execute("hello", value="world") == "hi world"

    with pytest.raises(ValueError):
        registry.register(ToolDefinition("hello", "dup", {"type": "object"}))

    no_handler = ToolDefinition("later", "No executor", {"type": "object"})
    registry.register(no_handler)
    with pytest.raises(RuntimeError):
        registry.execute("later")

    with pytest.raises(KeyError):
        registry.get("missing")


def test_context_window_rejects_invalid_config_and_runtime_controller_requires_loop():
    with pytest.raises(ValueError):
        ContextWindowManager(max_turns=0, max_chars=10)

    with pytest.raises(ValueError):
        ContextWindowManager(max_turns=3, max_chars=0)

    controller = RuntimeSessionController(runtime=object(), agent_loop=None)
    with pytest.raises(IntegrationRequestError):
        controller.tick("runtime-1", "user-1")


def test_model_health_marks_unreachable_ollama_as_unavailable_without_blocking():
    class UnreachableProvider:
        async def available_models(self):
            raise httpx.ConnectError("connection refused")

    registry = StaticModelRegistry([
        ModelDefinition(
            "llama3:8b",
            (TaskCategory.GENERAL_CONVERSATION,),
            capabilities=("fallback",),
        )
    ])
    service = ModelHealthService(UnreachableProvider(), registry)

    result = asyncio.run(asyncio.wait_for(service.check_async(), timeout=1.0))

    assert len(result) == 1
    assert result[0].model == "llama3:8b"
    assert result[0].available is False
    assert result[0].error is not None


def test_event_bus_handles_subscribe_publish_and_wait_since():
    bus = EventBus()
    seen = []

    bus.subscribe("demo.event", seen.append)
    bus.publish("demo.event", {"step": "start"})

    events = bus.since(0)
    assert len(events) == 1
    assert events[0]["type"] == "demo.event"
    assert events[0]["data"]["step"] == "start"
    assert seen == [{"step": "start"}]

    wait_result = bus.wait_since(0, timeout=0.1)
    assert len(wait_result) >= 1
    assert wait_result[-1]["data"]["step"] == "start"


def test_run_cli_executes_single_command_and_launches_interactive_mode(capsys):
    class FakeAgent:
        def __init__(self):
            self.interactive_calls = 0
            self.command_calls = []

        def run_once(self, user_id, command, project_id=None):
            self.command_calls.append((user_id, command, project_id))
            return [type("Event", (), {"event_type": "prompter", "message": "hello"})()]

        def run_interactive(self, user_id, project_id=None):
            self.interactive_calls += 1

    fake = FakeAgent()
    exit_code = run_cli(fake, ["--user-id", "u1", "say-hi"])
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "[prompter] hello" in captured.out
    assert fake.command_calls == [("u1", "say-hi", None)]

    fake2 = FakeAgent()
    exit_code = run_cli(fake2, ["--user-id", "u2"])
    assert exit_code == 0
    assert fake2.interactive_calls == 1


def test_intelligence_ports_module_exposes_protocols():
    assert hasattr(intelligence_ports, "ModelRegistry")
    assert hasattr(intelligence_ports, "RoutingPolicy")
    assert hasattr(intelligence_ports, "InferenceProvider")
    assert hasattr(intelligence_ports, "PerformanceRepository")
    assert hasattr(intelligence_ports, "IntelligenceService")
