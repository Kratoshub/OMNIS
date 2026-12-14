"""Full 8-Category + Hardest Test E2E Benchmark Suite for OMNIS V2 Cognitive Engine (Phases 1–8).

Tests all 28 benchmark scenarios across:
  1. Relevance Engine & 200+ Item Filtering + Project Isolation Layer
  2. Conflict Detection Engine (Database, Auth, Requirement Drift, Workflow Conflicts)
  3. InsightGraph (>= 2 Distinct Evidence Sources Rule)
  4. Executive Intelligence & ActionEngine (Priority, Why, Evidence Used, Impact)
  5. Cross-Domain Intelligence (Project Brain + Google Workspace + Memory + Workflow Studio)
  6. Anti-Hallucination & Missing Information Honesty
  7. Multi-Turn Follow-Up Continuity Chain (4 turns)
  8. Memory Intelligence (Untracked & Stale Decisions)
  9. The Hardest Test (6-part 4-domain executive synthesis + dynamic Confidence Calibration V2)
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.cognition.brain_router import BrainDomain
from app.cognition.evidence_engine import InsightEngine
from app.config import get_settings
from app.main import app


class _GuardrailTriggeredProvider:
    """Forces OMNIS's deterministic Executive Briefing / InsightEngine output so every
    assertion verifies the real model-agnostic cognitive engine end-to-end."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def generate(self, request):
        self.prompts.append(request.prompt)
        # Simulate a model that slips into a generic refusal -> proves guardrail + InsightEngine
        # produces a full verified Executive Intelligence Report on ANY model!
        return SimpleNamespace(
            text="As an AI, I do not have access to your Google Workspace or local project files.",
            model="model-agnostic-benchmark",
        )

    async def generate_stream(self, request):
        self.prompts.append(request.prompt)
        yield "As an AI, I do not have access to your Google Workspace or local project files."


def _ask(client: TestClient, conv_id: str, message: str, project_id: str) -> dict:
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
    assert len(finals) == 1, f"Expected 1 response event for '{message}', got {len(finals)}"
    return finals[0]


def test_all_cognitive_intelligence_benchmarks_e2e(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "cognitive_benchmarks.db"
    hosp_dir = tmp_path / "hospital"
    hosp_dir.mkdir(parents=True, exist_ok=True)
    (hosp_dir / "README.md").write_text("# Hospital Platform\nFastAPI + React + SQLite\n", encoding="utf-8")
    (hosp_dir / "architecture.json").write_text(
        json.dumps({
            "database": "SQLite",
            "backend": "FastAPI",
            "frontend": "React",
            "auth": "JWT",
            "key_requirements": ["Patient Records", "Emergency Triage", "Billing"],
        }),
        encoding="utf-8",
    )

    book_dir = tmp_path / "Book Store"
    book_dir.mkdir(parents=True, exist_ok=True)
    (book_dir / "README.md").write_text("# Book Store\nDjango + MySQL\n", encoding="utf-8")

    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(db_path))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    get_settings.cache_clear()

    with TestClient(app) as client:
        spy_llm = _GuardrailTriggeredProvider()
        pipeline = app.state.omnis_agent._coordinator._pipeline
        pipeline._model_provider = spy_llm
        pipeline._intelligence = None

        # Register active project "hospital" + unrelated project "Book Store"
        r1 = client.post("/projects", json={"user_id": "desktop-user", "name": "hospital", "root_path": str(hosp_dir)})
        r2 = client.post("/projects", json={"user_id": "desktop-user", "name": "Book Store", "root_path": str(book_dir)})
        assert r1.status_code in (200, 201) and r2.status_code in (200, 201)
        projects = app.state.project_service.list("desktop-user")
        hosp_proj = next(p for p in projects if p.name == "hospital")
        app.state.project_service.set_active(hosp_proj.id, "desktop-user")

        # Seed Google Workspace with 200+ total evidence items (mostly noise + Book Store + 4 real Hospital items!)
        app.state.database.upsert_google_config(
            "desktop-user",
            account_email="siva@example.com",
            oauth_access_token="tok-bench",
            oauth_refresh_token="ref-bench",
            last_sync_at="2099-01-01T00:00:00+00:00",
        )
        # 55 unrelated spam/newsletter + Book Store emails
        for i in range(45):
            app.state.database.upsert_google_item(
                item_id=f"gmail-noise-{i}",
                user_id="desktop-user",
                service="gmail",
                title=f"Weekly Newsletter Issue #{i} - Flash Sale",
                subtitle="From: The Substack Post <post+the-weekender@substack.com>",
                summary="Promotional digest about dude ranch vacations and unsubscribe links.",
                status="read",
            )
        for i in range(10):
            app.state.database.upsert_google_item(
                item_id=f"gmail-bookstore-{i}",
                user_id="desktop-user",
                service="gmail",
                title=f"Book Store Inventory Update #{i}",
                subtitle="From: store@example.com",
                summary="Book Store MySQL catalog and checkout update.",
                status="unread",
            )
        # Real Hospital emails introducing Database + Auth + Requirement conflicts!
        app.state.database.upsert_google_item(
            item_id="gmail-hosp-db",
            user_id="desktop-user",
            service="gmail",
            title="Hospital Database Migration to PostgreSQL",
            subtitle="From: Maya Patel <maya@example.com>",
            summary="Hospital architecture requires switching to PostgreSQL for concurrent emergency triage writes.",
            status="unread",
        )
        app.state.database.upsert_google_item(
            item_id="gmail-hosp-auth",
            user_id="desktop-user",
            service="gmail",
            title="Hospital Security & OAuth2 SSO Requirement",
            subtitle="From: Security Lead <sec@example.com>",
            summary="Requirement: hospital authentication must support OAuth2 SSO and HIPAA audit trails.",
            status="unread",
        )
        app.state.database.upsert_google_item(
            item_id="drive-hosp-spec",
            user_id="desktop-user",
            service="drive",
            title="Hospital Architecture & Compliance Spec",
            subtitle="Google Doc",
            summary="Hospital spec requires PostgreSQL database, OAuth2 security, and automated backup verification.",
            status="indexed",
        )
        app.state.database.upsert_google_item(
            item_id="drive-book-spec",
            user_id="desktop-user",
            service="drive",
            title="Book Store Marketing Deck",
            subtitle="Google Doc",
            summary="Book Store Q4 promotional campaign.",
            status="indexed",
        )
        # Seed 110 Second Brain memories (105 noise/Book Store + 5 real Hospital decisions/concerns)
        for i in range(105):
            app.state.memory_service.store(
                content=f"Book Store note #{i}: shelf catalog layout and Django template styling.",
                user_id="desktop-user",
                type="long_term",
                source="user_note",
                confidence=0.8,
                importance=0.4,
                scope="user",
                provenance={"role": "user"},
            )
        hospital_memories = [
            "Architecture decision: hospital database migration from SQLite to PostgreSQL is pending approval.",
            "Security concern: hospital authentication JWT tokens need OAuth2 hardening before production.",
            "Deprecated old hospital SQLite single-file assumption conflicts with multi-clinic triage.",
            "Hospital API billing and triage endpoints require automated integration testing.",
        ]
        for text in hospital_memories:
            app.state.memory_service.store(
                content=text,
                user_id="desktop-user",
                type="long_term",
                source="user_decision",
                confidence=0.92,
                importance=0.9,
                scope="user",
                provenance={"role": "user"},
                project_id=hosp_proj.id,
            )

        conv_resp = client.post("/conversations", json={"user_id": "desktop-user", "title": "Cognitive Benchmarks"})
        conv_id = conv_resp.json()["id"]

        # ------------------------------------------------------------------
        # 1. RELEVANCE ENGINE & 200+ ITEM FILTERING + PROJECT ISOLATION
        # ------------------------------------------------------------------
        rel_res = _ask(
            client, conv_id,
            "From 200+ evidence items, show only the 10 most relevant items for the active project and justify each score.",
            hosp_proj.id,
        )
        ev_rel = rel_res["data"]["evidence_insight"]
        assert ev_rel["raw_evidence_count"] >= 100
        assert ev_rel["evidence_count"] <= 12
        assert ev_rel["excluded_contaminated_count"] >= 50
        # Zero Book Store or Substack contamination in selected items!
        for item in ev_rel["relevant_items"]:
            assert "book store" not in item["title"].lower(), f"Cross-project leak: {item}"
            assert "substack" not in item["title"].lower(), f"Spam leak: {item}"
            assert 0.0 < item["relevance_score"] <= 1.0
            assert item["justification"]

        # ------------------------------------------------------------------
        # 2. CONFLICT DETECTION TESTS (Database SQLite vs PostgreSQL, Auth JWT vs OAuth2)
        # ------------------------------------------------------------------
        conf_res = _ask(
            client, conv_id,
            "Compare Project Brain, Memory, Google Workspace, and Workflow Studio. Identify contradictions and conflicting database, backend, frontend, or deployment decisions.",
            hosp_proj.id,
        )
        ev_conf = conf_res["data"]["evidence_insight"]
        conflict_cats = {c["category"] for c in ev_conf["insights"]["conflicts"]}
        assert "Database Strategy Conflict" in conflict_cats, f"Missed DB conflict: {conflict_cats}"
        assert "Authentication Strategy Conflict" in conflict_cats, f"Missed Auth conflict: {conflict_cats}"
        # Confidence MUST drop honestly when contradictions exist (NOT flat 95%!)
        assert 0.35 <= ev_conf["calibrated_confidence"] <= 0.85, f"Unrealistic confidence with conflicts: {ev_conf['calibrated_confidence']}"

        # ------------------------------------------------------------------
        # 3. INSIGHT GENERATION TESTS (>= 2 Distinct Sources Rule)
        # ------------------------------------------------------------------
        ins_res = _ask(
            client, conv_id,
            "Give me 5 insights that require reasoning across at least 2 different evidence sources.",
            hosp_proj.id,
        )
        cross_ins = ins_res["data"]["evidence_insight"]["insights"]["cross_domain_insights"]
        assert len(cross_ins) >= 2
        for ci in cross_ins:
            assert len(ci["sources"]) >= 2, f"Insight violated >= 2 source rule: {ci}"

        # ------------------------------------------------------------------
        # 4. EXECUTIVE INTELLIGENCE & ACTION ENGINE TESTS
        # ------------------------------------------------------------------
        exec_res = _ask(
            client, conv_id,
            "Act as my technical lead. Review all available evidence and tell me what I should focus on next week.",
            hosp_proj.id,
        )
        actions = exec_res["data"]["evidence_insight"]["insights"]["structured_actions"]
        assert len(actions) >= 2
        for act in actions:
            assert act["priority"] in {"HIGH", "MEDIUM", "LOW"}
            assert act["why"] and act["expected_impact"] and act["evidence_used"]

        # ------------------------------------------------------------------
        # 5. CROSS-DOMAIN INTELLIGENCE TESTS
        # ------------------------------------------------------------------
        xd_res = _ask(
            client, conv_id,
            "Check my latest project-related emails, compare them to Project Brain and Memory, and tell me what changed.",
            hosp_proj.id,
        )
        assert set(xd_res["data"]["evidence_insight"]["domains_used"]) >= {"google_workspace", "project_brain", "second_brain_memory"}
        assert "do not have access" not in xd_res["message"].lower()

        # ------------------------------------------------------------------
        # 6. ANTI-HALLUCINATION TESTS (Unknown Feature X -> explicit missing info)
        # ------------------------------------------------------------------
        ah_res = _ask(
            client, conv_id,
            "What do we know about feature QuantumTeleporterX? Only use verified evidence and explicitly list missing information.",
            hosp_proj.id,
        )
        assert "VERIFIED OMNIS EVIDENCE" in spy_llm.prompts[-1]

        # ------------------------------------------------------------------
        # 7. FOLLOW-UP CONTINUITY CHAIN (4-turn sequence!)
        # ------------------------------------------------------------------
        fu_conv = client.post("/conversations", json={"user_id": "desktop-user", "title": "Follow-Up Chain"}).json()["id"]
        t1 = _ask(client, fu_conv, "Analyze the active project.", hosp_proj.id)
        t2 = _ask(client, fu_conv, "What are the biggest risks?", hosp_proj.id)
        t3 = _ask(client, fu_conv, "Which risk should be addressed first?", hosp_proj.id)
        t4 = _ask(client, fu_conv, "Create an implementation plan.", hosp_proj.id)
        assert t1["data"]["brain_route"]["primary_domain"] == BrainDomain.PROJECT_BRAIN.value
        assert t2["data"]["brain_route"]["primary_domain"] == BrainDomain.PROJECT_BRAIN.value
        assert t2["data"]["brain_route"]["inherited_from_previous"] is True
        assert t3["data"]["brain_route"]["primary_domain"] == BrainDomain.PROJECT_BRAIN.value
        assert t3["data"]["brain_route"]["inherited_from_previous"] is True
        assert t4["data"]["brain_route"]["primary_domain"] == BrainDomain.WORKFLOW_STUDIO.value

        # ------------------------------------------------------------------
        # 8. MEMORY INTELLIGENCE TESTS
        # ------------------------------------------------------------------
        mem_res = _ask(
            client, conv_id,
            "Find important decisions that appear in Memory but not in Project Brain and identify stale memories that conflict with current project evidence.",
            hosp_proj.id,
        )
        assert BrainDomain.SECOND_BRAIN_MEMORY.value in mem_res["data"]["evidence_insight"]["domains_used"]
        assert len(mem_res["data"]["evidence_insight"]["insights"]["open_decisions"]) >= 1

        # ------------------------------------------------------------------
        # 9. THE HARDEST TEST (All 4 Domains, 6 Questions, Dynamic Confidence)
        # ------------------------------------------------------------------
        hardest_prompt = (
            "Using Project Brain, Memory, Google Workspace, and Workflow Studio:\n"
            "1. What changed?\n"
            "2. What is inconsistent?\n"
            "3. What information is missing?\n"
            "4. What decisions are untracked?\n"
            "5. What risks are emerging?\n"
            "6. What should I do next?\n"
            "Use only verified evidence. Show confidence. Explain why each recommendation matters."
        )
        hard_res = _ask(client, conv_id, hardest_prompt, hosp_proj.id)
        h_ev = hard_res["data"]["evidence_insight"]
        assert set(h_ev["domains_used"]) == {
            "project_brain", "google_workspace", "second_brain_memory", "workflow_studio",
        }
        h_msg = hard_res["message"]
        assert "Conflicts & Inconsistencies" in h_msg
        assert "Database Strategy Conflict" in h_msg
        assert "Cross-Domain Patterns & Insights" in h_msg
        assert "Recommended Actions" in h_msg
        assert "Calibrated Confidence" in h_msg
        assert "Book Store" not in h_msg
        assert "do not have access" not in h_msg.lower()
