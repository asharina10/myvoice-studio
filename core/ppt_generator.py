"""
MyVoice Studio - PowerPoint Generation & Slide Preview Engine
Creates 16:9 professional educational presentations using python-pptx
and generates high-definition slide preview images via pure Pillow rendering
with optional Microsoft PowerPoint COM export fallback.
"""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE


class PresentationTheme:
    """Color themes for modern, academic and corporate presentations."""

    THEMES = {
        "Classic Tech Blue": {
            "bg": RGBColor(248, 250, 252),  # #f8fafc
            "primary": RGBColor(15, 23, 42),  # #0f172a
            "secondary": RGBColor(37, 99, 235),  # #2563eb
            "accent": RGBColor(14, 165, 233),  # #0ea5e9
            "card_bg": RGBColor(255, 255, 255),
            "card_border": RGBColor(226, 232, 240),
            "text": RGBColor(30, 41, 59),
            "muted_text": RGBColor(100, 116, 139),
            "callout_bg": RGBColor(238, 242, 255),
            "callout_border": RGBColor(99, 102, 241),
            "pil_bg": (248, 250, 252),
            "pil_primary": (15, 23, 42),
            "pil_secondary": (37, 99, 235),
            "pil_accent": (14, 165, 233),
            "pil_card_bg": (255, 255, 255),
            "pil_card_border": (226, 232, 240),
            "pil_text": (30, 41, 59),
            "pil_muted": (100, 116, 139),
            "pil_callout_bg": (238, 242, 255),
            "pil_callout_border": (99, 102, 241),
        },
        "Modern Minimalist": {
            "bg": RGBColor(250, 250, 250),
            "primary": RGBColor(24, 24, 27),
            "secondary": RGBColor(16, 185, 129),
            "accent": RGBColor(5, 150, 105),
            "card_bg": RGBColor(255, 255, 255),
            "card_border": RGBColor(228, 228, 231),
            "text": RGBColor(39, 39, 42),
            "muted_text": RGBColor(113, 113, 122),
            "callout_bg": RGBColor(236, 253, 245),
            "callout_border": RGBColor(16, 185, 129),
            "pil_bg": (250, 250, 250),
            "pil_primary": (24, 24, 27),
            "pil_secondary": (16, 185, 129),
            "pil_accent": (5, 150, 105),
            "pil_card_bg": (255, 255, 255),
            "pil_card_border": (228, 228, 231),
            "pil_text": (39, 39, 42),
            "pil_muted": (113, 113, 122),
            "pil_callout_bg": (236, 253, 245),
            "pil_callout_border": (16, 185, 129),
        },
        "Deep Academic": {
            "bg": RGBColor(253, 251, 247),
            "primary": RGBColor(67, 20, 20),
            "secondary": RGBColor(180, 83, 9),
            "accent": RGBColor(217, 119, 6),
            "card_bg": RGBColor(255, 255, 255),
            "card_border": RGBColor(243, 238, 230),
            "text": RGBColor(41, 37, 36),
            "muted_text": RGBColor(120, 113, 108),
            "callout_bg": RGBColor(254, 243, 199),
            "callout_border": RGBColor(217, 119, 6),
            "pil_bg": (253, 251, 247),
            "pil_primary": (67, 20, 20),
            "pil_secondary": (180, 83, 9),
            "pil_accent": (217, 119, 6),
            "pil_card_bg": (255, 255, 255),
            "pil_card_border": (243, 238, 230),
            "pil_text": (41, 37, 36),
            "pil_muted": (120, 113, 108),
            "pil_callout_bg": (254, 243, 199),
            "pil_callout_border": (217, 119, 6),
        },
    }

    @classmethod
    def get_theme(cls, name: str = "Classic Tech Blue") -> Dict[str, Any]:
        return cls.THEMES.get(name, cls.THEMES["Classic Tech Blue"])


class PowerPointGenerator:
    """Builds presentation files (.pptx) and renders slide preview images."""

    @classmethod
    def create_presentation(
        cls,
        slides_data: List[Dict[str, Any]],
        topic: str,
        output_path: str,
        theme_name: str = "Classic Tech Blue",
    ) -> str:
        """Creates a modern 16:9 widescreen PPTX presentation."""
        prs = Presentation()
        # Set 16:9 widescreen dimensions (13.333 x 7.5 inches)
        prs.slide_width = Inches(13.333)
        prs.slide_height = Inches(7.5)

        theme = PresentationTheme.get_theme(theme_name)
        blank_slide_layout = prs.slide_layouts[6]  # Blank slide

        for idx, slide_info in enumerate(slides_data, start=1):
            slide = prs.slides.add_slide(blank_slide_layout)
            is_title = idx == 1
            is_conclusion = idx == len(slides_data)

            # Slide background color
            bg_shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
            bg_shape.fill.solid()
            bg_shape.fill.fore_color.rgb = theme["bg"]
            bg_shape.line.fill.background()

            if is_title:
                cls._build_title_slide(slide, slide_info, topic, theme, prs.slide_width, prs.slide_height)
            elif is_conclusion:
                cls._build_conclusion_slide(slide, slide_info, idx, len(slides_data), theme, prs.slide_width, prs.slide_height)
            else:
                cls._build_content_slide(slide, slide_info, idx, len(slides_data), theme, prs.slide_width, prs.slide_height)

        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        prs.save(output_path)
        return output_path

    @classmethod
    def _build_title_slide(cls, slide, info, topic, theme, w, h):
        # Decorative top accent banner
        banner = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, w, Inches(0.2))
        banner.fill.solid()
        banner.fill.fore_color.rgb = theme["secondary"]
        banner.line.fill.background()

        # Category / Topic pill
        pill = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(1.2), Inches(1.5), Inches(3.2), Inches(0.45))
        pill.fill.solid()
        pill.fill.fore_color.rgb = theme["callout_bg"]
        pill.line.color.rgb = theme["secondary"]
        tf_pill = pill.text_frame
        tf_pill.text = f"STUDIO LESSON • {topic.upper()[:30]}"
        tf_pill.paragraphs[0].font.size = Pt(11)
        tf_pill.paragraphs[0].font.bold = True
        tf_pill.paragraphs[0].font.color.rgb = theme["secondary"]
        tf_pill.paragraphs[0].alignment = PP_ALIGN.CENTER

        # Main Title Box
        title_box = slide.shapes.add_textbox(Inches(1.2), Inches(2.3), Inches(11.0), Inches(2.2))
        tf = title_box.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = info.get("title", topic)
        p.font.size = Pt(40)
        p.font.bold = True
        p.font.color.rgb = theme["primary"]

        # Subtitle / Core Explanation
        if info.get("explanation"):
            p2 = tf.add_paragraph()
            p2.text = info.get("explanation")
            p2.font.size = Pt(20)
            p2.font.color.rgb = theme["muted_text"]
            p2.space_before = Pt(14)

        # Bottom presenter card
        card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(1.2), Inches(5.2), Inches(10.9), Inches(1.3))
        card.fill.solid()
        card.fill.fore_color.rgb = theme["card_bg"]
        card.line.color.rgb = theme["card_border"]
        tf_card = card.text_frame
        tf_card.word_wrap = True
        pc1 = tf_card.paragraphs[0]
        pc1.text = "Key Learning Objectives:"
        pc1.font.bold = True
        pc1.font.size = Pt(14)
        pc1.font.color.rgb = theme["secondary"]

        bullets = info.get("bullet_points", [])
        if bullets:
            pc2 = tf_card.add_paragraph()
            pc2.text = "  •  ".join(bullets[:3])
            pc2.font.size = Pt(13)
            pc2.font.color.rgb = theme["text"]
            pc2.space_before = Pt(6)

    @classmethod
    def _build_content_slide(cls, slide, info, idx, total, theme, w, h):
        # Top Header Bar
        header = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, w, Inches(1.2))
        header.fill.solid()
        header.fill.fore_color.rgb = theme["card_bg"]
        header.line.color.rgb = theme["card_border"]

        # Slide Number Badge
        badge = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.8), Inches(0.35), Inches(1.1), Inches(0.5))
        badge.fill.solid()
        badge.fill.fore_color.rgb = theme["callout_bg"]
        badge.line.color.rgb = theme["secondary"]
        tf_b = badge.text_frame
        tf_b.text = f"{idx}/{total}"
        tf_b.paragraphs[0].font.size = Pt(12)
        tf_b.paragraphs[0].font.bold = True
        tf_b.paragraphs[0].font.color.rgb = theme["secondary"]
        tf_b.paragraphs[0].alignment = PP_ALIGN.CENTER

        # Slide Title
        t_box = slide.shapes.add_textbox(Inches(2.1), Inches(0.25), Inches(10.2), Inches(0.75))
        tf_t = t_box.text_frame
        tf_t.word_wrap = True
        pt = tf_t.paragraphs[0]
        pt.text = info.get("title", f"Slide {idx}")
        pt.font.size = Pt(26)
        pt.font.bold = True
        pt.font.color.rgb = theme["primary"]

        # Left Column: Key Points Card
        left_card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.8), Inches(1.6), Inches(6.8), Inches(5.2))
        left_card.fill.solid()
        left_card.fill.fore_color.rgb = theme["card_bg"]
        left_card.line.color.rgb = theme["card_border"]
        tf_l = left_card.text_frame
        tf_l.word_wrap = True
        tf_l.margin_left = Inches(0.4)
        tf_l.margin_right = Inches(0.4)
        tf_l.margin_top = Inches(0.4)

        pl1 = tf_l.paragraphs[0]
        pl1.text = "Key Concepts & Explanations"
        pl1.font.bold = True
        pl1.font.size = Pt(18)
        pl1.font.color.rgb = theme["secondary"]

        for bp in info.get("bullet_points", []):
            pb = tf_l.add_paragraph()
            pb.text = f"•  {bp}"
            pb.font.size = Pt(15)
            pb.font.color.rgb = theme["text"]
            pb.space_before = Pt(14)

        if info.get("explanation"):
            pe = tf_l.add_paragraph()
            pe.text = f"Core Insight: {info.get('explanation')}"
            pe.font.size = Pt(14)
            pe.font.italic = True
            pe.font.color.rgb = theme["muted_text"]
            pe.space_before = Pt(20)

        # Right Column Top: Practical Example / Real World Analogy
        r_card_top = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(7.9), Inches(1.6), Inches(4.6), Inches(2.8))
        r_card_top.fill.solid()
        r_card_top.fill.fore_color.rgb = theme["callout_bg"]
        r_card_top.line.color.rgb = theme["callout_border"]
        tf_rt = r_card_top.text_frame
        tf_rt.word_wrap = True
        tf_rt.margin_left = Inches(0.3)
        tf_rt.margin_right = Inches(0.3)
        tf_rt.margin_top = Inches(0.3)

        pr1 = tf_rt.paragraphs[0]
        pr1.text = "💡 Real-World Example"
        pr1.font.bold = True
        pr1.font.size = Pt(16)
        pr1.font.color.rgb = theme["secondary"]

        pr2 = tf_rt.add_paragraph()
        pr2.text = info.get("example", "Practical applications anchor the theoretical understanding.")
        pr2.font.size = Pt(14)
        pr2.font.color.rgb = theme["text"]
        pr2.space_before = Pt(10)

        # Right Column Bottom: Definition or Takeaway
        r_card_bot = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(7.9), Inches(4.7), Inches(4.6), Inches(2.1))
        r_card_bot.fill.solid()
        r_card_bot.fill.fore_color.rgb = theme["card_bg"]
        r_card_bot.line.color.rgb = theme["card_border"]
        tf_rb = r_card_bot.text_frame
        tf_rb.word_wrap = True
        tf_rb.margin_left = Inches(0.3)
        tf_rb.margin_right = Inches(0.3)
        tf_rb.margin_top = Inches(0.3)

        pb1 = tf_rb.paragraphs[0]
        def_text = info.get("definition")
        if def_text:
            pb1.text = "📖 Key Definition"
            pb1.font.bold = True
            pb1.font.size = Pt(16)
            pb1.font.color.rgb = theme["secondary"]

            pb2 = tf_rb.add_paragraph()
            pb2.text = def_text
            pb2.font.size = Pt(13)
            pb2.font.color.rgb = theme["text"]
            pb2.space_before = Pt(8)
        else:
            pb1.text = "🎯 Key Takeaway"
            pb1.font.bold = True
            pb1.font.size = Pt(16)
            pb1.font.color.rgb = theme["secondary"]

            pb2 = tf_rb.add_paragraph()
            pb2.text = info.get("conclusion", "Master this principle before advancing.")
            pb2.font.size = Pt(13)
            pb2.font.color.rgb = theme["text"]
            pb2.space_before = Pt(8)

    @classmethod
    def _build_conclusion_slide(cls, slide, info, idx, total, theme, w, h):
        # Header banner
        header = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, w, Inches(1.3))
        header.fill.solid()
        header.fill.fore_color.rgb = theme["card_bg"]
        header.line.color.rgb = theme["card_border"]

        t_box = slide.shapes.add_textbox(Inches(1.0), Inches(0.3), Inches(11.3), Inches(0.8))
        tf = t_box.text_frame
        p = tf.paragraphs[0]
        p.text = info.get("title", "Summary & Key Takeaways")
        p.font.size = Pt(30)
        p.font.bold = True
        p.font.color.rgb = theme["primary"]

        bullets = info.get("bullet_points", ["Review key concepts", "Practice examples", "Apply insights"])
        card_w = Inches(3.5)
        card_h = Inches(4.2)
        start_x = Inches(1.0)
        gap = Inches(0.4)

        for i, b in enumerate(bullets[:3]):
            x = start_x + (i * (card_w + gap))
            c = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, Inches(1.8), card_w, card_h)
            c.fill.solid()
            c.fill.fore_color.rgb = theme["card_bg"]
            c.line.color.rgb = theme["card_border"]
            tf_c = c.text_frame
            tf_c.word_wrap = True
            tf_c.margin_left = Inches(0.3)
            tf_c.margin_top = Inches(0.4)

            p1 = tf_c.paragraphs[0]
            p1.text = f"Takeaway 0{i+1}"
            p1.font.bold = True
            p1.font.size = Pt(18)
            p1.font.color.rgb = theme["secondary"]

            p2 = tf_c.add_paragraph()
            p2.text = b
            p2.font.size = Pt(15)
            p2.font.color.rgb = theme["text"]
            p2.space_before = Pt(14)

        # Footer notes
        footer = slide.shapes.add_textbox(Inches(1.0), Inches(6.3), Inches(11.3), Inches(0.6))
        tf_foot = footer.text_frame
        pf = tf_foot.paragraphs[0]
        pf.text = info.get("references", "MyVoice Studio • Thank you for watching!")
        pf.font.size = Pt(12)
        pf.font.color.rgb = theme["muted_text"]
        pf.alignment = PP_ALIGN.CENTER

    @classmethod
    def render_slide_images(
        cls,
        slides_data: List[Dict[str, Any]],
        topic: str,
        output_dir: str,
        theme_name: str = "Classic Tech Blue",
        width: int = 1920,
        height: int = 1080,
    ) -> List[str]:
        """
        Renders crystal-clear 1920x1080 slide images for browser preview and video creation.
        Uses pure Pillow graphics rendering, running seamlessly on all platforms without Microsoft Office.
        """
        theme = PresentationTheme.get_theme(theme_name)
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        rendered_images = []

        total = len(slides_data)
        for idx, slide_info in enumerate(slides_data, start=1):
            img_file = out_path / f"slide_{idx:02d}.png"
            img = Image.new("RGB", (width, height), theme["pil_bg"])
            draw = ImageDraw.Draw(img)

            # Load default fonts
            try:
                title_font = ImageFont.truetype("arial.ttf", 52)
                h2_font = ImageFont.truetype("arial.ttf", 36)
                body_font = ImageFont.truetype("arial.ttf", 26)
                badge_font = ImageFont.truetype("arialbd.ttf", 20)
                small_font = ImageFont.truetype("arial.ttf", 20)
            except Exception:
                title_font = ImageFont.load_default()
                h2_font = ImageFont.load_default()
                body_font = ImageFont.load_default()
                badge_font = ImageFont.load_default()
                small_font = ImageFont.load_default()

            is_title = idx == 1
            is_conclusion = idx == total

            if is_title:
                cls._render_title_pil(draw, slide_info, topic, theme, width, height, title_font, h2_font, body_font, badge_font)
            elif is_conclusion:
                cls._render_conclusion_pil(draw, slide_info, idx, total, theme, width, height, title_font, h2_font, body_font, badge_font, small_font)
            else:
                cls._render_content_pil(draw, slide_info, idx, total, theme, width, height, title_font, h2_font, body_font, badge_font, small_font)

            img.save(str(img_file), "PNG", quality=95)
            rendered_images.append(str(img_file))

        return rendered_images

    @classmethod
    def _render_title_pil(cls, draw, info, topic, theme, w, h, t_font, h2_font, b_font, bd_font):
        # Top banner
        draw.rectangle([0, 0, w, 24], fill=theme["pil_secondary"])

        # Topic badge
        badge_text = f"STUDIO LESSON • {topic.upper()[:35]}"
        draw.rounded_rectangle([120, 180, 560, 240], radius=12, fill=theme["pil_callout_bg"], outline=theme["pil_secondary"], width=2)
        draw.text((140, 198), badge_text, fill=theme["pil_secondary"], font=bd_font)

        # Title
        title_text = info.get("title", topic)
        draw.text((120, 280), title_text, fill=theme["pil_primary"], font=t_font)

        # Subtitle / Explanation
        if info.get("explanation"):
            draw.text((120, 370), info.get("explanation")[:120], fill=theme["pil_muted"], font=h2_font)

        # Bottom card
        draw.rounded_rectangle([120, 680, w - 120, 920], radius=16, fill=theme["pil_card_bg"], outline=theme["pil_card_border"], width=2)
        draw.text((160, 710), "KEY LEARNING OBJECTIVES:", fill=theme["pil_secondary"], font=bd_font)

        bullets = info.get("bullet_points", [])
        y = 760
        for b in bullets[:3]:
            draw.text((160, y), f"•  {b}", fill=theme["pil_text"], font=b_font)
            y += 45

    @classmethod
    def _render_content_pil(cls, draw, info, idx, total, theme, w, h, t_font, h2_font, b_font, bd_font, sm_font):
        # Header bar
        draw.rectangle([0, 0, w, 140], fill=theme["pil_card_bg"], outline=theme["pil_card_border"], width=2)

        # Slide Number Badge
        draw.rounded_rectangle([80, 45, 200, 95], radius=10, fill=theme["pil_callout_bg"], outline=theme["pil_secondary"], width=2)
        draw.text((115, 58), f"{idx} / {total}", fill=theme["pil_secondary"], font=bd_font)

        # Slide Title
        draw.text((230, 45), info.get("title", f"Slide {idx}"), fill=theme["pil_primary"], font=h2_font)

        # Left Column Card (Key points)
        draw.rounded_rectangle([80, 180, 1050, 960], radius=16, fill=theme["pil_card_bg"], outline=theme["pil_card_border"], width=2)
        draw.text((120, 220), "KEY CONCEPTS & EXPLANATIONS", fill=theme["pil_secondary"], font=bd_font)

        y = 280
        for bp in info.get("bullet_points", []):
            words = bp.split()
            line = ""
            is_first_line = True
            for word in words:
                if len(line + " " + word) > 48:
                    prefix = "• " if is_first_line else "   "
                    draw.text((120, y), f"{prefix}{line.strip()}", fill=theme["pil_text"], font=b_font)
                    is_first_line = False
                    y += 38
                    line = word
                else:
                    line += " " + word
            if line:
                prefix = "• " if is_first_line else "   "
                draw.text((120, y), f"{prefix}{line.strip()}", fill=theme["pil_text"], font=b_font)
                y += 48

        if info.get("explanation"):
            draw.text((120, 780), "Core Insight:", fill=theme["pil_secondary"], font=bd_font)
            draw.text((120, 820), info.get("explanation")[:110], fill=theme["pil_muted"], font=b_font)

        # Right Column Top Card (Example)
        draw.rounded_rectangle([1100, 180, w - 80, 540], radius=16, fill=theme["pil_callout_bg"], outline=theme["pil_callout_border"], width=2)
        draw.text((1140, 220), "💡 REAL-WORLD EXAMPLE", fill=theme["pil_secondary"], font=bd_font)
        ex_text = info.get("example", "Practical applications anchor the theoretical understanding.")
        # Wrap example text
        words = ex_text.split()
        line = ""
        ey = 280
        for word in words:
            if len(line + " " + word) > 38:
                draw.text((1140, ey), line.strip(), fill=theme["pil_text"], font=b_font)
                ey += 40
                line = word
            else:
                line += " " + word
        if line:
            draw.text((1140, ey), line.strip(), fill=theme["pil_text"], font=b_font)

        # Right Column Bottom Card (Definition or Takeaway)
        draw.rounded_rectangle([1100, 580, w - 80, 960], radius=16, fill=theme["pil_card_bg"], outline=theme["pil_card_border"], width=2)
        def_text = info.get("definition")
        if def_text:
            draw.text((1140, 620), "📖 KEY DEFINITION", fill=theme["pil_secondary"], font=bd_font)
            words = def_text.split()
            line = ""
            dy = 675
            for word in words:
                if len(line + " " + word) > 38:
                    draw.text((1140, dy), line.strip(), fill=theme["pil_text"], font=b_font)
                    dy += 38
                    line = word
                else:
                    line += " " + word
            if line:
                draw.text((1140, dy), line.strip(), fill=theme["pil_text"], font=b_font)
        else:
            draw.text((1140, 620), "🎯 KEY TAKEAWAY", fill=theme["pil_secondary"], font=bd_font)
            draw.text((1140, 680), info.get("conclusion", "Master this principle before advancing.")[:80], fill=theme["pil_text"], font=b_font)

    @classmethod
    def _render_conclusion_pil(cls, draw, info, idx, total, theme, w, h, t_font, h2_font, b_font, bd_font, sm_font):
        # Header bar
        draw.rectangle([0, 0, w, 150], fill=theme["pil_card_bg"], outline=theme["pil_card_border"], width=2)
        draw.text((100, 50), info.get("title", "Summary & Key Takeaways"), fill=theme["pil_primary"], font=t_font)

        bullets = info.get("bullet_points", ["Review key concepts", "Practice examples", "Apply insights"])
        card_w = 540
        card_h = 650
        start_x = 100
        gap = 50

        for i, b in enumerate(bullets[:3]):
            x = start_x + (i * (card_w + gap))
            draw.rounded_rectangle([x, 220, x + card_w, 220 + card_h], radius=16, fill=theme["pil_card_bg"], outline=theme["pil_card_border"], width=2)
            draw.text((x + 40, 270), f"TAKEAWAY 0{i+1}", fill=theme["pil_secondary"], font=bd_font)

            words = b.split()
            line = ""
            cy = 340
            for word in words:
                if len(line + " " + word) > 28:
                    draw.text((x + 40, cy), line.strip(), fill=theme["pil_text"], font=b_font)
                    cy += 40
                    line = word
                else:
                    line += " " + word
            if line:
                draw.text((x + 40, cy), line.strip(), fill=theme["pil_text"], font=b_font)

        # Footer
        draw.text((w // 2 - 200, 980), info.get("references", "MyVoice Studio • Thank you for watching!"), fill=theme["pil_muted"], font=sm_font)
