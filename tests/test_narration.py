"""
Unit tests for Narration Studio and Conversational Script Editor
"""

from unittest.mock import MagicMock, patch
import pytest
from core.storage import ProjectStorage
from core.narration_studio import NarrationStudio
from core.script_editor import ScriptEditor


@pytest.fixture
def sample_project():
    p_id = ProjectStorage.create_project(
        name="Python Programming Basics",
        topic="Introduction to Python Variables",
        settings={"language": "English", "teaching_style": "Friendly Teacher", "duration_minutes": 2},
    )
    slides = [
        {
            "title": "Welcome to Python",
            "bullet_points": ["Interpreted language", "Easy syntax", "Dynamic typing"],
            "explanation": "Python lets you write clear, readable programs.",
        },
        {
            "title": "Understanding Variables",
            "bullet_points": ["Integers", "Strings", "Booleans"],
            "explanation": "Variables store data values in memory.",
        },
    ]
    ProjectStorage.save_slides(p_id, slides)
    yield p_id
    ProjectStorage.delete_project(p_id)


@patch("core.narration_studio.GeminiService.generate_slide_narration")
def test_narration_generation_pipeline(mock_generate, sample_project):
    mock_generate.side_effect = [
        "Hello everyone! Welcome to Python programming.",
        "Now let's explore variables and how they store data.",
    ]

    narrations = NarrationStudio.generate_project_narrations(sample_project)
    assert len(narrations) == 2
    assert narrations[0]["slide_number"] == 1
    assert "Hello everyone!" in narrations[0]["current_script"]
    assert narrations[1]["slide_number"] == 2


@patch("core.script_editor.GeminiService.edit_script_conversational")
def test_script_editor_conversational_flow(mock_edit, sample_project):
    # Set up initial narration
    ProjectStorage.save_narrations(
        sample_project,
        [
            {"slide_number": 1, "script": "Intro script"},
            {"slide_number": 2, "script": "Variables script"},
        ],
    )

    mock_edit.return_value = "Vanakkam! Today we are learning Python in Tanglish."

    res = ScriptEditor.apply_conversational_edit(
        project_id=sample_project,
        slide_number=1,
        user_instruction="Explain in Tanglish",
    )

    assert res["slide_number"] == 1
    assert "Vanakkam" in res["revised_script"]

    # Verify version history
    history = ScriptEditor.get_slide_history(sample_project, 1)
    assert len(history) >= 2
    assert history[0]["instruction"] == "Explain in Tanglish"

    # Approve all
    ScriptEditor.approve_all(sample_project)
    narrs = ProjectStorage.get_narrations(sample_project)
    assert all(n["is_approved"] == 1 for n in narrs)
