"""Integration tests for OMNIS RC2 First-Run Onboarding API & Ollama pull/recovery."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.config import get_settings
from app.hardware import HardwareCapabilityProfile
from app.main import app


def _parse_ndjson(raw_text: str) -> list[dict]:
    return [json.loads(line) for line in raw_text.splitlines() if line.strip()]


def _make_client(tmp_path: Path, monkeypatch) -> TestClient:
    db_path = tmp_path / "onboarding_api.db"
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(db_path))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_REQUIRE_AUTHENTICATION", "false")
    get_settings.cache_clear()
    return TestClient(app)


def test_onboarding_first_run_owner_first_full_flow(tmp_path: Path, monkeypatch) -> None:
    """Fresh install -> Awakening -> Owner Profile -> Hardware Scan -> Custom Install -> Init -> /chat."""
    fake_profile = HardwareCapabilityProfile(
        ram_gb=32.0,
        ram_available_gb=24.0,
        vram_gb=12.0,
        gpu_name="NVIDIA GeForce RTX 4070",
        cpu_count=16,
        cpu_name="AMD Ryzen 9 7940HS",
        disk_free_gb=250.0,
        disk_total_gb=1000.0,
        os_name="Windows",
        os_version="Windows 11",
    )

    with _make_client(tmp_path, monkeypatch) as client:
        # 1. Fresh install triggers onboarding and exposes durable installation_id
        status_resp = client.get("/system/onboarding/status")
        assert status_resp.status_code == 200
        status = status_resp.json()
        assert status["is_first_run"] is True
        assert status["state"]["status"] == "not_started"
        assert status["state"]["current_step"] == "awakening"
        install_id = status["installation_id"]
        assert isinstance(install_id, str) and install_id.startswith("omnis-") and len(install_id) >= 16

        # 2. Step 2: Owner Profile (BEFORE Hardware Scan)
        bad_owner = client.put("/system/onboarding/owner", json={"display_name": ""})
        assert bad_owner.status_code == 400

        owner_resp = client.put(
            "/system/onboarding/owner",
            json={
                "display_name": "Alex Mercer",
                "primary_role": "engineer",
                "communication_style": "deep_technical",
                "primary_focus": "Local-first AI OS",
            },
        )
        assert owner_resp.status_code == 200
        owner_data = owner_resp.json()
        assert owner_data["installation_id"] == install_id
        assert owner_data["current_step"] == "hardware_scan"
        assert owner_data["owner_profile"]["display_name"] == "Alex Mercer"
        assert owner_data["owner_profile"]["primary_role"] == "engineer"

        # 3. Step 3: Live Hardware Scan (5 probes + recommendation)
        with (
            patch("app.onboarding.service.detect_hardware_profile", return_value=fake_profile),
            patch.object(
                app.state.onboarding_service._installer,
                "probe_ollama",
                return_value=(True, ["nomic-embed-text:latest"]),
            ),
        ):
            scan_resp = client.post("/system/onboarding/scan", json={})
        assert scan_resp.status_code == 200
        events = _parse_ndjson(scan_resp.text)
        probes = [e["probe"] for e in events if e.get("event_type") == "probe"]
        assert probes == ["os_cpu", "memory", "gpu", "storage", "ollama"]
        rec_event = next(e for e in events if e.get("event_type") == "recommendation")
        assert rec_event["installation_id"] == install_id
        assert rec_event["recommendation"]["recommended_tier"] == "plus"
        assert "custom" in rec_event["tiers"]
        assert "workstation" in rec_event["tiers"]

        # 4. Step 4: Custom Tier validation + mocked Ollama NDJSON pull
        bad_custom = client.post(
            "/system/onboarding/models/install",
            json={"tier": "custom", "custom_models": {"general": "invalid tag!!"}},
        )
        assert bad_custom.status_code == 400

        def fake_pull_handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "nomic-embed-text:latest"}]})
            if request.url.path == "/api/pull":
                body = json.loads(request.content.decode("utf-8"))
                model = body["name"]
                lines = [
                    json.dumps({"status": "pulling manifest"}),
                    json.dumps({
                        "status": f"downloading {model}",
                        "digest": "sha256:abc123",
                        "total": 1000,
                        "completed": 500,
                    }),
                    json.dumps({
                        "status": f"downloading {model}",
                        "digest": "sha256:abc123",
                        "total": 1000,
                        "completed": 1000,
                    }),
                    json.dumps({"status": "success"}),
                ]
                return httpx.Response(200, text="\n".join(lines) + "\n")
            return httpx.Response(404)

        mock_transport = httpx.MockTransport(fake_pull_handler)
        orig_client = httpx.Client

        def _client_factory(*args, **kwargs):
            kwargs["transport"] = mock_transport
            return orig_client(*args, **kwargs)

        with patch("app.onboarding.installer.httpx.Client", side_effect=_client_factory):
            install_resp = client.post(
                "/system/onboarding/models/install",
                json={
                    "tier": "custom",
                    "custom_models": {
                        "general": "qwen2.5:7b",
                        "coding": "qwen2.5-coder:7b",
                        "reasoning": "qwen2.5:7b",
                        "embeddings": "nomic-embed-text",
                    },
                },
            )
        assert install_resp.status_code == 200
        pull_events = _parse_ndjson(install_resp.text)
        assert any(
            e.get("event_type") == "model_complete"
            and e.get("job", {}).get("model_name") == "qwen2.5:7b"
            for e in pull_events
        )
        summary = next(e for e in pull_events if e.get("event_type") == "complete")
        assert summary["all_succeeded"] is True

        # 5. Step 5: Initialize Workspace -> seeds memory + creates first conversation
        with patch.object(
            app.state.onboarding_service._installer,
            "probe_ollama",
            return_value=(True, ["qwen2.5:7b", "qwen2.5-coder:7b", "nomic-embed-text:latest"]),
        ):
            init_resp = client.post(
                "/system/onboarding/initialize",
                json={"selected_tier": "custom"},
            )
        assert init_resp.status_code == 200
        init_data = init_resp.json()
        assert init_data["installation_id"] == install_id
        assert init_data["status"] == "completed"
        assert init_data["redirect_url"] == "/chat"
        conv_id = init_data["conversation_id"]
        assert conv_id

        # Verify welcome message exists in conversation
        msgs = app.state.database.list_messages(conv_id, "desktop-user")
        assert len(msgs) == 1
        assert "Alex Mercer" in msgs[0]["content"]

        # Verify onboarding no longer triggers on reload
        after_status = client.get("/system/onboarding/status").json()
        assert after_status["is_first_run"] is False
        assert after_status["state"]["status"] == "completed"
        assert after_status["state"]["first_conversation_id"] == conv_id


def test_onboarding_existing_user_auto_migrated(tmp_path: Path, monkeypatch) -> None:
    """Upgraded installations with existing conversations skip first-run onboarding."""
    with _make_client(tmp_path, monkeypatch) as client:
        app.state.database.create_conversation("legacy-conv", "desktop-user", "Old Chat")
        status = client.get("/system/onboarding/status").json()
        assert status["is_first_run"] is False
        assert status["state"]["status"] == "completed"
        assert status["installation_id"]


def test_onboarding_download_failure_and_resume_recovery(tmp_path: Path, monkeypatch) -> None:
    """Interrupted Ollama download persists failed state and succeeds on retry."""
    attempts = {"count": 0}

    def flaky_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": []})
        if request.url.path == "/api/pull":
            attempts["count"] += 1
            if attempts["count"] == 1:
                lines = [
                    json.dumps({
                        "status": "downloading",
                        "digest": "sha256:part",
                        "total": 2000,
                        "completed": 800,
                    }),
                    json.dumps({"error": "connection reset by peer"}),
                ]
                return httpx.Response(200, text="\n".join(lines) + "\n")
            lines = [
                json.dumps({
                    "status": "downloading",
                    "digest": "sha256:part",
                    "total": 2000,
                    "completed": 2000,
                }),
                json.dumps({"status": "success"}),
            ]
            return httpx.Response(200, text="\n".join(lines) + "\n")
        return httpx.Response(404)

    mock_transport = httpx.MockTransport(flaky_handler)
    orig_client = httpx.Client

    def _client_factory(*args, **kwargs):
        kwargs["transport"] = mock_transport
        return orig_client(*args, **kwargs)

    with (
        _make_client(tmp_path, monkeypatch) as client,
        patch("app.onboarding.installer.httpx.Client", side_effect=_client_factory),
    ):
        first = client.post(
            "/system/onboarding/models/install",
            json={
                "tier": "custom",
                "custom_models": {"general": "qwen2.5:3b"},
            },
        )
        assert first.status_code == 200
        first_events = _parse_ndjson(first.text)
        assert any(e.get("event_type") == "model_failed" for e in first_events)

        # Check status reports pending/failed download
        st = client.get("/system/onboarding/status").json()
        assert st["has_pending_downloads"] is True
        assert any(j["status"] == "failed" for j in st["download_jobs"])

        # Retry resumes and completes
        retry = client.post(
            "/system/onboarding/models/retry",
            json={"model_name": "qwen2.5:3b"},
        )
        assert retry.status_code == 200
        retry_events = _parse_ndjson(retry.text)
        assert any(e.get("event_type") == "model_complete" for e in retry_events)

        st_after = client.get("/system/onboarding/status").json()
        assert st_after["has_pending_downloads"] is False
        assert any(
            j["model_name"] == "qwen2.5:3b" and j["status"] == "completed"
            for j in st_after["download_jobs"]
        )


def test_onboarding_skip_endpoint(tmp_path: Path, monkeypatch) -> None:
    with _make_client(tmp_path, monkeypatch) as client:
        resp = client.post("/system/onboarding/skip", json={})
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "skipped"
        assert data["installation_id"]

        st = client.get("/system/onboarding/status").json()
        assert st["is_first_run"] is False


def test_onboarding_ollama_auto_install_and_partial_model_completion(
    tmp_path: Path, monkeypatch,
) -> None:
    """Auto-install Ollama endpoint starts local Ollama and pulls ONLY missing models when half are installed."""
    pulled_models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            # Simulate half of the recommended models already installed
            return httpx.Response(200, json={"models": [{"name": "llama3.1:8b"}]})
        if request.url.path == "/api/pull":
            body = json.loads(request.content.decode("utf-8"))
            pulled_models.append(body["name"])
            lines = [
                json.dumps({"status": "downloading", "total": 1000, "completed": 1000}),
                json.dumps({"status": "success"}),
            ]
            return httpx.Response(200, text="\n".join(lines) + "\n")
        return httpx.Response(404)

    mock_transport = httpx.MockTransport(handler)
    orig_client = httpx.Client

    def _client_factory(*args, **kwargs):
        kwargs["transport"] = mock_transport
        return orig_client(*args, **kwargs)

    with (
        _make_client(tmp_path, monkeypatch) as client,
        patch("app.onboarding.installer.httpx.Client", side_effect=_client_factory),
    ):
        # 1. Auto-install Ollama endpoint returns ready + refreshed recommendation showing missing models
        res = client.post("/system/onboarding/ollama/install", json={})
        assert res.status_code == 200
        evts = _parse_ndjson(res.text)
        assert any(e.get("event_type") == "ollama_status" and e.get("stage") == "ready" for e in evts)
        rec_evts = [e for e in evts if e.get("event_type") == "recommendation"]
        assert len(rec_evts) == 1
        assert "llama3.1:8b" in rec_evts[0]["ollama"]["installed_models"]

        # 2. Installing tier pulls ONLY missing models (skips already-installed llama3.1:8b!)
        inst = client.post(
            "/system/onboarding/models/install",
            json={
                "tier": "custom",
                "custom_models": {
                    "general": "llama3.1:8b",
                    "coding": "qwen2.5-coder:7b",
                },
            },
        )
        assert inst.status_code == 200
        assert "llama3.1:8b" not in pulled_models
        assert "qwen2.5-coder:7b" in pulled_models
