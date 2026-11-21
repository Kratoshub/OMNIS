from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ConversationTurn:
    role: str
    content: str


@dataclass(frozen=True)
class StreamEvent:
    event_type: str
    message: str
    data: dict[str, Any]


class StreamingResponseSystem:
    def stream(self, response) -> Iterator[StreamEvent]:
        yield StreamEvent("intent", response.intent.value, {})
        yield StreamEvent("status", response.status, {})
        yield StreamEvent("response", response.message, response.data)
