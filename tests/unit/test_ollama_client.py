import json
from unittest.mock import patch, MagicMock
import pytest

from core.ollama_client import OllamaClient


@pytest.fixture
def client():
    return OllamaClient()


# ── _parse_json ──────────────────────────────────────────────────────────────

class TestParseJson:
    def test_clean_json(self, client):
        raw = '{"action": "BUY", "confidence": 0.8}'
        result = client._parse_json(raw)
        assert result == {"action": "BUY", "confidence": 0.8}

    def test_json_with_markdown_fences(self, client):
        raw = '```json\n{"action": "SELL"}\n```'
        result = client._parse_json(raw)
        assert result == {"action": "SELL"}

    def test_json_with_plain_fences(self, client):
        raw = '```\n{"action": "HOLD"}\n```'
        result = client._parse_json(raw)
        assert result == {"action": "HOLD"}

    def test_json_embedded_in_text(self, client):
        raw = 'Here is my analysis: {"action": "BUY", "lot_size": 0.02} done.'
        result = client._parse_json(raw)
        assert result["action"] == "BUY"

    def test_invalid_json_returns_none(self, client):
        raw = "This is not JSON at all."
        result = client._parse_json(raw)
        assert result is None

    def test_empty_string_returns_none(self, client):
        result = client._parse_json("")
        assert result is None

    def test_nested_json(self, client):
        payload = {
            "action": "BUY",
            "nested": {"key": "value"},
            "list": [1, 2, 3],
        }
        result = client._parse_json(json.dumps(payload))
        assert result == payload

    def test_whitespace_padded_json(self, client):
        raw = '   \n\n  {"action": "HOLD"}  \n  '
        result = client._parse_json(raw)
        assert result == {"action": "HOLD"}


# ── token tracking ───────────────────────────────────────────────────────────

class TestTokenTracking:
    def test_initial_usage_is_zero(self, client):
        usage = client.get_token_usage()
        assert usage == {"prompt_tokens": 0, "completion_tokens": 0, "total": 0}

    def test_tokens_accumulate_across_calls(self, client):
        mock_response = {
            "message": {"content": '{"action": "HOLD"}'},
            "prompt_eval_count": 100,
            "eval_count": 50,
        }
        with patch("requests.post") as mock_post:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = mock_response
            mock_post.return_value = mock_resp

            client._chat("sys", "user")
            client._chat("sys", "user")

        usage = client.get_token_usage()
        assert usage["prompt_tokens"] == 200
        assert usage["completion_tokens"] == 100
        assert usage["total"] == 300

    def test_reset_clears_counters(self, client):
        client._session_tokens = {"prompt_tokens": 500, "completion_tokens": 300, "total": 800}
        client.reset_token_usage()
        assert client.get_token_usage()["total"] == 0

    def test_sync_loads_stored_values(self, client):
        stored = {"prompt_tokens": 1200, "completion_tokens": 800, "total": 2000}
        client.sync_token_usage(stored)
        assert client.get_token_usage() == stored

    def test_sync_partial_keys_defaults_to_zero(self, client):
        client.sync_token_usage({})
        usage = client.get_token_usage()
        assert usage["total"] == 0


# ── health_check ─────────────────────────────────────────────────────────────

class TestHealthCheck:
    def test_returns_true_on_200(self, client):
        with patch("requests.get") as mock_get:
            mock_get.return_value = MagicMock(status_code=200)
            assert client.health_check() is True

    def test_returns_false_on_non_200(self, client):
        with patch("requests.get") as mock_get:
            mock_get.return_value = MagicMock(status_code=503)
            assert client.health_check() is False

    def test_returns_false_on_connection_error(self, client):
        with patch("requests.get", side_effect=Exception("connection refused")):
            assert client.health_check() is False


# ── _chat timeout handling ────────────────────────────────────────────────────

class TestChatTimeout:
    def test_returns_none_on_timeout(self, client):
        import requests
        with patch("requests.post", side_effect=requests.Timeout()):
            result = client._chat("sys", "user")
        assert result is None

    def test_returns_none_on_generic_error(self, client):
        with patch("requests.post", side_effect=Exception("unexpected")):
            result = client._chat("sys", "user")
        assert result is None

    def test_returns_content_on_success(self, client):
        mock_response = {
            "message": {"content": "hello"},
            "prompt_eval_count": 10,
            "eval_count": 5,
        }
        with patch("requests.post") as mock_post:
            mock_resp = MagicMock()
            mock_resp.json.return_value = mock_response
            mock_post.return_value = mock_resp
            result = client._chat("sys", "user")
        assert result == "hello"
