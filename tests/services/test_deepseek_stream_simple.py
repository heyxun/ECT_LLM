"""简化的DeepSeek流式处理测试."""

import asyncio
import json
from typing import AsyncGenerator

import pytest
import pytest_asyncio

from src.app.utils.sse import SSEEvent, SSEParser


class MockStreamData:
    """模拟流式数据生成器。"""

    @staticmethod
    async def create_translation_chunks() -> AsyncGenerator[str, None]:
        """创建翻译流式数据块。"""
        chunks = [
            "data: {\"choices\": [{\"delta\": {\"content\": \"Hello\"}}]}\n\n",
            "data: {\"choices\": [{\"delta\": {\"content\": \" world\"}}]}\n\n",
            "data: [DONE]\n\n",
        ]
        for chunk in chunks:
            yield chunk

    @staticmethod
    def create_error_chunk() -> str:
        """创建错误数据块。"""
        return "data: {invalid json}\n\n"


class TestSSEParser:
    """测试SSE解析器。"""

    @pytest.mark.asyncio
    async def test_parse_successful_stream(self):
        """测试解析成功的流式数据。"""
        parser = SSEParser()

        events = []
        async for line in MockStreamData.create_translation_chunks():
            async for event in parser.parse_lines(self._line_generator(line)):
                events.append(event)

        assert len(events) == 3
        assert events[0].type == "data"
        assert events[1].type == "data"
        assert events[2].type == "done"

        # 检查内容提取
        delta1 = SSEParser.extract_delta(events[0])
        delta2 = SSEParser.extract_delta(events[1])
        assert delta1 == "Hello"
        assert delta2 == " world"

    @pytest.mark.asyncio
    async def test_parse_error_chunk(self):
        """测试解析错误数据块。"""
        parser = SSEParser()

        events = []
        error_line = MockStreamData.create_error_chunk()
        async for line in self._line_generator(error_line):
            async for event in parser.parse_lines(self._line_generator(line)):
                events.append(event)

        assert len(events) == 1
        assert events[0].type == "error"
        assert "parse_error" in events[0].data["error"]

    @pytest.mark.asyncio
    async def test_extract_usage_info(self):
        """测试提取使用信息。"""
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

    @staticmethod
    async def _line_generator(line: str) -> AsyncGenerator[str, None]:
        """将单行转换为异步生成器。"""
        yield line


class TestPromptConstructor:
    """测试提示词构造器。"""

    def test_zh2en_prompt(self):
        """测试中文到英文翻译提示词。"""
        from src.app.services.deepseek_executor import PromptConstructor

        text = "你好世界"
        messages = PromptConstructor.build_zh2en_prompt(text)

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert "Chinese to English translator" in messages[0]["content"]
        assert messages[1]["role"] == "user"
        assert "请将以下中文翻译成英文：" in messages[1]["content"]
        assert text in messages[1]["content"]

    def test_en2zh_prompt(self):
        """测试英文到中文翻译提示词。"""
        from src.app.services.deepseek_executor import PromptConstructor

        text = "Hello world"
        messages = PromptConstructor.build_en2zh_prompt(text)

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert "英中翻译" in messages[0]["content"]
        assert messages[1]["role"] == "user"
        assert "Please translate the following English to Chinese:" in messages[1]["content"]
        assert text in messages[1]["content"]

    def test_summarize_prompt_chinese(self):
        """测试中文文本摘要提示词。"""
        from src.app.services.deepseek_executor import PromptConstructor

        text = "这是一段很长的中文文本，需要被总结。"
        messages = PromptConstructor.build_summarize_prompt(text, "bullets", "short")

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert "文本总结专家" in messages[0]["content"]
        assert "使用项目符号" in messages[0]["content"]
        assert "2-3句话" in messages[0]["content"]
        assert "用中文回答" in messages[0]["content"]

    def test_summarize_prompt_english(self):
        """测试英文文本摘要提示词。"""
        from src.app.services.deepseek_executor import PromptConstructor

        text = "This is a long English text that needs to be summarized."
        messages = PromptConstructor.build_summarize_prompt(text, "paragraph", "medium")

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert "text summarizer" in messages[0]["content"]
        assert "cohesive paragraph" in messages[0]["content"]
        assert "1-2 paragraphs" in messages[0]["content"]
        assert "Respond in English" in messages[0]["content"]


class TestStreamSimulator:
    """测试流式处理模拟器。"""

    @pytest.mark.asyncio
    async def test_stream_accumulation(self):
        """测试流式数据累积。"""
        async def mock_stream():
            """模拟流式响应。"""
            chunks = ["Hello", " ", "world", "!"]
            for chunk in chunks:
                yield chunk
                await asyncio.sleep(0.01)  # 模拟网络延迟

        accumulated = []
        async for chunk in mock_stream():
            accumulated.append(chunk)

        assert "".join(accumulated) == "Hello world!"
        assert len(accumulated) == 4

    @pytest.mark.asyncio
    async def test_stream_cancellation(self):
        """测试流式取消。"""
        async def infinite_stream():
            """无限流式响应。"""
            i = 0
            while True:
                yield f"chunk-{i}"
                i += 1
                await asyncio.sleep(0.01)

        chunks = []
        async for chunk in infinite_stream():
            chunks.append(chunk)
            if len(chunks) >= 5:  # 5个块后停止
                break

        assert len(chunks) == 5
        assert chunks[0] == "chunk-0"
        assert chunks[4] == "chunk-4"


class TestDeepSeekExecutorMock:
    """测试DeepSeek执行器模拟。"""

    @pytest.mark.asyncio
    async def test_executor_mock_function_calls(self):
        """测试执行器模拟函数调用。"""
        from src.app.services.deepseek_executor import DeepSeekExecutor

        # 创建模拟客户端
        async def mock_client_stream(*args, **kwargs):
            """模拟客户端流式响应。"""
            events = [
                SSEEvent(type="data", data={"choices": [{"delta": {"content": "Hello"}}]}),
                SSEEvent(type="data", data={"choices": [{"delta": {"content": " world"}}]}),
            ]
            for event in events:
                yield event

        # 创建执行器并设置模拟客户端
        executor = DeepSeekExecutor()
        executor.client.chat_completion_stream = mock_client_stream

        # 测试流式翻译
        chunks = []
        async for chunk in executor.execute_function_stream("zh2en", "你好"):
            chunks.append(chunk)

        assert len(chunks) == 2
        assert "Hello" in "".join(chunks)
        assert "world" in "".join(chunks)

    @pytest.mark.asyncio
    async def test_executor_unsupported_function(self):
        """测试执行器不支持的功能。"""
        from src.app.services.deepseek_executor import DeepSeekExecutor

        executor = DeepSeekExecutor()

        with pytest.raises(ValueError, match="Unsupported function"):
            async for _ in executor.execute_function_stream("unsupported", "test"):
                pass


if __name__ == "__main__":
    # 直接运行测试
    pytest.main([__file__, "-v", "-s"])