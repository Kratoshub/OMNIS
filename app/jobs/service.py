import threading
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid4

from app.jobs.models import DurableJob, JobState


class DurableJobService:
    def __init__(self, database):
        self._database = database
        self._handlers: dict[str, Callable[[dict], object]] = {}
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._worker = threading.Thread(target=self._run, name="omnis-jobs", daemon=True)
        self._database.recover_jobs()
        self._worker.start()

    def register(self, kind: str, handler: Callable[[dict], object]) -> None:
        self._handlers[kind] = handler
        self._wake.set()

    def submit(self, kind: str, payload: dict, user_id: str | None = None,
               max_attempts: int = 3, idempotency_key: str | None = None) -> DurableJob:
        if kind not in self._handlers:
            raise ValueError(f"no handler registered for job kind: {kind}")
        if not 1 <= max_attempts <= 5:
            raise ValueError("max_attempts must be between 1 and 5")
        existing = self._database.get_job_by_idempotency(idempotency_key) if idempotency_key else None
        if existing:
            return existing
        job = DurableJob(
            id=str(uuid4()), kind=kind, payload=payload, state=JobState.QUEUED,
            attempts=0, max_attempts=max_attempts, user_id=user_id, error=None,
            created_at=datetime.now(UTC), updated_at=datetime.now(UTC),
        )
        self._database.insert_job(job, idempotency_key)
        self._wake.set()
        return job

    def get(self, job_id: str, user_id: str | None = None) -> DurableJob | None:
        return self._database.get_job(job_id, user_id)

    def cancel(self, job_id: str, user_id: str | None = None) -> DurableJob:
        job = self.get(job_id, user_id)
        if job is None:
            raise LookupError(job_id)
        if job.state in {JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED}:
            return job
        result = self._database.update_job(job_id, JobState.CANCELLED, error="cancelled by user")
        self._wake.set()
        return result

    def close(self) -> None:
        self._stop.set()
        self._wake.set()
        self._worker.join()

    def _run(self) -> None:
        while not self._stop.is_set():
            job = self._database.claim_next_job()
            if job is None:
                self._wake.wait(timeout=1)
                self._wake.clear()
                continue
            handler = self._handlers.get(job.kind)
            if handler is None:
                self._database.update_job(job.id, JobState.FAILED, error="handler unavailable")
                continue
            try:
                handler(job.payload)
            except Exception as exc:  # noqa: BLE001 - retry and persist arbitrary handler failures
                state = JobState.QUEUED if job.attempts < job.max_attempts else JobState.FAILED
                self._database.update_job(job.id, state, error=str(exc))
                if state == JobState.QUEUED:
                    self._wake.set()
            else:
                self._database.update_job(job.id, JobState.COMPLETED)
