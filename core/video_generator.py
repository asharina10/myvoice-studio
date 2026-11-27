"""
MyVoice Studio - Video Generator & Subtitle Pipeline
Combines slide graphics, voice narration, SRT/VTT subtitles, and optional background music
into a high-definition YouTube-ready MP4 using FFmpeg.
"""

import math
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
import soundfile as sf
import numpy as np

from core.ppt_generator import PowerPointGenerator
from core.storage import ProjectStorage


def get_ffmpeg_binary() -> str:
    """Finds ffmpeg binary in PATH, local ./bin directory, or Windows locations."""
    which_ffmpeg = shutil.which("ffmpeg")
    if which_ffmpeg:
        return which_ffmpeg

    # Check local bin directory (common on Render / Linux containers)
    local_bin = Path(__file__).resolve().parent.parent / "bin"
    if (local_bin / "ffmpeg").exists():
        return str(local_bin / "ffmpeg")
    if (local_bin / "ffmpeg.exe").exists():
        return str(local_bin / "ffmpeg.exe")

    # Common local winget install directories on Windows
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        Path(local_app_data) / "Microsoft" / "WinGet" / "Packages",
        Path("C:/ProgramData/chocolatey/bin"),
    ]
    for c in candidates:
        if c.exists():
            matches = list(c.glob("**/ffmpeg.exe"))
            if matches:
                return str(matches[0])

    return "ffmpeg"


class SubtitleGenerator:
    """Generates standard SRT and WebVTT subtitles synchronized with slide audio."""

    @staticmethod
    def _format_srt_time(seconds: float) -> str:
        hrs = int(seconds // 3600)
        mins = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int(round((seconds - int(seconds)) * 1000))
        return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"

    @staticmethod
    def _format_vtt_time(seconds: float) -> str:
        hrs = int(seconds // 3600)
        mins = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int(round((seconds - int(seconds)) * 1000))
        return f"{hrs:02d}:{mins:02d}:{secs:02d}.{millis:03d}"

    @classmethod
    def generate_subtitles(
        cls,
        timed_slides: List[Dict[str, Any]],
        srt_path: str,
        vtt_path: str,
    ) -> Tuple[str, str]:
        """
        Creates SRT and VTT subtitles from list of dicts with:
        {'slide_number': int, 'script': str, 'start_time': float, 'duration': float}
        """
        srt_lines = []
        vtt_lines = ["WEBVTT\n\n"]
        counter = 1

        for s in timed_slides:
            script = s.get("script", "").strip()
            if not script:
                continue

            start_t = s["start_time"]
            total_dur = max(1.0, s["duration"])

            # Break script into readable phrases (approx 6-10 words per subtitle block)
            words = script.split()
            chunk_size = 8
            chunks = [" ".join(words[i : i + chunk_size]) for i in range(0, len(words), chunk_size)]
            if not chunks:
                chunks = [script]

            chunk_dur = total_dur / float(len(chunks))
            for i, chunk in enumerate(chunks):
                c_start = start_t + (i * chunk_dur)
                c_end = min(start_t + total_dur, c_start + chunk_dur)

                # SRT block
                srt_lines.append(f"{counter}\n{cls._format_srt_time(c_start)} --> {cls._format_srt_time(c_end)}\n{chunk}\n\n")

                # VTT block
                vtt_lines.append(f"{cls._format_vtt_time(c_start)} --> {cls._format_vtt_time(c_end)}\n{chunk}\n\n")

                counter += 1

        Path(srt_path).parent.mkdir(parents=True, exist_ok=True)
        Path(srt_path).write_text("".join(srt_lines), encoding="utf-8")
        Path(vtt_path).write_text("".join(vtt_lines), encoding="utf-8")

        return srt_path, vtt_path


class VideoGenerator:
    """Combines slide graphics, voice narration, subtitles, and music into final MP4."""

    @classmethod
    def create_ambient_music_track(cls, output_path: str, duration_sec: float) -> str:
        """Generates a pleasant, subtle ambient chord drone for background music."""
        sr = 44100
        total_samples = int(sr * duration_sec)
        t = np.linspace(0, duration_sec, total_samples, endpoint=False)

        # Gentle warm harmonic chords (C major chord: C3, G3, E4, B4)
        c3 = 130.81
        g3 = 196.00
        e4 = 329.63
        b4 = 493.88

        chord = (
            0.12 * np.sin(2 * np.pi * c3 * t)
            + 0.08 * np.sin(2 * np.pi * g3 * t)
            + 0.06 * np.sin(2 * np.pi * e4 * t)
            + 0.04 * np.sin(2 * np.pi * b4 * t)
        )

        # Slow breathing amplitude modulation (0.1 Hz)
        mod = 0.5 + 0.5 * np.sin(2 * np.pi * 0.08 * t)
        ambient = (chord * mod).astype(np.float32)

        # Fade in first 2s, fade out last 3s
        fade_in = min(int(sr * 2.0), total_samples)
        fade_out = min(int(sr * 3.0), total_samples)
        ambient[:fade_in] *= np.linspace(0, 1, fade_in)
        ambient[-fade_out:] *= np.linspace(1, 0, fade_out)

        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        sf.write(output_path, ambient, sr)
        return output_path

    @classmethod
    def render_project_video(
        cls,
        project_id: str,
        resolution: str = "1080p",
        include_music: bool = False,
        music_volume_db: float = -24.0,
        burn_subtitles: bool = False,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> Dict[str, Any]:
        """Assembles PowerPoint slides, narration audio, and subtitles into YouTube MP4."""
        ffmpeg_bin = get_ffmpeg_binary()

        project = ProjectStorage.get_project(project_id)
        if not project:
            raise ValueError(f"Project '{project_id}' not found.")

        slides = ProjectStorage.get_slides(project_id)
        if not slides:
            raise ValueError("No slides found in project.")

        narrations = ProjectStorage.get_narrations(project_id)
        if not narrations:
            raise ValueError("No narrations found in project.")

        p_dir = ProjectStorage.get_project_dir(project_id)
        video_dir = p_dir / "video"
        img_dir = p_dir / "slides_img"
        sub_dir = p_dir / "subtitles"
        video_dir.mkdir(parents=True, exist_ok=True)

        if progress_callback:
            progress_callback(0.1, "Preparing slide graphics and timing...")

        # 1. Ensure slide images are rendered
        slide_images = sorted(list(img_dir.glob("slide_*.png")))
        if len(slide_images) < len(slides):
            PowerPointGenerator.render_slide_images(
                slides_data=slides,
                topic=project.get("topic", ""),
                output_dir=str(img_dir),
                width=1920 if resolution == "1080p" else 1280,
                height=1080 if resolution == "1080p" else 720,
            )
            slide_images = sorted(list(img_dir.glob("slide_*.png")))

        # 2. Collect audio files and calculate timelines
        timed_slides = []
        current_time = 0.0
        slide_video_segments = []

        temp_seg_dir = video_dir / "temp_segments"
        temp_seg_dir.mkdir(parents=True, exist_ok=True)

        total_slides = len(slides)
        for idx, s in enumerate(slides, start=1):
            n = next((item for item in narrations if item["slide_number"] == idx), None)
            audio_path = n.get("audio_path") if n else None

            # Fallback if audio doesn't exist: generate 3s silent WAV
            if not audio_path or not Path(audio_path).exists():
                fallback_wav = temp_seg_dir / f"silent_slide_{idx}.wav"
                sf.write(str(fallback_wav), np.zeros(24000 * 3, dtype=np.float32), 24000)
                audio_path = str(fallback_wav)
                audio_dur = 3.0
            else:
                a_data, a_sr = sf.read(audio_path)
                audio_dur = max(1.0, round(len(a_data) / float(a_sr), 2))

            img_path = img_dir / f"slide_{idx:02d}.png"
            if not img_path.exists() and slide_images:
                img_path = slide_images[min(idx - 1, len(slide_images) - 1)]

            timed_slides.append({
                "slide_number": idx,
                "script": n.get("current_script", "") if n else "",
                "start_time": current_time,
                "duration": audio_dur,
                "audio_path": str(audio_path),
                "image_path": str(img_path),
            })
            current_time += audio_dur

        # 3. Generate subtitles
        if progress_callback:
            progress_callback(0.25, "Generating synchronized subtitles (SRT / VTT)...")

        srt_file = sub_dir / f"{project_id}_subtitles.srt"
        vtt_file = sub_dir / f"{project_id}_subtitles.vtt"
        SubtitleGenerator.generate_subtitles(timed_slides, str(srt_file), str(vtt_file))

        # 4. Render individual slide video segments
        total_duration = current_time
        res_w = 1920 if resolution == "1080p" else 1280
        res_h = 1080 if resolution == "1080p" else 720

        for i, item in enumerate(timed_slides):
            seg_out = temp_seg_dir / f"seg_{item['slide_number']:02d}.mp4"
            slide_video_segments.append(str(seg_out))

            if progress_callback:
                progress_callback(0.3 + (0.4 * (i / total_slides)), f"Rendering slide {item['slide_number']} of {total_slides}...")

            # FFmpeg command to turn slide image + narration audio into MP4 segment
            cmd = [
                ffmpeg_bin,
                "-y",
                "-loop", "1",
                "-i", item["image_path"],
                "-i", item["audio_path"],
                "-c:v", "libx264",
                "-tune", "stillimage",
                "-c:a", "aac",
                "-b:a", "192k",
                "-pix_fmt", "yuv420p",
                "-s", f"{res_w}x{res_h}",
                "-shortest",
                str(seg_out),
            ]
            subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)

        # 5. Concatenate segments into full video
        if progress_callback:
            progress_callback(0.75, "Concatenating video segments...")

        concat_list_file = temp_seg_dir / "concat_list.txt"
        with open(concat_list_file, "w", encoding="utf-8") as f:
            for seg in slide_video_segments:
                f.write(f"file '{Path(seg).as_posix()}'\n")

        raw_combined = temp_seg_dir / "combined_raw.mp4"
        cmd_concat = [
            ffmpeg_bin,
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_list_file),
            "-c", "copy",
            str(raw_combined),
        ]
        subprocess.run(cmd_concat, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)

        # 6. Optional: Mix background music
        final_mp4_name = f"{project.get('name', 'video').replace(' ', '_')}_{resolution}.mp4"
        final_mp4_path = video_dir / final_mp4_name

        if include_music:
            if progress_callback:
                progress_callback(0.85, "Mixing subtle background study music...")

            bg_music_wav = temp_seg_dir / "ambient_music.wav"
            cls.create_ambient_music_track(str(bg_music_wav), duration_sec=total_duration + 1.0)

            # Mix voice with background music (-24dB music volume)
            music_vol_linear = 10 ** (music_volume_db / 20.0)
            cmd_mix = [
                ffmpeg_bin,
                "-y",
                "-i", str(raw_combined),
                "-i", str(bg_music_wav),
                "-filter_complex",
                f"[1:a]volume={music_vol_linear:.4f}[music];[0:a][music]amix=inputs=2:duration=first:dropout_transition=2[aout]",
                "-map", "0:v",
                "-map", "[aout]",
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k",
                str(final_mp4_path),
            ]
            subprocess.run(cmd_mix, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        else:
            shutil.copy2(str(raw_combined), str(final_mp4_path))

        # 7. Record in database
        ProjectStorage.save_video_artifact(
            project_id=project_id,
            video_path=str(final_mp4_path),
            srt_path=str(srt_file),
            vtt_path=str(vtt_file),
            duration=round(total_duration, 2),
            resolution=resolution,
        )
        ProjectStorage.update_project_stage(project_id, "completed")

        if progress_callback:
            progress_callback(1.0, "Video export complete! Ready to preview and download.")

        return {
            "video_path": str(final_mp4_path),
            "srt_path": str(srt_file),
            "vtt_path": str(vtt_file),
            "duration": round(total_duration, 2),
            "resolution": resolution,
            "total_slides": total_slides,
        }
