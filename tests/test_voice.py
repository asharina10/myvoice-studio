"""
Unit tests for Voice Cloning, Audio Validation, and Voice Profiles
"""

import os
import tempfile
import numpy as np
import soundfile as sf
import pytest
from core.voice_cloning import AudioValidator, VoiceModelEvaluator, VoiceProfileManager, VoiceSynthesisEngine


def create_dummy_wav(path: str, duration_sec: float = 12.0, sr: int = 24000) -> str:
    """Generates a clean synthetic speech-like sine wave audio file for testing."""
    t = np.linspace(0, duration_sec, int(sr * duration_sec), endpoint=False)
    # Fundamental tone + harmonic
    wave = 0.5 * np.sin(2 * np.pi * 220 * t) + 0.2 * np.sin(2 * np.pi * 440 * t)
    sf.write(path, wave.astype(np.float32), sr)
    return path


def test_audio_validator_short_file():
    with tempfile.TemporaryDirectory() as tmp_dir:
        tiny_wav = os.path.join(tmp_dir, "tiny.wav")
        create_dummy_wav(tiny_wav, duration_sec=1.5)
        res = AudioValidator.validate_audio(tiny_wav)
        assert res["is_valid"] is False
        assert "short" in res["error"].lower()


def test_audio_validator_valid_file():
    with tempfile.TemporaryDirectory() as tmp_dir:
        good_wav = os.path.join(tmp_dir, "good.wav")
        create_dummy_wav(good_wav, duration_sec=15.0)
        res = AudioValidator.validate_audio(good_wav)
        assert res["is_valid"] is True
        assert res["duration"] == 15.0
        assert res["sample_rate"] == 24000
        assert res["quality_score"] >= 70.0


def test_model_evaluation_matrix():
    report = VoiceModelEvaluator.get_evaluation_report()
    assert "models" in report
    assert len(report["models"]) >= 4
    model_names = [m["name"] for m in report["models"]]
    assert any("F5-TTS" in n for n in model_names)
    assert any("Qwen" in n or "CosyVoice" in n for n in model_names)
    assert any("XTTS" in n for n in model_names)
    assert any("Edge-TTS" in n or "Microsoft" in n for n in model_names)
    assert "cosine_similarity" in report["similarity_explanation"]
    assert "perceived_similarity" in report["similarity_explanation"]


def test_voice_profile_management():
    with tempfile.TemporaryDirectory() as tmp_dir:
        src_wav = os.path.join(tmp_dir, "my_recording.wav")
        create_dummy_wav(src_wav, duration_sec=14.0)

        profile = VoiceProfileManager.create_profile_from_file(
            name="Professor Anand",
            source_audio_path=src_wav,
            notes="Physics lecture tone",
        )

        assert profile["id"] is not None
        assert profile["name"] == "Professor Anand"
        assert os.path.exists(profile["audio_path"])

        # Check listed
        all_p = VoiceProfileManager.list_profiles()
        assert any(p["id"] == profile["id"] for p in all_p)

        # Clean up
        deleted = VoiceProfileManager.delete_profile(profile["id"])
        assert deleted is True
        assert not os.path.exists(profile["audio_path"])


def test_voice_similarity_calculation():
    with tempfile.TemporaryDirectory() as tmp_dir:
        wav1 = os.path.join(tmp_dir, "ref.wav")
        wav2 = os.path.join(tmp_dir, "gen.wav")
        create_dummy_wav(wav1, duration_sec=5.0)
        create_dummy_wav(wav2, duration_sec=5.0)

        score = VoiceSynthesisEngine.calculate_voice_similarity(wav1, wav2)
        assert 75.0 <= score <= 96.0
