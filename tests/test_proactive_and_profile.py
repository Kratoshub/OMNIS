from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


def test_personal_profile_upsert_list_and_forget(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "profile.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            saved = client.put(
                "/system/profile/personal",
                json={
                    "user_id": "u1",
                    "key": "coding_style",
                    "value": "Prefer strict TypeScript and small pure functions",
                    "why": "User preference for code reviews",
                },
            )
            assert saved.status_code == 200
            entry_id = saved.json()["id"]
            assert saved.json()["why"] == "User preference for code reviews"

            listed = client.get("/system/profile/personal", params={"user_id": "u1"})
            assert listed.status_code == 200
            assert len(listed.json()) == 1
            assert listed.json()[0]["key"] == "coding_style"

            # Updating the same key overwrites in-place instead of duplicating
            updated = client.put(
                "/system/profile/personal",
                json={"user_id": "u1", "key": "coding_style", "value": "Python 3.11 + ruff"},
            )
            assert updated.status_code == 200
            assert updated.json()["id"] == entry_id
            assert len(client.get("/system/profile/personal", params={"user_id": "u1"}).json()) == 1

            # Forgetting removes it permanently
            forgotten = client.delete(f"/system/profile/personal/{entry_id}", params={"user_id": "u1"})
            assert forgotten.status_code == 200
            assert client.get("/system/profile/personal", params={"user_id": "u1"}).json() == []
    finally:
        get_settings.cache_clear()


def test_proactive_nudges_surface_pending_approvals_and_respect_dismissal(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "nudges.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            proj = client.post("/projects", json={"user_id": "u1", "name": "NudgeProj"}).json()
            client.post(
                "/terminal/preview",
                json={
                    "user_id": "u1",
                    "project_id": proj["id"],
                    "command": ["python", "--version"],
                    "timeout_seconds": 10,
                },
            )
            nudges = client.get("/system/nudges", params={"user_id": "u1"}).json()
            assert len(nudges) == 1
            assert nudges[0]["kind"] == "approval"
            nudge_id = nudges[0]["id"]

            # Dismissing hides that nudge
            client.post(f"/system/nudges/{nudge_id}/dismiss", json={"user_id": "u1"})
            assert client.get("/system/nudges", params={"user_id": "u1"}).json() == []
    finally:
        get_settings.cache_clear()


def test_sqlite_nudge_snooze_temporal_activity_and_wakeup_dnd(tmp_path: Path, monkeypatch):
    from datetime import UTC, datetime, timedelta

    db_path = tmp_path / "proactive_durable.db"
    projects_root = tmp_path / "projects"
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(db_path))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(projects_root))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()
    try:
        # Session 1: Create project, backdate 10 days, snooze for 3 days, configure wakeup
        with TestClient(app) as client:
            proj = client.post("/projects", json={"user_id": "u2", "name": "TemporalRepo"}).json()
            client.post(
                "/system/proactive/simulate-activity",
                json={"user_id": "u2", "project_days_ago": {proj["id"]: 10}},
            )
            nudges = client.get("/system/nudges", params={"user_id": "u2"}).json()
            assert any("TemporalRepo for 10 days" in n["title"] for n in nudges)
            proj_nudge_id = next(n["id"] for n in nudges if n["kind"] == "unfinished_project")

            # Snooze for 3 days
            client.post(
                f"/system/nudges/{proj_nudge_id}/dismiss",
                json={"user_id": "u2", "mode": "snooze", "snooze_days": 3},
            )
            assert client.get("/system/nudges", params={"user_id": "u2"}).json() == []

            # Configure morning wakeup at 08:30 with respect_dnd=True
            sched = client.put(
                "/system/wakeup-schedule",
                json={"user_id": "u2", "enabled": True, "morning_time": "08:30", "respect_dnd": True},
            ).json()
            assert sched["enabled"] is True
            assert sched["morning_time"] == "08:30"

            # OS Do-Not-Disturb suppresses notification
            dnd_res = client.post(
                "/system/wakeup-schedule/check",
                json={"user_id": "u2", "local_time_hhmm": "09:00", "local_date_ymd": "2026-11-27", "os_dnd_active": True},
            ).json()
            assert dnd_res["should_notify"] is False
            assert dnd_res["suppressed_reason"] == "os_dnd_active"

            # Once DND clears at 09:00, digest fires once and deduplicates same day
            fired = client.post(
                "/system/wakeup-schedule/check",
                json={"user_id": "u2", "local_time_hhmm": "09:00", "local_date_ymd": "2026-11-27", "os_dnd_active": False},
            ).json()
            assert fired["should_notify"] is True
            dedup = client.post(
                "/system/wakeup-schedule/check",
                json={"user_id": "u2", "local_time_hhmm": "09:05", "local_date_ymd": "2026-11-27", "os_dnd_active": False},
            ).json()
            assert dedup["should_notify"] is False
            assert dedup["suppressed_reason"] == "already_triggered_today"

        # Session 2 (fresh app lifespan on same SQLite DB): snooze persists, 4 days later resurfaces, file watcher clears staleness
        get_settings.cache_clear()
        with TestClient(app) as client2:
            # Still snoozed right after restart
            assert client2.get("/system/nudges", params={"user_id": "u2"}).json() == []
            # 4 days in the future: snooze has expired so nudge resurfaces
            future_nudges = client2.app.state.proactive_partner.list_intelligent_nudges(
                "u2", as_of=datetime.now(UTC) + timedelta(days=4),
            )
            assert any(n["id"] == proj_nudge_id for n in future_nudges)

            # External file edit detected by watcher automatically updates last_worked_at and clears staleness
            (Path(proj["root_path"]) / "active_work.py").write_text("x = 42\n", encoding="utf-8")
            scan = client2.post("/system/watcher/scan", json={"user_id": "u2", "project_id": proj["id"]}).json()
            assert scan["changes_detected"] == 1
            attention_after = client2.get("/system/attention", params={"user_id": "u2"}).json()
            assert attention_after["unfinished_projects"] == []
    finally:
        get_settings.cache_clear()
