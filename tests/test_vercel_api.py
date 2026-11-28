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
