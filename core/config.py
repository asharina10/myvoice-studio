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
DATA_DIR = ROOT_DIR / "data"
PROJECTS_DIR = ROOT_DIR / "projects"
VOICE_PROFILES_DIR = ROOT_DIR / "voice_profiles"
ENV_PATH = ROOT_DIR / ".env"

# Ensure runtime directories exist
for path in (DATA_DIR, PROJECTS_DIR, VOICE_PROFILES_DIR):
    path.mkdir(parents=True, exist_ok=True)

# Create .env from .env.example if missing
if not ENV_PATH.exists():
    example_path = ROOT_DIR / ".env.example"
    if example_path.exists():
        ENV_PATH.write_text(example_path.read_text(encoding="utf-8"), encoding="utf-8")
    else:
        ENV_PATH.write_text("# MyVoice Studio Environment Config\nGEMINI_API_KEY=\n", encoding="utf-8")

# Load existing environment variables
load_dotenv(dotenv_path=ENV_PATH, override=True)


class AppConfig:
    """Manages application settings and local .env synchronization."""

    # Default fallback models in preferred order
    DEFAULT_FLASH_MODELS = [
        "gemini-3.8-flash",
        "gemini-3.7-flash",
        "gemini-3.5-flash",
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
        # Reload env to pick up any recent manual edits
        load_dotenv(dotenv_path=ENV_PATH, override=True)
        return os.environ.get("GEMINI_API_KEY", "").strip()

    @classmethod
    def set_api_key(cls, key: str) -> None:
        """Saves the Gemini API key locally to .env without exposing in logs."""
        clean_key = key.strip()
        set_key(str(ENV_PATH), "GEMINI_API_KEY", clean_key)
        os.environ["GEMINI_API_KEY"] = clean_key

    @classmethod
    def clear_api_key(cls) -> None:
        """Clears the stored API key."""
        set_key(str(ENV_PATH), "GEMINI_API_KEY", "")
        os.environ["GEMINI_API_KEY"] = ""

    @classmethod
    def get_active_model(cls) -> str:
        """Returns the chosen active Gemini model."""
        load_dotenv(dotenv_path=ENV_PATH, override=True)
        return os.environ.get("GEMINI_MODEL", "gemini-3.8-flash").strip()

    @classmethod
    def set_active_model(cls, model_name: str) -> None:
        """Saves the active model choice to .env."""
        clean = model_name.strip()
        set_key(str(ENV_PATH), "GEMINI_MODEL", clean)
        os.environ["GEMINI_MODEL"] = clean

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
        set_key(str(ENV_PATH), "DEFAULT_LANGUAGE", language)
        set_key(str(ENV_PATH), "DEFAULT_TEACHING_STYLE", style)
        set_key(str(ENV_PATH), "DEFAULT_DURATION_MINUTES", str(duration))
        set_key(str(ENV_PATH), "DEFAULT_SLIDE_COUNT", str(slide_count))
        os.environ["DEFAULT_LANGUAGE"] = language
        os.environ["DEFAULT_TEACHING_STYLE"] = style
        os.environ["DEFAULT_DURATION_MINUTES"] = str(duration)
        os.environ["DEFAULT_SLIDE_COUNT"] = str(slide_count)
