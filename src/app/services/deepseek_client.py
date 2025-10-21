"""DeepSeek API client implementation."""

import asyncio
import json
from typing import Any, AsyncGenerator, Optional

import httpx
import structlog
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from configs.settings import settings
from src.app.utils.sse import SSEEvent, SSEParser

logger = structlog.get_logger(__name__)


class DeepSeekError(Exception):
    """Base exception for DeepSeek API errors."""
    pass


class DeepSeekConnectionError(DeepSeekError):
    """Connection error with DeepSeek API."""
    pass


class DeepSeekAPIError(DeepSeekError):
    """API error from DeepSeek service."""

    def __init__(self, message: str, error_type: str, code: Optional[str] = None):
        super().__init__(message)
        self.error_type = error_type
        self.code = code


class DeepSeekTimeoutError(DeepSeekError):
    """Timeout error for DeepSeek API calls."""
    pass


class DeepSeekClient:
    """Async DeepSeek API client with retry logic and proper error handling."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[float] = None,
    ):
        """Initialize DeepSeek client.

        Args:
            api_key: DeepSeek API key (defaults to settings)
            base_url: API base URL (defaults to settings)
            model: Model name (defaults to settings)
            timeout: Request timeout in seconds (defaults to settings)
        """
        self.api_key = api_key or settings.deepseek_api_key
        self.base_url = base_url or settings.deepseek_api_base
        self.model = model or settings.model_name
        self.timeout = timeout or settings.timeout_seconds

        # Ensure base URL doesn't end with slash
        if self.base_url.endswith('/'):
            self.base_url = self.base_url.rstrip('/')

        self._client: Optional[httpx.AsyncClient] = None
        logger.info(
            "DeepSeek client initialized",
            base_url=self.base_url,
            model=self.model,
            timeout=self.timeout,
        )

    async def __aenter__(self):
        """Async context manager entry."""
        await self._ensure_client()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()

    async def _ensure_client(self) -> None:
        """Ensure HTTP client is initialized."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                limits=httpx.Limits(max_keepalive_connections=5, max_connections=10),
            )
            logger.debug("HTTP client created")

    async def close(self) -> None:
        """Close HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None
            logger.debug("HTTP client closed")

    def _build_chat_payload(
        self,
        messages: list[dict[str, str]],
        stream: bool = False,
        **kwargs
    ) -> dict[str, Any]:
        """Build chat completion payload.

        Args:
            messages: List of chat messages
            stream: Whether to enable streaming
            **kwargs: Additional parameters

        Returns:
            API request payload
        """
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            **kwargs
        }
        return payload

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((DeepSeekConnectionError, DeepSeekTimeoutError)),
        before_sleep=lambda retry_state: logger.warning(
            "Retrying DeepSeek API request",
            attempt=retry_state.attempt_number,
            max_attempts=retry_state.outcome.failure_state.remaining_attempts_to_retry + 1,
        ),
    )
    async def chat_completion(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> dict[str, Any]:
        """Create a chat completion (non-streaming).

        Args:
            messages: List of chat messages
            temperature: Sampling temperature (0.0-2.0)
            max_tokens: Maximum tokens to generate
            **kwargs: Additional parameters

        Returns:
            Chat completion response

        Raises:
            DeepSeekError: On API errors
            DeepSeekConnectionError: On connection issues
            DeepSeekTimeoutError: On timeout
        """
        await self._ensure_client()

        payload = self._build_chat_payload(
            messages=messages,
            stream=False,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs
        )

        logger.debug(
            "Sending chat completion request",
            messages_count=len(messages),
            temperature=temperature,
            max_tokens=max_tokens,
        )

        try:
            response = await self._client.post("/chat/completions", json=payload)
            response.raise_for_status()

            result = response.json()
            logger.debug(
                "Chat completion successful",
                usage=result.get("usage"),
                response_tokens=result.get("choices", [{}])[0].get("message", {}).get("content", "")[:100],
            )
            return result

        except httpx.TimeoutException as e:
            error_msg = f"DeepSeek API timeout after {self.timeout}s"
            logger.error(error_msg, timeout=self.timeout)
            raise DeepSeekTimeoutError(error_msg) from e

        except httpx.NetworkError as e:
            error_msg = f"DeepSeek API network error: {str(e)}"
            logger.error(error_msg, error=str(e))
            raise DeepSeekConnectionError(error_msg) from e

        except httpx.HTTPStatusError as e:
            error_msg = f"DeepSeek API HTTP error: {e.response.status_code}"
            try:
                error_data = e.response.json()
                if "error" in error_data:
                    error_info = error_data["error"]
                    error_msg = f"DeepSeek API error: {error_info.get('message', 'Unknown error')}"
                    logger.error(
                        error_msg,
                        status_code=e.response.status_code,
                        error_type=error_info.get("type"),
                        error_code=error_info.get("code"),
                    )
                    raise DeepSeekAPIError(
                        error_msg,
                        error_type=error_info.get("type", "unknown"),
                        code=error_info.get("code")
                    ) from e
            except (json.JSONDecodeError, KeyError):
                pass

            logger.error(
                error_msg,
                status_code=e.response.status_code,
                response_text=e.response.text,
            )
            raise DeepSeekAPIError(error_msg, "http_error", str(e.response.status_code)) from e

        except Exception as e:
            error_msg = f"Unexpected error calling DeepSeek API: {str(e)}"
            logger.error(error_msg, error=str(e), exc_info=True)
            raise DeepSeekError(error_msg) from e

    async def chat_completion_stream(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> AsyncGenerator[SSEEvent, None]:
        """Create a streaming chat completion with SSE parsing.

        Args:
            messages: List of chat messages
            temperature: Sampling temperature (0.0-2.0)
            max_tokens: Maximum tokens to generate
            **kwargs: Additional parameters

        Yields:
            SSEEvent objects representing streaming responses

        Raises:
            DeepSeekError: On API errors
            DeepSeekConnectionError: On connection issues
            DeepSeekTimeoutError: On timeout
        """
        await self._ensure_client()

        payload = self._build_chat_payload(
            messages=messages,
            stream=True,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs
        )

        logger.debug(
            "Sending streaming chat completion request",
            messages_count=len(messages),
            temperature=temperature,
            max_tokens=max_tokens,
        )

        try:
            async with self._client.stream("POST", "/chat/completions", json=payload) as response:
                response.raise_for_status()

                logger.debug("Starting stream processing")
                parser = SSEParser()

                async for event in parser.parse_lines(response.aiter_lines()):
                    if event.type == "data":
                        yield event
                    elif event.type == "done":
                        logger.debug("Stream completed successfully")
                        return
                    elif event.type == "error":
                        logger.error(
                            "Stream parsing error",
                            error=event.data,
                        )
                        raise DeepSeekAPIError(
                            f"Stream parsing error: {event.data}",
                            error_type="parse_error"
                        )

        except httpx.TimeoutException as e:
            error_msg = f"DeepSeek API streaming timeout after {self.timeout}s"
            logger.error(error_msg, timeout=self.timeout)
            raise DeepSeekTimeoutError(error_msg) from e

        except httpx.NetworkError as e:
            error_msg = f"DeepSeek API streaming network error: {str(e)}"
            logger.error(error_msg, error=str(e))
            raise DeepSeekConnectionError(error_msg) from e

        except httpx.HTTPStatusError as e:
            error_msg = f"DeepSeek API streaming HTTP error: {e.response.status_code}"
            try:
                error_data = e.response.json()
                if "error" in error_data:
                    error_info = error_data["error"]
                    error_msg = f"DeepSeek API streaming error: {error_info.get('message', 'Unknown error')}"
                    logger.error(
                        error_msg,
                        status_code=e.response.status_code,
                        error_type=error_info.get("type"),
                        error_code=error_info.get("code"),
                    )
                    raise DeepSeekAPIError(
                        error_msg,
                        error_type=error_info.get("type", "unknown"),
                        code=error_info.get("code")
                    ) from e
            except (json.JSONDecodeError, KeyError):
                pass

            logger.error(
                error_msg,
                status_code=e.response.status_code,
                response_text=e.response.text,
            )
            raise DeepSeekAPIError(error_msg, "http_error", str(e.response.status_code)) from e

        except Exception as e:
            error_msg = f"Unexpected error in DeepSeek API streaming: {str(e)}"
            logger.error(error_msg, error=str(e), exc_info=True)
            raise DeepSeekError(error_msg) from e


# Global client instance
_client: Optional[DeepSeekClient] = None


def get_deepseek_client() -> DeepSeekClient:
    """Get global DeepSeek client instance."""
    global _client
    if _client is None:
        _client = DeepSeekClient()
    return _client


async def close_deepseek_client() -> None:
    """Close global DeepSeek client."""
    global _client
    if _client:
        await _client.close()
        _client = None