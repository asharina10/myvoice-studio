"""
MyVoice Studio - Complete Professional Web Dashboard
10-Tab Navigation covering the full Topic-to-YouTube Video workflow with Voice Cloning.
"""

import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional
import gradio as gr

from core.config import AppConfig
from core.gemini_client import GeminiService
from core.storage import ProjectStorage
from core.ppt_generator import PowerPointGenerator, PresentationTheme
from core.narration_studio import NarrationStudio
from core.script_editor import ScriptEditor
from core.voice_cloning import (
    AudioValidator,
    VoiceModelEvaluator,
    VoiceProfileManager,
    VoiceSynthesisEngine,
)
from core.audio_studio import AudioStudio
from core.video_generator import VideoGenerator


# Global session state helpers
def get_current_project(project_id: Optional[str]) -> Optional[Dict[str, Any]]:
    if not project_id:
        projects = ProjectStorage.list_projects()
        return projects[0] if projects else None
    return ProjectStorage.get_project(project_id)


def build_status_header(project_id: Optional[str]) -> str:
    """Generates the HTML dashboard status bar."""
    p = get_current_project(project_id)
    api_key = AppConfig.get_api_key()
    api_connected = "🟢 Connected" if bool(api_key) else "🔴 Not Configured"
    active_model = AppConfig.get_active_model()

    p_name = p["name"] if p else "No Active Project"
    stage = p.get("current_stage", "Ready").replace("_", " ").title() if p else "Ready"
    slides = ProjectStorage.get_slides(p["id"]) if p else []
    slide_count = f"{len(slides)} Slides" if slides else "0 Slides"

    # Stage color badge
    stage_colors = {
        "Topic": "#3b82f6",
        "Slides Ready": "#8b5cf6",
        "Narrations Ready": "#ec4899",
        "Narrations Approved": "#10b981",
        "Audio Ready": "#f59e0b",
        "Completed": "#059669",
    }
    stage_color = stage_colors.get(stage, "#64748b")

    html = f"""
    <div style="background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%); padding: 18px 24px; border-radius: 12px; margin-bottom: 20px; color: white; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.1);">
        <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;">
            <div>
                <div style="display: flex; align-items: center; gap: 10px;">
                    <span style="font-size: 26px;">🎙️</span>
                    <h1 style="margin: 0; font-size: 22px; font-weight: 700; color: #f8fafc; letter-spacing: -0.5px;">MyVoice Studio</h1>
                    <span style="background: #2563eb; color: white; font-size: 11px; font-weight: 600; padding: 3px 8px; border-radius: 9999px;">AI Video Creator</span>
                </div>
                <div style="color: #94a3b8; font-size: 13px; margin-top: 4px;">Topic → Presentation → Personal Voice Narration → YouTube MP4 Video</div>
            </div>
            <div style="display: flex; align-items: center; gap: 16px; flex-wrap: wrap;">
                <div style="background: #1e293b; border: 1px solid #334155; padding: 6px 14px; border-radius: 8px; font-size: 13px;">
                    <span style="color: #94a3b8;">Project:</span> <strong style="color: #38bdf8;">{p_name[:24]}</strong>
                </div>
                <div style="background: #1e293b; border: 1px solid #334155; padding: 6px 14px; border-radius: 8px; font-size: 13px;">
                    <span style="color: #94a3b8;">Stage:</span> <span style="background: {stage_color}; color: white; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 600;">{stage}</span>
                </div>
                <div style="background: #1e293b; border: 1px solid #334155; padding: 6px 14px; border-radius: 8px; font-size: 13px;">
                    <span style="color: #94a3b8;">Gemini:</span> <strong>{api_connected}</strong>
                </div>
                <div style="background: #1e293b; border: 1px solid #334155; padding: 6px 14px; border-radius: 8px; font-size: 13px;">
                    <span style="color: #94a3b8;">Model:</span> <strong style="color: #cbd5e1;">{active_model}</strong>
                </div>
                <div style="background: #1e293b; border: 1px solid #334155; padding: 6px 14px; border-radius: 8px; font-size: 13px;">
                    <span style="color: #94a3b8;">Slides:</span> <strong style="color: #34d399;">{slide_count}</strong>
                </div>
            </div>
        </div>
    </div>
    """
    return html


def create_app() -> gr.Blocks:
    """Builds the complete Gradio Blocks application."""

    with gr.Blocks(title="MyVoice Studio - AI Video Creator") as demo:
        # State variables
        current_project_id = gr.State(value="")

        # Real-time Header Dashboard
        status_bar = gr.HTML(value=build_status_header(None))

        with gr.Tabs() as tabs:
            # -------------------------------------------------------------
            # TAB 1: CREATE NEW VIDEO
            # -------------------------------------------------------------
            with gr.TabItem("1. Create New Video", id="tab_create"):
                gr.Markdown("### 🎯 Enter Educational Topic & Customize Video Parameters")
                with gr.Row():
                    with gr.Column(scale=2):
                        topic_input = gr.Textbox(
                            label="Topic Name *",
                            placeholder="e.g. Introduction to Quantum Computing, How Photosynthesis Works, Machine Learning 101",
                            lines=1,
                        )
                        key_points_input = gr.Textbox(
                            label="Specific Key Points or Subtopics (Optional)",
                            placeholder="e.g. Superposition, Quantum Entanglement, Qubits vs Classical bits, Real world quantum computers",
                            lines=2,
                        )
                        with gr.Row():
                            target_audience = gr.Dropdown(
                                label="Target Audience",
                                choices=["General Students", "College / Engineering Students", "School Kids (Ages 10-15)", "Professionals / Beginners", "Tech Enthusiasts"],
                                value="College / Engineering Students",
                            )
                            difficulty_level = gr.Dropdown(
                                label="Difficulty Level",
                                choices=["Beginner", "Intermediate", "Advanced"],
                                value="Beginner",
                            )

                    with gr.Column(scale=1):
                        language_select = gr.Dropdown(
                            label="Presentation & Voice Language",
                            choices=AppConfig.SUPPORTED_LANGUAGES,
                            value=AppConfig.get_defaults()["language"],
                        )
                        teaching_style_select = gr.Dropdown(
                            label="Teaching Style",
                            choices=AppConfig.TEACHING_STYLES,
                            value=AppConfig.get_defaults()["teaching_style"],
                        )
                        with gr.Row():
                            num_slides = gr.Slider(
                                label="Slide Count",
                                minimum=3,
                                maximum=12,
                                step=1,
                                value=AppConfig.get_defaults()["slide_count"],
                            )
                            target_duration = gr.Slider(
                                label="Video Duration (Minutes)",
                                minimum=1,
                                maximum=10,
                                step=1,
                                value=AppConfig.get_defaults()["duration_minutes"],
                            )

                with gr.Row():
                    create_btn = gr.Button("🚀 Generate PowerPoint & Lesson Content", variant="primary", size="lg")

                create_feedback = gr.Markdown("Ready to generate. Enter a topic and click the button above.")

            # -------------------------------------------------------------
            # TAB 2: POWERPOINT GENERATOR
            # -------------------------------------------------------------
            with gr.TabItem("2. PowerPoint Generator", id="tab_ppt"):
                gr.Markdown("### 📊 PowerPoint Slide Visualizer & PPTX Download")
                with gr.Row():
                    with gr.Column(scale=2):
                        slide_gallery = gr.Gallery(
                            label="Slide Preview Deck (1920x1080 High-Definition)",
                            show_label=True,
                            columns=2,
                            rows=2,
                            height=520,
                            object_fit="contain",
                        )
                    with gr.Column(scale=1):
                        gr.Markdown("#### Presentation Options")
                        theme_dropdown = gr.Dropdown(
                            label="Visual Theme",
                            choices=["Classic Tech Blue", "Modern Minimalist", "Deep Academic"],
                            value="Classic Tech Blue",
                        )
                        re_render_btn = gr.Button("🎨 Apply Theme & Re-render Slides", variant="secondary")
                        download_pptx_btn = gr.File(label="Download Editable PowerPoint File (.pptx)")
                        ppt_feedback = gr.Markdown("")

            # -------------------------------------------------------------
            # TAB 3: NARRATION STUDIO
            # -------------------------------------------------------------
            with gr.TabItem("3. Narration Studio", id="tab_narration"):
                gr.Markdown("### 🎙️ Slide-Wise Conversational Teaching Narration")
                with gr.Row():
                    narrate_btn = gr.Button("✨ Generate Narration for All Slides", variant="primary")
                    regen_single_btn = gr.Button("🔄 Regenerate Selected Slide Narration")
                    slide_select_dropdown = gr.Dropdown(label="Select Slide to Inspect/Edit", choices=["Slide 1"], value="Slide 1")

                with gr.Row():
                    with gr.Column(scale=2):
                        slide_narration_box = gr.Textbox(
                            label="Slide Narration Script (Conversational Teacher Speech)",
                            lines=6,
                        )
                    with gr.Column(scale=1):
                        slide_context_display = gr.Markdown("### Slide Details\nGenerate slides to view context.")
                        narration_stats = gr.Markdown("**Estimated Duration:** 0s | **Word Count:** 0 words")
                        slide_mic_recording = gr.Audio(
                            label="🎙️ Record Narration with Microphone (Voice Memo)",
                            sources=["microphone", "upload"],
                            type="filepath",
                        )

            # -------------------------------------------------------------
            # TAB 4: SCRIPT EDITOR
            # -------------------------------------------------------------
            with gr.TabItem("4. Script Editor", id="tab_editor"):
                gr.Markdown("### 💬 Conversational Script Refinement & Chat Editor")
                with gr.Row():
                    with gr.Column(scale=2):
                        gr.Markdown("#### Chat with AI to Refine Narration")
                        chat_instruction = gr.Textbox(
                            label="Instruction for Selected Slide",
                            placeholder="e.g. Explain this more simply, add a real-world example, make it sound like classroom teaching...",
                            lines=2,
                        )
                        with gr.Row():
                            quick_btn_simple = gr.Button("💡 Explain More Simply", size="sm")
                            quick_btn_example = gr.Button("🌍 Add Real-World Example", size="sm")
                            quick_btn_tanglish = gr.Button("🇮🇳 Explain in Tanglish", size="sm")
                            quick_btn_transition = gr.Button("➡️ Add Slide Transition", size="sm")

                        apply_edit_btn = gr.Button("⚡ Apply AI Edit to Script", variant="primary")

                        with gr.Row():
                            orig_script_view = gr.Textbox(label="Original / Previous Script", lines=4, interactive=False)
                            revised_script_view = gr.Textbox(label="Revised Script (Live Editable)", lines=4, interactive=True)

                        with gr.Row():
                            save_script_btn = gr.Button("💾 Save Manual Edits", variant="secondary")
                            approve_all_btn = gr.Button("✅ Approve All Scripts for Audio Synthesis", variant="primary")

                    with gr.Column(scale=1):
                        gr.Markdown("#### Version History Checkpoints")
                        version_history_list = gr.Dataframe(
                            headers=["Version", "Instruction", "Timestamp"],
                            datatype=["number", "str", "str"],
                            interactive=False,
                        )
                        editor_feedback = gr.Markdown("Ready to edit.")

            # -------------------------------------------------------------
            # TAB 5: MY VOICE PROFILES
            # -------------------------------------------------------------
            with gr.TabItem("5. My Voice Profiles", id="tab_voice"):
                gr.Markdown("### 🎤 Personal Voice Profiles & Voice Cloning")
                with gr.Row():
                    with gr.Column(scale=1):
                        gr.Markdown("#### 1. Upload or Record Your Voice Sample")
                        voice_name_input = gr.Textbox(label="Voice Profile Name", placeholder="e.g. My Teaching Voice - Quiet Room")
                        voice_notes_input = gr.Textbox(label="Notes / Tone", placeholder="e.g. Energetic classroom lecture tone", lines=1)

                        voice_audio_input = gr.Audio(
                            label="Voice Recording (Upload WAV/MP3 or Record via Mic)",
                            sources=["upload", "microphone"],
                            type="filepath",
                        )
                        validate_audio_btn = gr.Button("🔍 Validate Audio Quality & SNR")
                        audio_validation_output = gr.JSON(label="Audio Validation Report")
                        create_profile_btn = gr.Button("💾 Create Reusable Voice Profile", variant="primary")

                    with gr.Column(scale=1):
                        gr.Markdown("#### 2. Saved Voice Profiles")
                        saved_profiles_df = gr.Dataframe(
                            headers=["ID", "Name", "Duration", "Sample Rate", "Quality Score", "Created At"],
                            datatype=["str", "str", "str", "number", "str", "str"],
                            interactive=False,
                        )
                        with gr.Row():
                            profile_selector = gr.Dropdown(label="Select Profile", choices=[])
                            preview_profile_audio = gr.Audio(label="Preview Profile Audio", interactive=False)
                        delete_profile_btn = gr.Button("🗑️ Delete Selected Profile", variant="stop", size="sm")

                with gr.Accordion("🔬 Technical Evaluation: Voice Cloning Models & Similarity Benchmark", open=False):
                    eval_data = VoiceModelEvaluator.get_evaluation_report()
                    gr.Markdown("#### Technical Comparison Matrix")
                    models_table = [
                        [m["name"], m["architecture"], m["speaker_similarity"], m["tamil_pronunciation"], m["tanglish_support"], m["hardware_requirements"], m["licensing"]]
                        for m in eval_data["models"]
                    ]
                    gr.Dataframe(
                        headers=["Model Name", "Architecture", "Speaker Similarity", "Tamil Pronunciation", "Tanglish Support", "Hardware / GPU", "License"],
                        value=models_table,
                        interactive=False,
                    )
                    gr.Markdown(f"**Speaker Embedding Cosine Similarity:** {eval_data['similarity_explanation']['cosine_similarity']}")
                    gr.Markdown(f"**Human Perceived Similarity:** {eval_data['similarity_explanation']['perceived_similarity']}")
                    gr.Markdown("**Tips for Achieving 90–95% Similarity:**\n" + "\n".join(f"- {tip}" for tip in eval_data['similarity_explanation']['actionable_tips']))

            # -------------------------------------------------------------
            # TAB 6: AUDIO PREVIEW
            # -------------------------------------------------------------
            with gr.TabItem("6. Audio Preview", id="tab_audio"):
                gr.Markdown("### 🎧 Slide-by-Slide Narration Audio Studio")
                with gr.Row():
                    with gr.Column(scale=1):
                        active_voice_selector = gr.Dropdown(
                            label="Voice Persona / Profile",
                            choices=["Default Indian Male (Prabhat)", "Default Indian Female (Neerja)", "Default Tamil Male (Valluvar)", "Default Tamil Female (Pallavi)"],
                            value="Default Indian Male (Prabhat)",
                        )
                        speech_speed = gr.Slider(label="Speech Speed (Multiplier)", minimum=0.8, maximum=1.3, step=0.05, value=1.0)
                        gender_radio = gr.Radio(label="Voice Gender Preference", choices=["Male", "Female"], value="Male")
                        gen_all_audio_btn = gr.Button("🎙️ Generate Audio for All Slides", variant="primary", size="lg")
                        audio_feedback = gr.Markdown("Ready to synthesize.")

                    with gr.Column(scale=2):
                        audio_slide_selector = gr.Dropdown(label="Choose Slide to Listen", choices=["Slide 1"], value="Slide 1")
                        single_slide_player = gr.Audio(label="Slide Narration Audio Player", interactive=False)
                        with gr.Row():
                            regen_slide_audio_btn = gr.Button("🔄 Regenerate This Slide's Audio", size="sm")
                        slide_audio_info = gr.Markdown("**Slide Audio Duration:** 0s | **Similarity Score:** N/A")

            # -------------------------------------------------------------
            # TAB 7: VIDEO PREVIEW
            # -------------------------------------------------------------
            with gr.TabItem("7. Video Preview", id="tab_video"):
                gr.Markdown("### 🎬 Video Preview & YouTube MP4 Renderer")
                with gr.Row():
                    with gr.Column(scale=1):
                        video_resolution = gr.Radio(label="Video Resolution", choices=["1080p (Full HD)", "720p (HD)"], value="1080p (Full HD)")
                        aspect_ratio = gr.Radio(label="Aspect Ratio", choices=["16:9 (YouTube Standard)", "9:16 (Shorts/Reels)"], value="16:9 (YouTube Standard)")
                        music_toggle = gr.Checkbox(label="Add Ambient Background Study Music", value=True)
                        music_volume = gr.Slider(label="Music Volume (dB ducking)", minimum=-36.0, maximum=-16.0, step=2.0, value=-24.0)
                        render_video_btn = gr.Button("🎥 Render YouTube-Ready MP4 Video", variant="primary", size="lg")
                        video_render_status = gr.Markdown("Ready to render.")

                    with gr.Column(scale=2):
                        final_video_player = gr.Video(label="Final Synchronized Video Preview", height=420)
                        with gr.Row():
                            download_video_direct = gr.File(label="Download MP4 Video")

            # -------------------------------------------------------------
            # TAB 8: MY PROJECTS
            # -------------------------------------------------------------
            with gr.TabItem("8. My Projects", id="tab_projects"):
                gr.Markdown("### 📁 Saved Projects Library (SQLite Persisted)")
                projects_table = gr.Dataframe(
                    headers=["Project ID", "Name", "Topic", "Stage", "Updated At"],
                    datatype=["str", "str", "str", "str", "str"],
                    interactive=False,
                )
                with gr.Row():
                    selected_project_dropdown = gr.Dropdown(label="Select Project to Open or Manage", choices=[])
                    open_project_btn = gr.Button("📂 Reopen Selected Project", variant="primary")
                    rename_name_input = gr.Textbox(label="New Project Name", placeholder="e.g. Machine Learning Masterclass")
                    rename_project_btn = gr.Button("✏️ Rename")
                    delete_project_btn = gr.Button("🗑️ Delete", variant="stop")
                projects_feedback = gr.Markdown("")

            # -------------------------------------------------------------
            # TAB 9: DOWNLOAD CENTER
            # -------------------------------------------------------------
            with gr.TabItem("9. Download Center", id="tab_downloads"):
                gr.Markdown("### 📦 Export & Download Center")
                with gr.Row():
                    dl_video = gr.File(label="Final MP4 Video (YouTube-Ready 1080p)")
                    dl_pptx = gr.File(label="Editable PowerPoint (.pptx)")
                with gr.Row():
                    dl_srt = gr.File(label="Subtitles File (.srt)")
                    dl_vtt = gr.File(label="WebVTT Subtitles (.vtt)")
                with gr.Row():
                    refresh_downloads_btn = gr.Button("🔄 Refresh Download Files", variant="secondary")

            # -------------------------------------------------------------
            # TAB 10: SETTINGS
            # -------------------------------------------------------------
            with gr.TabItem("10. Settings", id="tab_settings"):
                gr.Markdown("### ⚙️ Gemini API Configuration & System Settings")
                with gr.Row():
                    with gr.Column(scale=2):
                        api_key_box = gr.Textbox(
                            label="Gemini API Key",
                            placeholder="Enter your Gemini API key from Google AI Studio (stored securely in local .env)",
                            type="password",
                            value=AppConfig.get_api_key(),
                        )
                        with gr.Row():
                            save_key_btn = gr.Button("💾 Save API Key to .env", variant="primary")
                            test_key_btn = gr.Button("🧪 Test Gemini Connection & Discover Models")
                            clear_key_btn = gr.Button("🗑️ Clear Stored API Key", variant="stop")

                        with gr.Row():
                            model_dropdown = gr.Dropdown(
                                label="Active Gemini Model (Dynamically Discovered)",
                                choices=AppConfig.DEFAULT_FLASH_MODELS,
                                value=AppConfig.get_active_model(),
                            )
                            set_model_btn = gr.Button("Set Active Model")

                        api_test_status = gr.Markdown("Enter your API key and click 'Test Connection' to verify.")

                    with gr.Column(scale=1):
                        gr.Markdown("#### Default Generation Preferences")
                        default_lang = gr.Dropdown(label="Default Language", choices=AppConfig.SUPPORTED_LANGUAGES, value=AppConfig.get_defaults()["language"])
                        default_style = gr.Dropdown(label="Default Style", choices=AppConfig.TEACHING_STYLES, value=AppConfig.get_defaults()["teaching_style"])
                        default_dur = gr.Slider(label="Default Duration (Minutes)", minimum=1, maximum=10, step=1, value=AppConfig.get_defaults()["duration_minutes"])
                        default_slides = gr.Slider(label="Default Slide Count", minimum=3, maximum=12, step=1, value=AppConfig.get_defaults()["slide_count"])
                        save_defaults_btn = gr.Button("💾 Save Default Preferences", variant="secondary")
                        settings_feedback = gr.Markdown("")

        # -------------------------------------------------------------
        # EVENT HANDLERS & LOGIC
        # -------------------------------------------------------------

        # Tab 1: Create Video Pipeline
        def handle_create_project(topic, key_points, audience, diff, lang, style, slides_cnt, duration, current_id):
            if not topic or not topic.strip():
                return None, gr.update(), "⚠️ Please enter a topic name.", build_status_header(None), gr.update(), gr.update()

            # Verify API key
            key = AppConfig.get_api_key()
            if not key:
                return None, gr.update(), "⚠️ Gemini API Key not configured. Please open Tab 10 (Settings) and enter your key.", build_status_header(None), gr.update(), gr.update()

            project_name = f"{topic[:35]} Lesson"
            active_model = AppConfig.get_active_model()
            settings = {
                "language": lang,
                "teaching_style": style,
                "duration_minutes": duration,
                "slide_count": slides_cnt,
                "audience": audience,
                "difficulty": diff,
                "model": active_model,
            }

            p_id = ProjectStorage.create_project(name=project_name, topic=topic, settings=settings)
            p_dir = ProjectStorage.get_project_dir(p_id)

            try:
                # 1. Generate content with Gemini
                content_data = GeminiService.generate_presentation_content(
                    topic=topic,
                    target_audience=audience,
                    language=lang,
                    teaching_style=style,
                    num_slides=int(slides_cnt),
                    target_duration_minutes=int(duration),
                    key_points=key_points,
                    difficulty_level=diff,
                    model_name=active_model,
                )
                slides_list = content_data.get("slides", [])
                ProjectStorage.save_slides(p_id, slides_list)

                # 2. Build PPTX
                pptx_path = str(p_dir / "pptx" / f"{p_id}_presentation.pptx")
                PowerPointGenerator.create_presentation(slides_list, topic, pptx_path, "Classic Tech Blue")

                # 3. Render Slide Images for preview
                img_dir = p_dir / "slides_img"
                img_paths = PowerPointGenerator.render_slide_images(slides_list, topic, str(img_dir))

                ProjectStorage.update_project_stage(p_id, "slides_ready")
                new_header = build_status_header(p_id)
                msg = f"✅ Successfully created project '{project_name}' and generated {len(slides_list)} PowerPoint slides!"

                choices = [f"Slide {i}" for i in range(1, len(slides_list) + 1)]
                return p_id, img_paths, msg, new_header, pptx_path, gr.update(choices=choices, value=choices[0] if choices else None)

            except Exception as e:
                err = f"❌ Generation error: {str(e)}"
                return p_id, [], err, build_status_header(p_id), None, gr.update()

        create_btn.click(
            fn=handle_create_project,
            inputs=[topic_input, key_points_input, target_audience, difficulty_level, language_select, teaching_style_select, num_slides, target_duration, current_project_id],
            outputs=[current_project_id, slide_gallery, create_feedback, status_bar, download_pptx_btn, slide_select_dropdown],
        )

        # Tab 2: Re-render Theme
        def handle_rerender_theme(p_id, theme_name):
            if not p_id:
                return [], "No active project.", None
            slides = ProjectStorage.get_slides(p_id)
            project = ProjectStorage.get_project(p_id)
            if not slides:
                return [], "No slides found.", None

            p_dir = ProjectStorage.get_project_dir(p_id)
            pptx_path = str(p_dir / "pptx" / f"{p_id}_presentation.pptx")
            PowerPointGenerator.create_presentation(slides, project.get("topic", ""), pptx_path, theme_name)
            img_paths = PowerPointGenerator.render_slide_images(slides, project.get("topic", ""), str(p_dir / "slides_img"), theme_name)
            return img_paths, f"✅ Applied '{theme_name}' theme successfully!", pptx_path

        re_render_btn.click(
            fn=handle_rerender_theme,
            inputs=[current_project_id, theme_dropdown],
            outputs=[slide_gallery, ppt_feedback, download_pptx_btn],
        )

        # Tab 3: Generate Narration
        def handle_generate_narrations(p_id, style, lang):
            if not p_id:
                return "⚠️ Please create a project first.", "", "", build_status_header(None), gr.update()

            try:
                project = ProjectStorage.get_project(p_id)
                p_model = project.get("settings", {}).get("model") if project else None
                chosen_model = p_model or AppConfig.get_active_model()
                narrs = NarrationStudio.generate_project_narrations(p_id, style=style, language=lang, model_name=chosen_model)
                first_script = narrs[0]["current_script"] if narrs else ""
                words = len(first_script.split())
                dur_est = max(5, int(words / 2.3))

                stats = f"**Estimated Duration:** ~{dur_est}s | **Word Count:** {words} words"
                new_header = build_status_header(p_id)
                choices = [f"Slide {n['slide_number']}" for n in narrs]
                return (
                    first_script,
                    f"✅ Generated teaching narrations for all {len(narrs)} slides!",
                    stats,
                    new_header,
                    gr.update(choices=choices, value=choices[0] if choices else None),
                )
            except Exception as e:
                return f"Error: {str(e)}", f"❌ Failed: {str(e)}", "", build_status_header(p_id), gr.update()

        narrate_btn.click(
            fn=handle_generate_narrations,
            inputs=[current_project_id, teaching_style_select, language_select],
            outputs=[slide_narration_box, narration_stats, narration_stats, status_bar, slide_select_dropdown],
        )

        # Slide select update in narration tab
        def handle_slide_selection(p_id, slide_choice):
            if not p_id or not slide_choice:
                return "", "No slide selected.", ""
            slide_num = int(slide_choice.replace("Slide ", "").strip())
            narrs = ProjectStorage.get_narrations(p_id)
            target = next((n for n in narrs if n["slide_number"] == slide_num), None)
            script = target.get("current_script", "") if target else ""

            slides = ProjectStorage.get_slides(p_id)
            s_obj = next((s for s in slides if s["slide_number"] == slide_num), None)

            context_md = f"### Slide {slide_num}: {s_obj.get('title', '') if s_obj else ''}\n"
            if s_obj:
                context_md += f"**Core:** {s_obj.get('explanation', '')}\n\n**Example:** {s_obj.get('example', '')}"

            words = len(script.split())
            dur_est = max(5, int(words / 2.3))
            stats = f"**Estimated Duration:** ~{dur_est}s | **Word Count:** {words} words"

            return script, context_md, stats

        slide_select_dropdown.change(
            fn=handle_slide_selection,
            inputs=[current_project_id, slide_select_dropdown],
            outputs=[slide_narration_box, slide_context_display, narration_stats],
        )

        # Tab 4: Script Editor Conversational Edit
        def handle_chat_edit(p_id, slide_choice, instruction):
            if not p_id or not instruction.strip():
                return "", "", [], "Please select a slide and enter an instruction."
            slide_num = int(slide_choice.replace("Slide ", "").strip())

            try:
                project = ProjectStorage.get_project(p_id)
                p_model = project.get("settings", {}).get("model") if project else None
                chosen_model = p_model or AppConfig.get_active_model()
                res = ScriptEditor.apply_conversational_edit(p_id, slide_num, instruction, model_name=chosen_model)
                versions = res.get("versions", [])
                table = [[v["version_number"], v["instruction"], v["created_at"]] for v in versions]
                return res["original_script"], res["revised_script"], table, "✅ Applied edit successfully!"
            except Exception as e:
                return "", "", [], f"❌ Error: {str(e)}"

        apply_edit_btn.click(
            fn=handle_chat_edit,
            inputs=[current_project_id, slide_select_dropdown, chat_instruction],
            outputs=[orig_script_view, revised_script_view, version_history_list, editor_feedback],
        )

        # Quick instruction buttons
        quick_btn_simple.click(lambda: "Explain this more simply for beginners with an easy analogy.", outputs=chat_instruction)
        quick_btn_example.click(lambda: "Add a concrete real-world engineering example to make the concept memorable.", outputs=chat_instruction)
        quick_btn_tanglish.click(lambda: "Explain in Tanglish (conversational Tamil mixed with English terms).", outputs=chat_instruction)
        quick_btn_transition.click(lambda: "Add a smooth, engaging transition leading into the next slide.", outputs=chat_instruction)

        # Manual Save and Approve
        def handle_manual_save(p_id, slide_choice, text):
            if not p_id:
                return "No active project."
            slide_num = int(slide_choice.replace("Slide ", "").strip())
            ScriptEditor.manual_save_script(p_id, slide_num, text)
            return "✅ Saved manual changes."

        save_script_btn.click(
            fn=handle_manual_save,
            inputs=[current_project_id, slide_select_dropdown, revised_script_view],
            outputs=editor_feedback,
        )

        def handle_approve_all(p_id):
            if not p_id:
                return "No active project.", build_status_header(None)
            ScriptEditor.approve_all(p_id)
            return "✅ Approved all slide narrations! Ready for Audio Generation.", build_status_header(p_id)

        approve_all_btn.click(
            fn=handle_approve_all,
            inputs=[current_project_id],
            outputs=[editor_feedback, status_bar],
        )

        # Tab 5: Voice Profiles & Validation
        def handle_validate_audio(audio_path):
            if not audio_path:
                return {"is_valid": False, "error": "No audio file provided."}
            return AudioValidator.validate_audio(audio_path)

        validate_audio_btn.click(fn=handle_validate_audio, inputs=voice_audio_input, outputs=audio_validation_output)

        def handle_create_voice_profile(name, audio_path, notes):
            if not name or not audio_path:
                return None, [], "⚠️ Please provide a profile name and audio file."
            try:
                res = VoiceProfileManager.create_profile_from_file(name, audio_path, notes)
                profiles = VoiceProfileManager.list_profiles()
                table = [[p["id"], p["name"], f"{p['duration_seconds']:.1f}s", p["sample_rate"], f"{p['quality_score']:.1f}%", p["created_at"]] for p in profiles]
                choices = [f"{p['name']} ({p['id']})" for p in profiles]
                return gr.update(choices=choices, value=choices[0] if choices else None), table, f"✅ Profile '{name}' created with quality score {res['quality_score']}!"
            except Exception as e:
                return gr.update(), [], f"❌ Error: {str(e)}"

        create_profile_btn.click(
            fn=handle_create_voice_profile,
            inputs=[voice_name_input, voice_audio_input, voice_notes_input],
            outputs=[profile_selector, saved_profiles_df, audio_validation_output],
        )

        # Tab 6: Audio Generation Studio
        def handle_generate_all_audio(p_id, persona_name, speed, gender):
            if not p_id:
                return "No active project.", None, "", build_status_header(None)
            try:
                results = AudioStudio.generate_all_slide_audios(
                    project_id=p_id,
                    speed_multiplier=float(speed),
                    gender=gender.lower(),
                )
                first_audio = results[0]["audio_path"] if results else None
                new_header = build_status_header(p_id)
                msg = f"✅ Synthesized audio for all {len(results)} slides with natural voice!"
                return msg, first_audio, f"**Slide Audio Duration:** {results[0]['duration']}s", new_header
            except Exception as e:
                return f"❌ Audio generation failed: {str(e)}", None, "", build_status_header(p_id)

        gen_all_audio_btn.click(
            fn=handle_generate_all_audio,
            inputs=[current_project_id, active_voice_selector, speech_speed, gender_radio],
            outputs=[audio_feedback, single_slide_player, slide_audio_info, status_bar],
        )

        # Tab 7: Render Video
        def handle_render_video(p_id, resolution, aspect, include_music, music_vol):
            if not p_id:
                return None, None, "⚠️ Please select or create an active project.", build_status_header(None)

            res_mode = "1080p" if "1080p" in resolution else "720p"
            try:
                res = VideoGenerator.render_project_video(
                    project_id=p_id,
                    resolution=res_mode,
                    include_music=include_music,
                    music_volume_db=float(music_vol),
                )
                new_header = build_status_header(p_id)
                msg = f"🎉 Video successfully rendered! Duration: {res['duration']}s | Resolution: {res['resolution']}."
                return res["video_path"], res["video_path"], msg, new_header
            except Exception as e:
                return None, None, f"❌ Video rendering failed: {str(e)}", build_status_header(p_id)

        render_video_btn.click(
            fn=handle_render_video,
            inputs=[current_project_id, video_resolution, aspect_ratio, music_toggle, music_volume],
            outputs=[final_video_player, download_video_direct, video_render_status, status_bar],
        )

        # Tab 8: My Projects Management
        def handle_load_projects():
            projs = ProjectStorage.list_projects()
            table = [[p["id"], p["name"], p["topic"][:30], p["current_stage"], p["updated_at"]] for p in projs]
            choices = [f"{p['name']} ({p['id']})" for p in projs]
            return table, gr.update(choices=choices, value=choices[0] if choices else None)

        def handle_open_project(choice):
            if not choice:
                return "", "No project selected.", build_status_header(None)
            p_id = choice.split("(")[-1].replace(")", "").strip()
            p = ProjectStorage.get_project(p_id)
            if not p:
                return "", "Project not found.", build_status_header(None)
            return p_id, f"✅ Reopened project '{p['name']}'.", build_status_header(p_id)

        open_project_btn.click(
            fn=handle_open_project,
            inputs=selected_project_dropdown,
            outputs=[current_project_id, projects_feedback, status_bar],
        )

        # Tab 9: Download Center Refresh
        def handle_refresh_downloads(p_id):
            if not p_id:
                return None, None, None, None
            p_dir = ProjectStorage.get_project_dir(p_id)
            vid = ProjectStorage.get_latest_video_artifact(p_id)
            vid_path = vid["video_path"] if vid and Path(vid["video_path"]).exists() else None
            srt_path = vid["srt_path"] if vid and Path(vid["srt_path"]).exists() else None
            vtt_path = vid["vtt_path"] if vid and Path(vid["vtt_path"]).exists() else None

            pptx_files = list((p_dir / "pptx").glob("*.pptx"))
            pptx_path = str(pptx_files[0]) if pptx_files else None

            return vid_path, pptx_path, srt_path, vtt_path

        refresh_downloads_btn.click(
            fn=handle_refresh_downloads,
            inputs=current_project_id,
            outputs=[dl_video, dl_pptx, dl_srt, dl_vtt],
        )

        # Tab 10: Settings Handlers
        def handle_save_key(key):
            AppConfig.set_api_key(key)
            return "✅ API Key saved locally to .env.", build_status_header(None)

        save_key_btn.click(fn=handle_save_key, inputs=api_key_box, outputs=[api_test_status, status_bar])

        def handle_test_key(key):
            res = GeminiService.test_connection(api_key=key)
            status_text = f"**Status:** {'🟢 SUCCESS' if res['success'] else '🔴 FAILED'}\n\n{res['message']}"
            models = res.get("models", AppConfig.DEFAULT_FLASH_MODELS)
            active_m = AppConfig.get_active_model()
            if active_m not in models:
                models = [active_m] + models

            # Format per-model quota status
            quota_status = res.get("model_quota_status") or {}
            if quota_status:
                status_text += "\n\n**📊 Per-Model Quota & Availability:**\n"
                for m in models:
                    st = quota_status.get(m, {})
                    lbl = st.get("status_label", "🟢 Available")
                    status_text += f"- `{m}`: {lbl}\n"

            return status_text, gr.update(choices=models, value=active_m), build_status_header(None)

        test_key_btn.click(fn=handle_test_key, inputs=api_key_box, outputs=[api_test_status, model_dropdown, status_bar])

        def handle_set_model(m):
            if not m or not m.strip():
                return "⚠️ Please select a valid model.", build_status_header(None)
            AppConfig.set_active_model(m)
            return f"✅ Active model updated to '{m}'.", build_status_header(None)

        set_model_btn.click(fn=handle_set_model, inputs=model_dropdown, outputs=[api_test_status, status_bar])

        def handle_clear_key():
            AppConfig.clear_api_key()
            return "", "API Key cleared.", build_status_header(None)

        clear_key_btn.click(fn=handle_clear_key, outputs=[api_key_box, api_test_status, status_bar])

        def handle_save_defaults(lang, style, dur, slides):
            AppConfig.set_defaults(lang, style, int(dur), int(slides))
            return "✅ Default preferences saved to .env."

        save_defaults_btn.click(
            fn=handle_save_defaults,
            inputs=[default_lang, default_style, default_dur, default_slides],
            outputs=settings_feedback,
        )

    return demo
