from pathlib import Path

import pytest

from app.hardware import (
    TIER_PROFILES,
    HardwareCapabilityProfile,
    HardwareInfo,
    ModelTier,
    detect_hardware_profile,
    is_valid_ollama_model_tag,
    models_to_pull,
    recommend_tier,
    resolve_onboarding_models,
    select_tier,
    tier_overrides,
)
from app.infrastructure.sqlite import SQLiteDatabase
from app.onboarding.models import ModelDownloadJob


@pytest.mark.parametrize(
    ("ram", "vram", "expected"),
    [
        (8.0, 0.0, ModelTier.LITE),
        (16.0, 0.0, ModelTier.STANDARD),
        (8.0, 8.0, ModelTier.STANDARD),
        (32.0, 0.0, ModelTier.PLUS),
        (16.0, 16.0, ModelTier.PLUS),
        (32.0, 24.0, ModelTier.WORKSTATION),
        (64.0, 16.0, ModelTier.WORKSTATION),
    ],
)
def test_select_tier_covers_lite_standard_plus_and_workstation(ram, vram, expected):
    assert select_tier(HardwareInfo(ram_gb=ram, vram_gb=vram, cpu_count=12)) == expected


def test_custom_tier_overrides_and_tag_validation():
    assert is_valid_ollama_model_tag("llama3.1:8b")
    assert is_valid_ollama_model_tag("hf.co/bartowski/qwen2.5-coder:7b-q4")
    assert not is_valid_ollama_model_tag("")
    assert not is_valid_ollama_model_tag("llama3.1:8b; rm -rf /")
    assert not is_valid_ollama_model_tag("model with spaces")

    custom = {
        "general": "mistral:7b",
        "coding": "qwen2.5-coder:14b",
        "reasoning": "deepseek-r1:14b",
        "embeddings": "nomic-embed-text",
    }
    overrides = tier_overrides(ModelTier.CUSTOM, custom)
    assert overrides["default_general_model"] == "mistral:7b"
    assert overrides["default_coding_model"] == "qwen2.5-coder:14b"
    assert overrides["default_reasoning_model"] == "deepseek-r1:14b"

    resolved = resolve_onboarding_models(ModelTier.CUSTOM, custom)
    assert resolved == custom

    missing = models_to_pull(
        ModelTier.CUSTOM,
        {"mistral:7b", "nomic-embed-text:latest"},
        "mxbai-embed-large",
        custom_models=custom,
    )
    assert missing == ["deepseek-r1:14b", "qwen2.5-coder:14b"]
    assert set(TIER_PROFILES[ModelTier.WORKSTATION]) == set(TIER_PROFILES[ModelTier.CUSTOM])


def test_recommend_tier_downgrades_honestly_when_disk_space_is_low():
    big_gpu_low_disk = HardwareCapabilityProfile(
        ram_gb=64.0,
        ram_available_gb=48.0,
        vram_gb=24.0,
        gpu_name="NVIDIA GeForce RTX 4090",
        cpu_count=24,
        cpu_name="AMD Ryzen 9",
        disk_free_gb=11.0,
        disk_total_gb=512.0,
        os_name="Windows",
        os_version="11 (AMD64)",
    )
    rec = recommend_tier(big_gpu_low_disk, installed=set())
    assert rec.compute_tier == ModelTier.WORKSTATION
    assert rec.recommended_tier == ModelTier.LITE
    assert any("Downgraded recommendation" in w for w in rec.warnings)

    # When workstation models are already installed, 0 GB download is needed -> no downgrade
    already_installed = {"qwen2.5:14b", "qwen2.5-coder:14b", "deepseek-r1:14b", "mxbai-embed-large"}
    rec_installed = recommend_tier(big_gpu_low_disk, installed=already_installed)
    assert rec_installed.recommended_tier == ModelTier.WORKSTATION
    assert rec_installed.missing_models == ()
    assert rec_installed.estimated_download_gb == 0.0
    assert rec_installed.warnings == ()


def test_detect_hardware_profile_returns_real_host_telemetry():
    profile = detect_hardware_profile()
    assert profile.ram_gb > 0
    assert profile.cpu_count >= 1
    assert profile.os_name
    assert profile.cpu_name
    assert profile.disk_total_gb >= 0


def test_sqlite_installation_id_onboarding_owner_profile_and_download_recovery(tmp_path: Path):
    db_path = tmp_path / "onboarding_m1.db"
    db = SQLiteDatabase(db_path)
    db.initialize()
    try:
        # 1. Durable singleton Installation ID
        install_id_1 = db.get_or_create_installation_id()
        install_id_2 = db.get_or_create_installation_id()
        assert install_id_1.startswith("omnis-")
        assert install_id_1 == install_id_2

        # 2. Fresh user has no existing activity
        assert db.user_has_existing_activity("fresh-user") is False

        # 3. Owner Profile persistence (Step 2 before Hardware Scan)
        owner = db.upsert_owner_profile(
            "fresh-user",
            display_name="Siva",
            primary_role="engineer",
            communication_style="concise",
            primary_focus="Local-first AI OS",
        )
        assert owner["display_name"] == "Siva"
        assert owner["primary_role"] == "engineer"
        assert db.get_owner_profile("fresh-user")["primary_focus"] == "Local-first AI OS"

        # 4. Onboarding state with Custom tier + Installation ID
        state = db.upsert_onboarding_state(
            "fresh-user",
            status="in_progress",
            current_step="models",
            selected_tier="custom",
            custom_models={"general": "llama3.1:8b", "coding": "qwen2.5-coder:7b"},
            hardware_snapshot={"ram_gb": 16.0, "vram_gb": 8.0},
        )
        assert state["installation_id"] == install_id_1
        assert state["selected_tier"] == "custom"
        assert state["custom_models"]["coding"] == "qwen2.5-coder:7b"

        # 5. Active model download job transitions to paused on restart recovery
        job = db.upsert_model_download_job(
            job_id="pull-1",
            user_id="fresh-user",
            model_name="llama3.1:8b",
            role="general",
            status="pulling",
            digest="sha256:abc",
            total_bytes=4_900_000_000,
            completed_bytes=2_450_000_000,
            status_detail="pulling layer",
            attempt_count=1,
        )
        assert job["status"] == "pulling"
        assert ModelDownloadJob(**job).as_dict()["percent"] == 50.0
    finally:
        db.close()

    # Reopen DB simulating app restart
    db2 = SQLiteDatabase(db_path)
    db2.initialize()
    db2.recover_interrupted_work()
    try:
        assert db2.get_or_create_installation_id() == install_id_1
        jobs = db2.list_model_download_jobs("fresh-user")
        assert len(jobs) == 1
        assert jobs[0]["status"] == "paused"
        assert "Interrupted by application restart" in jobs[0]["status_detail"]
        assert jobs[0]["completed_bytes"] == 2_450_000_000
    finally:
        db2.close()
