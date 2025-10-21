"""Simplified tests for DeepSeek client."""

import json
from unittest.mock import AsyncMock, patch

import pytest

from src.app.services.deepseek_client import (
    DeepSeekAPIError,
    DeepSeekClient,
    DeepSeekConnectionError,
    DeepSeekError,
    DeepSeekTimeoutError,
)


class TestDeepSeekClientSimple:
    """Simplified test cases for DeepSeekClient."""

    @pytest.fixture
    def client(self):
        """Create a DeepSeek client for testing."""
        return DeepSeekClient(
            api_key="test_key",
            base_url="https://api.test.com/v1",
            model="test-model",
            timeout=30.0,
        )

    @pytest.mark.asyncio
    async def test_client_initialization(self):
        """Test client initialization with custom parameters."""
        client = DeepSeekClient(
            api_key="custom_key",
            base_url="https://custom.api.com/v1/",
            model="custom-model",
            timeout=60.0,
        )

        assert client.api_key == "custom_key"
        assert client.base_url == "https://custom.api.com/v1"  # Should strip trailing slash
        assert client.model == "custom-model"
        assert client.timeout == 60.0

    @pytest.mark.asyncio
    async def test_context_manager(self):
        """Test async context manager functionality."""
        async with DeepSeekClient(api_key="test") as client:
            assert client._client is not None
        # Client should be closed after context
        assert client._client is None

    @pytest.mark.asyncio
    async def test_build_chat_payload(self, client):
        """Test chat completion payload building."""
        messages = [{"role": "user", "content": "Hello"}]
        payload = client._build_chat_payload(messages, temperature=0.5, max_tokens=100)

        assert payload["model"] == "test-model"
        assert payload["messages"] == messages
        assert payload["temperature"] == 0.5
        assert payload["max_tokens"] == 100
        assert payload["stream"] is False

    @pytest.mark.asyncio
    async def test_build_chat_payload_streaming(self, client):
        """Test chat completion payload building for streaming."""
        messages = [{"role": "user", "content": "Hello"}]
        payload = client._build_chat_payload(messages, stream=True)

        assert payload["stream"] is True

    @pytest.mark.asyncio
    async def test_chat_completion_success(self, client):
        """Test successful chat completion."""
        mock_response_data = {
            "choices": [
                {"message": {"content": "Test response"}}
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5}
        }

        with patch('httpx.AsyncClient') as MockAsyncClient:
            mock_client = AsyncMock()
            MockAsyncClient.return_value = mock_client
            mock_client.post.return_value.json.return_value = mock_response_data

            # Create new client with mocked httpx
            new_client = DeepSeekClient(
                api_key="test_key",
                base_url="https://api.test.com/v1",
                model="test-model"
            )

            result = await new_client.chat_completion(
                messages=[{"role": "user", "content": "Hello"}],
                temperature=0.7,
                max_tokens=100
            )

            assert result == mock_response_data
            mock_client.post.assert_called_once()

    @pytest.mark.asyncio
    async def test_chat_completion_timeout_error(self):
        """Test chat completion timeout handling."""
        with patch('httpx.AsyncClient') as MockAsyncClient:
            mock_client = AsyncMock()
            MockAsyncClient.return_value = mock_client
            mock_client.post.side_effect = Exception("Request timeout")

            client = DeepSeekClient(api_key="test_key")

            with pytest.raises(Exception):
                await client.chat_completion([{"role": "user", "content": "Hello"}])

    @pytest.mark.asyncio
    async def test_close_client(self, client):
        """Test client cleanup."""
        await client._ensure_client()
        mock_client = client._client
        await client.close()
        assert client._client is None

    @pytest.mark.asyncio
    async def test_get_deepseek_client(self):
        """Test global client getter."""
        from src.app.services.deepseek_client import get_deepseek_client

        client1 = get_deepseek_client()
        client2 = get_deepseek_client()

        # Should return the same instance
        assert client1 is client2

    @pytest.mark.asyncio
    async def test_close_deepseek_client(self):
        """Test global client cleanup."""
        from src.app.services.deepseek_client import close_deepseek_client, get_deepseek_client

        client = get_deepseek_client()
        await client._ensure_client()
        assert client._client is not None

        await close_deepseek_client()

        # Global client should be reset to None
        new_client = get_deepseek_client()
        assert new_client is not client