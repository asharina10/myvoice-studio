"""
Unit tests for input validation, edge cases, and JSON sanitization
"""

import os
import tempfile
from unittest.mock import MagicMock, patch
import pytest
from core.gemini_client import GeminiService, QuotaCooldown
from core.voice_cloning import AudioValidator, VoiceSynthesisEngine
from core.storage import ProjectStorage, PROJECTS_DIR


def test_empty_topic_validation():
    QuotaCooldown.reset()
    with pytest.raises(ValueError) as exc:
        GeminiService.generate_presentation_content(topic="")
    assert "cannot be empty" in str(exc.value).lower()

    with pytest.raises(ValueError) as exc2:
        GeminiService.generate_presentation_content(topic="   ")
    assert "cannot be empty" in str(exc2.value).lower()


@patch("core.gemini_client.AppConfig.get_api_key", return_value="mock_key")
@patch("core.gemini_client.genai.Client")
def test_markdown_and_prose_wrapped_json_parsing(mock_client_cls, mock_get_key):
    QuotaCooldown.reset()
    mock_inst = MagicMock()
    mock_client_cls.return_value = mock_inst

    mock_resp = MagicMock()
    mock_resp.text = """Here is the structured presentation content you requested:
    ```json
    {
      "topic": "Edge Case Topic",
      "slides": [
        {
          "slide_number": 1,
          "title": "Edge Case Testing",
          "bullet_points": ["Validating JSON", "Regex fallback"],
          "explanation": "Ensures models returning markdown codeblocks are parsed cleanly."
        }
      ]
    }
    ```
    Hope this helps with your educational video!"""

    mock_inst.models.generate_content.return_value = mock_resp

    data = GeminiService.generate_presentation_content(topic="Edge Case Topic", num_slides=1)
    assert "slides" in data
    assert len(data["slides"]) == 1
    assert data["slides"][0]["title"] == "Edge Case Testing"


@patch("core.gemini_client.AppConfig.get_api_key", return_value="mock_key")
@patch("core.gemini_client.genai.Client")
def test_missing_slides_key_raises_error(mock_client_cls, mock_get_key):
    QuotaCooldown.reset()
    mock_inst = MagicMock()
    mock_client_cls.return_value = mock_inst

    mock_resp = MagicMock()
    mock_resp.text = '{"topic": "No Slides Object", "content": "Just a text response"}'
    mock_inst.models.generate_content.return_value = mock_resp

    with pytest.raises(RuntimeError) as exc:
        GeminiService.generate_presentation_content(topic="No Slides Object")
    assert "slides" in str(exc.value).lower()


def test_audio_validator_nonexistent_and_empty():
    res = AudioValidator.validate_audio("non_existent_audio_file.wav")
    assert res["is_valid"] is False
    assert "not exist" in res["error"].lower()

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        temp_path = f.name

    try:
        res_empty = AudioValidator.validate_audio(temp_path)
        assert res_empty["is_valid"] is False
        assert "0 bytes" in res_empty["error"].lower()
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


def test_voice_synthesis_offline_fallback():
    with tempfile.TemporaryDirectory() as tmp_dir:
        out_wav = os.path.join(tmp_dir, "offline_test.wav")
        # With patch edge_tts to fail, synthesize_speech must gracefully generate synthetic audio
        with patch("core.voice_cloning.edge_tts.Communicate.save", side_effect=RuntimeError("Network offline")):
            res = VoiceSynthesisEngine.synthesize_speech("Hello test offline fallback.", out_wav)
            assert os.path.exists(out_wav)
            assert res["duration"] > 0


def test_project_delete_cleans_up_directory():
    p_id = ProjectStorage.create_project("Temp Clean Project", "Testing delete", {})
    p_dir = ProjectStorage.get_project_dir(p_id)
    assert p_dir.exists()

    # Create dummy file inside project dir
    dummy_file = p_dir / "pptx" / "dummy.pptx"
    dummy_file.write_text("dummy content")

    # Delete project
    deleted = ProjectStorage.delete_project(p_id)
    assert deleted is True
    # Disk directory must be removed
    assert not p_dir.exists()
