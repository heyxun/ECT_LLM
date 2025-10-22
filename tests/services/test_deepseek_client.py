"""Tests for DeepSeek client."""

import json
from unittest.mock import AsyncMock, Mock, patch

import httpx
import pytest
from tenacity import RetryError

from src.app.services.deepseek_client import (
    DeepSeekAPIError,
    DeepSeekClient,
    DeepSeekConnectionError,
    DeepSeekError,
    DeepSeekTimeoutError,
)


class TestDeepSeekClient:
    """Test cases for DeepSeekClient."""

    @pytest.fixture
    def client(self):
        """Create a DeepSeek client for testing."""
        return DeepSeekClient(
            api_key="test_key",
            base_url="https://api.test.com/v1",
            model="test-model",
            timeout=30.0,
        )

    @pytest.fixture
    def mock_response(self):
        """Create a mock HTTP response."""
        response = Mock()
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": "Test response"
                    }
                }
            ],
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 5,
                "total_tokens": 15
            }
        }
        return response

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
    async def test_ensure_client(self, client):
        """Test HTTP client creation."""
        assert client._client is None
        await client._ensure_client()
        assert client._client is not None
        # httpx adds trailing slash to base_url, so we handle this comparison
        expected_base_url = client.base_url if client.base_url.endswith('/') else f"{client.base_url}/"
        assert str(client._client.base_url) == expected_base_url
        assert client._client.timeout.connect == client.timeout
        assert client._client.headers["Authorization"] == "Bearer test_key"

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
    async def test_chat_completion_success(self, client, mock_response):
        """Test successful chat completion."""
        with patch.object(client, "_ensure_client", new_callable=AsyncMock), \
            patch.object(client, "_client") as mock_http_client:

            mock_http_client.post = AsyncMock(return_value=mock_response)

            result = await client.chat_completion(
                messages=[{"role": "user", "content": "Hello"}],
                temperature=0.7,
                max_tokens=100
            )

            assert result == mock_response.json.return_value
            mock_http_client.post.assert_called_once()

    @pytest.mark.asyncio
    async def test_chat_completion_timeout_error(self, client):
        """Test chat completion timeout handling."""
        with patch.object(client, "_ensure_client", new_callable=AsyncMock), \
            patch.object(client, "_client") as mock_http_client:

            mock_http_client.post = AsyncMock(side_effect=httpx.TimeoutException("Request timeout"))

            with pytest.raises(DeepSeekTimeoutError) as exc_info:
                await client.chat_completion([{"role": "user", "content": "Hello"}])

            assert "DeepSeek API timeout" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_chat_completion_network_error(self, client):
        """Test chat completion network error handling."""
        with patch.object(client, "_ensure_client", new_callable=AsyncMock), \
            patch.object(client, "_client") as mock_http_client:

            mock_http_client.post = AsyncMock(side_effect=httpx.NetworkError("Network error"))

            with pytest.raises(DeepSeekConnectionError) as exc_info:
                await client.chat_completion([{"role": "user", "content": "Hello"}])

            assert "DeepSeek API network error" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_chat_completion_http_error_with_details(self, client):
        """Test chat completion HTTP error with API error details."""
        with patch.object(client, "_ensure_client", new_callable=AsyncMock), \
            patch.object(client, "_client") as mock_http_client:

            mock_response = Mock()
            mock_response.status_code = 400
            mock_response.json.return_value = {
                "error": {
                    "message": "Invalid request",
                    "type": "invalid_request_error",
                    "code": "invalid_prompt"
                }
            }
            mock_http_client.post.side_effect = httpx.HTTPStatusError(
                "Bad Request", request=Mock(), response=mock_response
            )

            with pytest.raises(DeepSeekAPIError) as exc_info:
                await client.chat_completion([{"role": "user", "content": "Hello"}])

            error = exc_info.value
            assert "Invalid request" in str(error)
            assert error.error_type == "invalid_request_error"
            assert error.code == "invalid_prompt"

    @pytest.mark.asyncio
    async def test_chat_completion_http_error_without_details(self, client):
        """Test chat completion HTTP error without API error details."""
        with patch.object(client, "_ensure_client", new_callable=AsyncMock), \
            patch.object(client, "_client") as mock_http_client:

            mock_response = Mock()
            mock_response.status_code = 500
            mock_response.text = "Internal Server Error"
            mock_http_client.post.side_effect = httpx.HTTPStatusError(
                "Internal Server Error", request=Mock(), response=mock_response
            )

            with pytest.raises(DeepSeekAPIError) as exc_info:
                await client.chat_completion([{"role": "user", "content": "Hello"}])

            error = exc_info.value
            assert "DeepSeek API HTTP error: 500" in str(error)
            assert error.error_type == "http_error"
            assert error.code == "500"

    @pytest.mark.asyncio
    async def test_chat_completion_unexpected_error(self, client):
        """Test chat completion unexpected error handling."""
        with patch.object(client, "_ensure_client", new_callable=AsyncMock), \
            patch.object(client, "_client") as mock_http_client:

            mock_http_client.post.side_effect = ValueError("Unexpected error")

            with pytest.raises(DeepSeekError) as exc_info:
                await client.chat_completion([{"role": "user", "content": "Hello"}])

            assert "Unexpected error calling DeepSeek API" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_chat_completion_retry_logic(self, client):
        """Test that retry logic works for connection errors."""
        with patch.object(client, "_ensure_client", new_callable=AsyncMock), \
            patch.object(client, "_client") as mock_http_client:

            # First call fails with network error, second succeeds
            mock_response = Mock()
            mock_response.json.return_value = {
                "choices": [{"message": {"content": "Success"}}]
            }

            mock_http_client.post.side_effect = [
                httpx.NetworkError("Connection failed"),
                mock_response
            ]

            result = await client.chat_completion([{"role": "user", "content": "Hello"}])

            assert result == mock_response.json.return_value
            assert mock_http_client.post.call_count == 2

    @pytest.mark.asyncio
    async def test_chat_completion_retry_exhaustion(self, client):
        """Test that retry logic eventually gives up."""
        with patch.object(client, "_ensure_client", new_callable=AsyncMock), \
            patch.object(client, "_client") as mock_http_client:

            mock_http_client.post.side_effect = httpx.NetworkError("Persistent connection error")

            with pytest.raises(DeepSeekConnectionError):
                await client.chat_completion([{"role": "user", "content": "Hello"}])

            # Should retry 3 times total
            assert mock_http_client.post.call_count == 3

    @pytest.mark.asyncio
    async def test_streaming_chat_completion_success(self, client):
        """Test successful streaming chat completion."""
        mock_chunks = [
            'data: {"choices": [{"delta": {"content": "Hello"}}]}',
            'data: {"choices": [{"delta": {"content": " world"}}]}',
            'data: [DONE]',
            '',
            'data: {"choices": [{"delta": {"content": "!"}}]}'
        ]

        with patch.object(client, "_ensure_client", new_callable=AsyncMock), \
            patch.object(client, "_client") as mock_http_client:

            mock_stream = AsyncMock()
            mock_stream.raise_for_status = AsyncMock()
            mock_stream.aiter_lines.return_value = mock_chunks

            mock_http_client.stream.return_value.__aenter__.return_value = mock_stream

            chunks = []
            async for chunk in client.chat_completion_stream(
                messages=[{"role": "user", "content": "Say hello"}]
            ):
                chunks.append(chunk)

            assert len(chunks) == 2  # Should ignore [DONE] and empty lines
            assert chunks[0]["choices"][0]["delta"]["content"] == "Hello"
            assert chunks[1]["choices"][0]["delta"]["content"] == " world!"

    @pytest.mark.asyncio
    async def test_streaming_chat_completion_malformed_chunk(self, client):
        """Test streaming chat completion with malformed JSON chunk."""
        mock_chunks = [
            'data: {"choices": [{"delta": {"content": "Hello"}}]}',
            'data: {"invalid json"',
            'data: [DONE]',
        ]

        with patch.object(client, "_ensure_client", new_callable=AsyncMock), \
            patch.object(client, "_client") as mock_http_client:

            mock_stream = AsyncMock()
            mock_stream.raise_for_status = AsyncMock()
            mock_stream.aiter_lines.return_value = mock_chunks

            mock_http_client.stream.return_value.__aenter__.return_value = mock_stream

            chunks = []
            async for chunk in client.chat_completion_stream(
                messages=[{"role": "user", "content": "Say hello"}]
            ):
                chunks.append(chunk)

            # Should skip malformed chunk and continue
            assert len(chunks) == 1
            assert chunks[0]["choices"][0]["delta"]["content"] == "Hello"

    @pytest.mark.asyncio
    async def test_streaming_chat_completion_timeout(self, client):
        """Test streaming chat completion timeout."""
        with patch.object(client, "_ensure_client", new_callable=AsyncMock), \
            patch.object(client, "_client") as mock_http_client:

            mock_http_client.stream.side_effect = httpx.TimeoutException("Stream timeout")

            with pytest.raises(DeepSeekTimeoutError):
                async for _ in client.chat_completion_stream(
                    messages=[{"role": "user", "content": "Hello"}]
                ):
                    pass

    @pytest.mark.asyncio
    async def test_close_client(self, client):
        """Test client cleanup."""
        await client._ensure_client()
        # Client should be created
        assert client._client is not None

        await client.close()
        # Client should be None after close
        assert client._client is None


class TestDependencyInjection:
    """Test dependency injection pattern."""

    @pytest.mark.asyncio
    async def test_client_injection(self):
        """Test that client can be injected as dependency."""
        from src.app.services.deepseek_client import DeepSeekClient
        from src.app.services.deepseek_executor import DeepSeekExecutor

        # Create client instance
        client = DeepSeekClient(api_key="test_key")

        # Inject into executor
        executor = DeepSeekExecutor(client)

        # Should have the same client reference
        assert executor.client is client

    @pytest.mark.asyncio
    async def test_client_lifecycle(self):
        """Test client lifecycle management."""
        from src.app.services.deepseek_client import DeepSeekClient

        client = DeepSeekClient(api_key="test_key")

        # Client should not have HTTP client initially
        assert client._client is None

        # Use async context manager
        async with client:
            assert client._client is not None

        # Client should be closed after context
        assert client._client is None