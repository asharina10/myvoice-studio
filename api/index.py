"""
MyVoice Studio - Vercel Serverless Function API Entrypoint
Provides high-performance, stateless REST endpoints for AI presentation generation,
slide narration, script editing, and voice model evaluations on Vercel Functions.
"""

import json
import os
import sys
from pathlib import Path
from urllib.parse import parse_qs

# Ensure core modules are discoverable on Vercel runtime
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.config import AppConfig
from core.gemini_client import GeminiService, QuotaCooldown
from core.voice_cloning import VoiceModelEvaluator


def json_response(start_response, status_code: int, data: dict):
    """Utility to emit clean JSON HTTP responses with CORS enabled."""
    body = json.dumps(data, indent=2).encode("utf-8")
    status_map = {
        200: "200 OK",
        400: "400 Bad Request",
        404: "404 Not Found",
        429: "429 Too Many Requests",
        500: "500 Internal Server Error",
    }
    status = status_map.get(status_code, f"{status_code} Status")
    headers = [
        ("Content-Type", "application/json; charset=utf-8"),
        ("Content-Length", str(len(body))),
        ("Access-Control-Allow-Origin", "*"),
        ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"),
        ("Access-Control-Allow-Headers", "Content-Type, Authorization"),
    ]
    start_response(status, headers)
    return [body]


def app(environ, start_response):
    """Standard WSGI entrypoint executed by @vercel/python."""
    method = environ.get("REQUEST_METHOD", "GET").upper()
    path = environ.get("PATH_INFO", "/").rstrip("/")

    # Handle CORS preflight
    if method == "OPTIONS":
        headers = [
            ("Access-Control-Allow-Origin", "*"),
            ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"),
            ("Access-Control-Allow-Headers", "Content-Type, Authorization"),
        ]
        start_response("200 OK", headers)
        return [b""]

    # Read body for POST requests
    body_data = {}
    if method == "POST":
        try:
            content_length = int(environ.get("CONTENT_LENGTH", 0))
            if content_length > 0:
                raw_body = environ["wsgi.input"].read(content_length).decode("utf-8")
                body_data = json.loads(raw_body)
        except Exception as e:
            return json_response(start_response, 400, {"success": False, "error": f"Invalid JSON payload: {str(e)}"})

    try:
        # Route: GET /api/health
        if path in ("/api/health", "/api"):
            active, remaining, reason = QuotaCooldown.is_active()
            return json_response(
                start_response,
                200,
                {
                    "status": "healthy",
                    "service": "MyVoice Studio Vercel API",
                    "active_model": AppConfig.get_active_model(),
                    "quota_cooldown_active": active,
                    "cooldown_remaining_sec": remaining,
                    "version": "1.0.0",
                },
            )

        # Route: GET /api/models
        if path == "/api/models":
            return json_response(
                start_response,
                200,
                {
                    "success": True,
                    "active_model": AppConfig.get_active_model(),
                    "supported_models": AppConfig.DEFAULT_FLASH_MODELS,
                },
            )

        # Route: GET /api/settings
        if path == "/api/settings":
            return json_response(
                start_response,
                200,
                {
                    "languages": AppConfig.SUPPORTED_LANGUAGES,
                    "teaching_styles": AppConfig.TEACHING_STYLES,
                    "difficulty_levels": AppConfig.DIFFICULTY_LEVELS,
                    "active_model": AppConfig.get_active_model(),
                },
            )

        # Route: GET /api/voice-models
        if path == "/api/voice-models":
            report = VoiceModelEvaluator.get_evaluation_report()
            return json_response(start_response, 200, {"success": True, "report": report})

        # Route: POST /api/generate-content
        if path == "/api/generate-content" and method == "POST":
            topic = body_data.get("topic", "").strip()
            if not topic:
                return json_response(start_response, 400, {"success": False, "error": "Topic is required."})

            res = GeminiService.generate_presentation_content(
                topic=topic,
                target_audience=body_data.get("target_audience", "General Students"),
                language=body_data.get("language", "English"),
                teaching_style=body_data.get("teaching_style", "Friendly Teacher"),
                num_slides=int(body_data.get("num_slides", 6)),
                target_duration_minutes=int(body_data.get("target_duration_minutes", 3)),
                key_points=body_data.get("key_points"),
                difficulty_level=body_data.get("difficulty_level", "Beginner"),
                model_name=body_data.get("model_name"),
            )
            return json_response(start_response, 200, {"success": True, "data": res})

        # Route: POST /api/generate-narration
        if path == "/api/generate-narration" and method == "POST":
            slide = body_data.get("slide", {})
            slide_number = int(body_data.get("slide_number", 1))
            total_slides = int(body_data.get("total_slides", 6))
            topic = body_data.get("topic", "")

            narration = GeminiService.generate_slide_narration(
                slide=slide,
                slide_number=slide_number,
                total_slides=total_slides,
                topic=topic,
                style=body_data.get("style", "Friendly Teacher"),
                language=body_data.get("language", "English"),
                target_seconds_per_slide=int(body_data.get("target_seconds", 30)),
                previous_narration=body_data.get("previous_narration"),
                model_name=body_data.get("model_name"),
            )
            return json_response(start_response, 200, {"success": True, "narration": narration})

        # Route: POST /api/edit-script
        if path == "/api/edit-script" and method == "POST":
            current_script = body_data.get("current_script", "")
            user_instruction = body_data.get("user_instruction", "").strip()
            slide_info = body_data.get("slide_info", {})

            if not user_instruction:
                return json_response(start_response, 400, {"success": False, "error": "Edit instruction is required."})

            revised = GeminiService.edit_script_conversational(
                current_script=current_script,
                user_instruction=user_instruction,
                slide_info=slide_info,
                style=body_data.get("style", "Friendly Teacher"),
                language=body_data.get("language", "English"),
                model_name=body_data.get("model_name"),
            )
            return json_response(start_response, 200, {"success": True, "revised_script": revised})

        # 404 Not Found
        return json_response(
            start_response,
            404,
            {
                "success": False,
                "error": f"Endpoint '{path}' not found.",
                "valid_endpoints": [
                    "GET /api/health",
                    "GET /api/models",
                    "GET /api/settings",
                    "GET /api/voice-models",
                    "POST /api/generate-content",
                    "POST /api/generate-narration",
                    "POST /api/edit-script",
                ],
            },
        )

    except RuntimeError as e:
        status_code = 429 if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e) else 500
        return json_response(start_response, status_code, {"success": False, "error": str(e)})

    except Exception as e:
        return json_response(start_response, 500, {"success": False, "error": f"Internal server error: {str(e)}"})
