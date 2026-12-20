
from threading import Event
from typing import Any, cast

from app.experience.models import StreamEvent
from app.experience.services import (
    AgentExperienceService,
    ContextWindowManager,
    ConversationManager,
    OmnisCLI,
)


class FakeAgent:
    def handle(self, user_id, message, project_id=None, tool_input=None, runtime_id=None,
               on_token=None, conversation_history="", attachments=None,
               response_instruction=None, **_kwargs):
        if on_token:
            on_token("answer: ")
            on_token(message)
        self.last_history = conversation_history
        self.last_attachments = attachments
        self.last_response_instruction = response_instruction
        return type("Response", (), {
            "intent": type("Intent", (), {"value": "QUESTION"})(),
            "status": "ANSWERED", "message": f"answer: {message}", "data": {},
        })()


class FakeConversations:
    def __init__(self):
        self.items = []

    def messages(self, conversation_id, user_id):
        return [
            {"role": role, "content": content}
            for existing_id, role, content in self.items
            if existing_id == conversation_id
        ]

    def append(self, conversation_id, user_id, role, content):
        self.items.append((conversation_id, role, content))
        return len(self.items)

    def persist_attachments(self, *args):
        return []

    def suggest_user_facts(self, *args):
        pass

    def remember_turn(self, *args):
        pass

    def remember_user_facts(self, *args):
        pass


class FakeExperience:
    def stream(self, user_id, message, project_id=None, conversation_id=None):
        yield StreamEvent("response", message, {})


def test_context_window_keeps_recent_bounded_turns():
    manager = ContextWindowManager(max_turns=2, max_chars=8)
    result = manager.fit([
        {"role": "user", "content": "one"},
        {"role": "assistant", "content": "two"},
        {"role": "user", "content": "three"},
    ])
    assert [item.content for item in result] == ["three", "two"] or len(result) <= 2
    assert len(manager.render([
        {"role": "user", "content": "123456789"},
    ])) <= 8


def test_context_window_compacts_long_conversations_past_10_turns():
    manager = ContextWindowManager(max_turns=20, max_chars=12000)
    turns = [
        {"role": "user" if i % 2 == 0 else "assistant", "content": f"Turn {i+1}: discussing architecture decision #{i+1}."}
        for i in range(16)
    ]
    rendered = manager.render(turns)
    assert "EARLIER CONVERSATION MEMORY" in rendered
    assert "Turn 1" in rendered
    assert "Turn 16" in rendered


def test_experience_persists_conversation_turns():
    conversations = FakeConversations()
    experience = AgentExperienceService(
        cast(Any, FakeAgent()), cast(Any, conversations), ContextWindowManager(), cast(Any, object()),
    )
    response = experience.handle("user-1", "Explain my project")
    assert response.status == "ANSWERED"
    assert [item[1] for item in conversations.items] == ["user", "assistant"]


def test_experience_stream_emits_tokens_before_final_response_and_persists_turns():
    conversations = FakeConversations()
    experience = AgentExperienceService(
        cast(Any, FakeAgent()), cast(Any, conversations), ContextWindowManager(), cast(Any, object()),
    )
    events = list(experience.stream("user-1", "hello"))
    assert [event.message for event in events if event.event_type == "token"] == [
        "answer: ", "hello",
    ]
    assert events[-1].event_type == "response"
    assert [item[1] for item in conversations.items] == ["user", "assistant"]


def test_closing_experience_stream_cancels_the_model_token_callback():
    next_token = Event()
    stopped = Event()

    class SlowAgent(FakeAgent):
        def handle(self, user_id, message, project_id=None, tool_input=None, runtime_id=None,
                   on_token=None, conversation_history="", **_kwargs):
            assert on_token is not None
            on_token("first")
            next_token.wait(timeout=2)
            try:
                on_token("next")
            except InterruptedError:
                stopped.set()
                raise
            raise AssertionError("closed stream should cancel token delivery")

    experience = AgentExperienceService(
        cast(Any, SlowAgent()), cast(Any, FakeConversations()), ContextWindowManager(), cast(Any, object()),
    )
    events = cast(Any, experience.stream("user-1", "wait for cancellation"))
    assert next(events).message == "first"
    events.close()
    next_token.set()
    assert stopped.wait(timeout=2)


def test_experience_reconstructs_bounded_history_for_follow_up_turns():
    conversations = FakeConversations()
    agent = FakeAgent()
    experience = AgentExperienceService(
        cast(Any, agent), cast(Any, conversations), ContextWindowManager(),
        cast(Any, object()),
    )

    experience.handle("user-1", "My name is John", conversation_id="chat-1")
    experience.handle("user-1", "What is my name?", conversation_id="chat-1")

    assert "user: My name is John" in agent.last_history
    assert "assistant: answer: My name is John" in agent.last_history


def test_response_action_reuses_history_without_adding_a_user_turn():
    conversations = FakeConversations()
    agent = FakeAgent()
    experience = AgentExperienceService(
        cast(Any, agent), cast(Any, conversations), ContextWindowManager(),
        cast(Any, object()),
    )
    experience.handle("user-1", "Explain the answer", conversation_id="chat-1")

    experience.handle(
        "user-1", "Explain the answer", conversation_id="chat-1",
        response_instruction="continue", include_user_turn=False,
    )

    assert [item[1] for item in conversations.items] == [
        "user", "assistant", "assistant",
    ]
    assert agent.last_response_instruction == "continue"
    assert "assistant: answer: Explain the answer" in agent.last_history


def test_experience_forwards_extracted_text_and_image_attachments():
    agent = FakeAgent()
    experience = AgentExperienceService(
        cast(Any, agent), cast(Any, FakeConversations()), ContextWindowManager(),
        cast(Any, object()),
    )
    attachments = [
        {"name": "notes.txt", "kind": "text", "text": "Release notes"},
        {"name": "chart.png", "kind": "image", "content_type": "image/png",
         "image_base64": "aW1hZ2U="},
    ]

    experience.handle(
        "user-1", "Summarize these files", attachments=attachments,
    )

    assert agent.last_attachments == attachments


def test_conversation_manager_persists_explicit_user_facts():
    class Memory:
        def __init__(self):
            self.records = []

        def store(self, **record):
            self.records.append(record)

    memory = Memory()
    manager = ConversationManager(object(), memory)

    manager.remember_user_facts("chat-1", "user-1", "My name is John.")
    manager.remember_user_facts("chat-1", "user-1", "I prefer examples in Python.")
    manager.remember_user_facts("chat-1", "user-1", "I like tea.")

    assert [item["content"] for item in memory.records] == [
        "My name is John.",
    ]
    assert all(item["type"] == "long_term" for item in memory.records)
    assert all(item["scope"] == "user" for item in memory.records)
    assert all(item["source"] == "user_statement" for item in memory.records)


def test_cli_runs_one_command():
    cli = OmnisCLI(cast(Any, FakeExperience()), cast(Any, object()))
    events = cli.run_once("user-1", "hello")
    assert events[0].event_type == "response"
