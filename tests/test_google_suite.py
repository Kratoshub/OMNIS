import json
import urllib.parse
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from tests.mock_google_cloud import start_mock_google_server


def test_google_suite_strict_online_gate_oauth_pkce_refresh_and_live_crud(
    tmp_path: Path, monkeypatch,
):
    server, base_url, cloud_state = start_mock_google_server()
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "google_live.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_GOOGLE_AUTH_URL", f"{base_url}/o/oauth2/v2/auth")
    monkeypatch.setenv("OMNIS_GOOGLE_OAUTH_BASE", base_url)
    monkeypatch.setenv("OMNIS_GOOGLE_API_BASE", base_url)
    monkeypatch.setenv("OMNIS_GOOGLE_DOCS_BASE", base_url)
    monkeypatch.setenv("OMNIS_GOOGLE_MAPS_BASE", base_url)
    monkeypatch.setenv("OMNIS_GOOGLE_PLACES_BASE", base_url)
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            uid = "desktop-user"

            # 1. Offline Gate: when device is offline, zero data & 503 on sync
            monkeypatch.setenv("OMNIS_GOOGLE_FORCE_OFFLINE", "1")
            offline_dash = client.get("/system/google", params={"user_id": uid}).json()
            assert offline_dash["status"]["online"] is False
            assert offline_dash["status"]["mode"] == "offline"
            assert offline_dash["calendar"] == []
            assert client.post("/system/google/sync", json={"user_id": uid}).status_code == 503
            offline_chat = client.post(
                "/experience/requests",
                json={"user_id": uid, "message": "What is on my Google Calendar?"},
            ).json()
            assert "currently offline" in offline_chat["message"].lower()

            # 2. Online + Signed-Out Gate: requires real Google Sign-In (401 on sync)
            monkeypatch.delenv("OMNIS_GOOGLE_FORCE_OFFLINE", raising=False)
            logged_out = client.get("/system/google", params={"user_id": uid}).json()
            assert logged_out["status"]["online"] is True
            assert logged_out["status"]["signed_in"] is False
            assert logged_out["status"]["mode"] == "auth_required"
            assert logged_out["calendar"] == []
            assert client.post("/system/google/sync", json={"user_id": uid}).status_code == 401

            # 3. Import Google Cloud client_secret.json & complete OAuth 2.0 PKCE callback
            secret_json = json.dumps({
                "installed": {
                    "client_id": "999888-omnis.apps.googleusercontent.com",
                    "client_secret": "GOCSPX-secret-xyz",
                }
            })
            client.put(
                "/system/google/config",
                json={
                    "user_id": uid,
                    "client_secret_json": secret_json,
                    "maps_api_key": "AIzaSyLiveTestKey12345",
                    "home_address": "Pacific Heights, San Francisco",
                    "work_address": "SoMa, San Francisco",
                },
            )
            oauth_start = client.post("/system/google/oauth/start", json={"user_id": uid}).json()
            parsed_auth = urllib.parse.urlparse(oauth_start["authorize_url"])
            qs = urllib.parse.parse_qs(parsed_auth.query)
            assert qs["code_challenge_method"] == ["S256"]
            state = qs["state"][0]

            cb = client.get("/system/google/oauth/callback", params={"code": "4/0AeanLiveCode", "state": state})
            assert cb.status_code == 200
            assert "founder@omnis-live.io" in cb.text

            dash = client.get("/system/google", params={"user_id": uid}).json()
            assert dash["status"]["signed_in"] is True
            assert dash["status"]["account_email"] == "founder@omnis-live.io"
            assert any(e["title"] == "Live Series A Architecture Review" for e in dash["calendar"])
            assert len(dash["maps"]) >= 1
            assert len(dash["gmail"]) == 1
            assert len(dash["drive"]) == 1
            assert len(dash["tasks"]) == 1

            # 4. Automatic Refresh Token renewal when access_token expires
            client.app.state.database.upsert_google_config(
                uid,
                token_expires_at=(datetime.now(UTC) - timedelta(minutes=5)).isoformat(timespec="seconds"),
            )
            resync = client.post("/system/google/sync", json={"user_id": uid})
            assert resync.status_code == 200
            cfg_after = client.app.state.database.get_google_config(uid)
            assert cfg_after["oauth_access_token"] == "ya29.refreshed_live_token_9999"

            # 5. Live CRUD via natural Chat commands + Approval Gate (Reschedule Calendar, Create Google Doc)
            resched_chat = client.post(
                "/experience/requests",
                json={"user_id": uid, "message": 'Reschedule "Live Series A Architecture Review" to 17:30'},
            ).json()
            assert resched_chat["status"] == "AWAITING_APPROVAL"
            action_id = resched_chat["data"]["google_suite"]["action"]["id"]
            assert client.post(f"/system/google/actions/{action_id}/approve", json={"user_id": uid}).status_code == 200
            assert "17:30" in cloud_state.events["ev-live-1"]["start"]["dateTime"]

            doc_chat = client.post(
                "/experience/requests",
                json={"user_id": uid, "message": 'Create a Google Doc titled "Q4 Launch Plan" saying "Phase 1 live"'},
            ).json()
            assert doc_chat["status"] == "AWAITING_APPROVAL"
            doc_act_id = doc_chat["data"]["google_suite"]["action"]["id"]
            assert client.post(f"/system/google/actions/{doc_act_id}/approve", json={"user_id": uid}).status_code == 200
            assert any(f["name"] == "Q4 Launch Plan" for f in cloud_state.files.values())

            # 6. Direct UI CRUD: Complete Google Task, Archive Gmail, Sign Out
            assert client.patch("/system/google/tasks/task-live-1", json={"user_id": uid, "completed": True}).status_code == 200
            assert cloud_state.tasks["task-live-1"]["status"] == "completed"

            assert client.post("/system/google/gmail/messages/msg-live-1/modify", json={"user_id": uid, "archive": True}).status_code == 200
            assert "INBOX" not in cloud_state.messages["msg-live-1"]["labelIds"]

            out = client.post("/system/google/logout", json={"user_id": uid}).json()
            assert out["signed_in"] is False
            assert client.get("/system/google", params={"user_id": uid}).json()["calendar"] == []
    finally:
        server.shutdown()
        get_settings.cache_clear()
