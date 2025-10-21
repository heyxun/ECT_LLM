"""Integration tests for DeepSeek streaming functionality."""

import asyncio
import json
from typing import Any, AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio

from src.app.services.deepseek_client import DeepSeekClient, DeepSeekError
from src.app.services.deepseek_executor import DeepSeekExecutor
from src.app.utils.sse import SSEEvent, SSEParser


class MockDeepSeekServer:
    """Mock DeepSeek API server for testing."""

    @staticmethod
    def create_mock_stream_response(text: str) -> AsyncGenerator[str, None]:
        """Create mock streaming response data."""
        # Simulate streaming chunks
        chunks = text.split()
        for i, chunk in enumerate(chunks):
            chunk_data = {
                "id": f"chatcmpl-{i}",
                "object": "chat.completion.chunk",
                "created": 1234567890,
                "model": "deepseek-chat",
                "choices": [
                    {
                        "index": 0,
                        "delta": {"content": f"{chunk} "},
                        "finish_reason": None
                    }
                ]
            }
            yield f"data: {json.dumps(chunk_data)}\n\n"

        # Send final [DONE] signal
        yield "data: [DONE]\n\n"

    @staticmethod
    def create_mock_error_response() -> str:
        """Create mock error response."""
        error_data = {
            "error": {
                "message": "Rate limit exceeded",
                "type": "rate_limit_error",
                "code": "rate_limit"
            }
        }
        return json.dumps(error_data)


@pytest_asyncio.fixture
async def deepseek_client():
    """Create DeepSeek client for testing."""
    client = DeepSeekClient(
        api_key="test_key",
        base_url="http://localhost:9999",
        model="deepseek-chat",
        timeout=5.0,
    )
    yield client
    await client.close()


@pytest_asyncio.fixture
async def deepseek_executor(deepseek_client):
    """Create DeepSeek executor for testing."""
    return DeepSeekExecutor(client=deepseek_client)


class TestDeepSeekStreaming:
    """Test DeepSeek streaming functionality."""

    @pytest.mark.asyncio
    async def test_sse_parser_data_events(self):
        """Test SSE parser with data events."""
        parser = SSEParser()

        # Create test lines
        test_lines = [
            "data: {\"id\": \"1\", \"choices\": [{\"delta\": {\"content\": \"Hello\"}}]}\n",
            "data: {\"id\": \"2\", \"choices\": [{\"delta\": {\"content\": \" world\"}}]}\n",
            "data: [DONE]\n",
        ]

        events = []
        async for line in self._async_line_generator(test_lines):
            async for event in parser.parse_lines(self._line_generator(line)):
                events.append(event)

        assert len(events) == 3
        assert events[0].type == "data"
        assert events[0].data["choices"][0]["delta"]["content"] == "Hello"
        assert events[1].type == "data"
        assert events[1].data["choices"][0]["delta"]["content"] == " world"
        assert events[2].type == "done"

    @pytest.mark.asyncio
    async def test_sse_parser_extract_delta(self):
        """Test SSE parser delta extraction."""
        event = SSEEvent(
            type="data",
            data={
                "choices": [
                    {
                        "delta": {"content": "Hello world"}
                    }
                ]
            }
        )

        delta = SSEParser.extract_delta(event)
        assert delta == "Hello world"

    @pytest.mark.asyncio
    async def test_sse_parser_extract_usage(self):
        """Test SSE parser usage extraction."""
        event = SSEEvent(
            type="data",
            data={
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 5,
                    "total_tokens": 15
                }
            }
        )

        usage = SSEParser.extract_usage(event)
        assert usage == {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}

    @pytest.mark.asyncio
    async def test_sse_parser_error_handling(self):
        """Test SSE parser with malformed JSON."""
        parser = SSEParser()

        test_lines = [
            "data: {invalid json}\n",
        ]

        events = []
        async for line in self._async_line_generator(test_lines):
            async for event in parser.parse_lines(self._line_generator(line)):
                events.append(event)

        assert len(events) == 1
        assert events[0].type == "error"
        assert "parse_error" in events[0].data["error"]

    @pytest.mark.asyncio
    async def test_deepseek_client_stream_success(self, deepseek_client):
        """Test successful streaming response from DeepSeek client."""
        mock_response = MagicMock()
        mock_response.raise_for_status = AsyncMock()

        # Mock the stream response
        mock_stream = MagicMock()
        mock_stream.aiter_lines = AsyncMock()
        mock_stream.aiter_lines.return_value = self._async_line_generator(
            MockDeepSeekServer.create_mock_stream_response("Hello world")
        )

        mock_response.__aenter__.return_value = mock_response
        mock_response.__aexit__.return_value = None

        # Mock the client properly
        with patch.object(deepseek_client, '_ensure_client') as mock_ensure:
            with patch('httpx.AsyncClient.stream') as mock_stream_func:
                mock_stream_func.return_value.__aenter__.return_value = mock_response

                events = []
                async for event in deepseek_client.chat_completion_stream(
                    messages=[{"role": "user", "content": "test"}]
                ):
                    events.append(event)
                    if len(events) >= 3:  # Limit test size
                        break

        assert len(events) > 0
        assert events[0].type == "data"
        assert SSEParser.extract_delta(events[0]) is not None

    @pytest.mark.asyncio
    async def test_deepseek_executor_stream_translation(self, deepseek_executor):
        """Test streaming translation through executor."""
        # Mock the client stream response
        mock_events = [
            SSEEvent(type="data", data={"choices": [{"delta": {"content": "Hello"}}]}),
            SSEEvent(type="data", data={"choices": [{"delta": {"content": " world"}}]}),
        ]

        async def mock_stream_func(*args, **kwargs):
            for event in mock_events:
                yield event

        # Create a proper async mock
        mock_client = AsyncMock()
        mock_client.chat_completion_stream = mock_stream_func
        deepseek_executor.client = mock_client

        chunks = []
        async for chunk in deepseek_executor.execute_function_stream("zh2en", "你好世界"):
            chunks.append(chunk)
            if len(chunks) >= 2:  # Limit test size
                break

        assert len(chunks) > 0
        assert "Hello" in "".join(chunks)

    @pytest.mark.asyncio
    async def test_deepseek_executor_stream_summarization(self, deepseek_executor):
        """Test streaming summarization through executor."""
        mock_client = MagicMock()
        mock_events = [
            SSEEvent(type="data", data={"choices": [{"delta": {"content": "Summary:"}}]}),
            SSEEvent(type="data", data={"choices": [{"delta": {"content": " This is"}}]}),
            SSEEvent(type="data", data={"choices": [{"delta": {"content": " a test"}}]}),
        ]

        mock_client.chat_completion_stream = AsyncMock()
        mock_client.chat_completion_stream.return_value = self._async_event_generator(mock_events)

        deepseek_executor.client = mock_client

        chunks = []
        options = {"format": "paragraph", "length": "short"}
        async for chunk in deepseek_executor.execute_function_stream("summarize", "Long text here...", options):
            chunks.append(chunk)
            if len(chunks) >= 3:  # Limit test size
                break

        assert len(chunks) > 0
        result = "".join(chunks)
        assert "Summary:" in result

    @pytest.mark.asyncio
    async def test_stream_error_handling(self, deepseek_client):
        """Test stream error handling."""
        mock_response = MagicMock()
        mock_response.raise_for_status = AsyncMock(side_effect=Exception("Network error"))

        mock_stream = MagicMock()
        mock_stream.__aenter__.return_value = mock_stream
        mock_stream.__aexit__.return_value = None

        with patch.object(deepseek_client, '_client') as mock_client:
            mock_client.stream.return_value = mock_stream

            with pytest.raises(DeepSeekError):
                async for _ in deepseek_client.chat_completion_stream(
                    messages=[{"role": "user", "content": "test"}]
                ):
                    pass

    @pytest.mark.asyncio
    async def test_stream_cancellation(self, deepseek_executor):
        """Test stream cancellation handling."""
        mock_client = MagicMock()

        # Create a slow stream that can be cancelled
        async def slow_stream():
            for i in range(100):
                yield SSEEvent(type="data", data={"choices": [{"delta": {"content": f"chunk{i}"}}]})
                await asyncio.sleep(0.01)  # Small delay

        mock_client.chat_completion_stream = AsyncMock()
        mock_client.chat_completion_stream.return_value = slow_stream()

        deepseek_executor.client = mock_client

        chunks = []
        chunk_count = 0
        async for chunk in deepseek_executor.execute_function_stream("zh2en", "test"):
            chunks.append(chunk)
            chunk_count += 1
            if chunk_count >= 5:  # Cancel after 5 chunks
                break

        assert len(chunks) == 5
        assert all("chunk" in chunk for chunk in chunks)

    @pytest.mark.asyncio
    async def test_stream_rate_limit_error(self, deepseek_client):
        """Test rate limit error in streaming."""
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.text = MockDeepSeekServer.create_mock_error_response()
        mock_response.raise_for_status = AsyncMock(side_effect=Exception("Rate limit"))

        mock_stream = MagicMock()
        mock_stream.__aenter__.return_value = mock_stream
        mock_stream.__aexit__.return_value = None

        with patch.object(deepseek_client, '_client') as mock_client:
            mock_client.stream.return_value = mock_stream

            with pytest.raises(DeepSeekError):
                async for _ in deepseek_client.chat_completion_stream(
                    messages=[{"role": "user", "content": "test"}]
                ):
                    pass

    @staticmethod
    async def _async_line_generator(lines: list[str]) -> AsyncGenerator[str, None]:
        """Convert list of lines to async generator."""
        for line in lines:
            yield line

    @staticmethod
    async def _line_generator(line: str) -> AsyncGenerator[str, None]:
        """Convert single line to async generator for SSE parser."""
        yield line

    @staticmethod
    async def _async_event_generator(events: list[SSEEvent]) -> AsyncGenerator[SSEEvent, None]:
        """Convert list of events to async generator."""
        for event in events:
            yield event


class TestPromptConstructor:
    """Test prompt construction for streaming."""

    def test_zh2en_prompt_construction(self):
        """Test Chinese to English translation prompt construction."""
        from src.app.services.deepseek_executor import PromptConstructor

        text = "你好世界"
        messages = PromptConstructor.build_zh2en_prompt(text)

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert "Chinese to English translator" in messages[0]["content"]
        assert messages[1]["role"] == "user"
        assert "请将以下中文翻译成英文：" in messages[1]["content"]
        assert text in messages[1]["content"]

    def test_en2zh_prompt_construction(self):
        """Test English to Chinese translation prompt construction."""
        from src.app.services.deepseek_executor import PromptConstructor

        text = "Hello world"
        messages = PromptConstructor.build_en2zh_prompt(text)

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert "英中翻译" in messages[0]["content"]
        assert messages[1]["role"] == "user"
        assert "Please translate the following English to Chinese:" in messages[1]["content"]
        assert text in messages[1]["content"]

    def test_summarize_prompt_chinese_input(self):
        """Test summarization prompt construction for Chinese input."""
        from src.app.services.deepseek_executor import PromptConstructor

        text = "这是一段很长的中文文本，需要被总结成更简洁的形式。"
        messages = PromptConstructor.build_summarize_prompt(text, "bullets", "short")

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert "文本总结专家" in messages[0]["content"]
        assert "使用项目符号" in messages[0]["content"]
        assert "2-3句话" in messages[0]["content"]
        assert "用中文回答" in messages[0]["content"]
        assert messages[1]["role"] == "user"
        assert "请总结以下内容：" in messages[1]["content"]
        assert text in messages[1]["content"]

    def test_summarize_prompt_english_input(self):
        """Test summarization prompt construction for English input."""
        from src.app.services.deepseek_executor import PromptConstructor

        text = "This is a long English text that needs to be summarized."
        messages = PromptConstructor.build_summarize_prompt(text, "paragraph", "medium")

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert "text summarizer" in messages[0]["content"]
        assert "cohesive paragraph" in messages[0]["content"]
        assert "1-2 paragraphs" in messages[0]["content"]
        assert "Respond in English" in messages[0]["content"]
        assert messages[1]["role"] == "user"
        assert "Please summarize the following text:" in messages[1]["content"]
        assert text in messages[1]["content"]