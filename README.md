# 🎙️ MyVoice Studio

> **AI Topic-to-YouTube Video Creator with Personalized Voice Cloning**

MyVoice Studio is a complete, full-stack AI application designed to transform any educational topic into a fully synchronized, YouTube-ready video with professional PowerPoint slides, conversational teaching narration, custom voice cloning, and accurate subtitles.

---

## 🌟 Complete Workflow

```mermaid
flowchart LR
    A["1. Enter Topic"] --> B["2. Gemini Content"]
    B --> C["3. PPTX Slides"]
    C --> D["4. Slide Narration"]
    D --> E["5. Conversational Editor"]
    E --> F["6. Voice Cloning Profile"]
    F --> G["7. Audio Synthesis"]
    G --> H["8. Subtitles (SRT/VTT)"]
    H --> I["9. YouTube MP4 Export"]
```

1. **Enter Topic:** Provide an educational subject, target audience, difficulty, and duration.
2. **AI Presentation Content:** Gemini generates structured titles, bullet points, intuitive explanations, definitions, and practical real-world examples.
3. **PowerPoint Presentation:** Generates editable widescreen 16:9 `.pptx` slides and high-definition 1080p preview images.
4. **Slide-Wise Narration:** Reads the actual PowerPoint slide content to produce natural, engaging teacher narration across **English, Tamil, and Tanglish**.
5. **Conversational Script Editor:** Refine scripts slide-by-slide via an interactive AI chat interface with checkpointed version history.
6. **Voice Cloning Studio:** Upload or record your own voice, validate audio quality and SNR, and build a reusable personal voice profile.
7. **Audio Generation Studio:** Synthesizes narration for each slide with speech speed regulation and crossfade padding.
8. **Subtitles Generator:** Automatically creates synchronized `.srt` and `.vtt` subtitles.
9. **FFmpeg Video Assembler:** Merges slide graphics, audio stems, optional ambient background music, and subtitles into a broadcast-quality MP4 video.

---

## 🚀 Beginner's Quickstart Guide (Windows)

### Option 1: One-Click Launcher (Recommended)
Double-click `start_app.bat` in the project folder.

The launcher will automatically:
1. Verify Python 3.10+ and set up the isolated virtual environment (`.venv`).
2. Install all required dependencies.
3. Detect FFmpeg on your system.
4. Launch the web dashboard and automatically open it in your browser (`http://127.0.0.1:7860`).

### Option 2: Manual Terminal Startup
```bash
# 1. Activate the virtual environment
.\.venv\Scripts\activate

# 2. Start the application server
python main.py
```

---

## 🔑 Gemini API Configuration

1. Get a free API key from [Google AI Studio](https://aistudio.google.com/).
2. Open MyVoice Studio and navigate to **Tab 10: Settings**.
3. Paste your Gemini API key and click **Save API Key to .env**.
4. Click **Test Gemini Connection & Discover Models** to verify connectivity and dynamically list all available Gemini models (e.g. `gemini-2.5-flash`, `gemini-2.0-flash`, etc.).

---

## 🎤 Creating a Personal Voice Profile

For best results aiming toward **90–95% perceived voice similarity**:
1. Go to **Tab 5: My Voice Profiles**.
2. Upload a 15–45 second WAV/MP3 recording or record directly using the built-in browser microphone tool.
3. Click **Validate Audio Quality & SNR** to inspect volume levels, clipping, and background silence.
4. Enter a profile name (e.g. `Professor Anand - Lecture Voice`) and click **Create Reusable Voice Profile**.

### Audio Recording Tips:
- Record in a quiet room with minimal room echo.
- Keep the microphone 3–5 inches from your mouth.
- Speak in a steady, conversational educational lecture tone.
- Avoid background hum, fans, or keyboard clicks.

---

## 🎬 Exporting Your Video

1. Go to **Tab 7: Video Preview**.
2. Choose your preferred video resolution:
   - **1080p (Full HD)** for standard YouTube uploads.
   - **720p (HD)** for fast preview and smaller file sizes.
3. Toggle **Add Ambient Background Study Music** (optional gentle chord track auto-ducked to -24dB so narration remains crystal clear).
4. Click **Render YouTube-Ready MP4 Video**.
5. Once complete, preview the video in the player or download it from **Tab 9: Download Center**.

---

## 📁 Project Structure

```
myvoice_studio/
├── core/
│   ├── config.py           # Secure .env handling and paths
│   ├── gemini_client.py    # Official google-genai SDK integration
│   ├── storage.py          # SQLite database & project directory manager
│   ├── ppt_generator.py    # python-pptx widescreen presentation builder
│   ├── narration_studio.py # Slide-wise educational script generator
│   ├── script_editor.py    # Conversational chat script refinement & versioning
│   ├── voice_cloning.py    # Voice profiler, validator & model evaluator
│   ├── audio_studio.py     # Slide audio synthesis & tempo control
│   └── video_generator.py  # FFmpeg video assembler & subtitle generator
├── ui/
│   └── app.py              # 10-Tab modern Gradio dashboard
├── tests/                  # Pytest test suite (23 passing tests)
├── data/                   # SQLite database (myvoice_studio.db)
├── projects/               # Project assets (pptx, audio, video, srt)
├── voice_profiles/         # Saved personal voice audio samples
├── main.py                 # Application launcher with smart port detection
├── start_app.bat           # Windows 1-click startup script
├── requirements.txt        # Python dependency manifest
├── README.md               # Application documentation
├── ARCHITECTURE.md         # Technical architecture documentation
├── ROADMAP.md              # Project roadmap & milestones
└── TEST_REPORT.md          # Comprehensive test report
```

---

## 🛠️ Technology Stack

- **Web Framework:** Gradio 6.0+
- **LLM Engine:** Official Google Gen AI SDK (`google-genai` 3.6+)
- **Presentation Engine:** `python-pptx` + `Pillow`
- **Voice Synthesis:** `edge-tts` (zero-GPU neural fallback) + Voice Profile Cloning
- **Video & Audio Processing:** `ffmpeg` (Gyan Essentials 9.0+) + `soundfile` + `numpy`
- **Persistence:** SQLite3 (WAL mode) + structured file storage
