"""DeepSeek executor for handling specific function implementations."""

import json
from typing import Any, AsyncGenerator, Optional

import structlog

from .deepseek_client import DeepSeekError, DeepSeekTimeoutError, get_deepseek_client
from src.app.utils.sse import SSEEvent, SSEParser

logger = structlog.get_logger(__name__)


class PromptConstructor:
    """Utility class for constructing prompts for different functions."""

    @staticmethod
    def build_zh2en_prompt(text: str) -> list[dict[str, str]]:
        """Build prompt for Chinese to English translation.

        Args:
            text: Chinese text to translate

        Returns:
            List of messages for chat completion
        """
        return [
            {
                "role": "system",
                "content": (
                    "You are a professional Chinese to English translator. "
                    "Translate the given Chinese text into natural, accurate English. "
                    "Preserve the original meaning, tone, and context. "
                    "Only return the translated text without any explanations or notes."
                ),
            },
            {
                "role": "user",
                "content": f"请将以下中文翻译成英文：\n\n{text}",
            },
        ]

    @staticmethod
    def build_en2zh_prompt(text: str) -> list[dict[str, str]]:
        """Build prompt for English to Chinese translation.

        Args:
            text: English text to translate

        Returns:
            List of messages for chat completion
        """
        return [
            {
                "role": "system",
                "content": (
                    "你是一位专业的英中翻译。将给定的英文文本翻译成自然、准确的中文。"
                    "保持原文的意思、语调和上下文。只返回翻译结果，不要解释或备注。"
                ),
            },
            {
                "role": "user",
                "content": f"Please translate the following English to Chinese:\n\n{text}",
            },
        ]

    @staticmethod
    def build_summarize_prompt(text: str, format_type: str, length: str) -> list[dict[str, str]]:
        """Build prompt for text summarization.

        Args:
            text: Text to summarize
            format_type: Output format (bullets, paragraph, title_and_paragraph, json_struct)
            length: Summary length (short, medium, long)

        Returns:
            List of messages for chat completion
        """
        # Detect input language and set output language accordingly
        is_chinese_input = any('\u4e00' <= char <= '\u9fff' for char in text)
        output_lang = "中文" if is_chinese_input else "English"

        # Format instructions
        format_instructions = {
            "bullets": {
                "en": "Use bullet points (•) for key points",
                "zh": "使用项目符号（•）列出要点"
            },
            "paragraph": {
                "en": "Write a cohesive paragraph",
                "zh": "写一个连贯的段落"
            },
            "title_and_paragraph": {
                "en": "Include a title followed by a paragraph",
                "zh": "包含标题和段落"
            },
            "json_struct": {
                "en": "Return as JSON with 'title' and 'summary' fields",
                "zh": "返回JSON格式，包含'title'和'summary'字段"
            },
        }

        # Length instructions
        length_instructions = {
            "short": {
                "en": "Provide a brief summary (2-3 sentences or 3-5 bullet points)",
                "zh": "提供简短摘要（2-3句话或3-5个要点）"
            },
            "medium": {
                "en": "Provide a moderate summary (1-2 paragraphs or 5-8 bullet points)",
                "zh": "提供中等长度摘要（1-2段或5-8个要点）"
            },
            "long": {
                "en": "Provide a detailed summary (2-3 paragraphs or 8-12 bullet points)",
                "zh": "提供详细摘要（2-3段或8-12个要点）"
            },
        }

        lang_key = "zh" if output_lang == "中文" else "en"
        format_instruction = format_instructions.get(format_type, format_instructions["paragraph"])[lang_key]
        length_instruction = length_instructions.get(length, length_instructions["medium"])[lang_key]

        system_content = (
            f"You are a professional text summarizer. "
            f"Summarize the given text accurately and concisely. "
            f"{format_instruction}. {length_instruction}. "
            f"Respond in {output_lang}. Only return the summary, no explanations."
        )

        if is_chinese_input:
            system_content = (
                f"你是一位专业的文本总结专家。准确、简洁地总结给定的文本。"
                f"{format_instruction}。{length_instruction}。"
                f"用{output_lang}回答。只返回总结结果，不要解释。"
            )

        user_content = f"请总结以下内容：\n\n{text}" if is_chinese_input else f"Please summarize the following text:\n\n{text}"

        return [
            {
                "role": "system",
                "content": system_content,
            },
            {
                "role": "user",
                "content": user_content,
            },
        ]


class DeepSeekExecutor:
    """Executor for DeepSeek-based function implementations."""

    def __init__(self, client=None):
        """Initialize executor.

        Args:
            client: DeepSeek client (defaults to global client)
        """
        self.client = client or get_deepseek_client()
        self.prompt_constructor = PromptConstructor()

    async def execute_zh2en(self, text: str, options: Optional[dict[str, Any]] = None) -> str:
        """Execute Chinese to English translation.

        Args:
            text: Chinese text to translate
            options: Additional options (ignored for translation)

        Returns:
            English translation

        Raises:
            DeepSeekError: On API errors
        """
        logger.info("Executing zh2en translation", input_length=len(text))

        messages = self.prompt_constructor.build_zh2en_prompt(text)

        try:
            response = await self.client.chat_completion(
                messages=messages,
                temperature=0.3,  # Lower temperature for translation consistency
                max_tokens=min(len(text) * 2, 2000),  # Reasonable token limit
            )

            if not response.get("choices") or not response["choices"][0].get("message", {}).get("content"):
                raise DeepSeekError("Empty response from DeepSeek API")

            result = response["choices"][0]["message"]["content"].strip()

            logger.info(
                "zh2en translation completed",
                input_length=len(text),
                output_length=len(result),
                usage=response.get("usage"),
            )
            return result

        except DeepSeekTimeoutError:
            logger.error("zh2en translation timed out")
            raise
        except DeepSeekError as e:
            logger.error("zh2en translation failed", error=str(e))
            raise

    async def execute_en2zh(self, text: str, options: Optional[dict[str, Any]] = None) -> str:
        """Execute English to Chinese translation.

        Args:
            text: English text to translate
            options: Additional options (ignored for translation)

        Returns:
            Chinese translation

        Raises:
            DeepSeekError: On API errors
        """
        logger.info("Executing en2zh translation", input_length=len(text))

        messages = self.prompt_constructor.build_en2zh_prompt(text)

        try:
            response = await self.client.chat_completion(
                messages=messages,
                temperature=0.3,  # Lower temperature for translation consistency
                max_tokens=min(len(text) * 2, 2000),  # Reasonable token limit
            )

            if not response.get("choices") or not response["choices"][0].get("message", {}).get("content"):
                raise DeepSeekError("Empty response from DeepSeek API")

            result = response["choices"][0]["message"]["content"].strip()

            logger.info(
                "en2zh translation completed",
                input_length=len(text),
                output_length=len(result),
                usage=response.get("usage"),
            )
            return result

        except DeepSeekTimeoutError:
            logger.error("en2zh translation timed out")
            raise
        except DeepSeekError as e:
            logger.error("en2zh translation failed", error=str(e))
            raise

    async def execute_summarize(
        self, text: str, options: Optional[dict[str, Any]] = None
    ) -> str:
        """Execute text summarization.

        Args:
            text: Text to summarize
            options: Summarization options (format, length)

        Returns:
            Text summary

        Raises:
            DeepSeekError: On API errors
        """
        format_type = options.get("format", "paragraph") if options else "paragraph"
        length = options.get("length", "medium") if options else "medium"

        logger.info(
            "Executing summarization",
            input_length=len(text),
            format=format_type,
            length=length,
        )

        messages = self.prompt_constructor.build_summarize_prompt(text, format_type, length)

        try:
            response = await self.client.chat_completion(
                messages=messages,
                temperature=0.5,  # Moderate temperature for summarization
                max_tokens=min(len(text) // 2 + 100, 1500),  # Reasonable token limit
            )

            if not response.get("choices") or not response["choices"][0].get("message", {}).get("content"):
                raise DeepSeekError("Empty response from DeepSeek API")

            result = response["choices"][0]["message"]["content"].strip()

            # Validate JSON format if requested
            if format_type == "json_struct":
                try:
                    # Validate JSON structure
                    parsed = json.loads(result)
                    if not isinstance(parsed, dict) or "title" not in parsed or "summary" not in parsed:
                        raise DeepSeekError("Invalid JSON structure for summarization")
                except json.JSONDecodeError as e:
                    logger.error("Summarization returned invalid JSON", result=result, error=str(e))
                    raise DeepSeekError(f"Invalid JSON format: {str(e)}") from e

            logger.info(
                "Summarization completed",
                input_length=len(text),
                output_length=len(result),
                format=format_type,
                length=length,
                usage=response.get("usage"),
            )
            return result

        except DeepSeekTimeoutError:
            logger.error("Summarization timed out")
            raise
        except DeepSeekError as e:
            logger.error("Summarization failed", error=str(e))
            raise

    async def execute_function_stream(
        self, function: str, text: str, options: Optional[dict[str, Any]] = None
    ) -> AsyncGenerator[str, None]:
        """Execute any supported function with streaming output.

        Args:
            function: Function name (zh2en, en2zh, summarize)
            text: Input text
            options: Function-specific options

        Yields:
            Partial response content

        Raises:
            ValueError: On unsupported function
            DeepSeekError: On API errors
        """
        if function == "zh2en":
            async for chunk in self._execute_zh2en_stream(text, options):
                yield chunk
        elif function == "en2zh":
            async for chunk in self._execute_en2zh_stream(text, options):
                yield chunk
        elif function == "summarize":
            async for chunk in self._execute_summarize_stream(text, options):
                yield chunk
        else:
            raise ValueError(f"Unsupported function: {function}")

    async def _execute_zh2en_stream(self, text: str, options: Optional[dict[str, Any]] = None) -> AsyncGenerator[str, None]:
        """Execute Chinese to English translation with streaming."""
        logger.info("Executing zh2en translation (stream)", input_length=len(text))

        messages = self.prompt_constructor.build_zh2en_prompt(text)

        try:
            # 创建独立的客户端实例以避免并发冲突
            from .deepseek_client import get_deepseek_client
            client = get_deepseek_client()

            async with client:
                async for event in client.chat_completion_stream(
                    messages=messages,
                    temperature=0.3,
                    max_tokens=min(len(text) * 2, 2000),
                ):
                    if event.type == "data":
                        delta = SSEParser.extract_delta(event)
                        if delta:
                            yield delta

        except DeepSeekError as e:
            logger.error("zh2en translation stream failed", error=str(e))
            raise
        except Exception as e:
            logger.error("Unexpected error in zh2en stream", error=str(e), exc_info=True)
            raise DeepSeekError(f"Translation stream failed: {str(e)}")

    async def _execute_en2zh_stream(self, text: str, options: Optional[dict[str, Any]] = None) -> AsyncGenerator[str, None]:
        """Execute English to Chinese translation with streaming."""
        logger.info("Executing en2zh translation (stream)", input_length=len(text))

        messages = self.prompt_constructor.build_en2zh_prompt(text)

        try:
            # 创建独立的客户端实例以避免并发冲突
            from .deepseek_client import get_deepseek_client
            client = get_deepseek_client()

            async with client:
                async for event in client.chat_completion_stream(
                    messages=messages,
                    temperature=0.3,
                    max_tokens=min(len(text) * 2, 2000),
                ):
                    if event.type == "data":
                        delta = SSEParser.extract_delta(event)
                        if delta:
                            yield delta

        except DeepSeekError as e:
            logger.error("en2zh translation stream failed", error=str(e))
            raise
        except Exception as e:
            logger.error("Unexpected error in en2zh stream", error=str(e), exc_info=True)
            raise DeepSeekError(f"Translation stream failed: {str(e)}")

    async def _execute_summarize_stream(self, text: str, options: Optional[dict[str, Any]] = None) -> AsyncGenerator[str, None]:
        """Execute text summarization with streaming."""
        format_type = options.get("format", "paragraph") if options else "paragraph"
        length = options.get("length", "medium") if options else "medium"

        logger.info(
            "Executing summarization (stream)",
            input_length=len(text),
            format=format_type,
            length=length,
        )

        messages = self.prompt_constructor.build_summarize_prompt(text, format_type, length)

        try:
            # 创建独立的客户端实例以避免并发冲突
            from .deepseek_client import get_deepseek_client
            client = get_deepseek_client()

            async with client:
                async for event in client.chat_completion_stream(
                    messages=messages,
                    temperature=0.5,
                    max_tokens=min(len(text) // 2 + 100, 1500),
                ):
                    if event.type == "data":
                        delta = SSEParser.extract_delta(event)
                        if delta:
                            yield delta

        except DeepSeekError as e:
            logger.error("Summarization stream failed", error=str(e))
            raise
        except Exception as e:
            logger.error("Unexpected error in summarize stream", error=str(e), exc_info=True)
            raise DeepSeekError(f"Summarization stream failed: {str(e)}")

    async def execute_function(self, function: str, text: str, options: Optional[dict[str, Any]] = None) -> str:
        """Execute any supported function.

        Args:
            function: Function name (zh2en, en2zh, summarize)
            text: Input text
            options: Function-specific options

        Returns:
            Function result

        Raises:
            ValueError: On unsupported function
            DeepSeekError: On API errors
        """
        if function == "zh2en":
            return await self.execute_zh2en(text, options)
        elif function == "en2zh":
            return await self.execute_en2zh(text, options)
        elif function == "summarize":
            return await self.execute_summarize(text, options)
        else:
            raise ValueError(f"Unsupported function: {function}")


# Global executor instance
_executor: Optional[DeepSeekExecutor] = None


def get_deepseek_executor() -> DeepSeekExecutor:
    """Get global DeepSeek executor instance."""
    global _executor
    if _executor is None:
        _executor = DeepSeekExecutor()
    return _executor