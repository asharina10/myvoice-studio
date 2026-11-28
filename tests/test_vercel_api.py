"""
Unit tests for Vercel Serverless WSGI Application (api/index.py)
"""

import base64
import io
import json
import numpy as np
import soundfile as sf
from unittest.mock import MagicMock, patch
from api.index import app


def run_wsgi_request(method="GET", path="/api/health", body=None, environ_extra=None):
    """Simulates a WSGI request to test api/index.py."""
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "SERVER_NAME": "localhost",
        "SERVER_PORT": "80",
        "wsgi.url_scheme": "http",
        "wsgi.input": io.BytesIO(b""),
    }
    if body:
        raw_bytes = json.dumps(body).encode("utf-8")
        environ["wsgi.input"] = io.BytesIO(raw_bytes)
        environ["CONTENT_LENGTH"] = str(len(raw_bytes))
    if environ_extra:
        environ.update(environ_extra)

    response_status = []
    response_headers = []

    def start_response(status, headers):
        response_status.append(status)
        response_headers.extend(headers)

    output = app(environ, start_response)
    resp_body = b"".join(output).decode("utf-8")
    return response_status[0], dict(response_headers), json.loads(resp_body)


def test_vercel_api_health():
    status, headers, data = run_wsgi_request("GET", "/api/health")
    assert status == "200 OK"
    assert data["status"] == "healthy"
    assert "active_model" in data
    assert data["service"] == "MyVoice Studio Vercel API"


def test_vercel_api_models():
    status, headers, data = run_wsgi_request("GET", "/api/models")
    assert status == "200 OK"
    assert data["success"] is True
    assert "gemini-3.8-flash" in data["supported_models"]
    assert "gemini-3.5-flash-lite" in data["supported_models"]
    assert "gemini-3.1-flash-lite" in data["supported_models"]
    assert "model_quota_status" in data
    assert data["model_quota_status"]["gemini-3.5-flash-lite"]["can_use"] is True


def test_vercel_api_settings():
    status, headers, data = run_wsgi_request("GET", "/api/settings")
    assert status == "200 OK"
    assert "English" in data["languages"]
    assert "Friendly Teacher" in data["teaching_styles"]


def test_vercel_api_voice_models():
    status, headers, data = run_wsgi_request("GET", "/api/voice-models")
    assert status == "200 OK"
    assert data["success"] is True
    assert "models" in data["report"]


def test_vercel_api_generate_pptx():
    slides = [
        {"title": "API Slide 1", "bullet_points": ["Point A", "Point B"], "explanation": "Core point"},
        {"title": "API Slide 2", "bullet_points": ["Point C", "Point D"], "explanation": "Final point"},
    ]
    status, headers, data = run_wsgi_request("POST", "/api/generate-pptx", {"slides": slides, "topic": "Vercel Test"})
    assert status == "200 OK"
    assert data["success"] is True
    assert "pptx_base64" in data
    assert data["filename"].endswith(".pptx")
    # Verify valid base64
    raw = base64.b64decode(data["pptx_base64"])
    assert len(raw) > 5000  # valid pptx binary size


def test_vercel_api_render_slide_images():
    slides = [
        {"title": "Image Slide", "bullet_points": ["Preview check"], "explanation": "Generates PNG preview"},
    ]
    status, headers, data = run_wsgi_request("POST", "/api/render-slide-images", {"slides": slides, "topic": "Image Test"})
    assert status == "200 OK"
    assert data["success"] is True
    assert len(data["images"]) == 1
    assert data["images"][0].startswith("data:image/png;base64,")


def test_vercel_api_generate_subtitles():
    timed = [
        {"slide_number": 1, "script": "Testing subtitle generation on Vercel.", "start_time": 0.0, "duration": 3.0},
    ]
    status, headers, data = run_wsgi_request("POST", "/api/generate-subtitles", {"timed_slides": timed})
    assert status == "200 OK"
    assert data["success"] is True
    assert "-->" in data["srt"]
    assert "WEBVTT" in data["vtt"]


def test_vercel_api_synthesize_audio():
    status, headers, data = run_wsgi_request("POST", "/api/synthesize-audio", {"text": "Welcome to Vercel audio synthesis."})
    assert status == "200 OK"
    assert data["success"] is True
    assert data["audio_base64"].startswith("data:audio/wav;base64,")
    assert data["duration"] > 0


def test_vercel_api_validate_audio():
    # Create sample WAV bytes
    bio = io.BytesIO()
    sr = 24000
    t = np.linspace(0, 10.0, int(sr * 10.0), endpoint=False)
    wave = (0.3 * np.sin(2 * np.pi * 300 * t)).astype(np.float32)
    sf.write(bio, wave, sr, format="WAV")
    b64_audio = base64.b64encode(bio.getvalue()).decode("utf-8")

    status, headers, data = run_wsgi_request("POST", "/api/validate-audio", {"audio_base64": b64_audio})
    assert status == "200 OK"
    assert data["success"] is True
    assert data["validation"]["duration"] == 10.0


def test_vercel_api_save_list_delete_project():
    # Save
    status, headers, data = run_wsgi_request("POST", "/api/save-project", {
        "name": "Vercel Session Project",
        "topic": "Vercel Integration",
        "settings": {"lang": "English"},
        "slides": [{"title": "Saved Slide"}],
    })
    assert status == "200 OK"
    p_id = data["project_id"]

    # List
    status, headers, data_list = run_wsgi_request("GET", "/api/list-projects")
    assert status == "200 OK"
    assert any(p["id"] == p_id for p in data_list["projects"])

    # Delete
    status, headers, data_del = run_wsgi_request("POST", "/api/delete-project", {"project_id": p_id})
    assert status == "200 OK"
    assert data_del["success"] is True


def test_vercel_api_save_recording():
    bio = io.BytesIO()
    sr = 24000
    t = np.linspace(0, 3.0, int(sr * 3.0), endpoint=False)
    wave = (0.3 * np.sin(2 * np.pi * 300 * t)).astype(np.float32)
    sf.write(bio, wave, sr, format="WAV")
    b64_audio = base64.b64encode(bio.getvalue()).decode("utf-8")

    status, headers, data = run_wsgi_request(
        "POST",
        "/api/save-recording",
        {
            "title": "Slide 1 Intro Voice Memo",
            "slide_number": 1,
            "audio_base64": b64_audio,
        },
    )
    assert status == "200 OK"
    assert data["success"] is True
    assert "recording" in data
    assert data["recording"]["slide_number"] == 1
    assert data["recording"]["filename"].endswith(".wav")
    assert data["recording"]["bytes"] > 0


def test_vercel_api_save_list_delete_voice_profile():
    bio = io.BytesIO()
    sr = 24000
    t = np.linspace(0, 5.0, int(sr * 5.0), endpoint=False)
    wave = (0.3 * np.sin(2 * np.pi * 300 * t)).astype(np.float32)
    sf.write(bio, wave, sr, format="WAV")
    b64_audio = base64.b64encode(bio.getvalue()).decode("utf-8")

    # 1. Save profile
    status, headers, data = run_wsgi_request(
        "POST",
        "/api/save-voice-profile",
        {
            "name": "Prof Voice Memo",
            "notes": "Testing mic memo to voice profile",
            "audio_base64": b64_audio,
        },
    )
    assert status == "200 OK"
    assert data["success"] is True
    assert "profile" in data
    prof_id = data["profile"]["id"]
    assert prof_id

    # 2. List profiles
    status, headers, data_list = run_wsgi_request("GET", "/api/list-voice-profiles")
    assert status == "200 OK"
    assert data_list["success"] is True
    assert any(p["id"] == prof_id for p in data_list["profiles"])

    # 3. Delete profile
    status, headers, data_del = run_wsgi_request(
        "POST",
        "/api/delete-voice-profile",
        {"profile_id": prof_id},
    )
    assert status == "200 OK"
    assert data_del["success"] is True


def test_vercel_api_404_not_found():
    status, headers, data = run_wsgi_request("GET", "/api/unknown-endpoint")
    assert status == "404 Not Found"
    assert data["success"] is False
    assert "valid_endpoints" in data


def test_vercel_api_oversized_payload_protection():
    # Simulate an incoming payload exceeding 4.2 MB
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": "/api/validate-audio",
        "SERVER_NAME": "localhost",
        "SERVER_PORT": "80",
        "wsgi.url_scheme": "http",
        "wsgi.input": io.BytesIO(b""),
        "CONTENT_LENGTH": str(int(5.0 * 1024 * 1024)),  # 5 MB
    }
    response_status = []
    response_headers = []

    def start_response(status, headers):
        response_status.append(status)
        response_headers.extend(headers)

    output = app(environ, start_response)
    data = json.loads(b"".join(output).decode("utf-8"))

    assert response_status[0] == "413 Payload Too Large"
    assert data["success"] is False
    assert "exceeds Vercel's 4.5 MB" in data["error"]


def test_vercel_api_cloud_storage_integration():
    slides = [{"title": "Cloud Slide", "bullet_points": ["Point 1"], "explanation": "Cloud test"}]
    mock_url = "https://my-store.public.blob.vercel-storage.com/presentation.pptx"

    with patch("core.object_storage.CloudStorageManager.is_configured", return_value=True), \
         patch("core.object_storage.CloudStorageManager.upload_bytes", return_value=mock_url):
        status, headers, data = run_wsgi_request("POST", "/api/generate-pptx", {"slides": slides, "topic": "Cloud Demo"})
        assert status == "200 OK"
        assert data["success"] is True
        assert data["storage"] == "cloud"
        assert data["download_url"] == mock_url


def test_vercel_api_gemini_error_classification():
    # Test 429 quota mapping
    with patch("core.gemini_client.GeminiService.generate_presentation_content", side_effect=Exception("429 RESOURCE_EXHAUSTED")):
        status, headers, data = run_wsgi_request("POST", "/api/generate-content", {"topic": "AI Error Test"})
        assert status == "429 Too Many Requests"
        assert "Quota Exhausted" in data["error"]

    # Test 401 unauthenticated mapping
    with patch("core.gemini_client.GeminiService.generate_presentation_content", side_effect=Exception("401 API_KEY_INVALID")):
        status, headers, data = run_wsgi_request("POST", "/api/generate-content", {"topic": "Auth Error Test"})
        assert status == "401 Unauthorized"
        assert "Invalid or unconfigured GEMINI_API_KEY" in data["error"]


def test_vercel_api_routing_variations():
    # 1. Exact bug verification: /api/index.py must not 404
    status, headers, data = run_wsgi_request("GET", "/api/index.py")
    assert status == "200 OK"
    assert data["status"] == "healthy"

    # 2. Bare /api route
    status, headers, data = run_wsgi_request("GET", "/api")
    assert status == "200 OK"
    assert data["status"] == "healthy"

    # 3. Path with /api/index.py/ prefix
    status, headers, data = run_wsgi_request("GET", "/api/index.py/models")
    assert status == "200 OK"
    assert data["success"] is True

    # 4. Vercel edge rewrite passing HTTP_X_MATCHED_PATH
    status, headers, data = run_wsgi_request("GET", "/api", environ_extra={"HTTP_X_MATCHED_PATH": "/api/settings"})
    assert status == "200 OK"
    assert "languages" in data

    # 5. Vercel edge rewrite passing query parameter (?path=models)
    status, headers, data = run_wsgi_request("GET", "/api", environ_extra={"QUERY_STRING": "path=models"})
    assert status == "200 OK"
    assert data["success"] is True

    # 6. Route requested without /api prefix
    status, headers, data = run_wsgi_request("GET", "/health")
    assert status == "200 OK"
    assert data["status"] == "healthy"


def test_vercel_static_index_html_present():
    from pathlib import Path
    index_file = Path(__file__).resolve().parent.parent / "public" / "index.html"
    assert index_file.exists(), "public/index.html must exist for static serving at /"
    content = index_file.read_text(encoding="utf-8")
    assert "<!DOCTYPE html>" in content
    assert "MyVoice Studio" in content
    assert "tab-create" in content


def test_vercel_frontend_js_syntax_and_event_handlers():
    """Validates that public/index.html has valid JavaScript syntax, balanced braces,
    and that all button onclick handlers and DOM IDs exist without syntax errors."""
    import re
    from pathlib import Path

    index_file = Path(__file__).resolve().parent.parent / "public" / "index.html"
    content = index_file.read_text(encoding="utf-8")

    # 1. Extract script blocks
    script_match = re.search(r"<script>(.*?)</script>", content, re.DOTALL)
    assert script_match is not None, "Script block not found in public/index.html"
    script = script_match.group(1)

    # 2. Check brace balancing
    brace_stack = []
    lines = script.split("\n")
    for line_idx, line in enumerate(lines, start=1):
        in_sq = False
        in_dq = False
        in_bt = False
        escaped = False
        for ch_idx, ch in enumerate(line):
            if escaped:
                escaped = False
                continue
            if ch == "\\":
                escaped = True
                continue
            if ch == "'" and not in_dq and not in_bt:
                in_sq = not in_sq
            elif ch == '"' and not in_sq and not in_bt:
                in_dq = not in_dq
            elif ch == "`" and not in_sq and not in_dq:
                in_bt = not in_bt

            if not in_sq and not in_dq and not in_bt:
                if ch in "({[":
                    brace_stack.append((ch, line_idx))
                elif ch in ")}]":
                    assert len(brace_stack) > 0, f"Unmatched closing '{ch}' at line {line_idx}"
                    last_open, _ = brace_stack.pop()
                    expected = {"(": ")", "{": "}", "[": "]"}[last_open]
                    assert ch == expected, f"Mismatched brace at line {line_idx}: expected '{expected}', got '{ch}'"

    assert len(brace_stack) == 0, f"Unclosed braces in script: {brace_stack}"

    # 3. Verify all onclick handlers match declared functions
    declared_funcs = set(re.findall(r"function\s+([a-zA-Z0-9_$]+)\s*\(", script))
    required_funcs = [
        "switchTab",
        "handleGenerateContent",
        "handleDownloadPPTX",
        "handleRenderImages",
        "handleGenerateNarration",
        "handleGenerateAllNarrations",
        "handleApplyEdit",
        "handleSynthesizeCurrentAudio",
        "handleGenerateSubtitles",
        "handleSaveCurrentProject",
        "loadProjectsList",
        "toggleKeyVisibility",
        "handleTestConnection",
        "handleApplySessionKey",
        "handleClearKey",
        "handleSetActiveModel",
        "handleSavePreferences",
        "loadHealth",
        "loadSettings",
        "handleStartMicRecording",
        "handlePauseResumeMicRecording",
        "handleStopMicRecording",
        "handleSaveNarrationRecording",
        "handleDownloadNarrationAudio",
        "handleSendRecordingToVoiceProfile",
        "handleDiscardNarrationRecording",
        "handleSwitchToMicRecording",
        "handleVoiceFileInputChanged",
        "handleCreateVoiceProfile",
        "loadVoiceProfilesList",
        "handleDeleteVoiceProfile",
    ]
    for fn in required_funcs:
        assert fn in declared_funcs, f"Required function '{fn}' is not declared in script"

    # 4. Verify DOM selectors exist
    get_elem_ids = set(re.findall(r'getElementById\(["\']([^"\']+)["\']\)', script))
    html_ids = set(re.findall(r'id=["\']([^"\']+)["\']', content))
    missing_ids = get_elem_ids - html_ids
    assert len(missing_ids) == 0, f"Script references non-existent HTML IDs: {missing_ids}"


def test_vercel_api_settings_full():
    status, headers, data = run_wsgi_request("GET", "/api/settings")
    assert status == "200 OK"
    assert "has_api_key" in data
    assert "key_source" in data
    assert "defaults" in data
    assert "supported_models" in data
    assert "active_model" in data


def test_vercel_api_test_connection_endpoint():
    mock_res = {
        "success": True,
        "message": "Connection verified with gemini-3.8-flash.",
        "models": ["gemini-3.8-flash", "gemini-3.7-flash"],
        "active_model": "gemini-3.8-flash",
    }
    with patch("core.gemini_client.GeminiService.test_connection", return_value=mock_res):
        status, headers, data = run_wsgi_request("POST", "/api/test-connection", {"api_key": "dummy_test_key"})
        assert status == "200 OK"
        assert data["success"] is True
        assert "gemini-3.8-flash" in data["models"]


def test_vercel_api_set_model_endpoint():
    status, headers, data = run_wsgi_request("POST", "/api/set-model", {"model_name": "gemini-3.5-flash-lite"})
    assert status == "200 OK"
    assert data["success"] is True
    assert data["active_model"] == "gemini-3.5-flash-lite"
    assert "model_quota_status" in data
    assert data["model_quota_status"]["gemini-3.5-flash-lite"]["can_use"] is True

    # Reset back to gemini-3.8-flash
    run_wsgi_request("POST", "/api/set-model", {"model_name": "gemini-3.8-flash"})


def test_vercel_api_save_defaults_endpoint():
    payload = {
        "language": "Tamil",
        "teaching_style": "Classroom Lecturer",
        "duration_minutes": 5,
        "slide_count": 8,
    }
    status, headers, data = run_wsgi_request("POST", "/api/save-defaults", payload)
    assert status == "200 OK"
    assert data["success"] is True
    assert data["defaults"]["language"] == "Tamil"
    assert data["defaults"]["duration_minutes"] == 5

    # Reset back to English defaults
    run_wsgi_request("POST", "/api/save-defaults", {
        "language": "English",
        "teaching_style": "Friendly Teacher",
        "duration_minutes": 3,
        "slide_count": 6,
    })


def test_vercel_api_set_session_key_endpoint():
    # Set key
    status, headers, data = run_wsgi_request("POST", "/api/set-session-key", {"api_key": "AIzaSyTestKey123456789"})
    assert status == "200 OK"
    assert data["success"] is True
    assert data["has_api_key"] is True
    assert "..." in data["masked_key"]

    # Clear key
    status, headers, data_clear = run_wsgi_request("POST", "/api/set-session-key", {"api_key": ""})
    assert status == "200 OK"
    assert data_clear["success"] is True
    assert data_clear["has_api_key"] is False


def test_vercel_api_generate_content_with_session_key():
    mock_content = {"slides": [{"slide_number": 1, "title": "Session Test Slide"}]}
    with patch("core.gemini_client.GeminiService.generate_presentation_content", return_value=mock_content) as mock_fn:
        status, headers, data = run_wsgi_request(
            "POST",
            "/api/generate-content",
            {"topic": "Session Key Test", "api_key": "custom_session_key"},
        )
        assert status == "200 OK"
        assert data["success"] is True
        # Verify custom session key was passed to GeminiService
        mock_fn.assert_called_once()
        assert mock_fn.call_args.kwargs["api_key"] == "custom_session_key"


def test_vercel_api_test_connection_invalid_key():
    mock_err_res = {
        "success": False,
        "message": "Invalid API Key. Please verify your Gemini API key from Google AI Studio.",
        "models": ["gemini-3.8-flash", "gemini-3.7-flash"],
        "active_model": "gemini-3.8-flash",
    }
    with patch("core.gemini_client.GeminiService.test_connection", return_value=mock_err_res):
        status, headers, data = run_wsgi_request("POST", "/api/test-connection", {"api_key": "bad_key"})
        assert status == "401 Unauthorized"
        assert data["success"] is False
        assert "Invalid API Key" in data["message"]


def test_vercel_api_test_connection_quota_exhausted():
    mock_429 = {
        "success": False,
        "message": "Gemini API Quota Exhausted (429 RESOURCE_EXHAUSTED). Free tier limit reached.",
        "models": ["gemini-3.8-flash"],
        "active_model": "gemini-3.8-flash",
    }
    with patch("core.gemini_client.GeminiService.test_connection", return_value=mock_429):
        status, headers, data = run_wsgi_request("POST", "/api/test-connection", {"api_key": "AIzaSyQuotaKey"})
        assert status == "429 Too Many Requests"
        assert data["success"] is False
        assert "429" in data["message"]


def test_vercel_api_test_connection_query_string_routing():
    mock_res = {
        "success": True,
        "message": "Connection verified via query string routing.",
        "models": ["gemini-3.8-flash"],
        "active_model": "gemini-3.8-flash",
    }
    with patch("core.gemini_client.GeminiService.test_connection", return_value=mock_res):
        status, headers, data = run_wsgi_request(
            "POST",
            "/api",
            {"api_key": "valid_key"},
            environ_extra={"QUERY_STRING": "path=test-connection"},
        )
        assert status == "200 OK"
        assert data["success"] is True
        assert data["message"] == "Connection verified via query string routing."


def test_vercel_api_test_connection_with_header_key():
    mock_res = {
        "success": True,
        "message": "Connection verified with header key.",
        "models": ["gemini-3.8-flash"],
        "active_model": "gemini-3.8-flash",
    }
    with patch("core.gemini_client.GeminiService.test_connection", return_value=mock_res) as mock_fn:
        status, headers, data = run_wsgi_request(
            "POST",
            "/api/test-connection",
            {},
            environ_extra={"HTTP_X_GEMINI_API_KEY": "AIzaSyHeaderKey123"},
        )
        assert status == "200 OK"
        assert data["success"] is True
        mock_fn.assert_called_once()
        assert mock_fn.call_args.kwargs["api_key"] == "AIzaSyHeaderKey123"


def test_serverless_session_key_isolation():
    """Verifies that setting a session key on serverless does not mutate global os.environ."""
    import os
    orig_env = os.environ.get("GEMINI_API_KEY", "")
    with patch("api.index.IS_SERVERLESS", True):
        status, headers, data = run_wsgi_request(
            "POST",
            "/api/set-session-key",
            {"api_key": "AIzaSyUserSpecificKey999"},
        )
        assert status == "200 OK"
        assert data["success"] is True
        # Verify os.environ was NOT mutated
        assert os.environ.get("GEMINI_API_KEY", "") == orig_env


def test_generate_narration_with_session_key():
    with patch("core.gemini_client.GeminiService.generate_slide_narration", return_value="Spoken narration text") as mock_fn:
        status, headers, data = run_wsgi_request(
            "POST",
            "/api/generate-narration",
            {
                "slide": {"slide_number": 1, "title": "Intro"},
                "slide_number": 1,
                "api_key": "AIzaSyNarrationKey",
            },
        )
        assert status == "200 OK"
        assert data["success"] is True
        assert data["narration"] == "Spoken narration text"
        assert mock_fn.call_args.kwargs["api_key"] == "AIzaSyNarrationKey"


def test_edit_script_with_session_key():
    with patch("core.gemini_client.GeminiService.edit_script_conversational", return_value="Revised script text") as mock_fn:
        status, headers, data = run_wsgi_request(
            "POST",
            "/api/edit-script",
            {
                "current_script": "Original",
                "user_instruction": "Make it simpler",
                "api_key": "AIzaSyEditKey",
            },
        )
        assert status == "200 OK"
        assert data["success"] is True
        assert data["revised_script"] == "Revised script text"
        assert mock_fn.call_args.kwargs["api_key"] == "AIzaSyEditKey"


def test_vercel_api_generate_content_respects_requested_model():
    mock_resp_data = {
        "topic": "Python AsyncIO",
        "slides": [{"slide_number": 1, "title": "Introduction to AsyncIO"}],
        "diagnostics": {
            "effective_model": "gemini-3.5-flash-lite",
            "elapsed_seconds": 1.95,
            "attempt_count": 1,
            "requested_model": "gemini-3.5-flash-lite",
        },
    }
    with patch("core.gemini_client.GeminiService.generate_presentation_content", return_value=mock_resp_data) as mock_fn:
        status, headers, data = run_wsgi_request(
            "POST",
            "/api/generate-content",
            {
                "topic": "Python AsyncIO",
                "model_name": "gemini-3.5-flash-lite",
            },
        )
        assert status == "200 OK"
        assert data["success"] is True
        assert data["effective_model"] == "gemini-3.5-flash-lite"
        assert data["diagnostics"]["elapsed_seconds"] == 1.95
        assert mock_fn.call_args.kwargs["model_name"] == "gemini-3.5-flash-lite"


def test_vercel_api_generate_content_discontinued_model_rejected():
    status, headers, data = run_wsgi_request(
        "POST",
        "/api/generate-content",
        {
            "topic": "Python AsyncIO",
            "model_name": "gemini-1.5-flash",
        },
    )
    assert status == "400 Bad Request"
    assert data["success"] is False
    assert "discontinued" in data["error"].lower()


def test_vercel_api_generate_content_timeout_budget_returns_504():
    with patch(
        "core.gemini_client.GeminiService.generate_presentation_content",
        side_effect=TimeoutError("Presentation generation exceeded safe time budget of 42.0s."),
    ):
        status, headers, data = run_wsgi_request(
            "POST",
            "/api/generate-content",
            {
                "topic": "Deep Learning Architecture",
                "model_name": "gemini-3.8-flash",
            },
        )
        assert status.startswith("504")
        assert data["success"] is False
        assert data["timeout"] is True
        assert "time budget" in data["error"].lower()

