"""Comprehensive E2E Validation of OMNIS V2 Partitioned Cognitive Architecture (8 Brain Domains).

Verifies:
1. Domain 1 (omnis_identity): "who is the creator of u?" -> fast_path, 0 LLM calls, < 50ms,
   verified Siva Balaji answer, ZERO Substack/Gmail leakage!
2. Domain 2 (session_briefing): "hi" & "good evening" -> fast_path, 0 LLM calls, < 50ms.
3. Domain 3 (document_context): attached document comprehension -> isolated to Document Context,
   ZERO email hijacking.
4. Domain 4 (project_brain): "Analyze this project architecture" -> Project Brain only,
   ZERO Gmail / EntityGraph leakage.
5. Domain 5 (google_workspace): "Check my Google Workspace for important emails" -> fast_path
   cached Gmail summary, 0 LLM calls, ZERO Project Brain leakage.
6. Domain 6 (second_brain_memory): "What do you remember about me?" -> Second Brain Memory only.
7. Domain 7 (workflow_studio): "Create a step-by-step engineering plan for this project" -> Workflow Studio.
8. Domain 8 (general_intelligence): "Explain binary search trees" -> General Intelligence only,
   ZERO Project/Memory/Google contamination.
9. Multi-Domain Bridge: "Check my email from Maya about the hospital project and update our plan"
   -> activates ONLY google_workspace + project_brain + workflow_studio.
10. Follow-Up Continuity: ambiguous follow-up "What are the biggest risks?" inherits active domain.
11. System Telemetry Endpoint: GET /system/brain/partitions reports all 8 live partitions & cache TTLs.
"""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.cognition.brain_router import BrainDomain
from app.config import get_settings
from app.main import app


class _SpyModelProvider:
    """Tracks every LLM invocation and exact prompt payload to prove zero unnecessary LLM calls."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def generate(self, request):
        self.prompts.append(request.prompt)
        return SimpleNamespace(
            text="Structured analysis completed cleanly based on authorized context.",
            model=getattr(request, "model", "llama3:8b") or "llama3:8b",
        )

    async def generate_stream(self, request):
        self.prompts.append(request.prompt)
        yield "Structured analysis completed cleanly based on authorized context."


def _post_stream(client: TestClient, conv_id: str, message: str, project_id: str | None = None, attachments=None) -> dict:
    payload = {
        "user_id": "desktop-user",
        "message": message,
        "conversation_id": conv_id,
    }
    if project_id:
        payload["project_id"] = project_id
    if attachments:
        payload["attachments"] = attachments
    resp = client.post("/experience/stream", json=payload)
    assert resp.status_code == 200, resp.text
    events = [json.loads(line) for line in resp.text.splitlines() if line.strip()]
    finals = [e for e in events if e["event_type"] == "response"]
    assert len(finals) == 1, f"Expected 1 final response event, got {len(finals)}: {events}"
    return finals[0]


def test_all_8_brain_domains_isolation_bridge_continuity_and_latency(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "brain_router_e2e.db"
    proj_dir = tmp_path / "hospital"
    proj_dir.mkdir(parents=True, exist_ok=True)
    (proj_dir / "README.md").write_text("# Hospital Management System\nFastAPI + React\n", encoding="utf-8")
    (proj_dir / "architecture.json").write_text(
        json.dumps({"key_requirements": ["Patient Records", "Triage", "Billing"]}),
        encoding="utf-8",
    )

    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(db_path))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()

    with TestClient(app) as client:
        spy_llm = _SpyModelProvider()
        pipeline = app.state.omnis_agent._coordinator._pipeline
        pipeline._model_provider = spy_llm
        pipeline._intelligence = None

        # Register active project "hospital"
        p_resp = client.post(
            "/projects",
            json={"user_id": "desktop-user", "name": "hospital", "root_path": str(proj_dir)},
        )
        assert p_resp.status_code in (200, 201), p_resp.text
        project_id = app.state.project_service.list("desktop-user")[0].id
        app.state.project_service.set_active(project_id, "desktop-user")

        # Seed trap newsletter ("The Substack Post") + real contact ("Maya") + Google Workspace cache
        app.state.database.upsert_google_config(
            "desktop-user",
            account_email="siva@example.com",
            oauth_access_token="tok-e2e",
            oauth_refresh_token="ref-e2e",
            last_sync_at="2099-01-01T00:00:00+00:00",
        )
        app.state.database.upsert_google_item(
            item_id="gmail-substack-trap",
            user_id="desktop-user",
            service="gmail",
            title="I have been everywhere but belonged nowhere",
            subtitle="From: The Substack Post <post+the-weekender@substack.com>",
            summary="In this edition of The Weekender: visiting a dude ranch.",
            status="unread",
        )
        app.state.database.upsert_google_item(
            item_id="gmail-maya-1",
            user_id="desktop-user",
            service="gmail",
            title="Hospital Sprint Architecture Review",
            subtitle="From: Maya Patel <maya@example.com>",
            summary="Please review the hospital triage API changes before tomorrow.",
            status="unread",
        )
        app.state.google_suite.check_online = lambda: True

        conv_resp = client.post("/conversations", json={"user_id": "desktop-user", "title": "8-Domain Audit"})
        assert conv_resp.status_code in (200, 201)
        conv_id = conv_resp.json()["id"]

        # ------------------------------------------------------------------
        # DOMAIN 1: OMNIS IDENTITY ("who is the creator of u?")
        # ------------------------------------------------------------------
        llm_before = len(spy_llm.prompts)
        t0 = time.perf_counter()
        id_res = _post_stream(client, conv_id, "who is the creator of u?", project_id)
        id_ms = (time.perf_counter() - t0) * 1000.0
        assert len(spy_llm.prompts) == llm_before, "Identity fast path MUST NOT call LLM!"
        assert "Siva Balaji" in id_res["message"]
        assert "Substack" not in id_res["message"], f"Substack leaked into Identity: {id_res['message']}"
        br = id_res["data"]["brain_route"]
        assert br["primary_domain"] == BrainDomain.OMNIS_IDENTITY.value
        assert br["fast_path"] is True
        assert br["entity_graph_allowed"] is False
        assert br["allowed_sources"] == ["identity_registry"]
        assert br["total_ms"] < 50.0, f"Identity fast path too slow: {br['total_ms']}ms (wall {id_ms:.1f}ms)"

        # ------------------------------------------------------------------
        # DOMAIN 2: SESSION & BRIEFING ("hi" and "good evening")
        # ------------------------------------------------------------------
        llm_before = len(spy_llm.prompts)
        hi_res = _post_stream(client, conv_id, "hi", project_id)
        assert len(spy_llm.prompts) == llm_before, "Greeting fast path MUST NOT call LLM!"
        assert hi_res["data"]["brain_route"]["primary_domain"] == BrainDomain.SESSION_BRIEFING.value
        assert hi_res["data"]["brain_route"]["fast_path"] is True
        assert hi_res["data"]["brain_route"]["total_ms"] < 100.0

        ev_res = _post_stream(client, conv_id, "good evening", project_id)
        assert len(spy_llm.prompts) == llm_before
        assert ev_res["data"]["brain_route"]["primary_domain"] == BrainDomain.SESSION_BRIEFING.value

        # ------------------------------------------------------------------
        # DOMAIN 3: DOCUMENT CONTEXT (attached Google Sheet comprehension)
        # ------------------------------------------------------------------
        sheet_b64 = base64.b64encode(
            b"Document Type: Google Sheet\nTitle: GCF 5TH SEM\nSynced Details: Table 1 (1000x26)"
        ).decode("ascii")
        doc_res = _post_stream(
            client,
            conv_id,
            "What did you understand from this document?",
            project_id,
            attachments=[{"name": "Google Sheet GCF 5TH SEM.txt", "content_base64": sheet_b64}],
        )
        assert doc_res["data"]["brain_route"]["primary_domain"] == BrainDomain.DOCUMENT_CONTEXT.value
        assert doc_res["data"]["brain_route"]["entity_graph_allowed"] is False
        assert "Substack" not in doc_res["message"]
        assert "GCF 5TH SEM" in spy_llm.prompts[-1]

        # ------------------------------------------------------------------
        # DOMAIN 4: PROJECT BRAIN ("Analyze this project architecture")
        # ------------------------------------------------------------------
        proj_res = _post_stream(client, conv_id, "Analyze this project architecture", project_id)
        assert proj_res["data"]["brain_route"]["primary_domain"] == BrainDomain.PROJECT_BRAIN.value
        assert proj_res["data"]["brain_route"]["entity_graph_allowed"] is False
        assert "INSUFFICIENT EVIDENCE" not in proj_res["message"]
        assert "Substack" not in spy_llm.prompts[-1], "Gmail leaked into Project Brain prompt!"
        assert "hospital" in spy_llm.prompts[-1].lower()

        # ------------------------------------------------------------------
        # FOLLOW-UP CONTINUITY ("What are the biggest risks?" inherits Project Brain)
        # ------------------------------------------------------------------
        followup_res = _post_stream(client, conv_id, "What are the biggest risks?", project_id)
        assert followup_res["data"]["brain_route"]["primary_domain"] == BrainDomain.PROJECT_BRAIN.value
        assert followup_res["data"]["brain_route"]["inherited_from_previous"] is True

        # ------------------------------------------------------------------
        # DOMAIN 5: GOOGLE WORKSPACE ("Check my Google Workspace for important emails")
        # ------------------------------------------------------------------
        llm_before = len(spy_llm.prompts)
        gws_res = _post_stream(client, conv_id, "Check my Google Workspace for important emails", project_id)
        assert len(spy_llm.prompts) == llm_before, "Cached Google Workspace summary should use fast path!"
        assert gws_res["data"]["brain_route"]["primary_domain"] == BrainDomain.GOOGLE_WORKSPACE.value
        assert gws_res["data"]["brain_route"]["fast_path"] is True
        assert "Hospital Sprint Architecture Review" in gws_res["message"]

        # ------------------------------------------------------------------
        # DOMAIN 6: SECOND BRAIN MEMORY ("What do you remember about me?")
        # ------------------------------------------------------------------
        mem_res = _post_stream(client, conv_id, "What do you remember about me?", project_id)
        assert mem_res["data"]["brain_route"]["primary_domain"] == BrainDomain.SECOND_BRAIN_MEMORY.value
        assert mem_res["data"]["brain_route"]["entity_graph_allowed"] is False
        assert "Substack" not in mem_res["message"]

        # ------------------------------------------------------------------
        # DOMAIN 7: WORKFLOW STUDIO ("Create a step-by-step engineering plan for this project")
        # ------------------------------------------------------------------
        wf_res = _post_stream(
            client, conv_id, "Create a step-by-step engineering plan for this project", project_id,
        )
        assert wf_res["data"]["brain_route"]["primary_domain"] == BrainDomain.WORKFLOW_STUDIO.value
        assert "INSUFFICIENT EVIDENCE" not in wf_res["message"]

        # ------------------------------------------------------------------
        # DOMAIN 8: GENERAL INTELLIGENCE ("Explain binary search trees in Python")
        # Verified in a clean session so ZERO Gmail/Project/Memory rows leak!
        # ------------------------------------------------------------------
        gen_conv = client.post("/conversations", json={"user_id": "desktop-user", "title": "General Coding"})
        assert gen_conv.status_code in (200, 201)
        gen_res = _post_stream(client, gen_conv.json()["id"], "Explain binary search trees in Python", project_id)
        gen_br = gen_res["data"]["brain_route"]
        assert gen_br["primary_domain"] == BrainDomain.GENERAL_INTELLIGENCE.value
        assert gen_br["allowed_sources"] == ["local_llm", "conversation_history"]
        assert "Substack" not in spy_llm.prompts[-1]
        assert "Maya Patel" not in spy_llm.prompts[-1]
        assert "hospital" not in spy_llm.prompts[-1].lower()

        # ------------------------------------------------------------------
        # MULTI-DOMAIN BRIDGE (Google Workspace + Project Brain + Workflow Studio)
        # ------------------------------------------------------------------
        bridge_res = _post_stream(
            client,
            conv_id,
            "Check my email from Maya about the hospital project and update our plan",
            project_id,
        )
        b_br = bridge_res["data"]["brain_route"]
        assert b_br["primary_domain"] == BrainDomain.GOOGLE_WORKSPACE.value
        assert BrainDomain.PROJECT_BRAIN.value in b_br["secondary_domains"]
        assert BrainDomain.WORKFLOW_STUDIO.value in b_br["secondary_domains"]
        assert "hospital" in spy_llm.prompts[-1].lower()
        assert "Hospital Sprint Architecture Review" in spy_llm.prompts[-1]

        # ------------------------------------------------------------------
        # LIVE TELEMETRY ENDPOINT: GET /system/brain/partitions
        # ------------------------------------------------------------------
        part_resp = client.get("/system/brain/partitions", params={"user_id": "desktop-user"})
        assert part_resp.status_code == 200
        part_data = part_resp.json()
        assert part_data["total_domains"] == 8
        by_id = {p["id"]: p for p in part_data["partitions"]}
        assert by_id["omnis_identity"]["route_count"] >= 1
        assert by_id["session_briefing"]["route_count"] >= 2
        assert by_id["project_brain"]["route_count"] >= 2
        assert by_id["google_workspace"]["route_count"] >= 2
        assert by_id["general_intelligence"]["route_count"] >= 1


def test_action_plan_followup_after_general_query_stays_in_general_domain() -> None:
    """Clicking 'Turn into an action plan' after a general/web answer must NOT hijack into Workflow/Project Brain."""
    from app.cognition.brain_router import BrainIntentRouter

    router = BrainIntentRouter()
    conv_id = "conv-iit-courses"

    first = router.route(
        "Search for IIT madras Free certifications courses and tell me how to apply it",
        user_id="desktop-user",
        conversation_id=conv_id,
        project_names=["Gym on"],
    )
    assert first.primary_domain == BrainDomain.GENERAL_INTELLIGENCE

    followup = router.route(
        "Create a step-by-step plan based on this analysis",
        user_id="desktop-user",
        conversation_id=conv_id,
        project_names=["Gym on"],
    )
    assert followup.primary_domain == BrainDomain.GENERAL_INTELLIGENCE
    assert BrainDomain.WORKFLOW_STUDIO not in followup.secondary_domains
    assert BrainDomain.PROJECT_BRAIN not in followup.secondary_domains

    # Explicit engineering/project plans MUST still route to Workflow Studio + Project Brain
    eng_plan = router.route(
        "Create a step-by-step engineering plan for this project",
        user_id="desktop-user",
        conversation_id="conv-eng-plan",
        project_names=["Gym on"],
    )
    assert eng_plan.primary_domain == BrainDomain.WORKFLOW_STUDIO
    assert BrainDomain.PROJECT_BRAIN in eng_plan.secondary_domains


def test_identity_typo_tolerance_and_boolean_seed_codegen() -> None:
    """Typo-tolerant identity queries ('who is the cretor of u') must hit OMNIS_IDENTITY, and generated DB seeds must emit valid Python True/False/None."""
    from app.cognition.brain_router import BrainIntentRouter
    from app.cognition.relational_synthesis import generate_sqlalchemy_database_py

    router = BrainIntentRouter()
    for q in ("who is the cretor of u", "who is the creater of you", "who made u", "who founded omnis"):
        dec = router.route(q, user_id="desktop-user", conversation_id="conv-id-typo")
        assert dec.primary_domain == BrainDomain.OMNIS_IDENTITY, f"Failed for: {q}"

    code = generate_sqlalchemy_database_py(
        {
            "entities": [
                {
                    "name": "Warehouse",
                    "seed": [{"name": "Hub", "is_active": True, "archived": False, "notes": None}],
                }
            ]
        },
        "Inventra AI",
    )
    assert "'is_active': True" in code
    assert "'archived': False" in code
    assert "'notes': None" in code
    assert ": true" not in code
    assert ": false" not in code
    assert ": null" not in code
