"""Background File-System Watcher hooked into the SQLite-backed DurableJobService.

Watches registered project directories using SHA-256 content hashes, detects file additions,
modifications, and deletions made in external editors, queues durable ``repository_index``
jobs with content-fingerprint idempotency keys, and publishes live SSE events so repository
graphs stay current automatically.
"""
from __future__ import annotations

import hashlib
import logging
import threading
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.projects.analyzer import IGNORED

logger = logging.getLogger("omnis.watcher")

_MAX_WATCH_FILE_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class ProjectChangeEvent:
    project_id: str
    project_name: str
    user_id: str
    added: list[str]
    modified: list[str]
    deleted: list[str]
    job_id: str
    fingerprint: str
    detected_at: str


class BackgroundProjectWatcher:
    """Incremental SHA-256 file-system watcher that feeds DurableJobService."""

    def __init__(
        self,
        *,
        database: Any,
        project_service: Any,
        jobs: Any,
        event_bus: Any = None,
        poll_interval_seconds: float = 2.0,
    ) -> None:
        self._database = database
        self._projects = project_service
        self._jobs = jobs
        self._events = event_bus
        self._poll_interval = max(0.25, float(poll_interval_seconds))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._recent_events: list[ProjectChangeEvent] = []
        self._last_fingerprints: dict[str, str] = {}
        self._scans_completed = 0

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run_loop, name="omnis-fs-watcher", daemon=True,
        )
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=3.0)

    def status(self, user_id: str | None = None) -> dict[str, Any]:
        try:
            projects = (
                self._database.list_projects(user_id)
                if user_id else self._database.list_all_projects()
            )
        except Exception:  # noqa: BLE001
            projects = []
        with self._lock:
            events = [
                asdict(e) for e in self._recent_events
                if user_id is None or e.user_id == user_id
            ]
        return {
            "running": bool(self._thread and self._thread.is_alive() and not self._stop.is_set()),
            "poll_interval_seconds": self._poll_interval,
            "watched_projects_count": len(projects),
            "watched_projects": [
                {"id": p.id, "name": p.name, "root_path": p.root_path} for p in projects
            ],
            "scans_completed": self._scans_completed,
            "events_count": len(events),
            "recent_events": events[-20:],
        }

    @staticmethod
    def _disk_hashes(root_path: str) -> dict[str, str] | None:
        root = Path(root_path)
        if not root.is_dir():
            return None
        hashes: dict[str, str] = {}
        try:
            for item in sorted(root.rglob("*")):
                if not item.is_file():
                    continue
                try:
                    rel = item.relative_to(root)
                except ValueError:
                    continue
                if any(part in IGNORED for part in rel.parts):
                    continue
                try:
                    stat = item.stat()
                    if stat.st_size > _MAX_WATCH_FILE_BYTES:
                        continue
                    digest = hashlib.sha256(item.read_bytes()).hexdigest()
                except OSError:
                    continue
                hashes[rel.as_posix()] = digest
        except OSError:
            return None
        return hashes

    @staticmethod
    def _fingerprint(hashes: dict[str, str]) -> str:
        payload = "\n".join(f"{path}:{digest}" for path, digest in sorted(hashes.items()))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def scan_now(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        wait_for_index: bool = True,
    ) -> list[dict[str, Any]]:
        """Scan watched project folders immediately and enqueue durable index jobs on change."""
        try:
            if project_id and user_id:
                target = self._database.get_project(project_id, user_id)
                projects = [target] if target else []
            elif user_id:
                projects = self._database.list_projects(user_id)
            else:
                projects = self._database.list_all_projects()
        except Exception:  # noqa: BLE001
            return []

        detected: list[dict[str, Any]] = []
        for project in projects:
            if self._stop.is_set():
                break
            disk = self._disk_hashes(project.root_path)
            if disk is None:
                continue
            stored = self._database.list_project_file_hashes(project.id)
            added = sorted(path for path in disk if path not in stored)
            modified = sorted(
                path for path, digest in disk.items()
                if path in stored and stored[path] != digest
            )
            deleted = sorted(path for path in stored if path not in disk)
            if not added and not modified and not deleted:
                continue

            try:
                self._database.touch_project_activity(
                    project.user_id, project.id, source="file_watcher",
                )
            except Exception:  # noqa: BLE001
                pass

            fp = self._fingerprint(disk)
            idempotency_key = f"repository-index:{project.id}:{fp}"
            job = self._jobs.submit(
                "repository_index",
                {"project_id": project.id, "user_id": project.user_id},
                project.user_id,
                idempotency_key=idempotency_key,
            )
            if wait_for_index:
                # Wait briefly for the durable job worker to complete, or run index directly
                deadline = time.perf_counter() + 3.0
                while time.perf_counter() < deadline:
                    current = self._jobs.get(job.id, project.user_id)
                    if current is not None and current.state.value in {"COMPLETED", "FAILED"}:
                        break
                    time.sleep(0.03)
                else:
                    self._projects._index(project)

            event = ProjectChangeEvent(
                project_id=project.id,
                project_name=project.name,
                user_id=project.user_id,
                added=added,
                modified=modified,
                deleted=deleted,
                job_id=job.id,
                fingerprint=fp,
                detected_at=datetime.now(UTC).isoformat(timespec="seconds"),
            )
            with self._lock:
                self._last_fingerprints[project.id] = fp
                self._recent_events.append(event)
                if len(self._recent_events) > 100:
                    self._recent_events = self._recent_events[-100:]
            if self._events is not None:
                try:
                    self._events.publish("project.files_changed", asdict(event))
                except Exception:  # noqa: BLE001
                    pass
            detected.append(asdict(event))

        self._scans_completed += 1
        return detected

    def _run_loop(self) -> None:
        while not self._stop.wait(timeout=self._poll_interval):
            try:
                self.scan_now(wait_for_index=False)
            except Exception:  # noqa: BLE001
                logger.debug("Background project watcher scan skipped during shutdown", exc_info=True)
