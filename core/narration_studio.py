"""
MyVoice Studio - Slide-Wise Narration Studio
Reads generated PowerPoint slides and orchestrates conversational teacher narrations
across English, Tamil, Tanglish, and other supported languages.
"""

from typing import Any, Dict, List, Optional
from core.config import AppConfig
from core.gemini_client import GeminiService
from core.storage import ProjectStorage


class NarrationStudio:
    """Orchestrates slide-wise narration generation with continuity and style control."""

    @classmethod
    def generate_project_narrations(
        cls,
        project_id: str,
        style: Optional[str] = None,
        language: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Generates conversational teaching narration for every slide in the project."""
        project = ProjectStorage.get_project(project_id)
        if not project:
            raise ValueError(f"Project with ID '{project_id}' not found.")

        slides = ProjectStorage.get_slides(project_id)
        if not slides:
            raise ValueError(f"No slides found for project '{project_id}'. Please generate PowerPoint slides first.")

        settings = project.get("settings", {})
        topic = project.get("topic", "")
        chosen_style = style or settings.get("teaching_style", "Friendly Teacher")
        chosen_language = language or settings.get("language", "English")
        duration_minutes = settings.get("duration_minutes", 3)
        chosen_model = model_name or settings.get("model") or AppConfig.get_active_model()

        total_slides = len(slides)
        # Allocate speaking seconds per slide (e.g. 180s total / 6 slides = 30s each)
        target_seconds = max(15, int((duration_minutes * 60) / total_slides))

        narrations_to_save = []
        previous_script = ""

        for slide in slides:
            slide_num = slide.get("slide_number", 1)
            script = GeminiService.generate_slide_narration(
                slide=slide,
                slide_number=slide_num,
                total_slides=total_slides,
                topic=topic,
                style=chosen_style,
                language=chosen_language,
                target_seconds_per_slide=target_seconds,
                previous_narration=previous_script if previous_script else None,
                model_name=chosen_model,
            )
            narrations_to_save.append({
                "slide_number": slide_num,
                "script": script,
            })
            previous_script = script

        # Save to database
        ProjectStorage.save_narrations(project_id, narrations_to_save)
        ProjectStorage.update_project_stage(project_id, "narrations_ready")
        return ProjectStorage.get_narrations(project_id)

    @classmethod
    def regenerate_single_slide_narration(
        cls,
        project_id: str,
        slide_number: int,
        style: Optional[str] = None,
        language: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> str:
        """Regenerates narration for an individual slide while preserving overall project context."""
        project = ProjectStorage.get_project(project_id)
        if not project:
            raise ValueError(f"Project '{project_id}' not found.")

        slides = ProjectStorage.get_slides(project_id)
        target_slide = next((s for s in slides if s["slide_number"] == slide_number), None)
        if not target_slide:
            raise ValueError(f"Slide number {slide_number} not found in project.")

        settings = project.get("settings", {})
        chosen_style = style or settings.get("teaching_style", "Friendly Teacher")
        chosen_language = language or settings.get("language", "English")
        duration_minutes = settings.get("duration_minutes", 3)
        target_seconds = max(15, int((duration_minutes * 60) / max(1, len(slides))))
        chosen_model = model_name or settings.get("model") or AppConfig.get_active_model()

        # Look up previous slide script if available
        narrations = ProjectStorage.get_narrations(project_id)
        prev_narr = next((n["current_script"] for n in narrations if n["slide_number"] == slide_number - 1), None)

        new_script = GeminiService.generate_slide_narration(
            slide=target_slide,
            slide_number=slide_number,
            total_slides=len(slides),
            topic=project.get("topic", ""),
            style=chosen_style,
            language=chosen_language,
            target_seconds_per_slide=target_seconds,
            previous_narration=prev_narr,
            model_name=chosen_model,
        )

        ProjectStorage.update_single_narration(
            project_id=project_id,
            slide_number=slide_number,
            new_script=new_script,
            instruction="Regenerate Slide Narration",
        )
        return new_script
