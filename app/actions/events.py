from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from threading import Condition, RLock


class EventBus:
    def __init__(self):
        self._handlers: dict[str, list[Callable[[dict], None]]] = defaultdict(list)
        self._lock = RLock()
        self._condition = Condition(self._lock)
        self._events: list[dict] = []
        self._next_id = 1

    def subscribe(self, event_type: str, handler: Callable[[dict], None]) -> None:
        with self._lock:
            self._handlers[event_type].append(handler)

    def publish(self, event_type: str, data: dict) -> None:
        with self._lock:
            handlers = tuple(self._handlers.get(event_type, ()))
            event = {
                "id": self._next_id, "type": event_type, "data": dict(data),
                "created_at": datetime.now(UTC).isoformat(),
            }
            self._next_id += 1
            self._events.append(event)
            self._events = self._events[-500:]
            self._condition.notify_all()
        for handler in handlers:
            handler(data)

    def since(self, event_id: int = 0) -> list[dict]:
        with self._lock:
            return [dict(event) for event in self._events if event["id"] > event_id]

    def wait_since(self, event_id: int, timeout: float = 15.0) -> list[dict]:
        with self._condition:
            events = [dict(event) for event in self._events if event["id"] > event_id]
            if events:
                return events
            self._condition.wait(timeout=timeout)
            return [dict(event) for event in self._events if event["id"] > event_id]
