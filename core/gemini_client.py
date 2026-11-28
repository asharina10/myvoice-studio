"""
MyVoice Studio - Gemini Client & Model Discovery
Integrates with the official Google Gen AI Python SDK (google-genai).
Provides dynamic model discovery, connection verification, structured presentation generation,
slide-wise teaching narration, and conversational script refinement with automatic
model failover (e.g. gemini-3.8-flash with fallback to gemini-3.7-flash / gemini-3.5-flash).
"""

import inspect
import json
import logging
import math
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

# Preferred order of active, supported models (prioritize fast flash-lite models)
PREFERRED_ACTIVE_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
]

# Preferred alternate models for automatic fallback when primary model is unavailable
PREFERRED_FALLBACK_MODELS = [
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.7-flash",
]

# Models excluded from automatic fallback (e.g. daily quota exhausted on free tier)
EXCLUDED_FALLBACK_MODELS = {
    "gemini-3.8-flash",
}


def _invoke_call_fn(fn: Any, model_name: str, timeout_sec: float) -> Any:
    """Invokes call_fn with timeout_seconds if accepted, otherwise single argument."""
    try:
        sig = inspect.signature(fn)
        if len(sig.parameters) >= 2 or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
            return fn(model_name, timeout_seconds=timeout_sec)
    except (ValueError, TypeError):
        pass
    try:
        return fn(model_name, timeout_seconds=timeout_sec)
    except TypeError:
        return fn(model_name)


def _is_daily_quota_error(error_msg: str, delay_seconds: float = 0.0) -> bool:
    """Detects if a 429 error indicates daily quota exhaustion (RPD) vs short-term RPM limit."""
    msg = str(error_msg).lower()
    if any(k in msg for k in [
        "per day",
        "requests per day",
        "daily limit",
        "daily quota",
        "rpd",
        "day limit",
        "requests-per-day",
    ]):
        return True
    if delay_seconds >= 3600.0:
        return True
    return False


class ModelQuotaManager:
    """Manages per-model quota tracking, rate limits, and daily exhaustion.
    
    Distinguishes short-term RPM rate limits (seconds cooldown) from daily quota exhaustion (RPD).
    Prevents automatic retries on models with exhausted daily quotas and provides per-model
    status indicators for the UI.
    """

    _model_records: Dict[str, Dict[str, Any]] = {}

    @classmethod
    def _clean_name(cls, model_name: str) -> str:
        return (model_name or "").replace("models/", "").strip()

    @classmethod
    def record_quota_error(cls, model_name: str, delay_seconds: float, error_msg: str) -> None:
        """Records a 429 error against a specific model."""
        model = cls._clean_name(model_name)
        if not model:
            return
        now = time.time()
        is_daily = _is_daily_quota_error(error_msg, delay_seconds)
        cooldown_until = (now + 86400.0) if is_daily else (now + float(delay_seconds))

        cls._model_records[model] = {
            "model": model,
            "is_daily_exhausted": is_daily,
            "cooldown_until": cooldown_until,
            "last_retry_delay": float(delay_seconds),
            "last_error": error_msg,
            "timestamp": now,
        }
        logger.warning(
            f"Quota recorded for model '{model}': is_daily_exhausted={is_daily}, "
            f"delay={delay_seconds:.1f}s, cooldown_until={cooldown_until:.1f}."
        )

    @classmethod
    def is_daily_exhausted(cls, model_name: str) -> bool:
        """Checks whether a specific model has exhausted its daily quota."""
        model = cls._clean_name(model_name)
        rec = cls._model_records.get(model)
        if not rec:
            return False
        if rec.get("is_daily_exhausted", False):
            if time.time() < rec.get("cooldown_until", 0.0):
                return True
            rec["is_daily_exhausted"] = False
        return False

    @classmethod
    def is_cooling_down(cls, model_name: str) -> Tuple[bool, int, str]:
        """Checks whether a specific model is in an active cooldown window."""
        model = cls._clean_name(model_name)
        rec = cls._model_records.get(model)
        if not rec:
            return False, 0, ""
        now = time.time()
        cooldown_until = rec.get("cooldown_until", 0.0)
        if now < cooldown_until:
            rem = max(1, int(cooldown_until - now))
            reason = rec.get("last_error", "Quota exhausted")
            return True, rem, reason
        return False, 0, ""

    @classmethod
    def get_model_status(cls, model_name: str) -> Dict[str, Any]:
        """Returns the current quota status object for a given model."""
        model = cls._clean_name(model_name)
        rec = cls._model_records.get(model, {})
        now = time.time()

        if cls.is_daily_exhausted(model):
            return {
                "model": model,
                "status": "daily_exhausted",
                "status_label": "🔴 Daily Quota Exhausted",
                "can_use": False,
                "is_daily_exhausted": True,
                "remaining_seconds": max(1, int(rec.get("cooldown_until", now + 86400) - now)),
                "message": "Daily request limit (RPD) reached for this model in Google AI Studio. Switch to another model.",
            }

        is_cool, remaining, reason = cls.is_cooling_down(model)
        if is_cool:
            return {
                "model": model,
                "status": "cooldown",
                "status_label": f"🟡 Cooldown ({remaining}s)",
                "can_use": False,
                "is_daily_exhausted": False,
                "remaining_seconds": remaining,
                "message": f"Temporary rate limit active. Please wait {remaining}s before retrying.",
            }

        return {
            "model": model,
            "status": "available",
            "status_label": "🟢 Available",
            "can_use": True,
            "is_daily_exhausted": False,
            "remaining_seconds": 0,
            "message": "Ready to generate content.",
        }

    @classmethod
    def get_all_quota_status(cls, models_list: Optional[List[str]] = None) -> Dict[str, Dict[str, Any]]:
        """Returns a mapping of model names to their quota status."""
        models = list(models_list or AppConfig.DEFAULT_FLASH_MODELS)
        for m in cls._model_records.keys():
            if m not in models and m not in DEPRECATED_MODELS:
                models.append(m)
        return {m: cls.get_model_status(m) for m in models}

    @classmethod
    def reset(cls, model_name: Optional[str] = None) -> None:
        """Resets quota records for a model or all models."""
        if model_name:
            cls._model_records.pop(cls._clean_name(model_name), None)
        else:
            cls._model_records.clear()


class QuotaCooldown:
    """Manages rate-limit cooldown across all Gemini API calls to prevent repeated 429 errors.
    
    Google AI Studio free tier enforces RPM/RPD rate limits at the API key level.
    When a 429 is hit, this manager prevents further network calls until the retry
    window has passed, protecting the user's quota.
    """

    _cooldown_until: float = 0.0
    _last_retry_delay: float = 0.0
    _last_reason: str = ""

    @classmethod
    def trigger(cls, delay_seconds: float, reason: str = "", model_name: Optional[str] = None) -> None:
        """Activates a cooldown window for delay_seconds."""
        cls._last_retry_delay = float(delay_seconds)
        cls._cooldown_until = max(cls._cooldown_until, time.time() + float(delay_seconds))
        cls._last_reason = reason or "Gemini API Quota Exhausted (429 RESOURCE_EXHAUSTED)"
        target_model = model_name or AppConfig.get_active_model()
        ModelQuotaManager.record_quota_error(target_model, delay_seconds, cls._last_reason)
        logger.warning(
            f"QuotaCooldown triggered: cooling down for {delay_seconds:.1f}s until {cls._cooldown_until:.1f}. Reason: {cls._last_reason}"
        )

    @classmethod
    def is_active(cls, model_name: Optional[str] = None) -> Tuple[bool, int, str]:
        """Returns (is_active, remaining_seconds, reason)."""
        now = time.time()
        if model_name:
            if ModelQuotaManager.is_daily_exhausted(model_name):
                return True, 86400, f"Daily quota exhausted for '{model_name}'"
            cool, rem, rsn = ModelQuotaManager.is_cooling_down(model_name)
            if cool:
                return True, rem, rsn

        if now < cls._cooldown_until:
            remaining = max(1, int(cls._cooldown_until - now))
            return True, remaining, cls._last_reason
        return False, 0, ""

    @classmethod
    def get_friendly_message(cls, model_name: Optional[str] = None) -> str:
        """Formats a helpful, friendly rate limit message with Google's retry delay."""
        target_model = model_name or AppConfig.get_active_model()
        if ModelQuotaManager.is_daily_exhausted(target_model):
            return (
                f"⏳ Gemini API Daily Quota Limit Exceeded for '{target_model}' (429 RESOURCE_EXHAUSTED).\n"
                f"Google AI Studio requests-per-day (RPD) limit is reached for this model.\n"
                f"💡 Tip: Select another model (e.g. gemini-3.5-flash-lite or gemini-3.1-flash-lite) in Settings.\n"
                f"💡 Note: Non-Gemini features (PowerPoint editing, Voice profiles, Audio synthesis, Video rendering) continue working without interruption."
            )

        active, remaining, _ = cls.is_active(target_model)
        if active:
            return (
                f"⏳ Gemini API Quota Limit Exceeded (429 RESOURCE_EXHAUSTED).\n"
                f"Google AI Studio rate limit is active. Please wait {remaining}s before retrying (quota cooldown).\n"
                f"💡 Note: Non-Gemini features (PowerPoint editing, Voice profiles, Audio synthesis, Video rendering) continue working without interruption."
            )
        return ""

    @classmethod
    def reset(cls, model_name: Optional[str] = None) -> None:
        """Resets the cooldown state."""
        cls._cooldown_until = 0.0
        cls._last_retry_delay = 0.0
        cls._last_reason = ""
        ModelQuotaManager.reset(model_name)


def _parse_retry_delay(error_msg: str, default_delay: float = 30.0) -> float:
    """Parses Google's retry delay from a 429 RESOURCE_EXHAUSTED error string."""
    patterns = [
        r"retry\s+(?:in|after)?\s*(\d+(?:\.\d+)?)\s*s",
        r"retry\s+after\s*(\d+(?:\.\d+)?)\s*second",
        r"reset\s+in\s*(\d+(?:\.\d+)?)\s*s",
        r"(\d+(?:\.\d+)?)\s*seconds",
    ]
    for pattern in patterns:
        m = re.search(pattern, str(error_msg), re.IGNORECASE)
        if m:
            try:
                val = float(m.group(1))
                if val > 0:
                    return min(val, 120.0)
            except (ValueError, TypeError):
                pass
    return default_delay


def _is_429_error(err: Exception) -> bool:
    """Checks whether an exception indicates HTTP 429 RESOURCE_EXHAUSTED."""
    err_str = str(err)
    if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
        return True
    code = getattr(err, "code", None)
    if code == 429:
        return True
    return False


def get_genai_client(api_key: Optional[str] = None, timeout_ms: int = 20000) -> genai.Client:
    """Returns an authenticated GenAI Client using the provided or configured API key
    with a bounded request timeout (milliseconds) and single-attempt retry policy."""
    key = api_key or AppConfig.get_api_key()
    if not key:
        raise ValueError("Gemini API key is not configured. Please add your API key in Settings.")
    http_opts = types.HttpOptions(
        timeout=int(timeout_ms),
        retry_options=types.HttpRetryOptions(attempts=1),
    )
    return genai.Client(api_key=key, http_options=http_opts)


class GeminiService:
    """Core AI services for presentation content, narration, and script editing."""

    @classmethod
    def test_connection(cls, api_key: Optional[str] = None, model_name: Optional[str] = None) -> Dict[str, Any]:
        """Tests connectivity to the Gemini API, checks quota, and retrieves verified available models."""
        target_model = (model_name or AppConfig.get_active_model()).replace("models/", "").strip()
        if target_model in DEPRECATED_MODELS:
            target_model = "gemini-3.8-flash"

        # 1. Check rate-limit cooldown and daily quota for target model
        active, remaining, reason = QuotaCooldown.is_active(target_model)
        if active:
            models_list = AppConfig.DEFAULT_FLASH_MODELS
            return {
                "success": False,
                "message": QuotaCooldown.get_friendly_message(target_model),
                "models": models_list,
                "active_model": AppConfig.get_active_model(),
                "model_quota_status": ModelQuotaManager.get_all_quota_status(models_list),
            }

        target_key = (api_key if api_key is not None else AppConfig.get_api_key()).strip()
        if not target_key:
            return {
                "success": False,
                "message": "API Key is empty. Please enter your Gemini API key in Settings.",
                "models": AppConfig.DEFAULT_FLASH_MODELS,
                "active_model": AppConfig.get_active_model(),
                "model_quota_status": ModelQuotaManager.get_all_quota_status(AppConfig.DEFAULT_FLASH_MODELS),
            }

        try:
            client = get_genai_client(api_key=target_key, timeout_ms=15000)

            # Discover available models dynamically
            available_models = cls.discover_models(client=client)

            # Verify with an actual generation request
            verified_model, reply = cls._verify_model_connectivity(client, target_model, available_models)

            # Preserve the configured model; do not silently rewrite user configuration!
            configured_model = AppConfig.get_active_model()
            models_list = available_models if available_models else AppConfig.DEFAULT_FLASH_MODELS
            if configured_model not in models_list:
                models_list = [configured_model] + models_list

            return {
                "success": True,
                "message": f"Connected successfully to Gemini! Verified response with '{verified_model}'.",
                "models": models_list,
                "active_model": configured_model,
                "model_quota_status": ModelQuotaManager.get_all_quota_status(models_list),
                "reply": reply,
            }

        except (ClientError, APIError) as e:
            err_msg = str(e)
            if _is_429_error(e):
                delay = _parse_retry_delay(err_msg)
                ModelQuotaManager.record_quota_error(target_model, delay, err_msg)
                QuotaCooldown.trigger(delay, err_msg, model_name=target_model)
                friendly = QuotaCooldown.get_friendly_message(target_model)
            elif "404" in err_msg or "NOT_FOUND" in err_msg:
                friendly = f"Model '{target_model}' is no longer available. Google recommends 'gemini-3.8-flash'."
            elif "401" in err_msg or "403" in err_msg or "API_KEY_INVALID" in err_msg or "PERMISSION_DENIED" in err_msg:
                friendly = "Invalid API Key. Please verify your Gemini API key from Google AI Studio."
            else:
                friendly = f"Gemini API Error: {err_msg}"
            return {
                "success": False,
                "message": friendly,
                "models": AppConfig.DEFAULT_FLASH_MODELS,
                "active_model": AppConfig.get_active_model(),
                "model_quota_status": ModelQuotaManager.get_all_quota_status(AppConfig.DEFAULT_FLASH_MODELS),
            }

        except ServerError as e:
            err_msg = str(e)
            if "503" in err_msg or "UNAVAILABLE" in err_msg:
                friendly = f"Model '{target_model}' is currently experiencing a temporary demand spike (503). Automatic fallback to alternative flash models is enabled."
            else:
                friendly = f"Gemini Server Error (5xx): {err_msg}"
            return {
                "success": False,
                "message": friendly,
                "models": AppConfig.DEFAULT_FLASH_MODELS,
                "active_model": AppConfig.get_active_model(),
                "model_quota_status": ModelQuotaManager.get_all_quota_status(AppConfig.DEFAULT_FLASH_MODELS),
            }

        except ValueError as e:
            friendly = f"Configuration error: {str(e)}"
            return {
                "success": False,
                "message": friendly,
                "models": AppConfig.DEFAULT_FLASH_MODELS,
                "active_model": AppConfig.get_active_model(),
                "model_quota_status": ModelQuotaManager.get_all_quota_status(AppConfig.DEFAULT_FLASH_MODELS),
            }

        except Exception as e:
            err_str = str(e)
            if _is_429_error(e):
                delay = _parse_retry_delay(err_str)
                ModelQuotaManager.record_quota_error(target_model, delay, err_str)
                QuotaCooldown.trigger(delay, err_str, model_name=target_model)
                friendly = QuotaCooldown.get_friendly_message(target_model)
            elif "401" in err_str or "403" in err_str or "API_KEY_INVALID" in err_str or "PERMISSION_DENIED" in err_str:
                friendly = "Invalid API Key. Please verify your Gemini API key from Google AI Studio."
            else:
                friendly = f"Connection failed: {err_str}"
            return {
                "success": False,
                "message": friendly,
                "models": AppConfig.DEFAULT_FLASH_MODELS,
                "active_model": AppConfig.get_active_model(),
                "model_quota_status": ModelQuotaManager.get_all_quota_status(AppConfig.DEFAULT_FLASH_MODELS),
            }

    @classmethod
    def _verify_model_connectivity(cls, client: genai.Client, primary_model: str, available_models: List[str]) -> Tuple[str, str]:
        """Tries primary model; if 404 or 503 occurs, tries at most one alternative candidate.
        If 429 occurs, immediately triggers cooldown and stops candidate iteration."""
        candidates = [primary_model] + [m for m in available_models if m != primary_model]
        last_error = None
        attempt_count = 0

        for cand in candidates:
            if cand in DEPRECATED_MODELS or ModelQuotaManager.is_daily_exhausted(cand):
                continue
            attempt_count += 1
            if attempt_count > 2:
                # Stop after 2 model attempts to prevent Vercel serverless execution timeouts
                break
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
                if _is_429_error(e):
                    delay = _parse_retry_delay(str(e))
                    ModelQuotaManager.record_quota_error(cand, delay, str(e))
                    QuotaCooldown.trigger(delay, str(e), model_name=cand)
                    logger.warning(f"Verification of {cand} hit 429 RESOURCE_EXHAUSTED. Halting candidate verification.")
                    raise e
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
                client = get_genai_client(api_key=key, timeout_ms=15000)

            models_pager = client.models.list()
            discovered = []

            for m in models_pager:
                m_name = m.name.replace("models/", "") if hasattr(m, "name") and m.name else ""
                
                # Check generation capabilities
                supports_generate = False
                if hasattr(m, "supported_actions") and m.supported_actions:
                    supports_generate = "generateContent" in m.supported_actions
                elif hasattr(m, "supported_generation_methods") and m.supported_generation_methods:
                    supports_generate = "generateContent" in m.supported_generation_methods
                elif hasattr(m, "capabilities") and m.capabilities:
                    supports_generate = "generateContent" in m.capabilities

                # Only include conversational/text models, filter out deprecated and image/vision-only
                lower_name = m_name.lower()
                is_deprecated = m_name in DEPRECATED_MODELS
                is_irrelevant = any(x in lower_name for x in ["embedding", "image", "imagen", "vision", "aqa", "banana", "robotics", "audio-bidi"])

                if supports_generate and "gemini" in lower_name and not is_deprecated and not is_irrelevant:
                    discovered.append(m_name)

            if discovered:
                # Prioritize: 3.8-flash, 3.7-flash, 3.5-flash, 3.5-flash-lite, 3.1-flash-lite, other flash, pro, others
                def sort_priority(item: str) -> Tuple[int, str]:
                    lower = item.lower()
                    if "3.8-flash" in lower:
                        return (0, lower)
                    if "3.7-flash" in lower:
                        return (1, lower)
                    if "3.5-flash-lite" in lower:
                        return (3, lower)
                    if "3.5-flash" in lower:
                        return (2, lower)
                    if "3.1-flash-lite" in lower:
                        return (4, lower)
                    if "flash-lite" in lower:
                        return (5, lower)
                    if "flash" in lower:
                        return (6, lower)
                    if "pro" in lower:
                        return (7, lower)
                    return (8, lower)

                discovered = sorted(list(set(discovered)), key=sort_priority)
                return discovered

            return AppConfig.DEFAULT_FLASH_MODELS

        except (ClientError, APIError) as e:
            err_str = str(e)
            if _is_429_error(e) or any(x in err_str for x in ["401", "403", "API_KEY_INVALID", "PERMISSION_DENIED"]):
                raise e
            logger.warning(f"Could not discover models dynamically: {e}")
            return AppConfig.DEFAULT_FLASH_MODELS
        except Exception as e:
            err_str = str(e)
            if _is_429_error(e) or any(x in err_str for x in ["401", "403", "API_KEY_INVALID", "PERMISSION_DENIED"]):
                raise e
            logger.warning(f"Could not discover models dynamically: {e}")
            return AppConfig.DEFAULT_FLASH_MODELS

    @classmethod
    def _execute_with_fallback(
        cls,
        client: genai.Client,
        primary_model: str,
        call_fn,
        max_timeout_seconds: float = 42.0,
        max_fallbacks: int = 1,
    ) -> Any:
        """Executes a generation call with strict time-budgeting and fallback.
        
        Strict 429 & Quota Guarantee:
        1. If a model has exhausted its daily quota (RPD), it is NEVER automatically retried.
        2. If HTTP 429 RESOURCE_EXHAUSTED is encountered, records per-model quota status
           and does NOT cascade to other models to prevent burning API quota.
        3. Activates ModelQuotaManager & QuotaCooldown immediately and raises friendly message.
        
        Serverless Timeout Protection (42s Budget):
        4. Strict overall wall-clock budget (approx. 42 seconds) to guarantee safe termination
           well before Vercel's 60-second execution ceiling.
        5. Limits fallback to AT MOST one alternate model after the primary model fails.
        6. If the remaining budget before an attempt is insufficient (< 8.0s), immediately halts
           and returns a structured JSON error instead of letting Vercel crash with an unhandled 504.
        """
        clean_primary = primary_model.replace("models/", "").strip()

        # Check if primary model has exhausted daily quota
        if ModelQuotaManager.is_daily_exhausted(clean_primary):
            raise RuntimeError(QuotaCooldown.get_friendly_message(clean_primary))

        # Check if primary model is cooling down
        is_cool, rem, _ = ModelQuotaManager.is_cooling_down(clean_primary)
        if is_cool:
            raise RuntimeError(
                f"Rate limit cooldown active for model '{clean_primary}' ({rem}s remaining). Please wait before retrying."
            )

        # Check global rate limit cooldown
        active, remaining, reason = QuotaCooldown.is_active(clean_primary)
        if active:
            raise RuntimeError(QuotaCooldown.get_friendly_message(clean_primary))

        # Candidates list: primary model first, followed by at most 1 preferred active alternate
        candidates = [clean_primary]
        if max_fallbacks > 0:
            for m in PREFERRED_FALLBACK_MODELS:
                if (
                    m not in candidates
                    and m not in DEPRECATED_MODELS
                    and m not in EXCLUDED_FALLBACK_MODELS
                    and not ModelQuotaManager.is_daily_exhausted(m)
                    and not ModelQuotaManager.is_cooling_down(m)[0]
                ):
                    candidates.append(m)
                    break  # Limit fallback to AT MOST ONE alternate model!

        start_time = time.time()
        overall_budget = float(max_timeout_seconds)
        last_error = None
        attempt_count = 0

        for idx, model in enumerate(candidates):
            # Strict check: never retry a model that exhausted its daily quota
            if ModelQuotaManager.is_daily_exhausted(model) or (model in EXCLUDED_FALLBACK_MODELS and idx > 0):
                continue

            elapsed = time.time() - start_time
            time_left = overall_budget - elapsed
            if time_left < 8.0:
                logger.warning(
                    f"[DIAGNOSTICS] Halting model fallback: elapsed {elapsed:.1f}s reached budget {overall_budget:.1f}s. "
                    f"Candidate '{model}' not attempted."
                )
                if last_error:
                    raise last_error
                raise TimeoutError(
                    f"Application execution budget exceeded ({overall_budget:.0f}s limit reached). "
                    f"Model '{clean_primary}' could not complete in time."
                )

            # Dynamic per-request timeout: primary gets up to 30s, fallback gets remaining budget - 2s buffer
            req_timeout = min(30.0, max(5.0, time_left - 2.0))

            attempt_count += 1
            try:
                logger.info(
                    f"[DIAGNOSTICS] Attempt {attempt_count}/{len(candidates)}: "
                    f"Generating with model '{model}' (timeout: {req_timeout:.1f}s, elapsed: {elapsed:.1f}s)..."
                )
                response = _invoke_call_fn(call_fn, model, req_timeout)
                total_elapsed = time.time() - start_time
                logger.info(
                    f"[DIAGNOSTICS] Success with model '{model}' in {total_elapsed:.2f}s (attempt {attempt_count})."
                )
                try:
                    response._effective_model = model
                    response._elapsed_seconds = total_elapsed
                    response._attempt_count = attempt_count
                except Exception:
                    pass
                return response

            except (ServerError, ClientError) as e:
                err_str = str(e)
                last_error = e
                elapsed = time.time() - start_time

                # 429 RESOURCE_EXHAUSTED: Record per-model quota, do NOT cascade to other models
                if _is_429_error(e):
                    delay = _parse_retry_delay(err_str)
                    ModelQuotaManager.record_quota_error(model, delay, err_str)
                    QuotaCooldown.trigger(delay, err_str, model_name=model)
                    msg = QuotaCooldown.get_friendly_message(model)
                    logger.warning(
                        f"[DIAGNOSTICS] 429 RESOURCE_EXHAUSTED on '{model}' after {elapsed:.1f}s. "
                        f"Halting all model fallbacks to preserve API key. Cooldown: {delay}s."
                    )
                    raise RuntimeError(msg) from e

                # Check for transient server errors or deadlines (503 UNAVAILABLE, 504 DEADLINE_EXCEEDED, 404 NOT_FOUND)
                is_transient = any(code in err_str for code in [
                    "503", "504", "404", "UNAVAILABLE", "DEADLINE_EXCEEDED", "NOT_FOUND"
                ])

                if is_transient:
                    logger.warning(
                        f"[DIAGNOSTICS] Model '{model}' returned transient error ({err_str[:80]}) after {elapsed:.1f}s. "
                        f"Fallbacks remaining: {len(candidates) - 1 - idx}"
                    )
                    remaining_budget = overall_budget - (time.time() - start_time)
                    if idx < len(candidates) - 1 and remaining_budget >= 8.0:
                        time.sleep(0.5)
                        continue
                    else:
                        if "504" in err_str or "DEADLINE_EXCEEDED" in err_str:
                            raise TimeoutError(
                                f"Google Gemini API deadline exceeded (504 DEADLINE_EXCEEDED) for model '{model}'. "
                                f"Google's servers took longer than {int(req_timeout)}s to generate slide content."
                            ) from e
                        elif "503" in err_str or "UNAVAILABLE" in err_str:
                            raise RuntimeError(
                                f"Model '{model}' is temporarily unavailable due to high Google Cloud demand (503 UNAVAILABLE). "
                                f"Please try again in a moment."
                            ) from e
                        else:
                            raise RuntimeError(f"Model '{model}' error: {err_str}") from e

                raise e

            except Exception as e:
                if _is_429_error(e):
                    delay = _parse_retry_delay(str(e))
                    ModelQuotaManager.record_quota_error(model, delay, str(e))
                    QuotaCooldown.trigger(delay, str(e), model_name=model)
                    raise RuntimeError(QuotaCooldown.get_friendly_message(model)) from e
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
        api_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generates structured presentation content for PowerPoint using Gemini."""
        if not topic or not topic.strip():
            raise ValueError("Topic name cannot be empty.")

        num_slides = max(1, min(15, int(num_slides)))
        target_duration_minutes = max(1, min(60, int(target_duration_minutes)))

        active, remaining, _ = QuotaCooldown.is_active()
        if active:
            raise RuntimeError(QuotaCooldown.get_friendly_message())

        # Validate requested model name if provided
        requested_model = (model_name or "").replace("models/", "").strip()
        if requested_model:
            clean_req = requested_model.lower()
            if clean_req in DEPRECATED_MODELS:
                raise ValueError(
                    f"Model '{requested_model}' has been discontinued. "
                    f"Please select 'gemini-3.8-flash' or 'gemini-3.5-flash-lite' in Settings."
                )
            if not clean_req.startswith("gemini-"):
                raise ValueError(
                    f"Invalid model name '{requested_model}'. Model name must begin with 'gemini-'."
                )
            active_model = requested_model
        else:
            active_model = AppConfig.get_active_model().replace("models/", "").strip()
            if active_model in DEPRECATED_MODELS:
                active_model = "gemini-3.5-flash-lite"

        client = get_genai_client(api_key=api_key, timeout_ms=30000)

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

        def do_call(m_name: str, timeout_seconds: float = 30.0):
            timeout_ms = int(max(5.0, timeout_seconds) * 1000)
            return client.models.generate_content(
                model=m_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    temperature=0.7,
                    http_options=types.HttpOptions(
                        timeout=timeout_ms,
                        retry_options=types.HttpRetryOptions(attempts=1),
                    ),
                ),
            )

        try:
            response = cls._execute_with_fallback(
                client=client,
                primary_model=active_model,
                call_fn=do_call,
                max_timeout_seconds=42.0,
                max_fallbacks=1,
            )
            raw_text = response.text.strip() if response.text else "{}"
            if raw_text.startswith("```json"):
                raw_text = raw_text[7:]
            if raw_text.startswith("```"):
                raw_text = raw_text[3:]
            if raw_text.endswith("```"):
                raw_text = raw_text[:-3]

            raw_text = raw_text.strip()
            try:
                data = json.loads(raw_text)
            except json.JSONDecodeError:
                # Robust regex extraction of JSON object block if surrounded by prose
                match = re.search(r"(\{[\s\S]*\})", raw_text)
                if match:
                    data = json.loads(match.group(1))
                else:
                    raise ValueError("Model output did not contain valid JSON.")

            if "slides" not in data or not isinstance(data["slides"], list):
                raise ValueError("Model output did not contain a valid 'slides' list.")

            effective_model = getattr(response, "_effective_model", active_model)
            elapsed_seconds = getattr(response, "_elapsed_seconds", 0.0)
            attempt_count = getattr(response, "_attempt_count", 1)

            data["diagnostics"] = {
                "effective_model": effective_model,
                "elapsed_seconds": round(elapsed_seconds, 2),
                "attempt_count": attempt_count,
                "requested_model": model_name or active_model,
            }
            logger.info(
                f"[DIAGNOSTICS] Presentation content generated successfully: effective_model='{effective_model}', "
                f"elapsed={elapsed_seconds:.2f}s, attempts={attempt_count}, "
                f"requested_model='{model_name or active_model}', slides={len(data.get('slides', []))}"
            )
            return data

        except Exception as e:
            if "⏳" in str(e):
                raise e
            fail_cat = (
                "quota_429" if _is_429_error(e)
                else ("timeout_budget" if isinstance(e, TimeoutError) or "budget" in str(e).lower() or "deadline" in str(e).lower()
                else "server_error")
            )
            logger.error(
                f"[DIAGNOSTICS] Presentation generation failed: model='{active_model}', "
                f"category='{fail_cat}', error='{str(e)}'"
            )
            if isinstance(e, TimeoutError):
                raise e
            err_text = str(e)
            if err_text.startswith("Google Gemini API") or err_text.startswith("Model '") or err_text.startswith("Application execution"):
                raise RuntimeError(err_text)
            raise RuntimeError(f"Error generating presentation with {active_model}: {err_text}")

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
        api_key: Optional[str] = None,
    ) -> str:
        """Generates conversational, spoken teaching narration for a specific slide."""
        active, remaining, _ = QuotaCooldown.is_active()
        if active:
            raise RuntimeError(QuotaCooldown.get_friendly_message())

        client = get_genai_client(api_key=api_key)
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
        api_key: Optional[str] = None,
    ) -> str:
        """Applies conversational edits to an existing narration script based on user feedback."""
        active, remaining, _ = QuotaCooldown.is_active()
        if active:
            raise RuntimeError(QuotaCooldown.get_friendly_message())

        client = get_genai_client(api_key=api_key)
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
