"""SSE Writer for streaming responses to clients."""

import asyncio
import json
from typing import Any, Dict, Optional, Union

import structlog

logger = structlog.get_logger(__name__)


class SSEWriter:
    """Writer for Server-Sent Events with proper formatting and flushing."""

    def __init__(self, response_writer):
        """
        Initialize SSE writer.

        Args:
            response_writer: The response writer from StreamingResponse
        """
        self.response_writer = response_writer
        self._closed = False

    async def _send_event(self, event_type: str, data: Optional[Union[Dict[str, Any], str]] = None) -> None:
        """
        Send an SSE event.

        Args:
            event_type: The event type (info, data, done, error)
            data: The data payload (optional)
        """
        if self._closed:
            logger.warning("Attempted to send event to closed SSE writer")
            return

        try:
            # Format the event
            lines = [f"event: {event_type}"]

            if data is not None:
                if isinstance(data, str):
                    lines.append(f"data: {data}")
                else:
                    lines.append(f"data: {json.dumps(data)}")

            lines.append("")  # Empty line to mark end of event
            lines.append("")  # Additional newline for proper SSE formatting

            event_text = "\n".join(lines)

            # Write and flush
            await self.response_writer.write(event_text)
            await self.response_writer.flush()

            logger.debug("SSE event sent", event_type=event_type, data_length=len(str(data)) if data else 0)

        except Exception as e:
            logger.error("Failed to send SSE event", event_type=event_type, error=str(e))
            self._closed = True
            raise

    async def send_info(self, info_data: Dict[str, Any]) -> None:
        """
        Send an info event.

        Args:
            info_data: Information payload
        """
        await self._send_event("info", info_data)

    async def send_data(self, data_content: str) -> None:
        """
        Send a data event with content.

        Args:
            data_content: The content delta or data payload
        """
        await self._send_event("data", {"content": data_content})

    async def send_done(self, usage_info: Optional[Dict[str, Any]] = None) -> None:
        """
        Send a done event to mark completion.

        Args:
            usage_info: Optional usage information from the API
        """
        payload = {"status": "completed"}
        if usage_info:
            payload["usage"] = usage_info
        await self._send_event("done", payload)

    async def send_error(self, error_code: str, error_message: str, details: Optional[Dict[str, Any]] = None) -> None:
        """
        Send an error event.

        Args:
            error_code: Error code
            error_message: Error message
            details: Additional error details (optional)
        """
        payload = {
            "code": error_code,
            "message": error_message
        }
        if details:
            payload["details"] = details
        await self._send_event("error", payload)

    async def send_heartbeat(self) -> None:
        """
        Send a heartbeat comment to keep the connection alive.

        This sends a comment line which clients should ignore but prevents
        proxies and connections from timing out.
        """
        if self._closed:
            return

        try:
            # Send a comment line for heartbeat
            heartbeat = ": keep-alive\n\n"
            await self.response_writer.write(heartbeat)
            await self.response_writer.flush()

            logger.debug("SSE heartbeat sent")

        except Exception as e:
            logger.error("Failed to send SSE heartbeat", error=str(e))
            self._closed = True
            raise

    def mark_closed(self) -> None:
        """Mark the writer as closed."""
        self._closed = True

    @property
    def is_closed(self) -> bool:
        """Check if the writer is closed."""
        return self._closed