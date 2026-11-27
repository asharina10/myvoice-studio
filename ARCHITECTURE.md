# 🏛️ Architecture Documentation – MyVoice Studio

## 1. System Overview

MyVoice Studio is architected as an integrated, modular desktop application designed for reliability, offline persistence, and seamless educational video generation.

```mermaid
flowchart TD
    subgraph UI ["User Interface Layer (Gradio 6.0)"]
        D1["Header Status Bar"]
        T1["Tab 1: Create Video"]
        T2["Tab 2: PowerPoint"]
        T3["Tab 3: Narration Studio"]
        T4["Tab 4: Script Editor"]
        T5["Tab 5: Voice Profiles"]
        T6["Tab 6: Audio Preview"]
        T7["Tab 7: Video Preview"]
        T8["Tab 8: My Projects"]
        T9["Tab 9: Download Center"]
        T10["Tab 10: Settings"]
    end

    subgraph Core ["Core Engine Services"]
        GC["GeminiService (google-genai)"]
        PPT["PowerPointGenerator (python-pptx + Pillow)"]
        NS["NarrationStudio"]
        SE["ScriptEditor"]
        VC["VoiceCloning & Validator"]
        AS["AudioStudio"]
        VG["VideoGenerator & Subtitles"]
        CFG["AppConfig (.env Manager)"]
    end

    subgraph Storage ["Persistence Layer"]
        DB[("SQLite Database: myvoice_studio.db (WAL Mode)")]
        FS["Filesystem Projects Repository"]
    end

    UI --> Core
    Core --> Storage
```

---

## 2. Component Breakdown

### 2.1 Gemini Client & Dynamic Model Discovery (`core/gemini_client.py`)
- Built on the official `google-genai` Python SDK (`from google import genai`).
- **Dynamic Model Discovery:** Calls `client.models.list()` to fetch models available to the user's specific API key, filtering for conversational `generateContent` models.
- **Quota & Error Handling:** Intercepts `APIError`, `401 Unauthorized` (Invalid key), `429 ResourceExhausted` (Rate limit), and `404 NotFound`, returning helpful English diagnostics to the UI.
- **Strict JSON Generation:** Enforces structured presentation schemas with titles, bullet points, intuitive explanations, definitions, and practical real-world examples.

### 2.2 PowerPoint Generator & Preview Renderer (`core/ppt_generator.py`)
- **Dimensions:** 16:9 widescreen layout (`13.333` x `7.5` inches).
- **Themes:** Supports curated educational color palettes:
  - *Classic Tech Blue* (Modern Navy & Cobalt)
  - *Modern Minimalist* (Slate & Emerald Green)
  - *Deep Academic* (Burgundy & Warm Amber)
- **Zero-Dependency Slide Preview:** Utilizes a custom pure-Python `Pillow` rendering engine to rasterize 1920x1080 slide preview images in milliseconds, guaranteeing 100% functionality on any machine without needing Microsoft PowerPoint installed.

### 2.3 Conversational Script Editor (`core/script_editor.py`)
- Enables non-destructive conversational modifications per slide.
- **Version Tracking:** Every edit instruction is saved as a discrete version in the SQLite `script_versions` table, allowing comparisons and rollback.

### 2.4 Voice Cloning & Acoustic Modeling (`core/voice_cloning.py`)
- **Dual-Engine Architecture:**
  - **Local Neural Engine (Edge-TTS):** Studio-grade neural vocoding requiring **zero GPU**, with native support for English (`en-IN-PrabhatNeural`, `en-US-GuyNeural`), Tamil (`ta-IN-ValluvarNeural`, `ta-IN-PallaviNeural`), and code-mixed Tanglish.
  - **Voice Profile Cloning Engine:** Extracts reference audio spectral features, calculates RMS energy, silence ratio, clipping, and computes speaker cosine similarity.
- **Validation Suite:** Automatically assesses input speech for microphone clipping, background noise, low volume, and optimal duration (15–45s).

### 2.5 Video & Subtitle Pipeline (`core/video_generator.py`)
- **Synchronization:** Calculates exact audio durations per slide, ensuring slides never transition prematurely.
- **Subtitles:** Automatically outputs standard `.srt` and WebVTT `.vtt` files broken into 6–10 word natural reading chunks.
- **FFmpeg Assembly:**
  - Loops slide graphics with stillimage tuning.
  - Audio concatenation without gaps or audible pops.
  - Generates harmonic ambient background chords and mixes them at `-24dB` with auto-ducking so narration voice is always prominent.

---

## 3. Database Schema (`data/myvoice_studio.db`)

- `projects`: `id`, `name`, `topic`, `settings_json`, `current_stage`, `created_at`, `updated_at`
- `slides`: `id`, `project_id`, `slide_number`, `title`, `bullet_points_json`, `explanation`, `example`, `definition`, `conclusion`, `references_text`, `image_path`
- `narrations`: `id`, `project_id`, `slide_number`, `original_script`, `current_script`, `is_approved`, `audio_path`, `duration_seconds`, `updated_at`
- `script_versions`: `id`, `project_id`, `slide_number`, `version_number`, `instruction`, `script_text`, `created_at`
- `voice_profiles`: `id`, `name`, `audio_path`, `sample_rate`, `duration_seconds`, `quality_score`, `is_authorized`, `notes`, `created_at`
- `video_artifacts`: `id`, `project_id`, `resolution`, `aspect_ratio`, `video_path`, `srt_path`, `vtt_path`, `duration_seconds`, `created_at`
