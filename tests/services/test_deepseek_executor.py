"""Tests for DeepSeek executor."""

import json
from unittest.mock import AsyncMock, Mock, patch

import pytest

from src.app.services.deepseek_client import DeepSeekError, DeepSeekTimeoutError
from src.app.services.deepseek_executor import DeepSeekExecutor, PromptConstructor


class TestPromptConstructor:
    """Test cases for PromptConstructor."""

    def test_build_zh2en_prompt(self):
        """Test Chinese to English translation prompt construction."""
        text = "你好，世界！"
        messages = PromptConstructor.build_zh2en_prompt(text)

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert "Chinese to English translator" in messages[0]["content"]
        assert "Only return the translated text" in messages[0]["content"]
        assert messages[1]["role"] == "user"
        assert "请将以下中文翻译成英文：" in messages[1]["content"]
        assert text in messages[1]["content"]

    def test_build_en2zh_prompt(self):
        """Test English to Chinese translation prompt construction."""
        text = "Hello, world!"
        messages = PromptConstructor.build_en2zh_prompt(text)

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert "英中翻译" in messages[0]["content"]
        assert "只返回翻译结果" in messages[0]["content"]
        assert messages[1]["role"] == "user"
        assert "Please translate the following English to Chinese:" in messages[1]["content"]
        assert text in messages[1]["content"]

    def test_build_summarize_prompt_chinese_input(self):
        """Test summarization prompt construction for Chinese input."""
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

    def test_build_summarize_prompt_english_input(self):
        """Test summarization prompt construction for English input."""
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

    def test_build_summarize_prompt_json_format(self):
        """Test summarization prompt construction with JSON format."""
        text = "Some text to summarize"
        messages = PromptConstructor.build_summarize_prompt(text, "json_struct", "long")

        assert "JSON with 'title' and 'summary' fields" in messages[0]["content"]
        assert "2-3 paragraphs" in messages[0]["content"]


class TestDeepSeekExecutor:
    """Test cases for DeepSeekExecutor."""

    @pytest.fixture
    def mock_client(self):
        """Create a mock DeepSeek client."""
        from src.app.services.deepseek_client import DeepSeekClient
        mock = Mock(spec=DeepSeekClient)
        # Make the mock pass isinstance check
        mock.__class__ = DeepSeekClient
        return mock

    @pytest.fixture
    def executor(self, mock_client):
        """Create a DeepSeekExecutor with mock client."""
        return DeepSeekExecutor(client=mock_client)

    @pytest.mark.asyncio
    async def test_execute_zh2en_success(self, executor, mock_client):
        """Test successful Chinese to English translation."""
        input_text = "你好世界"
        expected_result = "Hello world"

        mock_client.chat_completion.return_value = {
            "choices": [
                {"message": {"content": expected_result}}
            ],
            "usage": {"prompt_tokens": 5, "completion_tokens": 3}
        }

        result = await executor.execute_zh2en(input_text)

        assert result == expected_result
        mock_client.chat_completion.assert_called_once()
        call_args = mock_client.chat_completion.call_args

        # Check parameters
        assert call_args.kwargs["temperature"] == 0.3
        assert call_args.kwargs["max_tokens"] == 8  # len(input_text) * 2 (4 chars * 2 = 8)

        # Check that prompt was built correctly
        messages = call_args.kwargs["messages"]
        assert len(messages) == 2
        assert messages[1]["content"] == "请将以下中文翻译成英文：\n\n" + input_text

    @pytest.mark.asyncio
    async def test_execute_en2zh_success(self, executor, mock_client):
        """Test successful English to Chinese translation."""
        input_text = "Hello world"
        expected_result = "你好世界"

        mock_client.chat_completion.return_value = {
            "choices": [
                {"message": {"content": expected_result}}
            ],
            "usage": {"prompt_tokens": 3, "completion_tokens": 5}
        }

        result = await executor.execute_en2zh(input_text)

        assert result == expected_result
        mock_client.chat_completion.assert_called_once()
        call_args = mock_client.chat_completion.call_args
        assert call_args[1]["temperature"] == 0.3

    @pytest.mark.asyncio
    async def test_execute_summarize_success(self, executor, mock_client):
        """Test successful text summarization."""
        input_text = "This is a long text that needs to be summarized."
        options = {"format": "bullets", "length": "short"}
        expected_result = "• Key point 1\n• Key point 2"

        mock_client.chat_completion.return_value = {
            "choices": [
                {"message": {"content": expected_result}}
            ],
            "usage": {"prompt_tokens": 20, "completion_tokens": 10}
        }

        result = await executor.execute_summarize(input_text, options)

        assert result == expected_result
        mock_client.chat_completion.assert_called_once()
        call_args = mock_client.chat_completion.call_args
        assert call_args[1]["temperature"] == 0.5

    @pytest.mark.asyncio
    async def test_execute_summarize_json_success(self, executor, mock_client):
        """Test successful JSON format summarization."""
        input_text = "Text to summarize"
        options = {"format": "json_struct", "length": "medium"}
        expected_result = json.dumps({"title": "Summary", "summary": "This is the summary."})

        mock_client.chat_completion.return_value = {
            "choices": [
                {"message": {"content": expected_result}}
            ],
            "usage": {"prompt_tokens": 15, "completion_tokens": 8}
        }

        result = await executor.execute_summarize(input_text, options)

        assert result == expected_result
        # JSON validation should pass

    @pytest.mark.asyncio
    async def test_execute_summarize_json_invalid_structure(self, executor, mock_client):
        """Test summarization with invalid JSON structure."""
        input_text = "Text to summarize"
        options = {"format": "json_struct", "length": "medium"}
        invalid_result = json.dumps({"invalid": "structure"})

        mock_client.chat_completion.return_value = {
            "choices": [
                {"message": {"content": invalid_result}}
            ]
        }

        with pytest.raises(DeepSeekError) as exc_info:
            await executor.execute_summarize(input_text, options)

        assert "Invalid JSON structure" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_execute_summarize_json_invalid_format(self, executor, mock_client):
        """Test summarization with invalid JSON format."""
        input_text = "Text to summarize"
        options = {"format": "json_struct", "length": "medium"}
        invalid_result = "not valid json"

        mock_client.chat_completion.return_value = {
            "choices": [
                {"message": {"content": invalid_result}}
            ]
        }

        with pytest.raises(DeepSeekError) as exc_info:
            await executor.execute_summarize(input_text, options)

        assert "Invalid JSON format" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_execute_empty_response(self, executor, mock_client):
        """Test handling of empty API response."""
        mock_client.chat_completion.return_value = {
            "choices": [
                {"message": {"content": ""}}
            ]
        }

        with pytest.raises(DeepSeekError) as exc_info:
            await executor.execute_zh2en("test")

        assert "Empty response from DeepSeek API" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_execute_no_choices(self, executor, mock_client):
        """Test handling of response with no choices."""
        mock_client.chat_completion.return_value = {}

        with pytest.raises(DeepSeekError) as exc_info:
            await executor.execute_zh2en("test")

        assert "Empty response from DeepSeek API" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_execute_timeout_error(self, executor, mock_client):
        """Test handling of timeout errors."""
        mock_client.chat_completion.side_effect = DeepSeekTimeoutError("API timeout")

        with pytest.raises(DeepSeekTimeoutError):
            await executor.execute_zh2en("test")

    @pytest.mark.asyncio
    async def test_execute_api_error(self, executor, mock_client):
        """Test handling of API errors."""
        mock_client.chat_completion.side_effect = DeepSeekError("API error")

        with pytest.raises(DeepSeekError):
            await executor.execute_zh2en("test")

    @pytest.mark.asyncio
    async def test_execute_function_zh2en(self, executor, mock_client):
        """Test generic execute_function for zh2en."""
        mock_client.chat_completion.return_value = {
            "choices": [{"message": {"content": "Hello"}}]
        }

        result = await executor.execute_function("zh2en", "你好", None)
        assert result == "Hello"

    @pytest.mark.asyncio
    async def test_execute_function_en2zh(self, executor, mock_client):
        """Test generic execute_function for en2zh."""
        mock_client.chat_completion.return_value = {
            "choices": [{"message": {"content": "你好"}}]
        }

        result = await executor.execute_function("en2zh", "Hello", None)
        assert result == "你好"

    @pytest.mark.asyncio
    async def test_execute_function_summarize(self, executor, mock_client):
        """Test generic execute_function for summarize."""
        mock_client.chat_completion.return_value = {
            "choices": [{"message": {"content": "Summary"}}]
        }

        result = await executor.execute_function("summarize", "Long text", {"length": "short"})
        assert result == "Summary"

    @pytest.mark.asyncio
    async def test_execute_function_unsupported(self, executor):
        """Test generic execute_function with unsupported function."""
        with pytest.raises(ValueError) as exc_info:
            await executor.execute_function("unsupported", "test", None)

        assert "Unsupported function: unsupported" in str(exc_info.value)


class TestDependencyInjection:
    """Test dependency injection pattern for executor."""

    @pytest.mark.asyncio
    async def test_executor_injection(self):
        """Test that executor can be created with dependency injection."""
        from src.app.services.deepseek_client import DeepSeekClient
        from src.app.services.deepseek_executor import DeepSeekExecutor

        # Create client and executor
        client = DeepSeekClient(api_key="test_key")
        executor = DeepSeekExecutor(client)

        # Should have the same client reference
        assert executor.client is client

    @pytest.mark.asyncio
    async def test_executor_injection_validation(self):
        """Test that executor validates client type."""
        from src.app.services.deepseek_executor import DeepSeekExecutor

        # Should raise TypeError for invalid client
        with pytest.raises(TypeError, match="client must be an instance of DeepSeekClient"):
            DeepSeekExecutor(client="invalid_client")