"""E2E tests for OMNIS V2 CP-4: Signature Built-In OMNIS Voice (Zero API Keys)."""
from __future__ import annotations

from pathlib import Path

from app.runtime.voice_engine import SignatureVoiceEngine, sanitize_text_for_speech


def test_sanitize_speech_strips_markdown_and_code_blocks() -> None:
    raw = "### Analysis\n**OMNIS** detected `2` files.\n```python\nprint('secret')\n```\n- Ready to launch."
    clean = sanitize_text_for_speech(raw)
    assert "###" not in clean
    assert "**" not in clean
    assert "print('secret')" not in clean
    assert "OMNIS" in clean
    assert "Ready to launch." in clean


def test_signature_voice_zero_keys_consistent_across_modes_and_generates_wav(tmp_path: Path) -> None:
    eng = SignatureVoiceEngine(tmp_path / "voice_prefs.json")
    st = eng.get_status("siva")
    assert st["api_key_required"] is False
    assert st["consistent_across_modes"] is True
    assert set(st["supported_modes"]) == {"local", "online", "hybrid"}

    # Preferences persist cleanly and api_key_required stays False
    updated = eng.update_preferences("siva", {"auto_speak_responses": True, "speech_rate": -1, "api_key_required": True})
    assert updated["auto_speak_responses"] is True
    assert updated["speech_rate"] == -1
    assert updated["api_key_required"] is False

    # Synthesizes real RIFF WAVE bytes locally
    wav_bytes, engine_used = eng.synthesize_wav("OMNIS core voice verified.", user_id="siva")
    assert len(wav_bytes) > 44
    assert wav_bytes[:4] == b"RIFF"
    assert engine_used in {
        "windows_sapi_signature",
        "macos_say_signature",
        "piper_neural_local",
        "fallback_silence",
    }
