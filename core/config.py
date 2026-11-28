"""
MyVoice Studio - Configuration Manager
Handles secure .env storage, application paths, and runtime settings.
"""

import os
from pathlib import Path
from dotenv import load_dotenv, set_key

# Root paths
CORE_DIR = Path(__file__).resolve().parent
ROOT_DIR = CORE_DIR.parent

# Detect serverless execution environment (e.g. Vercel, AWS Lambda)
IS_SERVERLESS = bool(os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"))
if IS_SERVERLESS:
    BASE_WRITABLE = Path("/tmp/myvoice_studio")
    DATA_DIR = BASE_WRITABLE / "data"
    PROJECTS_DIR = BASE_WRITABLE / "projects"
    VOICE_PROFILES_DIR = BASE_WRITABLE / "voice_profiles"
    ENV_PATH = BASE_WRITABLE / ".env"
else:
    DATA_DIR = ROOT_DIR / "data"
    PROJECTS_DIR = ROOT_DIR / "projects"
    VOICE_PROFILES_DIR = ROOT_DIR / "voice_profiles"
    ENV_PATH = ROOT_DIR / ".env"

# Ensure runtime directories exist safely
try:
    for path in (DATA_DIR, PROJECTS_DIR, VOICE_PROFILES_DIR):
        path.mkdir(parents=True, exist_ok=True)
except OSError:
    pass

# Create .env from .env.example if missing in local dev
if not IS_SERVERLESS:
    try:
        if not ENV_PATH.exists():
            example_path = ROOT_DIR / ".env.example"
            if example_path.exists():
                ENV_PATH.write_text(example_path.read_text(encoding="utf-8"), encoding="utf-8")
            else:
                ENV_PATH.write_text("# MyVoice Studio Environment Config\nGEMINI_API_KEY=\n", encoding="utf-8")
    except OSError:
        pass

# Load existing environment variables
if ENV_PATH.exists():
    try:
        load_dotenv(dotenv_path=ENV_PATH, override=True)
    except Exception:
        pass


class AppConfig:
    """Manages application settings and local .env synchronization."""

    # Default fallback models in preferred order
    DEFAULT_FLASH_MODELS = [
        "gemini-3.8-flash",
        "gemini-3.7-flash",
        "gemini-3.5-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ]

    SUPPORTED_LANGUAGES = [
        "English",
        "Tamil",
        "Tanglish (Tamil + English)",
        "Hindi",
        "Spanish",
        "French",
        "German",
    ]

    TEACHING_STYLES = [
        "Friendly Teacher",
        "Classroom Lecturer",
        "Professional Presenter",
        "Simple Explanation",
        "Detailed Explanation",
    ]

    DIFFICULTY_LEVELS = [
        "Beginner",
        "Intermediate",
        "Advanced",
        "Kid / School Student",
        "College / Engineering Student",
    ]

    @classmethod
    def get_api_key(cls) -> str:
        """Returns the configured Gemini API key securely."""
        if not IS_SERVERLESS and ENV_PATH.exists():
            try:
                load_dotenv(dotenv_path=ENV_PATH, override=True)
            except Exception:
                pass
        return os.environ.get("GEMINI_API_KEY", "").strip()

    @classmethod
    def set_api_key(cls, key: str) -> None:
        """Saves the Gemini API key locally to .env without exposing in logs."""
        clean_key = key.strip()
        os.environ["GEMINI_API_KEY"] = clean_key
        if not IS_SERVERLESS and ENV_PATH.exists():
            try:
                set_key(str(ENV_PATH), "GEMINI_API_KEY", clean_key)
            except OSError:
                pass

    @classmethod
    def clear_api_key(cls) -> None:
        """Clears the stored API key."""
        os.environ["GEMINI_API_KEY"] = ""
        if not IS_SERVERLESS and ENV_PATH.exists():
            try:
                set_key(str(ENV_PATH), "GEMINI_API_KEY", "")
            except OSError:
                pass

    @classmethod
    def get_active_model(cls) -> str:
        """Returns the chosen active Gemini model."""
        if not IS_SERVERLESS and ENV_PATH.exists():
            try:
                load_dotenv(dotenv_path=ENV_PATH, override=True)
            except Exception:
                pass
        val = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash").strip()
        return val if val else "gemini-3.8-flash"

    @classmethod
    def set_active_model(cls, model_name: str) -> None:
        """Saves the active model choice to .env."""
        clean = (model_name or "gemini-3.8-flash").strip()
        if not clean:
            clean = "gemini-3.8-flash"
        os.environ["GEMINI_MODEL"] = clean
        if not IS_SERVERLESS and ENV_PATH.exists():
            try:
                set_key(str(ENV_PATH), "GEMINI_MODEL", clean)
            except OSError:
                pass

    @classmethod
    def get_defaults(cls) -> dict:
        """Returns default project preferences."""
        return {
            "language": os.environ.get("DEFAULT_LANGUAGE", "English"),
            "teaching_style": os.environ.get("DEFAULT_TEACHING_STYLE", "Friendly Teacher"),
            "duration_minutes": int(os.environ.get("DEFAULT_DURATION_MINUTES", "3")),
            "slide_count": int(os.environ.get("DEFAULT_SLIDE_COUNT", "6")),
            "tts_provider": os.environ.get("TTS_PROVIDER", "local"),
        }

    @classmethod
    def set_defaults(cls, language: str, style: str, duration: int, slide_count: int) -> None:
        """Saves default preferences to .env."""
        if not IS_SERVERLESS and ENV_PATH.exists():
            try:
                set_key(str(ENV_PATH), "DEFAULT_LANGUAGE", language)
                set_key(str(ENV_PATH), "DEFAULT_TEACHING_STYLE", style)
                set_key(str(ENV_PATH), "DEFAULT_DURATION_MINUTES", str(duration))
                set_key(str(ENV_PATH), "DEFAULT_SLIDE_COUNT", str(slide_count))
            except OSError:
                pass
        os.environ["DEFAULT_LANGUAGE"] = language
        os.environ["DEFAULT_TEACHING_STYLE"] = style
        os.environ["DEFAULT_DURATION_MINUTES"] = str(duration)
        os.environ["DEFAULT_SLIDE_COUNT"] = str(slide_count)
