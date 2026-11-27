"""
Unit tests for PowerPoint Generator and Slide Preview Image Renderer
"""

import os
import tempfile
from pathlib import Path
from PIL import Image
from pptx import Presentation
from core.ppt_generator import PowerPointGenerator, PresentationTheme


def test_theme_retrieval():
    theme = PresentationTheme.get_theme("Classic Tech Blue")
    assert "bg" in theme
    assert "primary" in theme
    assert "secondary" in theme
    assert "pil_bg" in theme


def test_pptx_generation_and_dimensions():
    with tempfile.TemporaryDirectory() as tmp_dir:
        out_file = os.path.join(tmp_dir, "test_presentation.pptx")
        slides_data = [
            {
                "title": "Introduction to AI",
                "bullet_points": ["Neural Networks", "Deep Learning", "Generative AI"],
                "explanation": "Artificial intelligence simulates human cognitive functions.",
                "example": "Recommendation systems on YouTube and Netflix.",
                "definition": "AI: Computational systems capable of intelligent behavior.",
            },
            {
                "title": "Machine Learning Fundamentals",
                "bullet_points": ["Supervised Learning", "Unsupervised Learning", "Reinforcement Learning"],
                "explanation": "Algorithms improve automatically through experience.",
                "example": "Spam filtering in Gmail.",
                "definition": "ML: Subfield of AI focused on learning patterns from data.",
            },
            {
                "title": "Summary & Key Takeaways",
                "bullet_points": ["Understand core paradigms", "Start with simple models", "Build real projects"],
                "references": "MyVoice Studio • https://ai.google.dev",
            },
        ]

        result_path = PowerPointGenerator.create_presentation(
            slides_data=slides_data,
            topic="Artificial Intelligence",
            output_path=out_file,
            theme_name="Classic Tech Blue",
        )

        assert os.path.exists(result_path)
        prs = Presentation(result_path)
        assert len(prs.slides) == 3
        # Verify 16:9 widescreen dimensions (13.333 x 7.5 inches = 12192000 x 6858000 EMUs)
        assert abs(prs.slide_width.inches - 13.333) < 0.01
        assert abs(prs.slide_height.inches - 7.5) < 0.01


def test_slide_image_rendering():
    with tempfile.TemporaryDirectory() as tmp_dir:
        slides_data = [
            {
                "title": "Overview Slide",
                "bullet_points": ["Point A", "Point B"],
                "explanation": "Introductory explanation.",
            },
            {
                "title": "Content Slide",
                "bullet_points": ["Point 1", "Point 2", "Point 3"],
                "example": "Practical real world example.",
                "definition": "Core definition.",
            },
        ]

        images = PowerPointGenerator.render_slide_images(
            slides_data=slides_data,
            topic="Testing Slides",
            output_dir=tmp_dir,
            theme_name="Modern Minimalist",
            width=1920,
            height=1080,
        )

        assert len(images) == 2
        for img_path in images:
            assert os.path.exists(img_path)
            with Image.open(img_path) as im:
                assert im.size == (1920, 1080)
