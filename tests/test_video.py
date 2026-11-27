"""
Unit tests for Subtitle Generator and Video Rendering Pipeline
"""

import os
import tempfile
from pathlib import Path
import numpy as np
import soundfile as sf
import pytest
from core.storage import ProjectStorage
from core.ppt_generator import PowerPointGenerator
from core.video_generator import SubtitleGenerator, VideoGenerator, get_ffmpeg_binary


def test_ffmpeg_binary_found():
    bin_path = get_ffmpeg_binary()
    assert bin_path is not None
    assert len(bin_path) > 0


def test_subtitle_generator():
    with tempfile.TemporaryDirectory() as tmp_dir:
        srt_file = os.path.join(tmp_dir, "test.srt")
        vtt_file = os.path.join(tmp_dir, "test.vtt")

        timed_slides = [
            {
                "slide_number": 1,
                "script": "Welcome everyone to our complete Python tutorial video.",
                "start_time": 0.0,
                "duration": 4.5,
            },
            {
                "slide_number": 2,
                "script": "Variables store values that you can reference throughout your code.",
                "start_time": 4.5,
                "duration": 5.0,
            },
        ]

        SubtitleGenerator.generate_subtitles(timed_slides, srt_file, vtt_file)

        assert os.path.exists(srt_file)
        assert os.path.exists(vtt_file)

        srt_content = Path(srt_file).read_text(encoding="utf-8")
        assert "-->" in srt_content
        assert "Python tutorial" in srt_content

        vtt_content = Path(vtt_file).read_text(encoding="utf-8")
        assert vtt_content.startswith("WEBVTT")


def test_ambient_music_generation():
    with tempfile.TemporaryDirectory() as tmp_dir:
        music_wav = os.path.join(tmp_dir, "ambient.wav")
        VideoGenerator.create_ambient_music_track(music_wav, duration_sec=3.0)

        assert os.path.exists(music_wav)
        data, sr = sf.read(music_wav)
        assert sr == 44100
        assert abs(len(data) / float(sr) - 3.0) < 0.1


def test_video_render_pipeline():
    with tempfile.TemporaryDirectory() as tmp_dir:
        # Create minimal project
        p_id = ProjectStorage.create_project(
            name="Video Test Project",
            topic="Quick Sort Algorithm",
            settings={"language": "English", "duration_minutes": 1},
        )
        p_dir = ProjectStorage.get_project_dir(p_id)

        # Slides
        slides = [
            {"title": "Slide 1 Overview", "bullet_points": ["Divide and conquer", "Pivot element"]},
            {"title": "Slide 2 Partitioning", "bullet_points": ["Left pointer", "Right pointer"]},
        ]
        ProjectStorage.save_slides(p_id, slides)

        # Slide images
        img_dir = p_dir / "slides_img"
        PowerPointGenerator.render_slide_images(slides, "Quick Sort", str(img_dir), width=640, height=360)

        # Mock audio for each slide
        audio_dir = p_dir / "audio"
        for idx in (1, 2):
            aud_path = audio_dir / f"slide_{idx:02d}.wav"
            t = np.linspace(0, 2.0, int(24000 * 2.0), endpoint=False)
            sf.write(str(aud_path), (0.2 * np.sin(2 * np.pi * 300 * t)).astype(np.float32), 24000)

        # Narrations in DB
        ProjectStorage.save_narrations(
            p_id,
            [
                {"slide_number": 1, "script": "Intro to quick sort"},
                {"slide_number": 2, "script": "How partitioning works"},
            ],
        )
        ProjectStorage.update_slide_audio(p_id, 1, str(audio_dir / "slide_01.wav"), 2.0)
        ProjectStorage.update_slide_audio(p_id, 2, str(audio_dir / "slide_02.wav"), 2.0)

        # Render video
        res = VideoGenerator.render_project_video(
            project_id=p_id,
            resolution="720p",
            include_music=True,
            music_volume_db=-24.0,
        )

        assert os.path.exists(res["video_path"])
        assert res["video_path"].endswith(".mp4")
        assert os.path.exists(res["srt_path"])
        assert os.path.exists(res["vtt_path"])
        assert res["duration"] >= 3.5

        # Clean up
        ProjectStorage.delete_project(p_id)
