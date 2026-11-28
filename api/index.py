"""
MyVoice Studio - Vercel Serverless Function API Entrypoint
Provides high-performance, stateless REST endpoints for AI presentation generation,
PowerPoint (.pptx) download, slide image previews, slide narration, conversational script editing,
neural audio synthesis, synchronized subtitles (SRT/VTT), voice validation, and project management.
Includes 4.5 MB payload guards, cloud object storage integration (Vercel Blob), and granular error handling.
"""

import base64
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path
from urllib.parse import parse_qs

# Ensure core modules are discoverable on Vercel runtime
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.config import AppConfig, PROJECTS_DIR, IS_SERVERLESS, DATA_DIR
from core.gemini_client import GeminiService, QuotaCooldown, ModelQuotaManager, DEPRECATED_MODELS
from core.object_storage import CloudStorageManager
from core.ppt_generator import PowerPointGenerator
from core.video_generator import SubtitleGenerator
from core.voice_cloning import AudioValidator, VoiceModelEvaluator, VoiceSynthesisEngine, VoiceProfileManager
from core.storage import ProjectStorage

# 4.2 MB safe ceiling (under Vercel's 4.5 MB = 4,718,592 byte hard boundary)
MAX_PAYLOAD_BYTES = int(4.2 * 1024 * 1024)


def json_response(start_response, status_code: int, data: dict):
    """
    Emits clean JSON HTTP responses with CORS enabled.
    Guards against exceeding Vercel's 4.5 MB serverless response boundary.
    """
    body = json.dumps(data, indent=2).encode("utf-8")

    # Intercept payloads approaching Vercel's hard limit and emit a graceful 413 error
    if len(body) > MAX_PAYLOAD_BYTES:
        error_payload = {
            "success": False,
            "error": (
                f"Response payload ({len(body) / (1024 * 1024):.1f} MB) exceeds Vercel's 4.5 MB limit. "
                "Please reduce slide count, compress media, or configure Vercel Blob cloud storage."
            ),
        }
        body = json.dumps(error_payload, indent=2).encode("utf-8")
        status_code = 413

    status_map = {
        200: "200 OK",
        400: "400 Bad Request",
        401: "401 Unauthorized",
        403: "403 Forbidden",
        404: "404 Not Found",
        413: "413 Payload Too Large",
        429: "429 Too Many Requests",
        500: "500 Internal Server Error",
        503: "503 Service Unavailable",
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


def resolve_api_path(environ: dict) -> str:
    """
    Robustly resolves the API route path across local WSGI tests,
    Vercel edge rewrites, and serverless proxies.
    Handles /api, /api/index.py, query-string forwarding (:path*),
    and custom headers like HTTP_X_MATCHED_PATH.
    """
    # 1. Check query string parameters forwarded by Vercel rewrites (e.g. ?path=test-connection)
    qs = parse_qs(environ.get("QUERY_STRING", ""))
    path = ""
    for key in ("path", "__path"):
        if key in qs and qs[key][0]:
            sub = qs[key][0].strip("/")
            if sub and ":path" not in sub and not sub.startswith("*"):
                path = f"/api/{sub}"
                break

    # 2. Check Vercel's original matched path header if provided and valid
    if not path:
        matched = environ.get("HTTP_X_MATCHED_PATH", "").split("?")[0].strip()
        if (
            matched
            and matched not in ("/api/index.py", "/api/index", "/api")
            and ":path" not in matched
            and not matched.endswith("*")
        ):
            path = matched

    # 3. Check standard URI headers
    if not path:
        req_uri = environ.get("REQUEST_URI", "").split("?")[0].strip()
        fwd_uri = environ.get("HTTP_X_FORWARDED_URI", "").split("?")[0].strip()
        raw_uri = environ.get("RAW_URI", "").split("?")[0].strip()
        candidates = [req_uri, fwd_uri, raw_uri]
        valid = next(
            (c for c in candidates if c and c not in ("/api/index.py", "/api/index", "/api", "/") and ":path" not in c),
            None,
        )
        if valid:
            path = valid
        else:
            # 4. Fallback to standard WSGI PATH_INFO
            path = environ.get("PATH_INFO", "/").split("?")[0].strip()

    # Clean trailing slashes
    path = path.rstrip("/") or "/"

    # Strip /api/index.py or /api/index prefixes if present
    if path.startswith("/api/index.py/"):
        path = "/api/" + path[len("/api/index.py/"):].lstrip("/")
    elif path.startswith("/api/index/"):
        path = "/api/" + path[len("/api/index/"):].lstrip("/")
    elif path in ("/api/index.py", "/api/index", "/api", "/"):
        path = "/api/health"

    # Normalize to ensure /api prefix if subpath was given without it (e.g. /health -> /api/health)
    if not path.startswith("/api") and path != "/":
        path = "/api" + path

    return path


def app(environ, start_response):
    """Standard WSGI entrypoint executed by @vercel/python."""
    method = environ.get("REQUEST_METHOD", "GET").upper()
    path = resolve_api_path(environ)

    # Handle CORS preflight
    if method == "OPTIONS":
        headers = [
            ("Access-Control-Allow-Origin", "*"),
            ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"),
            ("Access-Control-Allow-Headers", "Content-Type, Authorization"),
        ]
        start_response("200 OK", headers)
        return [b""]

    # Read body for POST requests with incoming payload size protection
    body_data = {}
    if method == "POST":
        try:
            content_length = int(environ.get("CONTENT_LENGTH", 0))
            if content_length > MAX_PAYLOAD_BYTES:
                return json_response(
                    start_response,
                    413,
                    {
                        "success": False,
                        "error": (
                            f"Uploaded request payload ({content_length / (1024 * 1024):.1f} MB) exceeds Vercel's 4.5 MB serverless limit. "
                            "Please compress media or upload a shorter audio recording (under 30s recommended)."
                        ),
                    },
                )
            if content_length > 0:
                raw_body = environ["wsgi.input"].read(content_length).decode("utf-8")
                body_data = json.loads(raw_body)
        except Exception as e:
            return json_response(start_response, 400, {"success": False, "error": f"Invalid JSON payload: {str(e)}"})

    try:
        # Route: GET /api/health
        if path in ("/api/health", "/api", "/api/index.py", "/api/index"):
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
                    "cloud_storage_enabled": CloudStorageManager.is_configured(),
                    "storage_provider": CloudStorageManager.get_provider_name(),
                    "version": "1.0.0",
                },
            )

        # Route: GET /api/models
        if path == "/api/models":
            models_list = AppConfig.DEFAULT_FLASH_MODELS
            return json_response(
                start_response,
                200,
                {
                    "success": True,
                    "active_model": AppConfig.get_active_model(),
                    "supported_models": models_list,
                    "model_quota_status": ModelQuotaManager.get_all_quota_status(models_list),
                },
            )

        # Route: GET /api/settings
        if path == "/api/settings":
            active_key = AppConfig.get_api_key()
            masked = f"{active_key[:6]}...{active_key[-4:]}" if len(active_key) >= 10 else ("Configured" if active_key else "")
            key_source = "environment" if os.environ.get("GEMINI_API_KEY") else ("session" if active_key else "none")
            models_list = AppConfig.DEFAULT_FLASH_MODELS
            return json_response(
                start_response,
                200,
                {
                    "languages": AppConfig.SUPPORTED_LANGUAGES,
                    "teaching_styles": AppConfig.TEACHING_STYLES,
                    "difficulty_levels": AppConfig.DIFFICULTY_LEVELS,
                    "active_model": AppConfig.get_active_model(),
                    "supported_models": models_list,
                    "model_quota_status": ModelQuotaManager.get_all_quota_status(models_list),
                    "has_api_key": bool(active_key),
                    "masked_key": masked,
                    "key_source": key_source,
                    "defaults": AppConfig.get_defaults(),
                    "cloud_storage_enabled": CloudStorageManager.is_configured(),
                    "storage_provider": CloudStorageManager.get_provider_name(),
                },
            )

        # Route: POST /api/test-connection
        if path == "/api/test-connection" and method == "POST":
            req_key = (
                str(body_data.get("api_key") or "").strip()
                or environ.get("HTTP_X_GEMINI_API_KEY", "").strip()
                or None
            )
            target_model = str(body_data.get("model_name") or "").strip() or None
            try:
                res = GeminiService.test_connection(api_key=req_key, model_name=target_model)
                is_ok = bool(res.get("success"))
                if is_ok:
                    status_code = 200
                else:
                    msg = (res.get("message") or "").lower()
                    if "invalid api key" in msg or "401" in msg or "api_key_invalid" in msg:
                        status_code = 401
                    elif "quota" in msg or "429" in msg or "resource_exhausted" in msg:
                        status_code = 429
                    elif "empty" in msg:
                        status_code = 400
                    else:
                        status_code = 400
                return json_response(start_response, status_code, res)
            except Exception as e:
                models_list = AppConfig.DEFAULT_FLASH_MODELS
                return json_response(
                    start_response,
                    500,
                    {
                        "success": False,
                        "message": f"Server error during connection test: {str(e)}",
                        "error": str(e),
                        "models": models_list,
                        "active_model": AppConfig.get_active_model(),
                        "model_quota_status": ModelQuotaManager.get_all_quota_status(models_list),
                    },
                )

        # Route: POST /api/set-model
        if path == "/api/set-model" and method == "POST":
            model_name = body_data.get("model_name", "").strip()
            if not model_name:
                return json_response(start_response, 400, {"success": False, "error": "Model name is required."})
            if model_name in DEPRECATED_MODELS:
                return json_response(
                    start_response,
                    400,
                    {
                        "success": False,
                        "error": f"Model '{model_name}' is deprecated and not supported.",
                    },
                )
            AppConfig.set_active_model(model_name)
            models_list = AppConfig.DEFAULT_FLASH_MODELS
            if model_name not in models_list:
                models_list = [model_name] + models_list
            return json_response(
                start_response,
                200,
                {
                    "success": True,
                    "active_model": AppConfig.get_active_model(),
                    "model_quota_status": ModelQuotaManager.get_all_quota_status(models_list),
                    "message": f"Active model set to '{AppConfig.get_active_model()}'.",
                },
            )

        # Route: POST /api/save-defaults
        if path == "/api/save-defaults" and method == "POST":
            lang = body_data.get("language", "English")
            style = body_data.get("teaching_style", "Friendly Teacher")
            dur = int(body_data.get("duration_minutes", 3))
            slides = int(body_data.get("slide_count", 6))
            AppConfig.set_defaults(lang, style, dur, slides)
            return json_response(start_response, 200, {"success": True, "defaults": AppConfig.get_defaults()})

        # Route: POST /api/set-session-key
        if path == "/api/set-session-key" and method == "POST":
            key = str(body_data.get("api_key") or "").strip()
            if not key:
                if not IS_SERVERLESS:
                    AppConfig.clear_api_key()
                return json_response(
                    start_response,
                    200,
                    {"success": True, "message": "API Key cleared from session.", "has_api_key": False},
                )
            if not IS_SERVERLESS:
                AppConfig.set_api_key(key)
            masked = f"{key[:6]}...{key[-4:]}" if len(key) >= 10 else "Configured"
            return json_response(
                start_response,
                200,
                {
                    "success": True,
                    "message": "API Key applied to current session memory.",
                    "has_api_key": True,
                    "masked_key": masked,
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

            req_key = (
                str(body_data.get("api_key") or "").strip()
                or environ.get("HTTP_X_GEMINI_API_KEY", "").strip()
                or None
            )
            req_model = str(body_data.get("model_name") or "").strip() or None

            # Validate requested model if provided
            if req_model:
                clean_req = req_model.replace("models/", "").strip().lower()
                if clean_req in DEPRECATED_MODELS:
                    return json_response(
                        start_response,
                        400,
                        {
                            "success": False,
                            "error": f"Model '{req_model}' has been discontinued. Please select 'gemini-3.8-flash' or 'gemini-3.5-flash-lite' in Settings.",
                        },
                    )
                if not clean_req.startswith("gemini-"):
                    return json_response(
                        start_response,
                        400,
                        {
                            "success": False,
                            "error": f"Invalid model name '{req_model}'. Model name must start with 'gemini-'.",
                        },
                    )

            try:
                res = GeminiService.generate_presentation_content(
                    topic=topic,
                    target_audience=body_data.get("target_audience", "General Students"),
                    language=body_data.get("language", "English"),
                    teaching_style=body_data.get("teaching_style", "Friendly Teacher"),
                    num_slides=int(body_data.get("num_slides", 6)),
                    target_duration_minutes=int(body_data.get("target_duration_minutes", 3)),
                    key_points=body_data.get("key_points"),
                    difficulty_level=body_data.get("difficulty_level", "Beginner"),
                    model_name=req_model,
                    api_key=req_key,
                )
                diag = res.get("diagnostics", {})
                return json_response(
                    start_response,
                    200,
                    {
                        "success": True,
                        "data": res,
                        "effective_model": diag.get("effective_model", req_model or AppConfig.get_active_model()),
                        "diagnostics": diag,
                    },
                )
            except TimeoutError as te:
                return json_response(start_response, 504, {"success": False, "error": str(te), "timeout": True})
            except ValueError as ve:
                return json_response(start_response, 400, {"success": False, "error": str(ve)})
            except RuntimeError as re_err:
                err_msg = str(re_err)
                status = 429 if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg or "quota" in err_msg.lower() else (
                    503 if "503" in err_msg or "UNAVAILABLE" in err_msg else (
                        504 if "budget" in err_msg.lower() or "timeout" in err_msg.lower() or "deadline" in err_msg.lower() or "504" in err_msg else 500
                    )
                )
                return json_response(start_response, status, {"success": False, "error": err_msg})

        # Route: POST /api/generate-pptx
        if path == "/api/generate-pptx" and method == "POST":
            slides = body_data.get("slides", [])
            topic = body_data.get("topic", "Presentation").strip()
            theme_name = body_data.get("theme_name", "Classic Tech Blue")
            if not slides:
                return json_response(start_response, 400, {"success": False, "error": "Slides data is required."})

            with tempfile.NamedTemporaryFile(suffix=".pptx", delete=False) as tf:
                temp_pptx = tf.name

            try:
                PowerPointGenerator.create_presentation(slides, topic, temp_pptx, theme_name)
                safe_name = "".join(c for c in topic if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_")
                filename = f"{safe_name or 'presentation'}.pptx"

                with open(temp_pptx, "rb") as f:
                    pptx_bytes = f.read()

                # If cloud object storage (e.g. Vercel Blob) is configured, deliver via direct public CDN URL
                if CloudStorageManager.is_configured():
                    cloud_url = CloudStorageManager.upload_bytes(
                        pptx_bytes,
                        filename,
                        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    )
                    if cloud_url:
                        return json_response(
                            start_response,
                            200,
                            {
                                "success": True,
                                "filename": filename,
                                "download_url": cloud_url,
                                "storage": "cloud",
                            },
                        )

                # Default fallback: Direct inline Base64 streaming
                b64_str = base64.b64encode(pptx_bytes).decode("utf-8")
                return json_response(
                    start_response,
                    200,
                    {
                        "success": True,
                        "filename": filename,
                        "pptx_base64": b64_str,
                        "storage": "inline",
                    },
                )
            finally:
                if os.path.exists(temp_pptx):
                    os.unlink(temp_pptx)

        # Route: POST /api/render-slide-images
        if path == "/api/render-slide-images" and method == "POST":
            slides = body_data.get("slides", [])
            topic = body_data.get("topic", "Presentation").strip()
            theme_name = body_data.get("theme_name", "Classic Tech Blue")
            if not slides:
                return json_response(start_response, 400, {"success": False, "error": "Slides data is required."})

            with tempfile.TemporaryDirectory() as td:
                img_paths = PowerPointGenerator.render_slide_images(slides, topic, td, theme_name, width=1280, height=720)

                # If cloud object storage is configured, upload images directly to avoid Base64 inflation
                if CloudStorageManager.is_configured():
                    cloud_imgs = []
                    for idx, p in enumerate(img_paths):
                        with open(p, "rb") as im_f:
                            c_url = CloudStorageManager.upload_bytes(im_f.read(), f"slide_{idx+1}.png", "image/png")
                            if c_url:
                                cloud_imgs.append(c_url)
                    if len(cloud_imgs) == len(img_paths):
                        return json_response(start_response, 200, {"success": True, "images": cloud_imgs, "storage": "cloud"})

                images_b64 = []
                for p in img_paths:
                    with open(p, "rb") as im_f:
                        images_b64.append("data:image/png;base64," + base64.b64encode(im_f.read()).decode("utf-8"))
            return json_response(start_response, 200, {"success": True, "images": images_b64, "storage": "inline"})

        # Route: POST /api/generate-narration
        if path == "/api/generate-narration" and method == "POST":
            slide = body_data.get("slide", {})
            slide_number = int(body_data.get("slide_number", 1))
            total_slides = int(body_data.get("total_slides", 6))
            topic = body_data.get("topic", "")
            req_key = (
                str(body_data.get("api_key") or "").strip()
                or environ.get("HTTP_X_GEMINI_API_KEY", "").strip()
                or None
            )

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
                api_key=req_key,
            )
            return json_response(start_response, 200, {"success": True, "narration": narration})

        # Route: POST /api/edit-script
        if path == "/api/edit-script" and method == "POST":
            current_script = body_data.get("current_script", "")
            user_instruction = body_data.get("user_instruction", "").strip()
            slide_info = body_data.get("slide_info", {})
            req_key = (
                str(body_data.get("api_key") or "").strip()
                or environ.get("HTTP_X_GEMINI_API_KEY", "").strip()
                or None
            )

            if not user_instruction:
                return json_response(start_response, 400, {"success": False, "error": "Edit instruction is required."})

            revised = GeminiService.edit_script_conversational(
                current_script=current_script,
                user_instruction=user_instruction,
                slide_info=slide_info,
                style=body_data.get("style", "Friendly Teacher"),
                language=body_data.get("language", "English"),
                model_name=body_data.get("model_name"),
                api_key=req_key,
            )
            return json_response(start_response, 200, {"success": True, "revised_script": revised})

        # Route: POST /api/synthesize-audio
        if path == "/api/synthesize-audio" and method == "POST":
            text = body_data.get("text", "").strip()
            if not text:
                return json_response(start_response, 400, {"success": False, "error": "Narration text is required."})

            language = body_data.get("language", "English")
            gender = body_data.get("gender", "male")
            speed = float(body_data.get("speed_multiplier", 1.0))

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                temp_wav = tf.name

            try:
                res = VoiceSynthesisEngine.synthesize_speech(
                    text=text,
                    output_path=temp_wav,
                    language=language,
                    gender=gender,
                    speed_multiplier=speed,
                )

                with open(temp_wav, "rb") as f:
                    wav_bytes = f.read()

                # If cloud object storage is available, upload directly to cloud CDN
                if CloudStorageManager.is_configured():
                    cloud_url = CloudStorageManager.upload_bytes(wav_bytes, "narration_audio.wav", "audio/wav")
                    if cloud_url:
                        return json_response(
                            start_response,
                            200,
                            {
                                "success": True,
                                "audio_url": cloud_url,
                                "duration": res["duration"],
                                "voice_used": res.get("voice_used"),
                                "storage": "cloud",
                            },
                        )

                # Inline Base64 streaming
                wav_b64 = base64.b64encode(wav_bytes).decode("utf-8")
                return json_response(
                    start_response,
                    200,
                    {
                        "success": True,
                        "audio_base64": f"data:audio/wav;base64,{wav_b64}",
                        "duration": res["duration"],
                        "voice_used": res.get("voice_used"),
                        "storage": "inline",
                    },
                )
            finally:
                if os.path.exists(temp_wav):
                    os.unlink(temp_wav)

        # Route: POST /api/generate-subtitles
        if path == "/api/generate-subtitles" and method == "POST":
            timed_slides = body_data.get("timed_slides", [])
            if not timed_slides:
                return json_response(start_response, 400, {"success": False, "error": "Timed slides are required."})

            with tempfile.TemporaryDirectory() as td:
                srt_path = os.path.join(td, "subtitles.srt")
                vtt_path = os.path.join(td, "subtitles.vtt")
                SubtitleGenerator.generate_subtitles(timed_slides, srt_path, vtt_path)
                with open(srt_path, "r", encoding="utf-8") as f:
                    srt_text = f.read()
                with open(vtt_path, "r", encoding="utf-8") as f:
                    vtt_text = f.read()

            return json_response(start_response, 200, {"success": True, "srt": srt_text, "vtt": vtt_text})

        # Route: POST /api/validate-audio
        if path == "/api/validate-audio" and method == "POST":
            audio_base64 = body_data.get("audio_base64", "")
            if not audio_base64:
                return json_response(start_response, 400, {"success": False, "error": "No audio provided."})

            if "," in audio_base64:
                audio_base64 = audio_base64.split(",", 1)[1]

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                temp_audio = tf.name

            try:
                raw_bytes = base64.b64decode(audio_base64)
                with open(temp_audio, "wb") as f:
                    f.write(raw_bytes)
                report = AudioValidator.validate_audio(temp_audio)
                return json_response(start_response, 200, {"success": True, "validation": report})
            finally:
                if os.path.exists(temp_audio):
                    os.unlink(temp_audio)

        # Route: POST /api/save-project
        if path == "/api/save-project" and method == "POST":
            name = body_data.get("name", "Lesson Project")
            topic = body_data.get("topic", "")
            settings = body_data.get("settings", {})
            slides = body_data.get("slides", [])
            narrations = body_data.get("narrations", [])

            p_id = ProjectStorage.create_project(name=name, topic=topic, settings=settings)
            if slides:
                ProjectStorage.save_slides(p_id, slides)
            if narrations:
                ProjectStorage.save_narrations(p_id, narrations)
            return json_response(start_response, 200, {"success": True, "project_id": p_id})

        # Route: GET /api/list-projects
        if path == "/api/list-projects":
            projs = ProjectStorage.list_projects()
            return json_response(start_response, 200, {"success": True, "projects": projs})

        # Route: POST /api/delete-project
        if path == "/api/delete-project" and method == "POST":
            p_id = body_data.get("project_id", "")
            deleted = ProjectStorage.delete_project(p_id)
            return json_response(start_response, 200, {"success": deleted})

        # Route: POST /api/save-recording
        if path == "/api/save-recording" and method == "POST":
            title = str(body_data.get("title") or "Slide Narration").strip()
            slide_num = int(body_data.get("slide_number", 1))
            audio_base64 = body_data.get("audio_base64", "")
            project_id = str(body_data.get("project_id") or "").strip()

            if not audio_base64:
                return json_response(start_response, 400, {"success": False, "error": "No audio provided."})
            if "," in audio_base64:
                audio_base64 = audio_base64.split(",", 1)[1]

            try:
                raw_bytes = base64.b64decode(audio_base64)
            except Exception as e:
                return json_response(start_response, 400, {"success": False, "error": f"Invalid base64 audio: {e}"})

            rec_id = str(uuid.uuid4())[:8]
            safe_title = "".join(c for c in title if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_") or "recording"
            filename = f"slide_{slide_num}_{rec_id}_{safe_title}.wav"

            # Save in writable recordings directory
            target_dir = Path("/tmp/myvoice_studio/recordings") if IS_SERVERLESS else (DATA_DIR / "recordings")
            try:
                target_dir.mkdir(parents=True, exist_ok=True)
                out_path = target_dir / filename
                out_path.write_bytes(raw_bytes)
                local_path_str = str(out_path)
            except Exception:
                local_path_str = ""

            # Attempt cloud storage delivery if configured
            cloud_url = CloudStorageManager.upload_bytes(raw_bytes, filename, content_type="audio/wav")

            return json_response(
                start_response,
                200,
                {
                    "success": True,
                    "recording": {
                        "id": rec_id,
                        "title": title,
                        "slide_number": slide_num,
                        "filename": filename,
                        "local_path": local_path_str,
                        "cloud_url": cloud_url,
                        "storage_mode": "cloud" if cloud_url else ("temporary_serverless" if IS_SERVERLESS else "local_disk"),
                        "cloud_storage_enabled": CloudStorageManager.is_configured(),
                        "bytes": len(raw_bytes),
                    },
                    "message": f"Recording '{title}' saved successfully.",
                },
            )

        # Route: POST /api/save-voice-profile
        if path == "/api/save-voice-profile" and method == "POST":
            name = str(body_data.get("name") or "My Voice Profile").strip()
            notes = str(body_data.get("notes") or "").strip()
            audio_base64 = body_data.get("audio_base64", "")

            if not audio_base64:
                return json_response(start_response, 400, {"success": False, "error": "No audio provided."})
            if "," in audio_base64:
                audio_base64 = audio_base64.split(",", 1)[1]

            try:
                raw_bytes = base64.b64decode(audio_base64)
            except Exception as e:
                return json_response(start_response, 400, {"success": False, "error": f"Invalid base64: {e}"})

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                temp_path = tf.name
            try:
                with open(temp_path, "wb") as f:
                    f.write(raw_bytes)
                profile = VoiceProfileManager.create_profile_from_file(name=name, source_audio_path=temp_path, notes=notes)
                return json_response(start_response, 200, {"success": True, "profile": profile})
            except Exception as e:
                return json_response(start_response, 400, {"success": False, "error": f"Failed to create voice profile: {e}"})
            finally:
                if os.path.exists(temp_path):
                    try:
                        os.unlink(temp_path)
                    except Exception:
                        pass

        # Route: GET /api/list-voice-profiles
        if path == "/api/list-voice-profiles":
            profiles = VoiceProfileManager.list_profiles()
            return json_response(start_response, 200, {"success": True, "profiles": profiles})

        # Route: POST /api/delete-voice-profile
        if path == "/api/delete-voice-profile" and method == "POST":
            profile_id = str(body_data.get("profile_id") or "").strip()
            if not profile_id:
                return json_response(start_response, 400, {"success": False, "error": "Profile ID is required."})
            deleted = VoiceProfileManager.delete_profile(profile_id)
            return json_response(start_response, 200, {"success": deleted})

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
                    "GET /api/list-projects",
                    "GET /api/list-voice-profiles",
                    "POST /api/test-connection",
                    "POST /api/set-model",
                    "POST /api/save-defaults",
                    "POST /api/set-session-key",
                    "POST /api/generate-content",
                    "POST /api/generate-pptx",
                    "POST /api/render-slide-images",
                    "POST /api/generate-narration",
                    "POST /api/edit-script",
                    "POST /api/synthesize-audio",
                    "POST /api/generate-subtitles",
                    "POST /api/validate-audio",
                    "POST /api/save-recording",
                    "POST /api/save-voice-profile",
                    "POST /api/delete-voice-profile",
                    "POST /api/save-project",
                    "POST /api/delete-project",
                ],
            },
        )

    except TimeoutError as e:
        return json_response(start_response, 504, {"success": False, "error": str(e), "timeout": True})

    except ValueError as e:
        return json_response(start_response, 400, {"success": False, "error": str(e)})

    except RuntimeError as e:
        err_msg = str(e)
        status_code = 429 if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg or "quota" in err_msg.lower() else (
            503 if "503" in err_msg or "UNAVAILABLE" in err_msg else (
                504 if "budget" in err_msg.lower() or "timeout" in err_msg.lower() or "deadline" in err_msg.lower() or "504" in err_msg else 500
            )
        )
        return json_response(start_response, status_code, {"success": False, "error": err_msg})

    except Exception as e:
        err_msg = str(e)
        status_code = 500
        # Granular API and Gemini error classification
        if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg or "quota" in err_msg.lower():
            status_code = 429
            err_msg = f"Gemini API Quota Exhausted (HTTP 429). Google requested a cooldown before retrying. Details: {err_msg}"
        elif "401" in err_msg or "invalid api key" in err_msg.lower() or "unauthenticated" in err_msg.lower():
            status_code = 401
            err_msg = "Invalid or unconfigured GEMINI_API_KEY. Please configure your key in Vercel Project Settings > Environment Variables."
        elif "403" in err_msg or "permission denied" in err_msg.lower():
            status_code = 403
            err_msg = "Gemini API Permission Denied (HTTP 403). Please verify account API permissions in Google AI Studio."
        elif "404" in err_msg or "model not found" in err_msg.lower():
            status_code = 404
            err_msg = f"Selected Gemini model is not accessible. Configured model: {AppConfig.get_active_model()}."
        elif "503" in err_msg or "unavailable" in err_msg.lower():
            status_code = 503
            err_msg = "Gemini service temporarily unavailable (HTTP 503). Please retry in a few moments."

        return json_response(start_response, status_code, {"success": False, "error": err_msg})
