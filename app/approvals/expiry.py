from datetime import UTC, datetime, timedelta
from threading import Event, Thread

from app.actions.events import EventBus
from app.infrastructure.sqlite import SQLiteDatabase


class ApprovalExpiryService:
    def __init__(
        self,
        database: SQLiteDatabase,
        event_bus: EventBus,
        timeout_seconds: int,
        poll_interval_seconds: float = 1.0,
    ):
        self._database = database
        self._event_bus = event_bus
        self._timeout_seconds = timeout_seconds
        self._poll_interval_seconds = poll_interval_seconds
        self._stop = Event()
        self._thread: Thread | None = None

    def start(self) -> None:
        self.expire_due()
        self._thread = Thread(target=self._run, name="approval-expiry", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)

    def list_pending(self, user_id: str) -> list[dict[str, object]]:
        self.expire_due()
        approvals = self._database.list_pending_approvals(user_id)
        result: list[dict[str, object]] = []
        for approval in approvals:
            created_at = datetime.fromisoformat(str(approval["created_at"]))
            result.append({
                **approval,
                "expires_at": (
                    created_at + timedelta(seconds=self._timeout_seconds)
                ).isoformat(),
            })
        return result

    def expire_due(self) -> list[dict[str, object]]:
        now = datetime.now(UTC)
        expired = self._database.expire_pending_approvals(
            self._timeout_seconds, now,
        )
        for approval in expired:
            self._event_bus.publish("approval.expired", approval)
            self._event_bus.publish(
                "approval.changed",
                {
                    "user_id": approval["user_id"],
                    "added": [],
                    "resolved": [{
                        "kind": approval["kind"],
                        "id": approval["id"],
                    }],
                    "updated": [],
                },
            )
        return expired

    def _run(self) -> None:
        while not self._stop.wait(self._poll_interval_seconds):
            self.expire_due()
