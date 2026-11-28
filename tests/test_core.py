"""
Unit tests for MyVoice Studio Core: Config, Storage, and Gemini Client
"""

import os
import tempfile
import pytest
from unittest.mock import MagicMock, patch
from core.config import AppConfig
from core.storage import ProjectStorage, get_db_connection
from core.gemini_client import GeminiService, QuotaCooldown, _parse_retry_delay, _is_429_error
from google.genai.errors import ClientError, ServerError


def test_app_config_defaults():
    defaults = AppConfig.get_defaults()
    assert "language" in defaults
    assert "teaching_style" in defaults
    assert "duration_minutes" in defaults
    assert "slide_count" in defaults
    assert defaults["duration_minutes"] > 0
    assert defaults["slide_count"] > 0


def test_app_config_api_key_cycle():
    orig_key = AppConfig.get_api_key()
    try:
        AppConfig.set_api_key("test_mock_key_12345")
        assert AppConfig.get_api_key() == "test_mock_key_12345"
    finally:
        AppConfig.set_api_key(orig_key)


def test_project_storage_lifecycle():
    # Create project
    p_name = "Test Robotics 101"
    p_topic = "Introduction to Autonomous Robots"
    settings = {"language": "English", "style": "Friendly Teacher", "slides": 4}

    project_id = ProjectStorage.create_project(p_name, p_topic, settings)
    assert project_id is not None
    assert len(project_id) > 0

    # Retrieve project
    p = ProjectStorage.get_project(project_id)
    assert p is not None
    assert p["name"] == p_name
    assert p["topic"] == p_topic
    assert p["settings"]["slides"] == 4

    # Update stage
    ProjectStorage.update_project_stage(project_id, "slides_ready")
    p_updated = ProjectStorage.get_project(project_id)
    assert p_updated["current_stage"] == "slides_ready"

    # Rename
    ProjectStorage.rename_project(project_id, "Renamed Robotics 101")
    p_renamed = ProjectStorage.get_project(project_id)
    assert p_renamed["name"] == "Renamed Robotics 101"

    # Slide management
    slides_data = [
        {
            "title": "Welcome to Robotics",
            "bullet_points": ["Sensors", "Actuators", "Controllers"],
            "explanation": "Robots perceive and act in the physical world.",
            "example": "A robotic vacuum navigating furniture.",
            "definition": "Robotics: The intersection of science, engineering and technology.",
        },
        {
            "title": "Sensor Integration",
            "bullet_points": ["LiDAR", "Ultrasonic", "Cameras"],
            "explanation": "Sensors provide real-time perception.",
            "example": "Self-driving cars using camera vision.",
            "definition": "Sensor: A device that detects environmental events.",
        },
    ]
    ProjectStorage.save_slides(project_id, slides_data)
    retrieved_slides = ProjectStorage.get_slides(project_id)
    assert len(retrieved_slides) == 2
    assert retrieved_slides[0]["title"] == "Welcome to Robotics"
    assert len(retrieved_slides[0]["bullet_points"]) == 3

    # Narration management
    narrations_data = [
        {"slide_number": 1, "script": "Hello everyone! Welcome to autonomous robotics."},
        {"slide_number": 2, "script": "Now, let's explore how robots perceive their surroundings using sensors."},
    ]
    ProjectStorage.save_narrations(project_id, narrations_data)
    retrieved_narr = ProjectStorage.get_narrations(project_id)
    assert len(retrieved_narr) == 2
    assert retrieved_narr[0]["current_script"] == "Hello everyone! Welcome to autonomous robotics."

    # Script version update
    ProjectStorage.update_single_narration(
        project_id, 1, "Welcome friends! Today we dive deep into robotics.", "Make it friendlier"
    )
    versions = ProjectStorage.get_script_versions(project_id, 1)
    assert len(versions) >= 2
    assert versions[0]["script_text"] == "Welcome friends! Today we dive deep into robotics."

    # Approve narrations
    ProjectStorage.approve_all_narrations(project_id)
    approved_narr = ProjectStorage.get_narrations(project_id)
    assert all(n["is_approved"] == 1 for n in approved_narr)

    # Clean up project
    deleted = ProjectStorage.delete_project(project_id)
    assert deleted is True
    assert ProjectStorage.get_project(project_id) is None


def test_voice_profile_storage():
    profile_id = ProjectStorage.create_voice_profile(
        name="Sample Teacher Voice",
        audio_path="temp/sample.wav",
        duration=15.4,
        sample_rate=24000,
        quality=92.5,
        notes="Clean classroom sample",
    )
    assert profile_id is not None

    p = ProjectStorage.get_voice_profile(profile_id)
    assert p["name"] == "Sample Teacher Voice"
    assert p["sample_rate"] == 24000
    assert p["quality_score"] == 92.5

    profiles = ProjectStorage.list_voice_profiles()
    assert any(x["id"] == profile_id for x in profiles)

    # Delete
    del_res = ProjectStorage.delete_voice_profile(profile_id)
    assert del_res is True
    assert ProjectStorage.get_voice_profile(profile_id) is None


def test_gemini_test_connection_empty_key():
    res = GeminiService.test_connection(api_key="")
    assert res["success"] is False
    assert "empty" in res["message"].lower()


@patch("core.gemini_client.genai.Client")
def test_gemini_test_connection_mock_success(mock_client_class):
    mock_instance = MagicMock()
    mock_client_class.return_value = mock_instance

    # Mock list models
    m1 = MagicMock()
    m1.name = "models/gemini-3.8-flash"
    m1.supported_actions = ["generateContent"]
    m2 = MagicMock()
    m2.name = "models/gemini-3.7-flash"
    m2.supported_actions = ["generateContent"]
    mock_instance.models.list.return_value = [m1, m2]

    # Mock generate response
    gen_resp = MagicMock()
    gen_resp.text = "OK"
    mock_instance.models.generate_content.return_value = gen_resp

    res = GeminiService.test_connection(api_key="mock_valid_key")
    assert res["success"] is True
    assert "Connected successfully" in res["message"]
    assert "gemini-3.8-flash" in res["models"]


def test_quota_cooldown_lifecycle():
    QuotaCooldown.reset()
    assert QuotaCooldown.is_active() == (False, 0, "")
    assert QuotaCooldown.get_friendly_message() == ""

    # Trigger cooldown for 45s
    QuotaCooldown.trigger(45.0, "RESOURCE_EXHAUSTED")
    active, remaining, reason = QuotaCooldown.is_active()
    assert active is True
    assert remaining > 0
    assert "RESOURCE_EXHAUSTED" in reason

    msg = QuotaCooldown.get_friendly_message()
    assert "429 RESOURCE_EXHAUSTED" in msg
    assert "Please wait" in msg

    # Reset
    QuotaCooldown.reset()
    assert QuotaCooldown.is_active()[0] is False


def test_parse_retry_delay():
    assert _parse_retry_delay("Please retry in 32s") == 32.0
    assert _parse_retry_delay("Please retry after 15 seconds") == 15.0
    assert _parse_retry_delay("reset in 45.5s") == 45.5
    assert _parse_retry_delay("Generic error without timing") == 30.0


def test_gemini_fallback_no_cascade_on_429():
    """Verify that a 429 error stops immediately and does NOT try other models."""
    QuotaCooldown.reset()
    mock_client = MagicMock()
    mock_call = MagicMock()
    # Raise 429 ClientError
    err = ClientError(429, {"error": {"message": "429 RESOURCE_EXHAUSTED: Quota exceeded for project. Please retry in 20s.", "status": "RESOURCE_EXHAUSTED"}})
    mock_call.side_effect = err

    with pytest.raises(RuntimeError) as exc_info:
        GeminiService._execute_with_fallback(mock_client, "gemini-3.8-flash", mock_call)

    # Must be friendly message
    assert "429 RESOURCE_EXHAUSTED" in str(exc_info.value)
    assert "before retrying" in str(exc_info.value)

    # STRICT GUARANTEE: Must have been called exactly ONCE (no cascade to 3.7, 3.6, 3.5)
    assert mock_call.call_count == 1

    # Cooldown must now be active
    assert QuotaCooldown.is_active()[0] is True
    QuotaCooldown.reset()


@patch("core.gemini_client.genai.Client")
def test_gemini_test_connection_preserves_configured_model(mock_client_class):
    """Verify that test_connection does not overwrite user's configured model."""
    QuotaCooldown.reset()
    orig = AppConfig.get_active_model()
    try:
        AppConfig.set_active_model("gemini-3.8-flash")
        mock_instance = MagicMock()
        mock_client_class.return_value = mock_instance

        m1 = MagicMock()
        m1.name = "models/gemini-3.7-flash"
        m1.supported_actions = ["generateContent"]
        mock_instance.models.list.return_value = [m1]

        gen_resp = MagicMock()
        gen_resp.text = "OK"
        mock_instance.models.generate_content.return_value = gen_resp

        res = GeminiService.test_connection(api_key="mock_key")
        assert res["success"] is True
        # AppConfig must still be gemini-3.8-flash!
        assert AppConfig.get_active_model() == "gemini-3.8-flash"
    finally:
        AppConfig.set_active_model(orig)


def test_app_config_model_persistence():
    orig = AppConfig.get_active_model()
    try:
        AppConfig.set_active_model("gemini-3.7-flash")
        assert AppConfig.get_active_model() == "gemini-3.7-flash"
        AppConfig.set_active_model("gemini-3.8-flash")
        assert AppConfig.get_active_model() == "gemini-3.8-flash"
    finally:
        AppConfig.set_active_model(orig)

