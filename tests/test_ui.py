"""
Unit tests for Gradio UI initialization and component assembly
"""

import pytest
from ui.app import create_app, build_status_header
from core.storage import ProjectStorage


def test_status_header_html():
    header_html = build_status_header(None)
    assert "MyVoice Studio" in header_html
    assert "Gemini" in header_html
    assert "Stage:" in header_html


def test_gradio_blocks_initialization():
    demo = create_app()
    assert demo is not None
    # Verify blocks contains tabs
    assert len(demo.blocks) > 0
