from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


def test_background_project_watcher_detects_added_modified_and_deleted_files_and_updates_graph(
    tmp_path: Path, monkeypatch,
):
    projects_root = tmp_path / "projects"
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "watcher.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(projects_root))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            proj = client.post(
                "/projects", json={"user_id": "w-user", "name": "LiveRepo"},
            ).json()
            project_id = proj["id"]
            repo_path = Path(proj["root_path"])

            # 1. Initial scan with no changes
            clean_scan = client.post(
                "/system/watcher/scan",
                json={"user_id": "w-user", "project_id": project_id},
            ).json()
            assert clean_scan["changes_detected"] == 0

            # 2. Simulate external editor adding a Python file
            service_py = repo_path / "auth_service.py"
            service_py.write_text(
                "class ExternalAuthService:\n    def verify(self) -> bool:\n        return True\n",
                encoding="utf-8",
            )
            add_scan = client.post(
                "/system/watcher/scan",
                json={"user_id": "w-user", "project_id": project_id},
            ).json()
            assert add_scan["changes_detected"] == 1
            ev = add_scan["events"][0]
            assert ev["added"] == ["auth_service.py"]
            assert ev["modified"] == []
            assert ev["deleted"] == []
            assert ev["job_id"]

            # Architecture graph immediately contains the newly indexed symbol
            graph = client.get(
                f"/projects/{project_id}/graph",
                params={"user_id": "w-user", "view": "architecture"},
            ).json()
            labels = {node["label"] for node in graph["nodes"]}
            assert "ExternalAuthService" in labels or "auth_service.py" in labels

            # 3. Simulate external editor modifying the file
            service_py.write_text(
                "class ExternalAuthService:\n    pass\n\ndef NewHelperFunction():\n    return 42\n",
                encoding="utf-8",
            )
            mod_scan = client.post(
                "/system/watcher/scan",
                json={"user_id": "w-user", "project_id": project_id},
            ).json()
            assert mod_scan["changes_detected"] == 1
            assert mod_scan["events"][0]["modified"] == ["auth_service.py"]

            symbols = client.get(
                f"/projects/{project_id}/symbols", params={"user_id": "w-user"},
            ).json()
            symbol_names = {s["name"] for s in symbols}
            assert "NewHelperFunction" in symbol_names

            # 4. Simulate external editor deleting the file
            service_py.unlink()
            del_scan = client.post(
                "/system/watcher/scan",
                json={"user_id": "w-user", "project_id": project_id},
            ).json()
            assert del_scan["changes_detected"] == 1
            assert del_scan["events"][0]["deleted"] == ["auth_service.py"]

            status = client.get("/system/watcher", params={"user_id": "w-user"}).json()
            assert status["running"] is True
            assert status["watched_projects_count"] == 1
            assert status["events_count"] >= 3
    finally:
        get_settings.cache_clear()
