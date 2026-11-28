"""
Unit tests for Vercel Serverless WSGI Application (api/index.py)
"""

import io
import json
from api.index import app


def run_wsgi_request(method="GET", path="/api/health", body=None):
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


def test_vercel_api_404_not_found():
    status, headers, data = run_wsgi_request("GET", "/api/unknown-endpoint")
    assert status == "404 Not Found"
    assert data["success"] is False
    assert "valid_endpoints" in data
