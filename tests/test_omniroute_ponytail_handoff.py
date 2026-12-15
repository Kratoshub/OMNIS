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


def test_guided_phases_project_workflow_sync_and_key_security(tmp_path: Path, monkeypatch) -> None:
    import pytest

    eng = OmniRouteEngine(tmp_path / "omniroute_state.json")

    # 1. Project & Workflow Studio sync into Canonical Shared Context Envelope
    eng.sync_project_context(project_id="proj-42", project_name="Hospital Platform")
    eng.sync_workflow_stage(
        workflow_id="wf-99",
        project_id="proj-42",
        project_name="Hospital Platform",
        stage="Architecture",
        progress_percent=20,
        completed_stages=["Planning"],
        model_used="omniroute/gemini-2.5-flash",
    )

    # 2. Simulate Gateway LIVE with HTTP 401 -> guided auth_required phase
    monkeypatch.setattr(
        eng,
        "probe_omniroute",
        lambda timeout=1.4, force=False: {
            "reachable": True,
            "auth_required": True,
            "models": [],
            "endpoint": "http://127.0.0.1:20128/v1",
        },
    )
    st_auth = eng.status(force_probe=True)
    assert st_auth["connection_phase"] == "auth_required"
    assert st_auth["guidance"]["next_action"] == "paste_api_key"
    assert st_auth["sync_targets"]["projects"] is True
    assert st_auth["synced_workflow"]["current_stage"] == "Architecture"

    # 3. Simulate Gateway LIVE + authenticated but 0 providers -> awaiting_provider guidance
    monkeypatch.setattr(
        eng,
        "probe_omniroute",
        lambda timeout=1.4, force=False: {
            "reachable": True,
            "auth_required": False,
            "models": [],
            "endpoint": "http://127.0.0.1:20128/v1",
        },
    )
    st_prov = eng.status(force_probe=True)
    assert st_prov["connection_phase"] == "awaiting_provider"
    assert st_prov["guidance"]["next_action"] == "connect_provider"

    # 4. Save local API key -> never leaked in status() or plaintext state file
    secret_key = "or-local-super-secret-key-999999"
    monkeypatch.setattr(
        eng,
        "probe_omniroute",
        lambda timeout=1.4, force=False: {
            "reachable": True,
            "auth_required": False,
            "models": ["gemini-2.5-flash", "claude-3-7-sonnet"],
            "endpoint": "http://127.0.0.1:20128/v1",
        },
    )
    st_ok = eng.set_api_key(secret_key)
    assert st_ok["connection_phase"] == "connected"
    assert st_ok["provider_ready"] is True
    assert st_ok["has_omniroute_api_key"] is True
    assert secret_key not in str(st_ok)
    assert secret_key not in (tmp_path / "omniroute_state.json").read_text(encoding="utf-8")
    assert eng.is_inference_ready() is True

    # 5. OAuth provider allowlist blocks arbitrary injection (both oauth & quick-connect)
    with pytest.raises(ValueError, match="Unsupported OAuth provider"):
        eng.launch_oauth_provider("gemini && calc.exe")
    with pytest.raises(ValueError, match="Unsupported OAuth provider"):
        eng.quick_connect_provider("codex; rm -rf /")

    # 6. Model selection prefers reliable auto/* frontier routes over experimental dva/* aliases
    monkeypatch.setattr(
        eng,
        "probe_omniroute",
        lambda timeout=1.4, force=False: {
            "reachable": True,
            "auth_required": False,
            "models": ["dva/claude-fable-5-1-max", "auto/glm", "auto/gemini", "auto/qwen"],
            "endpoint": "http://127.0.0.1:20128/v1",
        },
    )
    ranked = eng.select_gateway_models("coding")
    assert ranked[0] == "auto/gemini"
    assert ranked[-1] == "dva/claude-fable-5-1-max"

    # 7. Real usage_limits + quota_reset_in_seconds surface cleanly
    eng.record_gateway_fallback(RuntimeError("HTTP 429 rate limit exceeded (retry-after=1800)"))
    st_lim = eng.status(force_probe=True)
    assert st_lim["quota_exhausted"] is True
    assert st_lim["quota_reset_in_seconds"] is not None
    assert 1700 <= st_lim["quota_reset_in_seconds"] <= 1805
    assert st_lim["usage_limits"]["omnis_requests_rate_limited"] >= 1

    # 8. Zero configured upstream providers + only virtual auto/* aliases -> awaiting_provider & not inference ready
    eng2 = OmniRouteEngine(tmp_path / "omniroute_zero_prov.json")
    eng2.set_mode("online")
    monkeypatch.setattr(
        eng2,
        "probe_omniroute",
        lambda timeout=1.4, force=False: {
            "reachable": True,
            "auth_required": False,
            "models": ["auto/gemini", "auto/qwen", "dva/claude-fable-5-1-max"],
            "endpoint": "http://127.0.0.1:20128/v1",
        },
    )
    eng2._cli_telemetry_cache = (
        9999999999.0,
        {
            "configured_providers_count": 0,
            "configured_providers": [],
            "gateway_requests_total": 0,
            "gateway_tokens_in": 0,
            "gateway_tokens_out": 0,
            "provider_usage": [],
        },
    )
    st_zero = eng2.status()
    assert st_zero["connection_phase"] == "awaiting_provider"
    assert st_zero["provider_ready"] is False
    assert eng2.is_inference_ready() is False

    # 9. Ponytail compress_and_record persists real saved token counts
    comp = eng2.compress_and_record(
        "=====================================\nID: abc-123\nLine A\nLine A\nLine A\nContact test@example.com\n",
        redact_pii=True,
    )
    assert comp["saved_tokens_est"] > 0
    assert eng2.status()["ponytail_stats"]["total_tokens_saved"] >= comp["saved_tokens_est"]
