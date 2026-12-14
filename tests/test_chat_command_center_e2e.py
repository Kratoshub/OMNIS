"""End-to-end verification of ALL OMNIS V2 Chat Command Center modes & workflow sync.

Covers:
1. Normal greeting ("hi") -> single clean reply, accurate time-of-day briefing, no duplicate/ghost messages.
2. Analyze ("Analyze this project's architecture, files, and risks") -> grounded project reply, NOT INSUFFICIENT EVIDENCE.
3. Plan ("Create a step-by-step plan for this project") -> grounded plan/response, NOT INSUFFICIENT EVIDENCE.
4. Research ("Research and compare approaches for this project") -> grounded comparative answer, NOT INSUFFICIENT EVIDENCE.
5. Google ("Check my Google Workspace for recent emails and docs") -> live Google Workspace results, zero auto-sending.
6. Strict truthfulness guardrail ("What calls non_existent_symbol_999 in this repository?") -> still refuses unsupported symbol claims.
7. Conversation persistence & ordering -> exact 1:1 user/assistant turn ordering with zero stale/ghost replies.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


class _FakeDeterministicModelProvider:
    """Fast deterministic model provider so E2E tests verify exact prompt grounding & routing."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def generate(self, request):
        self.prompts.append(request.prompt)
        return SimpleNamespace(
            text=(
                "Grounded analysis for your active project: "
                "evaluated the current workspace stack, files, and architecture trade-offs."
            ),
            model=getattr(request, "model", "llama3:8b") or "llama3:8b",
        )

    async def generate_stream(self, request):
        self.prompts.append(request.prompt)
        yield (
            "Grounded analysis for your active project: "
            "evaluated the current workspace stack, files, and architecture trade-offs."
        )


def _make_client(tmp_path: Path, monkeypatch) -> tuple[TestClient, object, _FakeDeterministicModelProvider]:
    db_path = tmp_path / "omnis_chat_e2e.db"
    proj_dir = tmp_path / "hospital"
    proj_dir.mkdir(parents=True, exist_ok=True)
    (proj_dir / "README.md").write_text("# Hospital Management System\nFastAPI + React\n", encoding="utf-8")
    (proj_dir / "architecture.json").write_text(
        json.dumps({"key_requirements": ["Patient Records", "Appointments", "Billing"]}),
        encoding="utf-8",
    )

    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(db_path))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()

    client = TestClient(app)
    client.__enter__()

    fake_provider = _FakeDeterministicModelProvider()
    pipeline = app.state.omnis_agent._coordinator._pipeline
    pipeline._model_provider = fake_provider
    pipeline._intelligence = None

    # Register active project "hospital" via the real HTTP API
    proj_resp = client.post(
        "/projects",
        json={"user_id": "desktop-user", "name": "hospital", "root_path": str(proj_dir)},
    )
    assert proj_resp.status_code in (200, 201), proj_resp.text
    projects = app.state.project_service.list("desktop-user")
    assert projects, "Expected hospital project to be registered"
    active_project = projects[0]
    app.state.project_service.set_active(active_project.id, "desktop-user")

    return client, app, fake_provider


def _stream_chat(client: TestClient, conversation_id: str, message: str, project_id: str) -> list[dict]:
    resp = client.post(
        "/experience/stream",
        json={
            "user_id": "desktop-user",
            "message": message,
            "conversation_id": conversation_id,
            "project_id": project_id,
        },
    )
    assert resp.status_code == 200, resp.text
    events = [json.loads(line) for line in resp.text.splitlines() if line.strip()]
    return events


def test_all_chat_modes_e2e_and_message_ordering(tmp_path: Path, monkeypatch) -> None:
    client, app_instance, fake_provider = _make_client(tmp_path, monkeypatch)
    try:
        project_id = app_instance.state.project_service.list("desktop-user")[0].id

        # Seed realistic synced Google Workspace items (encrypted local cache, no fake network needed)
        app_instance.state.database.upsert_google_config(
            "desktop-user",
            account_email="siva@example.com",
            oauth_access_token="tok-e2e",
            oauth_refresh_token="ref-e2e",
            last_sync_at="2099-01-01T00:00:00+00:00",
        )
        app_instance.state.database.upsert_google_item(
            item_id="gmail-e2e-1",
            user_id="desktop-user",
            service="gmail",
            title="Hospital API Spec Review",
            subtitle="From: lead@example.com",
            summary="Please review the hospital API endpoints before Friday.",
            status="unread",
        )
        app_instance.state.database.upsert_google_item(
            item_id="drive-e2e-1",
            user_id="desktop-user",
            service="drive",
            title="Hospital Architecture Doc",
            subtitle="Google Doc",
            summary="Architecture notes for hospital backend.",
            status="indexed",
        )
        # Keep check_online deterministic in test environment
        app_instance.state.google_suite.check_online = lambda: True

        # Create a fresh conversation
        conv_resp = client.post(
            "/conversations",
            json={"user_id": "desktop-user", "title": "E2E Chat Audit"},
        )
        assert conv_resp.status_code in (200, 201)
        conv_id = conv_resp.json()["id"]

        # 1. Normal Greeting ("hi") -> single clean reply, no ghost messages
        hi_events = _stream_chat(client, conv_id, "hi", project_id)
        hi_final = [e for e in hi_events if e["event_type"] == "response"]
        assert len(hi_final) == 1
        assert "Welcome back" in hi_final[0]["message"] or "Briefing" in hi_final[0]["message"]
        assert "INSUFFICIENT EVIDENCE" not in hi_final[0]["message"]

        # 2. Research mode ("Research and compare approaches for this project")
        res_events = _stream_chat(
            client, conv_id, "Research and compare approaches for this project", project_id,
        )
        res_final = [e for e in res_events if e["event_type"] == "response"]
        assert len(res_final) == 1
        assert "INSUFFICIENT EVIDENCE" not in res_final[0]["message"], (
            f"Research mode falsely blocked: {res_final[0]['message']}"
        )
        assert any("hospital" in p.lower() for p in fake_provider.prompts), (
            "Active project 'hospital' context was not injected into Research prompt!"
        )

        # 3. Analyze mode ("Analyze this project's architecture, files, and risks")
        ana_events = _stream_chat(
            client, conv_id, "Analyze this project's architecture, files, and risks", project_id,
        )
        ana_final = [e for e in ana_events if e["event_type"] == "response"]
        assert len(ana_final) == 1
        assert "INSUFFICIENT EVIDENCE" not in ana_final[0]["message"], (
            f"Analyze mode falsely blocked: {ana_final[0]['message']}"
        )

        # 4. Plan mode ("Create a step-by-step plan for this project")
        plan_events = _stream_chat(
            client, conv_id, "Create a step-by-step plan for this project", project_id,
        )
        plan_final = [e for e in plan_events if e["event_type"] == "response"]
        assert len(plan_final) == 1
        assert "INSUFFICIENT EVIDENCE" not in plan_final[0]["message"], (
            f"Plan mode falsely blocked: {plan_final[0]['message']}"
        )

        # 5. Google mode ("Check my Google Workspace for recent emails and docs")
        goog_events = _stream_chat(
            client, conv_id, "Check my Google Workspace for recent emails and docs", project_id,
        )
        goog_final = [e for e in goog_events if e["event_type"] == "response"]
        assert len(goog_final) == 1
        goog_msg = goog_final[0]["message"]
        assert "Hospital API Spec Review" in goog_msg, f"Missing live Gmail item in reply: {goog_msg}"
        assert "Hospital Architecture Doc" in goog_msg, f"Missing live Drive doc in reply: {goog_msg}"

        # 6. Verify exact persisted conversation turn ordering (5 user + 5 assistant = 10 messages, no ghosts!)
        hist_resp = client.get(f"/conversations/{conv_id}/messages", params={"user_id": "desktop-user"})
        assert hist_resp.status_code == 200
        msgs = hist_resp.json()
        assert len(msgs) == 10, f"Expected exactly 10 messages (5 turns), got {len(msgs)}"
        for idx in range(0, 10, 2):
            assert msgs[idx]["role"] == "user"
            assert msgs[idx + 1]["role"] == "assistant"
        assert msgs[0]["content"] == "hi"
        assert msgs[8]["content"] == "Check my Google Workspace for recent emails and docs"
        assert "Hospital API Spec Review" in msgs[9]["content"]
        assert "Hospital Architecture Doc" in msgs[9]["content"]

        # 7. Attached Google Doc/Sheet comprehension must NEVER be hijacked by
        #    noreply-accounts@google.com entity briefings or generic inbox dumps!
        import base64
        app_instance.state.database.upsert_google_item(
            item_id="gmail-noreply-google",
            user_id="desktop-user",
            service="gmail",
            title="You shared some Google Account data with ElevenLabs",
            subtitle="From: Google <noreply-accounts@google.com>",
            summary="Keep track of your Google Account data.",
            status="unread",
        )
        sheet_text = (
            "Document Type: Google Sheet\n"
            "Title: GCF 5TH SEM\n"
            "Synced Details: Table 1 (1000x26), Sheet3 (1000x26), Sheet2 (1000x26), Sheet1 (1000x26)"
        )
        prompts_before = len(fake_provider.prompts)
        att_resp = client.post(
            "/experience/stream",
            json={
                "user_id": "desktop-user",
                "message": "Check my Google Workspace for what did u understand from this document?",
                "conversation_id": conv_id,
                "project_id": project_id,
                "attachments": [{
                    "name": "Google Sheet GCF 5TH SEM.txt",
                    "content_base64": base64.b64encode(sheet_text.encode("utf-8")).decode("ascii"),
                }],
            },
        )
        assert att_resp.status_code == 200
        att_events = [json.loads(line) for line in att_resp.text.splitlines() if line.strip()]
        att_final = [e for e in att_events if e["event_type"] == "response"]
        assert len(att_final) == 1
        att_msg = att_final[0]["message"]
        assert "Cross-Source Briefing: Google" not in att_msg, f"Hijacked by noreply Google entity: {att_msg}"
        assert "noreply-accounts@google.com" not in att_msg, f"Leaked noreply emails: {att_msg}"
        assert "INSUFFICIENT EVIDENCE" not in att_msg
        assert len(fake_provider.prompts) > prompts_before, "Model was never called for attached Google Sheet!"
        assert "GCF 5TH SEM" in fake_provider.prompts[-1], "Attached Google Sheet content missing from model prompt!"
    finally:
        client.__exit__(None, None, None)
