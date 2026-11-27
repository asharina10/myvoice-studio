"""
MyVoice Studio - Gemini Client & Model Discovery
Integrates with the official Google Gen AI Python SDK (google-genai).
Provides dynamic model discovery, connection verification, structured presentation generation,
slide-wise teaching narration, and conversational script refinement with automatic
model failover (e.g. gemini-3.8-flash with fallback to gemini-3.7-flash / gemini-3.5-flash).
"""

import json
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from google import genai
from google.genai import types
from google.genai.errors import APIError, ClientError, ServerError

from core.config import AppConfig

logger = logging.getLogger(__name__)

# Known deprecated/discontinued models that return 404
DEPRECATED_MODELS = {
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-1.5-flash",
    "gemini-1.5-pro",
    "gemini-1.0-pro",
}

# Preferred order of active, supported models
PREFERRED_ACTIVE_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.5-flash",
]


def get_genai_client(api_key: Optional[str] = None) -> genai.Client:
    """Returns an authenticated GenAI Client using the provided or configured API key."""
    key = api_key or AppConfig.get_api_key()
    if not key:
        raise ValueError("Gemini API key is not configured. Please add your API key in Settings.")
    return genai.Client(api_key=key)


class GeminiService:
    """Core AI services for presentation content, narration, and script editing."""

    @classmethod
    def test_connection(cls, api_key: Optional[str] = None, model_name: Optional[str] = None) -> Dict[str, Any]:
        """Tests connectivity to the Gemini API, checks quota, and retrieves verified available models."""
        target_key = (api_key if api_key is not None else AppConfig.get_api_key()).strip()
        if not target_key:
            return {
                "success": False,
                "message": "API Key is empty. Please enter your Gemini API key in Settings.",
                "models": AppConfig.DEFAULT_FLASH_MODELS,
                "active_model": AppConfig.get_active_model(),
            }

        target_model = (model_name or AppConfig.get_active_model()).replace("models/", "").strip()
        # If target model is deprecated, default immediately to gemini-3.8-flash
        if target_model in DEPRECATED_MODELS:
            target_model = "gemini-3.8-flash"
            AppConfig.set_active_model(target_model)

        try:
            client = genai.Client(api_key=target_key)

            # Discover available models dynamically
            available_models = cls.discover_models(client=client)

            # If target model is not in available models and available models exist, pick the first
            if available_models and target_model not in available_models:
                target_model = available_models[0]
                AppConfig.set_active_model(target_model)

            # Verify with an actual generation request
            verified_model, reply = cls._verify_model_connectivity(client, target_model, available_models)
            if verified_model != target_model:
                AppConfig.set_active_model(verified_model)

            return {
                "success": True,
                "message": f"Connected successfully to Gemini! Verified with '{verified_model}'.",
                "models": available_models if available_models else AppConfig.DEFAULT_FLASH_MODELS,
                "active_model": verified_model,
                "reply": reply,
            }

        except ClientError as e:
            err_msg = str(e)
            if "404" in err_msg or "NOT_FOUND" in err_msg:
                friendly = f"Model '{target_model}' is no longer available. Google recommends 'gemini-3.8-flash'. Switched automatically."
                AppConfig.set_active_model("gemini-3.8-flash")
            elif "401" in err_msg or "403" in err_msg or "API_KEY_INVALID" in err_msg:
                friendly = "Invalid API Key. Please verify your Gemini API key from Google AI Studio."
            elif "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
                friendly = "Quota limit reached for this API key. Try switching to gemini-3.5-flash or check your billing quota."
            else:
                friendly = f"Gemini Client Error: {err_msg}"
            return {"success": False, "message": friendly, "models": AppConfig.DEFAULT_FLASH_MODELS, "active_model": target_model}

        except ServerError as e:
            err_msg = str(e)
            if "503" in err_msg or "UNAVAILABLE" in err_msg:
                friendly = f"Model '{target_model}' is currently experiencing a temporary demand spike (503). Automatic fallback to alternative flash models is enabled."
            else:
                friendly = f"Gemini Server Error (5xx): {err_msg}"
            return {"success": False, "message": friendly, "models": AppConfig.DEFAULT_FLASH_MODELS, "active_model": target_model}

        except Exception as e:
            return {
                "success": False,
                "message": f"Connection failed: {str(e)}",
                "models": AppConfig.DEFAULT_FLASH_MODELS,
                "active_model": target_model,
            }

    @classmethod
    def _verify_model_connectivity(cls, client: genai.Client, primary_model: str, available_models: List[str]) -> Tuple[str, str]:
        """Tries primary model; if 404 or 503 occurs, tries other available candidates."""
        candidates = [primary_model] + [m for m in available_models if m != primary_model]
        last_error = None

        for cand in candidates:
            if cand in DEPRECATED_MODELS:
                continue
            try:
                response = client.models.generate_content(
                    model=cand,
                    contents="Ping. Respond with 'OK'.",
                    config=types.GenerateContentConfig(max_output_tokens=5, temperature=0.1),
                )
                reply = response.text.strip() if response.text else "OK"
                return cand, reply
            except Exception as e:
                last_error = e
                logger.warning(f"Verification of {cand} failed: {e}. Trying next candidate...")

        if last_error:
            raise last_error
        return primary_model, "OK"

    @classmethod
    def discover_models(cls, client: Optional[genai.Client] = None, api_key: Optional[str] = None) -> List[str]:
        """Dynamically lists models that support generateContent and filters out discontinued models."""
        try:
            if not client:
                key = api_key or AppConfig.get_api_key()
                if not key:
                    return AppConfig.DEFAULT_FLASH_MODELS
                client = genai.Client(api_key=key)

            models_pager = client.models.list()
            discovered = []

            for m in models_pager:
                m_name = m.name.replace("models/", "") if hasattr(m, "name") and m.name else ""
                
                # Check generation capabilities
                supports_generate = True
                if hasattr(m, "supported_actions") and m.supported_actions:
                    supports_generate = "generateContent" in m.supported_actions
                elif hasattr(m, "supported_generation_methods") and m.supported_generation_methods:
                    supports_generate = "generateContent" in m.supported_generation_methods

                # Only include conversational/text models, filter out deprecated and image/vision-only
                lower_name = m_name.lower()
                is_deprecated = m_name in DEPRECATED_MODELS
                is_irrelevant = any(x in lower_name for x in ["embedding", "image", "vision", "aqa", "banana", "robotics"])

                if supports_generate and "gemini" in lower_name and not is_deprecated and not is_irrelevant:
                    discovered.append(m_name)

            if discovered:
                # Prioritize: 3.8-flash, 3.7-flash, 3.5-flash, other flash, pro, others
                def sort_priority(item: str) -> Tuple[int, str]:
                    lower = item.lower()
                    if "3.8-flash" in lower:
                        return (0, lower)
                    if "3.7-flash" in lower:
                        return (1, lower)
                    if "3.5-flash" in lower:
                        return (2, lower)
                    if "flash" in lower:
                        return (3, lower)
                    if "pro" in lower:
                        return (4, lower)
                    return (5, lower)

                discovered = sorted(list(set(discovered)), key=sort_priority)
                return discovered

            return AppConfig.DEFAULT_FLASH_MODELS

        except Exception as e:
            logger.warning(f"Could not discover models dynamically: {e}")
            return AppConfig.DEFAULT_FLASH_MODELS

    @classmethod
    def _execute_with_fallback(cls, client: genai.Client, primary_model: str, call_fn) -> Any:
        """Executes a generation call with automatic fallback if primary model returns 404 or 503."""
        # Candidates list
        clean_primary = primary_model.replace("models/", "").strip()
        candidates = [clean_primary]
        for m in PREFERRED_ACTIVE_MODELS:
            if m not in candidates and m not in DEPRECATED_MODELS:
                candidates.append(m)

        last_error = None
        for idx, model in enumerate(candidates):
            try:
                logger.info(f"Generating with model '{model}'...")
                return call_fn(model)
            except (ServerError, ClientError) as e:
                err_str = str(e)
                last_error = e
                # If 503 (demand spike) or 404 (not found), try next model
                if "503" in err_str or "404" in err_str or "UNAVAILABLE" in err_str or "NOT_FOUND" in err_str:
                    logger.warning(f"Model '{model}' returned 503/404 ({err_str[:80]}). Attempting failover...")
                    if idx < len(candidates) - 1:
                        time.sleep(1.0)
                        continue
                raise e
            except Exception as e:
                last_error = e
                raise e

        if last_error:
            raise last_error

    @classmethod
    def generate_presentation_content(
        cls,
        topic: str,
        target_audience: str = "General Students",
        language: str = "English",
        teaching_style: str = "Friendly Teacher",
        num_slides: int = 6,
        target_duration_minutes: int = 3,
        key_points: Optional[str] = None,
        difficulty_level: str = "Beginner",
        model_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generates structured presentation content for PowerPoint using Gemini."""
        client = get_genai_client()
        active_model = (model_name or AppConfig.get_active_model()).replace("models/", "")
        if active_model in DEPRECATED_MODELS:
            active_model = "gemini-3.8-flash"

        system_instruction = f"""
You are an expert educational curriculum designer and senior instructor.
Your goal is to create high-quality, engaging presentation content on the topic: "{topic}".

Target Audience: {target_audience}
Difficulty Level: {difficulty_level}
Presentation Language: {language}
Teaching Style: {teaching_style}
Total Slides Needed: {num_slides}
Target Video Duration: {target_duration_minutes} minutes

Requirements for each slide:
1. title: Punchy, descriptive heading (under 8 words).
2. bullet_points: 3 to 4 concise, high-impact bullet points explaining key ideas.
3. explanation: 1-2 sentence core insight summarizing the slide clearly.
4. example: A concrete real-world analogy or practical industry example.
5. definition: Key technical term or formal definition if relevant (or empty string).
6. conclusion: Key takeaway or transition to next idea.
7. references: Brief citation, documentation link, or book reference if appropriate.

IMPORTANT RULES:
- First slide MUST be an Introduction / Overview slide.
- Final slide MUST be a Summary & Actionable Takeaways slide.
- Slide content must be in the requested language: {language}.
- If Tanglish is requested, write in colloquial Tamil transliterated into English alphabet (e.g. "Idhoda main purpose enna na...").
- Output MUST be valid strict JSON matching the schema below without markdown backticks.

Output JSON format:
{{
  "topic": "{topic}",
  "slides": [
    {{
      "slide_number": 1,
      "title": "Slide Title",
      "bullet_points": ["Point 1", "Point 2", "Point 3"],
      "explanation": "Clear explanation",
      "example": "Real world example",
      "definition": "Definition or empty string",
      "conclusion": "Takeaway",
      "references": "Reference or empty string"
    }}
  ]
}}
"""
        prompt = f"Topic: {topic}\n"
        if key_points and key_points.strip():
            prompt += f"Specific key points to cover:\n{key_points}\n"
        prompt += f"Generate exactly {num_slides} structured educational slides in JSON format."

        def do_call(m_name: str):
            return client.models.generate_content(
                model=m_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    temperature=0.7,
                ),
            )

        try:
            response = cls._execute_with_fallback(client, active_model, do_call)
            raw_text = response.text.strip() if response.text else "{}"
            if raw_text.startswith("```json"):
                raw_text = raw_text[7:]
            if raw_text.startswith("```"):
                raw_text = raw_text[3:]
            if raw_text.endswith("```"):
                raw_text = raw_text[:-3]

            data = json.loads(raw_text.strip())
            if "slides" not in data or not isinstance(data["slides"], list):
                raise ValueError("Model output did not contain a valid 'slides' list.")

            return data

        except Exception as e:
            logger.error(f"Failed to generate presentation content: {e}")
            raise RuntimeError(f"Error generating presentation with {active_model}: {str(e)}")

    @classmethod
    def generate_slide_narration(
        cls,
        slide: Dict[str, Any],
        slide_number: int,
        total_slides: int,
        topic: str,
        style: str = "Friendly Teacher",
        language: str = "English",
        target_seconds_per_slide: int = 30,
        previous_narration: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> str:
        """Generates conversational, spoken teaching narration for a specific slide."""
        client = get_genai_client()
        active_model = (model_name or AppConfig.get_active_model()).replace("models/", "")
        if active_model in DEPRECATED_MODELS:
            active_model = "gemini-3.8-flash"

        context = f"""
Topic: {topic}
Slide {slide_number} of {total_slides}:
Title: {slide.get('title', '')}
Bullets: {', '.join(slide.get('bullet_points', []))}
Explanation: {slide.get('explanation', '')}
Example: {slide.get('example', '')}
Definition: {slide.get('definition', '')}
"""
        if previous_narration:
            context += f"\nPrevious Slide Ending Narration: \"{previous_narration[-200:]}\"\n"

        system_instruction = f"""
You are a warm, engaging educator teaching in the style of '{style}'.
You are speaking directly to YouTube viewers or students watching this video.

Language: {language}
Target Speaking Time: Approximately {target_seconds_per_slide} seconds (around {int(target_seconds_per_slide * 2.3)} words).

Rules:
1. Speak naturally as if presenting live in a classroom.
2. DO NOT read the bullet points word-for-word. Explain the intuition behind them.
3. Bring in the example naturally ("For instance...", "Imagine if...").
4. If this is Slide 1, open with an inviting, enthusiastic welcome.
5. If this is the final slide, summarize inspiringly and invite questions in the comments.
6. If previous narration exists, make a smooth, natural transition.
7. Language instructions:
   - If English: Use crisp, clear, conversational English.
   - If Tamil: Use natural, spoken Tamil (pure or contemporary teaching Tamil script).
   - If Tanglish: Use Tamil written in English letters mixed with English terms naturally (e.g., "Hello friends! Innaiku namma paaka pora concept romba interesting...").
8. Do NOT output speaker notes or labels like 'Narrator:' or 'Slide 1:'. Output ONLY the spoken script text.
"""
        prompt = f"Write the spoken narration script for Slide {slide_number} now:\n{context}"

        def do_call(m_name: str):
            return client.models.generate_content(
                model=m_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=0.7,
                ),
            )

        response = cls._execute_with_fallback(client, active_model, do_call)
        narration = response.text.strip() if response.text else ""
        narration = re.sub(r"^(Narrator|Teacher|Speaker|Slide\s*\d+):\s*", "", narration, flags=re.IGNORECASE).strip()
        return narration

    @classmethod
    def edit_script_conversational(
        cls,
        current_script: str,
        user_instruction: str,
        slide_info: Dict[str, Any],
        style: str = "Friendly Teacher",
        language: str = "English",
        model_name: Optional[str] = None,
    ) -> str:
        """Applies conversational edits to an existing narration script based on user feedback."""
        client = get_genai_client()
        active_model = (model_name or AppConfig.get_active_model()).replace("models/", "")
        if active_model in DEPRECATED_MODELS:
            active_model = "gemini-3.8-flash"

        prompt = f"""
You are an expert script editor. A teacher has written the following slide narration:

--- CURRENT SCRIPT ---
{current_script}
----------------------

Slide Context:
Title: {slide_info.get('title', '')}
Key points: {', '.join(slide_info.get('bullet_points', []))}
Target Language: {language}
Teaching Style: {style}

Teacher's Edit Instruction:
"{user_instruction}"

Instructions:
1. Apply the user's specific instruction accurately.
2. Preserve what was already good about the script. Do NOT discard everything unless explicitly asked to rewrite from scratch.
3. Keep the narration natural, conversational, and YouTube-ready.
4. Output ONLY the revised script text. No meta explanations, no quotes around the whole text, no 'Here is your revised script:'.
"""
        def do_call(m_name: str):
            return client.models.generate_content(
                model=m_name,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.6),
            )

        response = cls._execute_with_fallback(client, active_model, do_call)
        edited = response.text.strip() if response.text else current_script
        edited = re.sub(r"^(Here is the revised script|Revised Script|Narrator):\s*", "", edited, flags=re.IGNORECASE).strip()
        return edited
