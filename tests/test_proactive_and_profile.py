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
