"""
Unit tests for Gemini Error Handling: 401, 403, 404, 503, and 429
"""

from unittest.mock import MagicMock, patch
import pytest
from google.genai.errors import ClientError, ServerError
from core.config import AppConfig
from core.gemini_client import GeminiService, QuotaCooldown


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
