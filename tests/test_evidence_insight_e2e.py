"""E2E Verification of OMNIS V2 Evidence-First Intelligence Layer:
- Model-agnostic EvidenceAggregator + InsightEngine + Calibrated Confidence
- Anti-Refusal Guardrail catching "As an AI, I do not have access..." on ANY model
- Honest missing-domain reporting & confidence calibration (never fake 100%)
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.cognition.brain_router import BrainDomain
from app.config import get_settings
from app.main import app


class _RefusalProneModelProvider:
    """Simulates a weak/RLHF-refusal-prone local or cloud model that ignores retrieved context."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def generate(self, request):
        self.prompts.append(request.prompt)
        return SimpleNamespace(
            text="As an AI language model, I do not have access to your Google Workspace or local project files.",
            model="test-8b-refusal",
        )

    async def generate_stream(self, request):
        self.prompts.append(request.prompt)
        yield "As an AI language model, I do not have access to your Google Workspace or local project files."


def _stream_once(client: TestClient, conv_id: str, message: str, project_id: str) -> dict:
    resp = client.post(
        "/experience/stream",
        json={
            "user_id": "desktop-user",
            "message": message,
            "conversation_id": conv_id,
            "project_id": project_id,
        },
    )
    assert resp.status_code == 200, resp.text
    events = [json.loads(line) for line in resp.text.splitlines() if line.strip()]
    finals = [e for e in events if e["event_type"] == "response"]
    assert len(finals) == 1
    return finals[0]


def test_evidence_first_cross_domain_guardrail_and_calibrated_confidence(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "evidence_insight_e2e.db"
    proj_dir = tmp_path / "hospital"
    proj_dir.mkdir(parents=True, exist_ok=True)
    (proj_dir / "README.md").write_text("# Hospital Platform\nFastAPI + React\n", encoding="utf-8")
    (proj_dir / "architecture.json").write_text(
        json.dumps({"key_requirements": ["Patient Records", "Appointments", "Emergency Triage"]}),
        encoding="utf-8",
    )

    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(db_path))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()

    with TestClient(app) as client:
        refusal_llm = _RefusalProneModelProvider()
        pipeline = app.state.omnis_agent._coordinator._pipeline
        pipeline._model_provider = refusal_llm
        pipeline._intelligence = None

        # Register active project
        p_resp = client.post(
            "/projects",
            json={"user_id": "desktop-user", "name": "hospital", "root_path": str(proj_dir)},
        )
        assert p_resp.status_code in (200, 201)
        project_id = app.state.project_service.list("desktop-user")[0].id
        app.state.project_service.set_active(project_id, "desktop-user")

        # Seed real Google Workspace items + Memory
        app.state.database.upsert_google_config(
            "desktop-user",
            account_email="siva@example.com",
            oauth_access_token="tok-ev",
            oauth_refresh_token="ref-ev",
            last_sync_at="2099-01-01T00:00:00+00:00",
        )
        app.state.database.upsert_google_item(
            item_id="gmail-ev-1",
            user_id="desktop-user",
            service="gmail",
            title="Hospital API Spec Review",
            subtitle="From: lead@example.com",
            summary="Urgent review of triage endpoint schema needed.",
            status="unread",
        )
        app.state.database.upsert_google_item(
            item_id="drive-ev-1",
            user_id="desktop-user",
            service="drive",
            title="Hospital Architecture Spec",
            subtitle="Google Doc",
            summary="Updated architecture decisions for hospital platform.",
            status="indexed",
        )
        app.state.memory_service.store(
            content="Architecture decision: use FastAPI + SQLite for hospital local-first backend.",
            user_id="desktop-user",
            type="long_term",
            source="user_decision",
            confidence=0.95,
            importance=0.9,
            scope="user",
            provenance={"role": "user"},
            project_id=project_id,
        )

        conv_resp = client.post("/conversations", json={"user_id": "desktop-user", "title": "Evidence Audit"})
        assert conv_resp.status_code in (200, 201)
        conv_id = conv_resp.json()["id"]

        # 1. Cross-Domain Query (Google Workspace + Project Brain + Second Brain Memory)
        res = _stream_once(
            client,
            conv_id,
            "Check my Google Workspace, compare it to Project Brain and compare it to Memory, tell me what changed, what is inconsistent, and what should I do next",
            project_id,
        )

        br = res["data"]["brain_route"]
        assert br["primary_domain"] == BrainDomain.GOOGLE_WORKSPACE.value
        assert BrainDomain.PROJECT_BRAIN.value in br["secondary_domains"]
        assert BrainDomain.SECOND_BRAIN_MEMORY.value in br["secondary_domains"]

        # Model prompt MUST contain our strict Evidence-First block
        assert refusal_llm.prompts, "Expected model to be invoked for cross-domain synthesis"
        assert "VERIFIED OMNIS EVIDENCE CONTEXT" in refusal_llm.prompts[-1]
        assert "Hospital API Spec Review" in refusal_llm.prompts[-1]

        # Anti-Refusal Guardrail MUST intercept "As an AI, I do not have access..."!
        msg = res["message"]
        assert "do not have access" not in msg.lower(), f"Refusal leaked to user: {msg}"
        assert "As an AI" not in msg, f"Generic AI disclaimer leaked: {msg}"
        assert "Current State & Selected Evidence" in msg
        assert "Recommended Actions" in msg
        assert "Hospital API Spec Review" in msg

        ev = res["data"]["evidence_insight"]
        assert ev["guardrail_triggered"] is True
        assert ev["evidence_count"] >= 3
        assert set(ev["domains_used"]) == {"google_workspace", "project_brain", "second_brain_memory"}
        # Calibrated confidence MUST NOT be fake 100%
        assert 0.50 <= ev["calibrated_confidence"] <= 0.95
        assert res["data"]["confidence"] == ev["calibrated_confidence"]
        assert res["data"]["confidence"] < 1.0

        # 2. Disconnect Google Workspace -> verify honest missing-domain note & lowered confidence
        app.state.database.upsert_google_config(
            "desktop-user",
            account_email="",
            oauth_access_token="",
            oauth_refresh_token="",
            last_sync_at="",
        )
        # Clear cached google items
        app.state.google_suite.purge_local_cache("desktop-user")

        res_partial = _stream_once(
            client,
            conv_id,
            "Check my Google Workspace and compare it to Project Brain",
            project_id,
        )
        ev_partial = res_partial["data"]["evidence_insight"]
        assert any("not connected" in note.lower() for note in ev_partial["missing_notes"])
        assert ev_partial["calibrated_confidence"] < ev["calibrated_confidence"]
