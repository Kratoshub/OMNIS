"""Local Ollama streaming model installer with real byte progress and resume recovery."""
from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import uuid4

import httpx

from app.hardware import is_valid_ollama_model_tag
from app.onboarding.models import ModelDownloadJob


class OllamaModelInstaller:
    """Streams real `/api/pull` progress from local Ollama and checkpoints SQLite for resume."""

    def __init__(self, database, ollama_base_url: str, *, chunk_timeout_seconds: float = 60.0) -> None:
        self._database = database
        self._base_url = ollama_base_url.rstrip("/")
        self._chunk_timeout = chunk_timeout_seconds
        self._lock = threading.RLock()
        self._cancel_flags: dict[tuple[str, str], threading.Event] = {}

    def probe_ollama(self) -> tuple[bool, list[str]]:
        """Check local Ollama reachability and return sorted installed model tags."""
        try:
            with httpx.Client(timeout=2.5) as client:
                resp = client.get(f"{self._base_url}/api/tags")
                resp.raise_for_status()
                payload = resp.json()
            models = payload.get("models", [])
            names = sorted(
                {
                    str(item["name"])
                    for item in models
                    if isinstance(item, dict) and isinstance(item.get("name"), str)
                },
            )
            return True, names
        except (httpx.HTTPError, OSError, ValueError):
            return False, []

    def cancel(self, user_id: str, model_name: str | None = None) -> list[dict[str, object]]:
        """Signal cancellation for active pull(s) and mark matching jobs paused for resume."""
        with self._lock:
            for (uid, mname), flag in list(self._cancel_flags.items()):
                if uid == user_id and (model_name is None or mname == model_name):
                    flag.set()
        jobs = self._database.list_model_download_jobs(user_id)
        updated: list[dict[str, object]] = []
        for job in jobs:
            if model_name is not None and job["model_name"] != model_name:
                continue
            if job["status"] in {"queued", "pulling"}:
                saved = self._database.upsert_model_download_job(
                    job_id=job["id"],
                    user_id=user_id,
                    model_name=job["model_name"],
                    role=job["role"],
                    status="paused",
                    digest=job["digest"],
                    total_bytes=job["total_bytes"],
                    completed_bytes=job["completed_bytes"],
                    status_detail="Paused by user — ready to resume",
                    error_message="",
                    attempt_count=job["attempt_count"],
                )
                updated.append(ModelDownloadJob(**saved).as_dict())
        return updated

    def stream_install(
        self,
        user_id: str,
        models: list[tuple[str, str]],
    ) -> Iterator[dict[str, object]]:
        """Sequentially pull `(role, model_name)` pairs, yielding real NDJSON progress events."""
        validated: list[tuple[str, str]] = []
        for role, raw_name in models:
            name = raw_name.strip()
            if not is_valid_ollama_model_tag(name):
                raise ValueError(f"Invalid Ollama model tag: {raw_name!r}")
            if not any(existing_name == name for _, existing_name in validated):
                validated.append((role, name))

        reachable, installed_list = self.probe_ollama()
        if not reachable:
            yield {
                "event_type": "error",
                "message": (
                    f"Local Ollama daemon is not reachable at {self._base_url}. "
                    "Start Ollama and retry."
                ),
            }
            return

        installed_set = {m.removesuffix(":latest") for m in installed_list} | set(installed_list)
        existing_by_model = {
            j["model_name"]: j for j in self._database.list_model_download_jobs(user_id)
        }

        jobs_to_run: list[dict] = []
        for role, model_name in validated:
            existing = existing_by_model.get(model_name)
            job_id = existing["id"] if existing else f"pull-{uuid4().hex[:12]}"
            attempts = int(existing["attempt_count"]) if existing else 0
            if model_name in installed_set or model_name.removesuffix(":latest") in installed_set:
                now_iso = datetime.now(UTC).isoformat(timespec="seconds")
                done = self._database.upsert_model_download_job(
                    job_id=job_id,
                    user_id=user_id,
                    model_name=model_name,
                    role=role,
                    status="completed",
                    total_bytes=existing["total_bytes"] if existing else 0,
                    completed_bytes=existing["total_bytes"] if existing else 0,
                    status_detail="Already installed locally",
                    attempt_count=attempts,
                    completed_at=now_iso,
                )
                yield {"event_type": "model_complete", "job": ModelDownloadJob(**done).as_dict()}
                continue

            queued = self._database.upsert_model_download_job(
                job_id=job_id,
                user_id=user_id,
                model_name=model_name,
                role=role,
                status="queued",
                digest=existing["digest"] if existing else "",
                total_bytes=existing["total_bytes"] if existing else 0,
                completed_bytes=existing["completed_bytes"] if existing else 0,
                status_detail="Queued for Ollama pull",
                error_message="",
                attempt_count=attempts,
            )
            jobs_to_run.append(queued)
            yield {"event_type": "model_queued", "job": ModelDownloadJob(**queued).as_dict()}

        all_succeeded = True
        for job in jobs_to_run:
            ok = False
            for evt in self._pull_single_model(user_id, job):
                if evt.get("event_type") == "model_complete":
                    ok = True
                yield evt
            if not ok:
                all_succeeded = False

        _, final_installed = self.probe_ollama()
        yield {
            "event_type": "complete",
            "all_succeeded": all_succeeded,
            "installed_models": final_installed,
            "jobs": [
                ModelDownloadJob(**j).as_dict()
                for j in self._database.list_model_download_jobs(user_id)
            ],
        }

    def stream_retry(self, user_id: str, model_name: str | None = None) -> Iterator[dict[str, object]]:
        """Resume paused, failed, or queued downloads (Ollama resumes partial blobs natively)."""
        jobs = self._database.list_model_download_jobs(user_id)
        targets = [
            (j["role"], j["model_name"])
            for j in jobs
            if j["status"] in {"paused", "failed", "queued"}
            and (model_name is None or j["model_name"] == model_name)
        ]
        if not targets:
            _, installed = self.probe_ollama()
            yield {
                "event_type": "complete",
                "all_succeeded": True,
                "installed_models": installed,
                "jobs": [ModelDownloadJob(**j).as_dict() for j in jobs],
            }
            return
        yield from self.stream_install(user_id, targets)

    def _pull_single_model(self, user_id: str, job: dict) -> Iterator[dict[str, object]]:
        model_name = str(job["model_name"])
        job_id = str(job["id"])
        role = str(job["role"])
        attempt = int(job["attempt_count"]) + 1
        cancel_event = threading.Event()
        with self._lock:
            self._cancel_flags[(user_id, model_name)] = cancel_event

        pulling = self._database.upsert_model_download_job(
            job_id=job_id,
            user_id=user_id,
            model_name=model_name,
            role=role,
            status="pulling",
            digest=job["digest"],
            total_bytes=job["total_bytes"],
            completed_bytes=job["completed_bytes"],
            status_detail="Connecting to local Ollama daemon",
            error_message="",
            attempt_count=attempt,
        )
        yield {
            "event_type": "model_progress",
            "job": ModelDownloadJob(**pulling).as_dict(),
            "speed_bps": 0,
            "eta_seconds": None,
        }

        last_digest = str(job["digest"])
        last_total = int(job["total_bytes"])
        last_completed = int(job["completed_bytes"])
        last_status = "pulling"
        last_checkpoint_ts = time.monotonic()
        speed_window_ts = last_checkpoint_ts
        speed_window_bytes = last_completed
        speed_bps = 0.0
        saw_success = False

        try:
            timeout = httpx.Timeout(connect=5.0, read=self._chunk_timeout, write=10.0, pool=5.0)
            with (
                httpx.Client(timeout=timeout) as client,
                client.stream(
                    "POST",
                    f"{self._base_url}/api/pull",
                    json={"name": model_name, "stream": True},
                ) as response,
            ):
                response.raise_for_status()
                for raw_line in response.iter_lines():
                    if cancel_event.is_set():
                        paused = self._database.upsert_model_download_job(
                            job_id=job_id,
                            user_id=user_id,
                            model_name=model_name,
                            role=role,
                            status="paused",
                            digest=last_digest,
                            total_bytes=last_total,
                            completed_bytes=last_completed,
                            status_detail="Paused by user — partial blobs preserved",
                            attempt_count=attempt,
                        )
                        yield {"event_type": "model_paused", "job": ModelDownloadJob(**paused).as_dict()}
                        return

                    if not raw_line.strip():
                        continue
                    try:
                        chunk = json.loads(raw_line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(chunk, dict):
                        continue
                    if chunk.get("error"):
                        raise RuntimeError(str(chunk["error"]))

                    status_text = str(chunk.get("status") or last_status)
                    digest = str(chunk.get("digest") or last_digest)
                    total = int(chunk["total"]) if isinstance(chunk.get("total"), (int, float)) else last_total
                    completed = (
                        int(chunk["completed"])
                        if isinstance(chunk.get("completed"), (int, float))
                        else last_completed
                    )

                    now_ts = time.monotonic()
                    elapsed = now_ts - speed_window_ts
                    if elapsed >= 0.4 and completed >= speed_window_bytes:
                        speed_bps = (completed - speed_window_bytes) / elapsed
                        speed_window_ts = now_ts
                        speed_window_bytes = completed

                    eta_seconds = (
                        round((total - completed) / speed_bps, 1)
                        if total > completed and speed_bps > 1024
                        else None
                    )
                    last_digest, last_total, last_completed, last_status = digest, total, completed, status_text

                    if status_text.lower() == "success":
                        saw_success = True

                    if (now_ts - last_checkpoint_ts) >= 1.2 or saw_success:
                        last_checkpoint_ts = now_ts
                        saved = self._database.upsert_model_download_job(
                            job_id=job_id,
                            user_id=user_id,
                            model_name=model_name,
                            role=role,
                            status="pulling",
                            digest=last_digest,
                            total_bytes=last_total,
                            completed_bytes=last_completed,
                            status_detail=status_text,
                            attempt_count=attempt,
                        )
                    else:
                        saved = {
                            **pulling,
                            "digest": last_digest,
                            "total_bytes": last_total,
                            "completed_bytes": last_completed,
                            "status_detail": status_text,
                            "attempt_count": attempt,
                        }

                    yield {
                        "event_type": "model_progress",
                        "job": ModelDownloadJob(**saved).as_dict(),
                        "speed_bps": round(speed_bps),
                        "eta_seconds": eta_seconds,
                    }

            if not saw_success:
                raise RuntimeError("Ollama pull stream closed before reporting success.")

            now_iso = datetime.now(UTC).isoformat(timespec="seconds")
            final_total = max(last_total, last_completed)
            done = self._database.upsert_model_download_job(
                job_id=job_id,
                user_id=user_id,
                model_name=model_name,
                role=role,
                status="completed",
                digest=last_digest,
                total_bytes=final_total,
                completed_bytes=final_total,
                status_detail="Installed and verified in Ollama",
                error_message="",
                attempt_count=attempt,
                completed_at=now_iso,
            )
            yield {"event_type": "model_complete", "job": ModelDownloadJob(**done).as_dict()}
        except (httpx.HTTPError, OSError, RuntimeError) as exc:
            failed = self._database.upsert_model_download_job(
                job_id=job_id,
                user_id=user_id,
                model_name=model_name,
                role=role,
                status="failed",
                digest=last_digest,
                total_bytes=last_total,
                completed_bytes=last_completed,
                status_detail="Interrupted — click Resume to continue from partial download",
                error_message=str(exc),
                attempt_count=attempt,
            )
            yield {"event_type": "model_failed", "job": ModelDownloadJob(**failed).as_dict()}
        finally:
            with self._lock:
                self._cancel_flags.pop((user_id, model_name), None)
