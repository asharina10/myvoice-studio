"""
MyVoice Studio - Conversational Script Editor
Provides targeted, instruction-based editing of narration scripts per slide,
with checkpointed version history, undo capability, and final narration approval.
"""

from typing import Any, Dict, List, Optional
from core.config import AppConfig
from core.gemini_client import GeminiService
from core.storage import ProjectStorage


class ScriptEditor:
    """Manages conversational refinements and version tracking for slide scripts."""

    @classmethod
    def apply_conversational_edit(
        cls,
        project_id: str,
        slide_number: int,
        user_instruction: str,
        model_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Applies a conversational modification instruction to a specific slide narration.
        Examples:
        - 'Explain this more simply for beginners'
        - 'Add a real-world example about smart devices'
        - 'Translate and explain in Tanglish'
        - 'Make it sound like an energetic classroom teacher'
        - 'Add a smooth transition to the next slide'
        """
        project = ProjectStorage.get_project(project_id)
        if not project:
            raise ValueError(f"Project '{project_id}' not found.")

        slides = ProjectStorage.get_slides(project_id)
        target_slide = next((s for s in slides if s["slide_number"] == slide_number), None)
        if not target_slide:
            raise ValueError(f"Slide {slide_number} not found.")

        narrations = ProjectStorage.get_narrations(project_id)
        target_narration = next((n for n in narrations if n["slide_number"] == slide_number), None)
        if not target_narration:
            raise ValueError(f"No existing narration found for Slide {slide_number}. Please generate initial narrations first.")

        current_script = target_narration.get("current_script", "")
        settings = project.get("settings", {})
        style = settings.get("teaching_style", "Friendly Teacher")
        language = settings.get("language", "English")
        chosen_model = model_name or settings.get("model") or AppConfig.get_active_model()

        # Refine script using Gemini
        revised_script = GeminiService.edit_script_conversational(
            current_script=current_script,
            user_instruction=user_instruction,
            slide_info=target_slide,
            style=style,
            language=language,
            model_name=chosen_model,
        )

        # Record in database with version history
        ProjectStorage.update_single_narration(
            project_id=project_id,
            slide_number=slide_number,
            new_script=revised_script,
            instruction=user_instruction,
        )

        versions = ProjectStorage.get_script_versions(project_id, slide_number)

        return {
            "slide_number": slide_number,
            "original_script": target_narration.get("original_script", ""),
            "revised_script": revised_script,
            "versions": versions,
        }

    @classmethod
    def manual_save_script(cls, project_id: str, slide_number: int, script_text: str) -> None:
        """Saves a direct manual edit made by the user."""
        ProjectStorage.update_single_narration(
            project_id=project_id,
            slide_number=slide_number,
            new_script=script_text.strip(),
            instruction="Manual User Edit",
        )

    @classmethod
    def get_slide_history(cls, project_id: str, slide_number: int) -> List[Dict[str, Any]]:
        """Retrieves all version history entries for a slide."""
        return ProjectStorage.get_script_versions(project_id, slide_number)

    @classmethod
    def approve_all(cls, project_id: str) -> None:
        """Approves all slide narrations and updates stage to narrations_approved."""
        ProjectStorage.approve_all_narrations(project_id)
        ProjectStorage.update_project_stage(project_id, "narrations_approved")
