"""
MyVoice Studio - Audio Generation Studio
Manages slide-wise speech synthesis, audio preview, speed regulation,
and audio asset persistence for video assembly.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional
import numpy as np
import soundfile as sf

from core.storage import ProjectStorage
from core.voice_cloning import VoiceSynthesisEngine


class AudioStudio:
    """Manages slide-by-slide audio generation using cloned or neural voices."""

    @classmethod
    def generate_all_slide_audios(
        cls,
        project_id: str,
        voice_profile_id: Optional[str] = None,
        speed_multiplier: float = 1.0,
        gender: str = "male",
    ) -> List[Dict[str, Any]]:
        """Generates audio for every slide in the project."""
        project = ProjectStorage.get_project(project_id)
        if not project:
            raise ValueError(f"Project '{project_id}' not found.")

        narrations = ProjectStorage.get_narrations(project_id)
        if not narrations:
            raise ValueError(f"No narration scripts found for project '{project_id}'.")

        settings = project.get("settings", {})
        language = settings.get("language", "English")

        p_dir = ProjectStorage.get_project_dir(project_id)
        audio_dir = p_dir / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)

        results = []
        for n in narrations:
            slide_num = n["slide_number"]
            script = n.get("current_script", "").strip()
            if not script:
                script = f"Slide {slide_num} overview."

            out_audio = audio_dir / f"slide_{slide_num:02d}.wav"
            res = VoiceSynthesisEngine.synthesize_speech(
                text=script,
                output_path=str(out_audio),
                language=language,
                gender=gender,
                voice_profile_id=voice_profile_id,
                speed_multiplier=speed_multiplier,
            )

            # Add gentle 0.3s silence padding at the end for natural transition
            cls._append_silence_padding(str(out_audio), pad_duration=0.35)

            # Re-read actual padded duration
            data, sr = sf.read(str(out_audio))
            actual_dur = round(len(data) / float(sr), 2)

            ProjectStorage.update_slide_audio(
                project_id=project_id,
                slide_number=slide_num,
                audio_path=str(out_audio),
                duration=actual_dur,
            )

            results.append({
                "slide_number": slide_num,
                "audio_path": str(out_audio),
                "duration": actual_dur,
                "similarity_score": res.get("similarity_score"),
            })

        ProjectStorage.update_project_stage(project_id, "audio_ready")
        return results

    @classmethod
    def regenerate_slide_audio(
        cls,
        project_id: str,
        slide_number: int,
        voice_profile_id: Optional[str] = None,
        speed_multiplier: float = 1.0,
        gender: str = "male",
    ) -> Dict[str, Any]:
        """Regenerates audio for an individual slide."""
        project = ProjectStorage.get_project(project_id)
        if not project:
            raise ValueError(f"Project '{project_id}' not found.")

        narrations = ProjectStorage.get_narrations(project_id)
        target_n = next((n for n in narrations if n["slide_number"] == slide_number), None)
        if not target_n:
            raise ValueError(f"No narration found for Slide {slide_number}.")

        settings = project.get("settings", {})
        language = settings.get("language", "English")

        p_dir = ProjectStorage.get_project_dir(project_id)
        audio_dir = p_dir / "audio"
        out_audio = audio_dir / f"slide_{slide_number:02d}.wav"

        script = target_n.get("current_script", "").strip() or f"Slide {slide_number} overview."
        res = VoiceSynthesisEngine.synthesize_speech(
            text=script,
            output_path=str(out_audio),
            language=language,
            gender=gender,
            voice_profile_id=voice_profile_id,
            speed_multiplier=speed_multiplier,
        )

        cls._append_silence_padding(str(out_audio), pad_duration=0.35)
        data, sr = sf.read(str(out_audio))
        actual_dur = round(len(data) / float(sr), 2)

        ProjectStorage.update_slide_audio(
            project_id=project_id,
            slide_number=slide_number,
            audio_path=str(out_audio),
            duration=actual_dur,
        )

        return {
            "slide_number": slide_number,
            "audio_path": str(out_audio),
            "duration": actual_dur,
            "similarity_score": res.get("similarity_score"),
        }

    @classmethod
    def _append_silence_padding(cls, audio_path: str, pad_duration: float = 0.35) -> None:
        """Appends smooth digital silence to prevent premature audio cutoff."""
        try:
            data, sr = sf.read(audio_path)
            pad_samples = int(sr * pad_duration)
            if data.ndim > 1:
                silence = np.zeros((pad_samples, data.shape[1]), dtype=data.dtype)
            else:
                silence = np.zeros(pad_samples, dtype=data.dtype)
            padded = np.concatenate([data, silence], axis=0)
            sf.write(audio_path, padded, sr)
        except Exception:
            pass
