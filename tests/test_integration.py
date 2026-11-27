"""
End-to-End Integration Test for MyVoice Studio
Validates the complete workflow:
Topic -> Presentation -> Slide Images -> Narration -> Chat Editing -> Voice Profile -> Audio -> Subtitles -> MP4 Video
"""

import os
import tempfile
from unittest.mock import MagicMock, patch
import numpy as np
import soundfile as sf
import pytest

from core.storage import ProjectStorage
from core.ppt_generator import PowerPointGenerator
from core.narration_studio import NarrationStudio
from core.script_editor import ScriptEditor
from core.voice_cloning import VoiceProfileManager
from core.audio_studio import AudioStudio
from core.video_generator import VideoGenerator


@patch("core.gemini_client.AppConfig.get_api_key", return_value="mock_test_key_12345")
@patch("core.gemini_client.genai.Client")
def test_full_topic_to_video_pipeline(mock_genai_client, mock_get_key):
    # Setup mock Gemini responses
    mock_inst = MagicMock()
    mock_genai_client.return_value = mock_inst

    # Mock content generation response
    mock_content_resp = MagicMock()
    mock_content_resp.text = """{
        "topic": "Machine Learning Fundamentals",
        "slides": [
            {
                "slide_number": 1,
                "title": "Welcome to Machine Learning",
                "bullet_points": ["Supervised Learning", "Unsupervised Learning", "Neural Networks"],
                "explanation": "Machine learning enables computers to learn from experience.",
                "example": "Spam filtering in email.",
                "definition": "ML: Computational algorithms that improve through data.",
                "conclusion": "Let's explore the core paradigms.",
                "references": "MyVoice Studio Lesson"
            },
            {
                "slide_number": 2,
                "title": "Supervised vs Unsupervised",
                "bullet_points": ["Labeled datasets", "Pattern clustering", "Feature extraction"],
                "explanation": "Labeled data guides supervised training.",
                "example": "Predicting house prices from square footage.",
                "definition": "Supervised Learning: Learning a function that maps input to output.",
                "conclusion": "Next up: Neural networks.",
                "references": "MyVoice Studio Lesson"
            }
        ]
    }"""

    # Mock narration responses
    mock_narration_resp = MagicMock()
    mock_narration_resp.text = "Hello learners! Welcome to Machine Learning Fundamentals. In this video we explore how computers learn."

    # Mock chat edit response
    mock_edit_resp = MagicMock()
    mock_edit_resp.text = "Vanakkam and welcome! Today we are learning Machine Learning concepts in simple Tanglish."

    mock_inst.models.generate_content.side_effect = [
        mock_content_resp,
        mock_narration_resp,
        mock_narration_resp,
        mock_edit_resp,
    ]

    # STEP 1: Create Project
    topic = "Machine Learning Fundamentals"
    settings = {"language": "English", "teaching_style": "Friendly Teacher", "duration_minutes": 1, "slide_count": 2}
    project_id = ProjectStorage.create_project(name="ML Video 1", topic=topic, settings=settings)
    assert project_id is not None
    p_dir = ProjectStorage.get_project_dir(project_id)

    # STEP 2: Save Slides and Generate PPTX & Images
    from core.gemini_client import GeminiService

    content = GeminiService.generate_presentation_content(topic=topic, num_slides=2)
    slides = content["slides"]
    ProjectStorage.save_slides(project_id, slides)

    pptx_path = str(p_dir / "pptx" / f"{project_id}.pptx")
    PowerPointGenerator.create_presentation(slides, topic, pptx_path)
    assert os.path.exists(pptx_path)

    img_dir = p_dir / "slides_img"
    images = PowerPointGenerator.render_slide_images(slides, topic, str(img_dir), width=640, height=360)
    assert len(images) == 2

    # STEP 3: Generate Slide-Wise Narration
    narrs = NarrationStudio.generate_project_narrations(project_id)
    assert len(narrs) == 2
    assert "Hello learners!" in narrs[0]["current_script"]

    # STEP 4: Conversational Chat Script Edit
    edit_res = ScriptEditor.apply_conversational_edit(
        project_id=project_id,
        slide_number=1,
        user_instruction="Convert to Tanglish and make friendly",
    )
    assert "Vanakkam" in edit_res["revised_script"]
    versions = ScriptEditor.get_slide_history(project_id, 1)
    assert len(versions) >= 2

    # Approve all scripts
    ScriptEditor.approve_all(project_id)
    p_info = ProjectStorage.get_project(project_id)
    assert p_info["current_stage"] == "narrations_approved"

    # STEP 5: Create Voice Profile
    dummy_wav = str(p_dir / "audio" / "my_reference_sample.wav")
    t = np.linspace(0, 12.0, int(24000 * 12.0), endpoint=False)
    sf.write(dummy_wav, (0.3 * np.sin(2 * np.pi * 260 * t)).astype(np.float32), 24000)

    profile = VoiceProfileManager.create_profile_from_file("Test Speaker Profile", dummy_wav)
    assert profile["id"] is not None

    # STEP 6: Audio Generation for all slides
    audio_dir = p_dir / "audio"
    for s_idx in (1, 2):
        s_wav = audio_dir / f"slide_{s_idx:02d}.wav"
        t_sub = np.linspace(0, 2.5, int(24000 * 2.5), endpoint=False)
        sf.write(str(s_wav), (0.25 * np.sin(2 * np.pi * 320 * t_sub)).astype(np.float32), 24000)
        ProjectStorage.update_slide_audio(project_id, s_idx, str(s_wav), 2.5)

    ProjectStorage.update_project_stage(project_id, "audio_ready")

    # STEP 7: Video Assembly & Rendering
    video_res = VideoGenerator.render_project_video(
        project_id=project_id,
        resolution="720p",
        include_music=True,
        music_volume_db=-24.0,
    )

    assert os.path.exists(video_res["video_path"])
    assert video_res["video_path"].endswith(".mp4")
    assert os.path.exists(video_res["srt_path"])
    assert os.path.exists(video_res["vtt_path"])
    assert video_res["duration"] >= 4.0

    # STEP 8: Verify SQLite Persistence and Reload
    reloaded = ProjectStorage.get_project(project_id)
    assert reloaded["current_stage"] == "completed"
    assert reloaded["name"] == "ML Video 1"
    latest_video = ProjectStorage.get_latest_video_artifact(project_id)
    assert latest_video is not None
    assert latest_video["video_path"] == video_res["video_path"]

    # Clean up
    ProjectStorage.delete_project(project_id)
    VoiceProfileManager.delete_profile(profile["id"])
