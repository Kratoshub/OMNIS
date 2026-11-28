import json
import urllib.parse
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.cognition.conversation_brain import (
    ALL_CONTEXT_SOURCES,
    QUESTION_TYPES,
    ContextSourceRouter,
    ConversationalIntentRouter,
)
from app.config import get_settings
from app.main import app
from tests.mock_google_cloud import start_mock_google_server


def test_phase1_intent_router_and_phase2_16_source_context_router():
    intent_router = ConversationalIntentRouter()
    source_router = ContextSourceRouter()

    assert len(QUESTION_TYPES) == 11
    assert len(ALL_CONTEXT_SOURCES) == 16

    cases = [
        ("My habit is every Friday I review experiment notes", "personal_information", "personal_profile"),
        ("What did I work on yesterday?", "memory_recall", "memory"),
        ("Do I have any new emails?", "email", "email"),
        ("What meetings do I have today?", "calendar", "calendar"),
        ("What tasks are open?", "tasks", "tasks"),
        ("Any approvals waiting for me?", "approvals", "approvals"),
        ("What project needs attention?", "projects", "current_project"),
        ("What calls RequestPipeline in the repository?", "repository", "repository"),
        ("Who won the 1998 World Cup?", "world_knowledge", "world_awareness"),
        ("What is happening right now?", "os_state", "local_system_state"),
        ("What should I focus on today?", "mixed_query", "active_mission"),
        ("Check my emails and my calendar meetings today", "mixed_query", "email"),
        ("Have I heard back from anyone yet?", "email", "email"),
        ("Am I double booked this afternoon?", "calendar", "calendar"),
        ("What is on my plate this week?", "tasks", "tasks"),
    ]
    for prompt, expected_qtype, expected_queried_source in cases:
        classified = intent_router.classify(prompt)
        assert classified["question_type"] == expected_qtype, f"Failed for {prompt}: {classified}"
        routed = source_router.rank(
            prompt, classified, has_attachments=True,
        )
        assert len(routed["ranked_sources"]) == 16
        assert expected_queried_source in routed["queried_sources"], (
            f"Expected {expected_queried_source} in {routed['queried_sources']} for {prompt}"
        )

    # Verify Entity-Aware Semantic Disambiguation ("Did Maya get back to me about Friday?")
    maya_entity = [{"id": "person:maya@sequoia.example", "kind": "person", "name": "Maya", "email": "maya@sequoia.example"}]
    implicit_cls = intent_router.classify(
        "Did Maya get back to me about Friday?",
        entity_matches=maya_entity,
    )
    assert implicit_cls["question_type"] == "mixed_query"
    assert implicit_cls["disambiguation_mode"] == "semantic_entity_hybrid"
    assert "email" in implicit_cls["matched_intents"]
    assert "calendar" in implicit_cls["matched_intents"]
    implicit_ranked = source_router.rank(
        "Did Maya get back to me about Friday?", implicit_cls, entity_matches=maya_entity,
    )
    for src in ("email", "calendar", "contacts"):
        assert src in implicit_ranked["queried_sources"]


def test_phases_3_to_6_live_os_conversation_brain_end_to_end(tmp_path: Path, monkeypatch):
    server, base_url, cloud_state = start_mock_google_server()
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "converse_brain.db"))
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

            # Connect Google OAuth PKCE against local mock Google Cloud server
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
                    "home_address": "HSR Layout, Bengaluru",
                },
            )
            start_oauth = client.post("/system/google/oauth/start", json={"user_id": uid}).json()
            state_param = urllib.parse.parse_qs(
                urllib.parse.urlparse(start_oauth["authorize_url"]).query
            )["state"][0]
            cb = client.get(
                "/system/google/oauth/callback",
                params={"code": "valid-google-auth-code", "state": state_param},
            )
            assert cb.status_code == 200

            # Seed workspace: Project Alpha (stale 10d) + Active Project + Mission + Task + Approval
            proj_alpha = client.post(
                "/projects",
                json={"user_id": uid, "name": "Project Alpha"},
            ).json()

            proj_core = client.post(
                "/projects",
                json={"user_id": uid, "name": "Omnis Core"},
            ).json()
            core_root = Path(proj_core["root_path"])
            (core_root / "engine.py").write_text("def run_engine():\n    return True\n", encoding="utf-8")
            # Capture initial watcher baseline before external edit
            client.post(
                "/system/watcher/scan",
                json={"user_id": uid, "project_id": proj_core["id"]},
            )

            # Age Project Alpha by 10 days
            client.post(
                "/system/proactive/simulate-activity",
                json={"user_id": uid, "project_days_ago": {proj_alpha["id"]: 10}},
            )

            # Create active mission + goal + milestone
            mission = client.post(
                "/missions",
                json={
                    "user_id": uid,
                    "title": "Launch Personal OS v2",
                    "purpose": "Ship unified conversational intelligence",
                },
            ).json()
            goal = client.post(
                f"/missions/{mission['id']}/goals",
                json={"user_id": uid, "title": "Complete Intent & Context Routers"},
            ).json()
            client.post(
                f"/missions/{mission['id']}/goals/{goal['id']}/milestones",
                json={"user_id": uid, "title": "Verify live Gmail & Calendar pull"},
            )

            # Create an open task + a yesterday memory + a pending plan approval
            client.post(
                "/tasks",
                json={"user_id": uid, "title": "Finalize architecture review deck"},
            )
            plan = client.post(
                "/plans",
                json={
                    "user_id": uid,
                    "project_id": proj_core["id"],
                    "goal": "Deploy staging telemetry collector",
                    "steps": ["Build container", "Verify healthcheck"],
                },
            ).json()
            client.post(f"/plans/{plan['id']}/submit", json={"user_id": uid})

            # Simulate an external file change & watcher refresh on Omnis Core
            (core_root / "engine.py").write_text(
                "def run_engine():\n    return 'v2'\n\ndef new_helper():\n    return 42\n",
                encoding="utf-8",
            )
            scan = client.post(
                "/system/watcher/scan",
                json={"user_id": uid, "project_id": proj_core["id"]},
            ).json()
            assert scan["changes_detected"] >= 1

            # Inject a brand-new unread email into mock Google Cloud AFTER initial OAuth sync
            # to prove Phase 3 pull-on-demand live refresh during conversation!
            cloud_state.messages["msg-brand-new-live"] = {
                "id": "msg-brand-new-live",
                "threadId": "th-brand-new",
                "labelIds": ["INBOX", "UNREAD", "IMPORTANT"],
                "snippet": "Please sign off on Q4 infrastructure budget before 5 PM.",
                "payload": {
                    "headers": [
                        {"name": "Subject", "value": "Urgent: Q4 Infrastructure Signoff"},
                        {"name": "From", "value": "cfo@acme.io"},
                        {"name": "Date", "value": datetime.now(UTC).isoformat(timespec="seconds")},
                    ]
                },
            }

            # Phase 4: Verify OmnisStateModel endpoint
            os_state = client.get(
                "/system/conversation/state",
                params={"user_id": uid, "project_id": proj_core["id"]},
            ).json()
            assert os_state["current_project"]["name"] == "Omnis Core"
            assert os_state["current_mission"]["title"] == "Launch Personal OS v2"
            assert len(os_state["pending_approvals"]) >= 1
            assert len(os_state["recent_files"]) >= 1
            assert len(os_state["recent_events"]) >= 1

            # Phase 6: Verify dismissible proactive observations
            obs = client.get("/system/conversation/observations", params={"user_id": uid}).json()
            obs_ids = [o["id"] for o in obs]
            assert "obs-pending-approvals" in obs_ids
            assert any(o["id"].startswith("obs-stale-proj-") for o in obs)
            assert any(o["id"].startswith("obs-repo-changed-") for o in obs)
            assert any(o["id"].startswith("obs-arch-refreshed-") for o in obs)
            target_obs = next(o for o in obs if o["id"] == "obs-pending-approvals")
            client.post(
                f"/system/conversation/observations/{target_obs['id']}/dismiss",
                json={"user_id": uid, "state_fingerprint": target_obs["state_fingerprint"]},
            )
            obs_after = client.get("/system/conversation/observations", params={"user_id": uid}).json()
            assert "obs-pending-approvals" not in [o["id"] for o in obs_after]

            # Phase 3: Live Email Refresh on "Do I have any new emails?"
            r_email = client.post(
                "/experience/requests",
                json={"user_id": uid, "project_id": proj_core["id"], "message": "Do I have any new emails?"},
            ).json()
            assert "Urgent: Q4 Infrastructure Signoff" in r_email["message"]
            assert r_email["data"]["conversational_routing"]["question_type"] == "email"
            assert "email" in r_email["data"]["conversational_routing"]["live_refreshed_sources"]

            # Phase 3: Live Calendar Refresh on "What meetings do I have today?"
            r_cal = client.post(
                "/experience/requests",
                json={"user_id": uid, "project_id": proj_core["id"], "message": "What meetings do I have today?"},
            ).json()
            assert "Live Series A Architecture Review" in r_cal["message"]
            assert r_cal["data"]["conversational_routing"]["question_type"] == "calendar"
            assert "calendar" in r_cal["data"]["conversational_routing"]["live_refreshed_sources"]

            # Phase 3: Approval Queue check on "Any approvals waiting for me?"
            r_app = client.post(
                "/experience/requests",
                json={"user_id": uid, "project_id": proj_core["id"], "message": "Any approvals waiting for me?"},
            ).json()
            assert "Deploy staging telemetry collector" in r_app["message"]
            assert r_app["data"]["conversational_routing"]["question_type"] == "approvals"

            # Project attention check on "What project needs attention?"
            r_proj = client.post(
                "/experience/requests",
                json={"user_id": uid, "project_id": proj_core["id"], "message": "What project needs attention?"},
            ).json()
            assert "Project Alpha" in r_proj["message"]
            assert "10d" in r_proj["message"] or "10 day" in r_proj["message"]

            # Phase 5: Self-Aware Conversation on "What is happening right now?"
            r_now = client.post(
                "/experience/requests",
                json={"user_id": uid, "project_id": proj_core["id"], "message": "What is happening right now?"},
            ).json()
            assert "Omnis Core" in r_now["message"]
            assert "Launch Personal OS v2" in r_now["message"]
            assert "Pending Approvals" in r_now["message"]
            assert r_now["data"]["conversational_routing"]["question_type"] == "os_state"

            # Holistic Mixed Query on "What should I focus on today?"
            r_focus = client.post(
                "/experience/requests",
                json={"user_id": uid, "project_id": proj_core["id"], "message": "What should I focus on today?"},
            ).json()
            assert r_focus["data"]["conversational_routing"]["question_type"] == "mixed_query"
            assert "Launch Personal OS v2" in r_focus["message"] or "Deploy staging telemetry collector" in r_focus["message"]

            # Tasks, Active Mission, and Temporal Recall ("What did I work on yesterday?")
            r_tasks = client.post(
                "/experience/requests",
                json={"user_id": uid, "project_id": proj_core["id"], "message": "What tasks are open?"},
            ).json()
            assert "Finalize architecture review deck" in r_tasks["message"]

            r_mission = client.post(
                "/experience/requests",
                json={"user_id": uid, "project_id": proj_core["id"], "message": "What is my active mission?"},
            ).json()
            assert "Launch Personal OS v2" in r_mission["message"]

            r_yday = client.post(
                "/experience/requests",
                json={"user_id": uid, "project_id": proj_core["id"], "message": "What did I work on yesterday?"},
            ).json()
            assert r_yday["data"]["conversational_routing"]["question_type"] == "memory_recall"
            assert "Omnis Core" in r_yday["message"] or "Finalize architecture review deck" in r_yday["message"]

            # Phase 1 SQLite Routing Log verification
            logs = client.get("/system/conversation/routing", params={"user_id": uid}).json()
            logged_qtypes = [entry["question_type"] for entry in logs]
            for expected in ("email", "calendar", "approvals", "projects", "os_state", "mixed_query"):
                assert expected in logged_qtypes

            # Cross-Source Entity Graph & "Prep me for my call with Maya" + "Did Maya get back to me about Friday?"
            entities = client.get("/system/conversation/entities", params={"user_id": uid}).json()
            assert any(e["email"] == "maya@sequoia.example" for e in entities["entities"])
            dossier = client.get(
                "/system/conversation/entities/dossier",
                params={"user_id": uid, "query": "Maya"},
            ).json()
            assert dossier["found"] is True
            assert len(dossier["entity"]["emails"]) >= 1
            assert len(dossier["entity"]["calendar_events"]) >= 1
            assert len(dossier["entity"]["drive_files"]) >= 1
            assert len(dossier["entity"]["missions"]) >= 1

            r_maya_friday = client.post(
                "/experience/requests",
                json={"user_id": uid, "project_id": proj_core["id"], "message": "Did Maya get back to me about Friday?"},
            ).json()
            assert r_maya_friday["data"]["conversational_routing"]["disambiguation_mode"] == "semantic_entity_hybrid"
            assert "Action Required: Production Rollout Signoff" in r_maya_friday["message"]

            r_prep_maya = client.post(
                "/experience/requests",
                json={"user_id": uid, "project_id": proj_core["id"], "message": "Prep me for my call with Maya"},
            ).json()
            assert "Cross-Source Briefing: Maya" in r_prep_maya["message"]
            assert "Live Series A Architecture Review" in r_prep_maya["message"]
            assert "OMNIS Live Engineering Roadmap" in r_prep_maya["message"]
            assert "Launch Personal OS v2" in r_prep_maya["message"]
            action_kinds = {a["action_kind"] for a in r_prep_maya["data"]["conversational_actions"]}
            assert "gmail_reply" in action_kinds
            assert "approve_item" in action_kinds

            # Approval-gated Inline Gmail Reply Proposal -> Approve & Send
            staged_reply = client.post(
                "/system/google/gmail/reply-proposal",
                json={
                    "user_id": uid,
                    "to": "maya@sequoia.example",
                    "subject": "Re: Action Required: Production Rollout Signoff",
                    "body": "Signed off and ready for Friday!",
                    "thread_id": "th-1",
                },
            ).json()
            assert staged_reply["state"] == "AWAITING_APPROVAL"
            approved_reply = client.post(
                f"/system/google/actions/{staged_reply['id']}/approve",
                json={"user_id": uid},
            ).json()
            assert approved_reply["state"] == "EXECUTED"
    finally:
        server.shutdown()
        get_settings.cache_clear()
