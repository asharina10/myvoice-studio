"""
Unit tests for Gemini Error Handling: 401, 403, 404, 503, and 429
"""

from unittest.mock import MagicMock, patch
import pytest
from google.genai.errors import ClientError, ServerError
from core.config import AppConfig
from core.gemini_client import GeminiService, QuotaCooldown, ModelQuotaManager, PREFERRED_ACTIVE_MODELS


def test_gemini_401_invalid_key():
    QuotaCooldown.reset()
    with patch("core.gemini_client.genai.Client") as mock_client_cls:
        mock_inst = MagicMock()
        mock_client_cls.return_value = mock_inst
        mock_inst.models.list.side_effect = ClientError(
            401,
            {"error": {"message": "API key not valid. Please pass a valid API key.", "status": "API_KEY_INVALID"}},
        )

        res = GeminiService.test_connection(api_key="invalid_test_key_xyz")
        assert res["success"] is False
        assert "invalid" in res["message"].lower() or "api key" in res["message"].lower()


def test_gemini_403_permission_denied():
    QuotaCooldown.reset()
    with patch("core.gemini_client.genai.Client") as mock_client_cls:
        mock_inst = MagicMock()
        mock_client_cls.return_value = mock_inst
        mock_inst.models.list.side_effect = ClientError(
            403,
            {"error": {"message": "Permission denied on resource.", "status": "PERMISSION_DENIED"}},
        )

        res = GeminiService.test_connection(api_key="forbidden_key_123")
        assert res["success"] is False
        assert "invalid" in res["message"].lower() or "client error" in res["message"].lower()


def test_gemini_404_model_not_found():
    QuotaCooldown.reset()
    with patch("core.gemini_client.genai.Client") as mock_client_cls:
        mock_inst = MagicMock()
        mock_client_cls.return_value = mock_inst
        err_404 = ClientError(
            404,
            {"error": {"message": "models/gemini-old-model is not found.", "status": "NOT_FOUND"}},
        )
        mock_inst.models.list.return_value = []
        mock_inst.models.generate_content.side_effect = err_404

        res = GeminiService.test_connection(api_key="valid_key", model_name="gemini-old-model")
        assert res["success"] is False
        assert "no longer available" in res["message"].lower() or "404" in res["message"].lower()


def test_gemini_503_failover_to_next_candidate():
    QuotaCooldown.reset()
    mock_client = MagicMock()
    mock_call = MagicMock()

    # Model 1 gives 503 UNAVAILABLE, Model 2 succeeds
    mock_call.side_effect = [
        ServerError(503, {"error": {"message": "Model experiencing high demand.", "status": "UNAVAILABLE"}}),
        "Success from fallback model",
    ]

    result = GeminiService._execute_with_fallback(mock_client, "gemini-3.8-flash", mock_call)
    assert result == "Success from fallback model"
    assert mock_call.call_count == 2


def test_gemini_429_blocks_subsequent_calls():
    QuotaCooldown.reset()
    assert QuotaCooldown.is_active()[0] is False

    # Trigger cooldown
    QuotaCooldown.trigger(30.0, "Test 429 Quota Exceeded")
    assert QuotaCooldown.is_active()[0] is True

    # Attempting to call generation during cooldown must raise RuntimeError immediately without network
    with pytest.raises(RuntimeError) as exc_info:
        GeminiService.generate_presentation_content(topic="Any Topic")

    assert "429 RESOURCE_EXHAUSTED" in str(exc_info.value)
    assert "cooldown" in str(exc_info.value).lower()

    # Attempting test_connection during cooldown must return friendly dict without network
    res = GeminiService.test_connection(api_key="any_key")
    assert res["success"] is False
    assert "429 RESOURCE_EXHAUSTED" in res["message"]

    QuotaCooldown.reset()


def test_flash_lite_models_configured():
    """Verify gemini-3.5-flash-lite and gemini-3.1-flash-lite are in default & preferred lists."""
    assert "gemini-3.5-flash-lite" in AppConfig.DEFAULT_FLASH_MODELS
    assert "gemini-3.1-flash-lite" in AppConfig.DEFAULT_FLASH_MODELS
    assert "gemini-3.5-flash-lite" in PREFERRED_ACTIVE_MODELS
    assert "gemini-3.1-flash-lite" in PREFERRED_ACTIVE_MODELS


def test_discover_models_requires_generate_content():
    """Verify discover_models dynamically filters models without generateContent capability."""
    mock_client = MagicMock()

    m_valid1 = MagicMock()
    m_valid1.name = "models/gemini-3.5-flash-lite"
    m_valid1.supported_actions = ["generateContent", "countTokens"]

    m_valid2 = MagicMock()
    m_valid2.name = "models/gemini-3.1-flash-lite"
    m_valid2.supported_actions = ["generateContent"]

    m_no_generate = MagicMock()
    m_no_generate.name = "models/gemini-embedding-001"
    m_no_generate.supported_actions = ["embedContent"]

    m_deprecated = MagicMock()
    m_deprecated.name = "models/gemini-1.5-flash"
    m_deprecated.supported_actions = ["generateContent"]

    mock_client.models.list.return_value = [m_valid1, m_valid2, m_no_generate, m_deprecated]

    discovered = GeminiService.discover_models(client=mock_client)
    assert "gemini-3.5-flash-lite" in discovered
    assert "gemini-3.1-flash-lite" in discovered
    assert "gemini-embedding-001" not in discovered
    assert "gemini-1.5-flash" not in discovered


def test_per_model_quota_isolation():
    """Verify quota errors are tracked separately per model; exhausting one model does not exhaust another."""
    ModelQuotaManager.reset()

    # Record 429 daily exhaustion for gemini-3.8-flash
    ModelQuotaManager.record_quota_error(
        "gemini-3.8-flash",
        86400.0,
        "429 Quota exceeded for quota metric 'generate-content-requests-per-day' per day.",
    )

    # 3.8-flash should be marked daily exhausted
    assert ModelQuotaManager.is_daily_exhausted("gemini-3.8-flash") is True
    status_38 = ModelQuotaManager.get_model_status("gemini-3.8-flash")
    assert status_38["status"] == "daily_exhausted"
    assert status_38["can_use"] is False

    # 3.5-flash-lite and 3.1-flash-lite must remain available
    assert ModelQuotaManager.is_daily_exhausted("gemini-3.5-flash-lite") is False
    status_35_lite = ModelQuotaManager.get_model_status("gemini-3.5-flash-lite")
    assert status_35_lite["status"] == "available"
    assert status_35_lite["can_use"] is True

    assert ModelQuotaManager.is_daily_exhausted("gemini-3.1-flash-lite") is False
    status_31_lite = ModelQuotaManager.get_model_status("gemini-3.1-flash-lite")
    assert status_31_lite["status"] == "available"
    assert status_31_lite["can_use"] is True

    ModelQuotaManager.reset()


def test_daily_quota_exhaustion_blocks_automatic_retry():
    """Verify models with exhausted daily quotas are not automatically retried."""
    ModelQuotaManager.reset()
    mock_client = MagicMock()
    mock_call = MagicMock()

    # Mark 3.8-flash as daily exhausted
    ModelQuotaManager.record_quota_error("gemini-3.8-flash", 86400.0, "Daily quota exceeded (requests per day).")

    # Calling with primary model 3.8-flash must immediately raise error without invoking network call
    with pytest.raises(RuntimeError) as exc_info:
        GeminiService._execute_with_fallback(mock_client, "gemini-3.8-flash", mock_call)

    assert "daily quota limit exceeded" in str(exc_info.value).lower()
    assert mock_call.call_count == 0

    # Clean up
    ModelQuotaManager.reset()


def test_select_and_save_active_model():
    """Verify selecting and saving an active model."""
    orig = AppConfig.get_active_model()
    try:
        AppConfig.set_active_model("gemini-3.5-flash-lite")
        assert AppConfig.get_active_model() == "gemini-3.5-flash-lite"

        AppConfig.set_active_model("gemini-3.1-flash-lite")
        assert AppConfig.get_active_model() == "gemini-3.1-flash-lite"
    finally:
        AppConfig.set_active_model(orig)


def test_gemini_503_fallback_limited_to_one_alternate():
    """Verify fallback is strictly capped at one alternate model (max 2 attempts total)."""
    QuotaCooldown.reset()
    mock_client = MagicMock()
    mock_call = MagicMock()

    # Both primary and alternate fail with 503
    mock_call.side_effect = [
        ServerError(503, {"error": {"message": "Primary high demand", "status": "UNAVAILABLE"}}),
        ServerError(503, {"error": {"message": "Alternate high demand", "status": "UNAVAILABLE"}}),
        "Should not reach model 3",
    ]

    with pytest.raises(RuntimeError) as exc_info:
        GeminiService._execute_with_fallback(
            client=mock_client,
            primary_model="gemini-3.8-flash",
            call_fn=mock_call,
            max_timeout_seconds=42.0,
            max_fallbacks=1,
        )

    # Must have attempted exactly 2 models (primary + 1 alternate), not 3+
    assert mock_call.call_count == 2
    assert "503" in str(exc_info.value) or "temporarily unavailable" in str(exc_info.value).lower()


def test_gemini_overall_deadline_stops_retries():
    """Verify that when time budget is exhausted, retries halt immediately."""
    QuotaCooldown.reset()
    mock_client = MagicMock()
    mock_call = MagicMock()

    # Set tiny timeout budget (0.1s) so the deadline check triggers immediately
    with pytest.raises((TimeoutError, RuntimeError)) as exc_info:
        GeminiService._execute_with_fallback(
            client=mock_client,
            primary_model="gemini-3.8-flash",
            call_fn=mock_call,
            max_timeout_seconds=0.01,
            max_fallbacks=1,
        )

    assert "budget" in str(exc_info.value).lower() or "timed out" in str(exc_info.value).lower()
    assert mock_call.call_count == 0


def test_gemini_generate_presentation_content_respects_requested_model():
    """Verify generate_presentation_content uses the explicitly passed model_name."""
    QuotaCooldown.reset()
    with patch("core.gemini_client.get_genai_client") as mock_get_client:
        mock_client = MagicMock()
        mock_get_client.return_value = mock_client
        mock_response = MagicMock()
        mock_response.text = '{"topic": "Physics", "slides": [{"slide_number": 1, "title": "Intro", "bullet_points": ["A"]}]}'
        mock_client.models.generate_content.return_value = mock_response

        # Request gemini-3.5-flash-lite while default is gemini-3.8-flash
        res = GeminiService.generate_presentation_content(
            topic="Physics",
            model_name="gemini-3.5-flash-lite",
            api_key="valid_key",
        )

        assert res["topic"] == "Physics"
        assert res["diagnostics"]["effective_model"] == "gemini-3.5-flash-lite"
        assert res["diagnostics"]["requested_model"] == "gemini-3.5-flash-lite"
        # Assert generate_content was called with gemini-3.5-flash-lite, NOT gemini-3.8-flash
        mock_client.models.generate_content.assert_called_once()
        assert mock_client.models.generate_content.call_args.kwargs["model"] == "gemini-3.5-flash-lite"


def test_gemini_discontinued_model_rejected():
    """Verify deprecated or invalid model names are rejected with ValueError."""
    with pytest.raises(ValueError) as exc_info:
        GeminiService.generate_presentation_content(
            topic="Physics",
            model_name="gemini-1.5-flash",
            api_key="valid_key",
        )
    assert "discontinued" in str(exc_info.value).lower()

    with pytest.raises(ValueError) as exc_info2:
        GeminiService.generate_presentation_content(
            topic="Physics",
            model_name="unsupported-model-x",
            api_key="valid_key",
        )
    assert "must begin with 'gemini-'" in str(exc_info2.value).lower()


def test_gemini_sdk_timeout_30s_and_x_server_timeout_header():
    """Verify that presentation generation configures 30s timeout and X-Server-Timeout header is 30."""
    from google.genai._api_client import populate_server_timeout_header
    headers = {}
    populate_server_timeout_header(headers, 30.0)
    assert headers.get("X-Server-Timeout") == "30"

    QuotaCooldown.reset()
    with patch("core.gemini_client.get_genai_client") as mock_get_client:
        mock_client = MagicMock()
        mock_get_client.return_value = mock_client
        mock_response = MagicMock()
        mock_response.text = '{"topic": "Physics", "slides": [{"slide_number": 1, "title": "Intro", "bullet_points": ["A"]}]}'
        mock_client.models.generate_content.return_value = mock_response

        GeminiService.generate_presentation_content(
            topic="Physics",
            model_name="gemini-3.5-flash-lite",
            api_key="valid_key",
        )

        mock_client.models.generate_content.assert_called_once()
        call_kwargs = mock_client.models.generate_content.call_args.kwargs
        cfg = call_kwargs["config"]
        # Verify timeout is 30,000 ms (30 seconds)
        assert cfg.http_options.timeout == 30000
        # Verify single-attempt retry options
        assert cfg.http_options.retry_options.attempts == 1


def test_gemini_504_deadline_exceeded_triggers_fallback():
    """Verify that a 504 DEADLINE_EXCEEDED on primary model triggers fallback to alternate model."""
    QuotaCooldown.reset()
    mock_client = MagicMock()
    mock_call = MagicMock()

    mock_success = MagicMock()
    mock_success.text = '{"topic": "Physics", "slides": [{"slide_number": 1, "title": "Intro"}]}'

    # Primary fails with 504 DEADLINE_EXCEEDED, alternate succeeds
    mock_call.side_effect = [
        ServerError(504, {"error": {"message": "Deadline expired before operation could complete.", "status": "DEADLINE_EXCEEDED"}}),
        mock_success,
    ]

    res = GeminiService._execute_with_fallback(
        client=mock_client,
        primary_model="gemini-3.5-flash-lite",
        call_fn=mock_call,
        max_timeout_seconds=42.0,
        max_fallbacks=1,
    )

    # Must have attempted primary, then successfully fallen back to alternate
    assert mock_call.call_count == 2
    assert res._effective_model == "gemini-3.1-flash-lite"
    assert res._attempt_count == 2


def test_gemini_fallback_never_selects_exhausted_gemini_3_8_flash():
    """Verify that when primary is gemini-3.5-flash-lite, fallback NEVER selects gemini-3.8-flash."""
    QuotaCooldown.reset()
    mock_client = MagicMock()
    recorded_models = []

    def tracking_call(model_name, timeout_seconds=30.0):
        recorded_models.append(model_name)
        raise ServerError(504, {"error": {"message": "Deadline expired", "status": "DEADLINE_EXCEEDED"}})

    with pytest.raises((TimeoutError, RuntimeError)):
        GeminiService._execute_with_fallback(
            client=mock_client,
            primary_model="gemini-3.5-flash-lite",
            call_fn=tracking_call,
            max_timeout_seconds=42.0,
            max_fallbacks=1,
        )

    # gemini-3.8-flash must NEVER appear in the attempted models list!
    assert "gemini-3.8-flash" not in recorded_models
    assert recorded_models[0] == "gemini-3.5-flash-lite"
    assert recorded_models[1] == "gemini-3.1-flash-lite"


def test_gemini_insufficient_time_stops_fallback():
    """Verify that if remaining budget is < 8.0s after primary attempt, fallback does not start."""
    QuotaCooldown.reset()
    mock_client = MagicMock()
    mock_call = MagicMock(
        side_effect=ServerError(504, {"error": {"message": "Deadline expired", "status": "DEADLINE_EXCEEDED"}})
    )

    with patch("time.time") as mock_time:
        # Start at t=0; candidate 0 check: elapsed=0, time_left=12.0 >= 8.0 -> primary runs
        # After attempt 1 fails at t=7.0: candidate 1 check: elapsed=7.0, time_left=5.0 < 8.0 -> halts!
        mock_time.side_effect = [0.0, 0.0, 0.0, 7.0, 7.0, 7.0, 7.0]

        with pytest.raises(TimeoutError) as exc_info:
            GeminiService._execute_with_fallback(
                client=mock_client,
                primary_model="gemini-3.5-flash-lite",
                call_fn=mock_call,
                max_timeout_seconds=12.0,
                max_fallbacks=1,
            )

        assert "deadline exceeded" in str(exc_info.value).lower() or "budget" in str(exc_info.value).lower()
        # Primary was attempted, but alternate was skipped because remaining time was < 8.0s
        assert mock_call.call_count == 1

