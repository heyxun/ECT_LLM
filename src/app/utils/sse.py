"""Server-Sent Events (SSE) parser for streaming responses."""

import json
from typing import Any, AsyncGenerator, Dict, Optional, Union

from pydantic import BaseModel


class SSEEvent(BaseModel):
    """Represents a Server-Sent Event."""

    type: str  # "info", "data", "done", "error"
    data: Optional[Dict[str, Any]] = None
    raw: Optional[str] = None


class SSEParser:
    """Parser for Server-Sent Events from DeepSeek API."""

    @staticmethod
    async def parse_lines(lines: AsyncGenerator[str, None]) -> AsyncGenerator[SSEEvent, None]:
        """
        Parse SSE lines into structured events.

        Args:
            lines: Async generator of lines from httpx response

        Yields:
            SSEEvent objects representing parsed events
        """
        buffer = ""

        async for line in lines:
            line = line.rstrip('\n\r')

            # Skip empty lines (heartbeat)
            if not line:
                continue

            # Handle SSE comments
            if line.startswith(':'):
                # Skip heartbeat comments like ": keep-alive"
                continue

            buffer += line + '\n'

            # If we have a complete event (followed by empty line or new event starts)
            if line.startswith('data:') and '[DONE]' in line:
                # Handle completion signal
                yield SSEEvent(
                    type="done",
                    raw=buffer.strip()
                )
                buffer = ""
            elif line.startswith('data:'):
                # Extract JSON data
                json_str = line[5:].strip()  # Remove 'data:' prefix
                if json_str:
                    try:
                        data = json.loads(json_str)
                        yield SSEEvent(
                            type="data",
                            data=data,
                            raw=buffer.strip()
                        )
                    except json.JSONDecodeError as e:
                        yield SSEEvent(
                            type="error",
                            data={"error": "parse_error", "message": str(e), "raw": json_str},
                            raw=buffer.strip()
                        )
                    buffer = ""

    @staticmethod
    def extract_delta(event: SSEEvent) -> Optional[str]:
        """Extract content delta from a data event."""
        if event.type != "data" or not event.data:
            return None

        try:
            choices = event.data.get("choices", [])
            if choices and len(choices) > 0:
                delta = choices[0].get("delta", {})
                return delta.get("content")
        except (KeyError, IndexError, TypeError):
            pass

        return None

    @staticmethod
    def extract_usage(event: SSEEvent) -> Optional[Dict[str, Any]]:
        """Extract usage information from a data event."""
        if event.type != "data" or not event.data:
            return None

        return event.data.get("usage")

    @staticmethod
    def extract_error(event: SSEEvent) -> Optional[Dict[str, Any]]:
        """Extract error information from an error event."""
        if event.type != "error" or not event.data:
            return None

        return event.data