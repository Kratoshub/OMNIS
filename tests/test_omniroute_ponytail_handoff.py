"""E2E tests for OMNIS V2 CP-3: 3-Mode OmniRoute, Ponytail Compression & Shared Context Handoff."""
from __future__ import annotations

from pathlib import Path

from app.runtime.omniroute_engine import (
    OmniRouteEngine,
    ponytail_compress_and_redact,
)


def test_ponytail_compresses_boilerplate_and_redacts_pii() -> None:
    raw = """
    ========================================
    ID: 75ebc026-7447-4a65-9727-4770f33dd911
    Root Path: C:\\Travelloop
    Contact: siva@example.com with key sk-proj-1234567890abcdef123456
    Architecture uses React + TypeScript + Firebase.
    Architecture uses React + TypeScript + Firebase.
    Architecture uses React + TypeScript + Firebase.
    """
    res = ponytail_compress_and_redact(raw, redact_pii=True)
    assert "[REDACTED_EMAIL]" in res["compressed_text"]
    assert "[REDACTED_API_KEY]" in res["compressed_text"]
    assert "siva@example.com" not in res["compressed_text"]
    assert "75ebc026-7447" not in res["compressed_text"]
    assert res["pii_redacted_count"] >= 2
    assert res["saved_percent"] > 35.0
    assert res["compressed_text"].count("React + TypeScript + Firebase") == 1


def test_three_mode_waterfall_and_canonical_shared_context_handoff(tmp_path: Path) -> None:
    eng = OmniRouteEngine(tmp_path / "omniroute_state.json")
    eng.update_shared_envelope({
        "project_id": "proj-1",
        "project_name": "Travelloop",
        "architecture_contract": {"frontend": "React 19 + Vite", "db": "Firebase"},
        "completed_stages": ["Idea", "Planning", "Architecture"],
        "active_goal": "Implement trip cost estimator",
        "evidence": "src/App.tsx depends on src/firebaseService.ts\nContact owner@test.dev",
    })

    # 1. Switch to Online Free-Tier mode — frontier model succeeds
    eng.set_mode("online")
    seen_prompts: list[str] = []

    def online_ok(prompt: str):
        seen_prompts.append(prompt)
        return {"model": "gemini-2.5-flash-free", "text": "Stage 4 complete"}

    out1 = eng.execute_with_waterfall(
        prompt="Generate Stage 4 backend module",
        local_executor=lambda p: {"model": "llama3:8b", "text": "local"},
        online_executor=online_ok,
    )
    assert out1["route"] == "online_omniroute"
    assert out1["fallback_used"] is False
    assert "Travelloop" in seen_prompts[0]
    assert "owner@test.dev" not in seen_prompts[0]  # PII scrubbed before cloud call

    # 2. Simulate HTTP 429 quota exhaustion mid-workflow -> seamless Local Ollama fallback with SAME Canonical Context!
    local_prompts: list[str] = []

    def online_429(_prompt: str):
        raise RuntimeError("HTTP 429 rate limit exceeded")

    def local_finish(prompt: str):
        local_prompts.append(prompt)
        return {"model": "llama3:8b", "text": "Stage 5 completed locally"}

    out2 = eng.execute_with_waterfall(
        prompt="Continue Stage 5 UI with identical architecture",
        local_executor=local_finish,
        online_executor=online_429,
        local_model_name="llama3:8b",
    )
    assert out2["route"] == "local_ollama"
    assert out2["fallback_used"] is True
    assert out2["quota_reset_at"] is not None
    assert "Travelloop" in local_prompts[0]
    assert "React 19 + Vite" in local_prompts[0]

    # Handoff history tracks the exact model transition cleanly
    st = eng.status()
    assert st["quota_exhausted"] is True
    assert st["fallback_active"] is True
    assert len(st["shared_envelope"]["handoff_history"]) >= 2

    # 3. Hybrid mode routes to Paid BYOK cleanly
    eng.set_mode("hybrid")
    out3 = eng.execute_with_waterfall(
        prompt="Audit security",
        local_executor=local_finish,
        hybrid_executor=lambda p: {"model": "claude-3-7-sonnet", "text": "Audited"},
    )
    assert out3["route"] == "hybrid_byok"
    assert out3["model"] == "claude-3-7-sonnet"
