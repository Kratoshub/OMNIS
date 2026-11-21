import threading
import time
from pathlib import Path

from app.infrastructure.sqlite import SQLiteDatabase
from app.jobs.models import JobState
from app.jobs.service import DurableJobService


def test_durable_job_runs_and_is_idempotent(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "jobs.db")
    database.initialize()
    jobs = DurableJobService(database)
    seen = []
    jobs.register("test", lambda payload: seen.append(payload["value"]))
    first = jobs.submit("test", {"value": 7}, user_id="u", idempotency_key="same")
    second = jobs.submit("test", {"value": 9}, user_id="u", idempotency_key="same")
    deadline = time.time() + 2
    while time.time() < deadline:
        job = jobs.get(first.id)
        if job is not None and job.state == JobState.COMPLETED:
            break
        time.sleep(0.01)
    assert first.id == second.id
    assert seen == [7]
    jobs.close()
    database.close()


def test_close_waits_for_in_progress_job_before_database_shutdown(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "jobs-close.db")
    database.initialize()
    jobs = DurableJobService(database)
    handler_started = threading.Event()
    release_handler = threading.Event()
    close_finished = threading.Event()
    jobs.register("slow", lambda _payload: (
        handler_started.set(), release_handler.wait(timeout=10),
    ))
    job = jobs.submit("slow", {})
    assert handler_started.wait(timeout=2)

    closer = threading.Thread(target=lambda: (
        jobs.close(), close_finished.set(),
    ))
    closer.start()
    try:
        time.sleep(5.1)
        assert not close_finished.is_set()
        assert jobs._worker.is_alive()
    finally:
        release_handler.set()
        closer.join(timeout=2)

    assert close_finished.is_set()
    assert not jobs._worker.is_alive()
    completed_job = jobs.get(job.id)
    assert completed_job is not None
    assert completed_job.state == JobState.COMPLETED
    database.close()
