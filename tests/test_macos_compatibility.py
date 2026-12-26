"""Cross-platform unit tests for macOS (Darwin) runtime compatibility in OMNIS v2.1."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from app import hardware
from app.onboarding.installer import OllamaModelInstaller
from app.runtime.omniroute_engine import OmniRouteEngine
from app.runtime.voice_engine import SignatureVoiceEngine
from app.security import token_vault


def test_hardware_detects_apple_silicon_unified_memory() -> None:
    with (
        patch.object(hardware.sys, "platform", "darwin"),
        patch.object(hardware.platform, "machine", return_value="arm64"),
        patch.object(hardware, "_ram_gb", return_value=24.0),
        patch.object(hardware, "_cpu_name", return_value="Apple M3 Pro"),
    ):
        vram_gb, gpu_name = hardware._gpu_info()
    assert vram_gb == 18.0
    assert "Apple M3 Pro" in gpu_name
    assert "Metal" in gpu_name


def test_hardware_macos_intel_gpu_fallback() -> None:
    with (
        patch.object(hardware.sys, "platform", "darwin"),
        patch.object(hardware.platform, "machine", return_value="x86_64"),
    ):
        vram_gb, gpu_name = hardware._gpu_info()
    assert vram_gb == 0.0
    assert "macOS" in gpu_name


def test_token_vault_reports_macos_label_on_darwin() -> None:
    with patch.object(token_vault.sys, "platform", "darwin"):
        assert token_vault._dpapi_available() is False
        assert token_vault.encryption_backend_label() == "macOS Authenticated Local Vault (0600 Key)"


def test_voice_engine_detects_macos_say_on_darwin() -> None:
    with (
        patch("app.runtime.voice_engine.os.name", "posix"),
        patch("app.runtime.voice_engine.sys.platform", "darwin"),
        patch(
            "app.runtime.voice_engine.shutil.which",
            side_effect=lambda name: f"/usr/bin/{name}" if name in {"say", "afconvert"} else None,
        ),
    ):
        assert SignatureVoiceEngine._detect_engine() == "macos_say_signature"


def test_ollama_installer_gives_macos_download_guidance_when_missing() -> None:
    installer = OllamaModelInstaller(database=None, ollama_base_url="http://127.0.0.1:11434")
    with (
        patch.object(installer, "probe_ollama", return_value=(False, [])),
        patch.object(installer, "_find_ollama_executable", return_value=None),
        patch("app.onboarding.installer.os.name", "posix"),
        patch("app.onboarding.installer.sys.platform", "darwin"),
    ):
        events = list(installer.stream_install_ollama())
    assert len(events) == 1
    assert events[0]["stage"] == "failed"
    assert events[0]["manual_url"] == "https://ollama.com/download/mac"
    assert "brew install --cask ollama" in str(events[0]["detail"])


def test_omniroute_augmented_path_includes_managed_posix_bin(tmp_path: Path) -> None:
    managed = tmp_path / "runtime" / "node"
    managed_bin = managed / "bin"
    managed_bin.mkdir(parents=True)
    with (
        patch("app.runtime.omniroute_engine.sys.platform", "darwin"),
        patch.object(OmniRouteEngine, "_managed_node_dir", return_value=managed),
    ):
        augmented = OmniRouteEngine._augmented_path("/usr/bin:/bin")
    assert str(managed_bin) in augmented
    assert "/usr/bin:/bin" in augmented
