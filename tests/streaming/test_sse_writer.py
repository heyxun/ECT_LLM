"""Tests for SSE Writer."""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.app.utils.sse_writer import SSEWriter


@pytest.fixture
def mock_response_writer():
    """Create a mock response writer."""
    writer = AsyncMock()
    writer.write = AsyncMock()
    writer.flush = AsyncMock()
    return writer


@pytest.fixture
def sse_writer(mock_response_writer):
    """Create an SSE writer instance."""
    return SSEWriter(mock_response_writer)


class TestSSEWriter:
    """Test cases for SSEWriter."""

    @pytest.mark.asyncio
    async def test_send_info_event(self, sse_writer, mock_response_writer):
        """Test sending an info event."""
        info_data = {"status": "waiting", "message": "Task queued"}

        await sse_writer.send_info(info_data)

        # Verify the correct format was written
        expected_event = (
            "event: info\n"
            f"data: {json.dumps(info_data)}\n"
            "\n"
        )
        mock_response_writer.write.assert_called_once_with(expected_event)
        mock_response_writer.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_data_event(self, sse_writer, mock_response_writer):
        """Test sending a data event with content."""
        content = "Hello, world!"

        await sse_writer.send_data(content)

        # Verify the correct format was written
        expected_data = {"content": content}
        expected_event = (
            "event: data\n"
            f"data: {json.dumps(expected_data)}\n"
            "\n"
        )
        mock_response_writer.write.assert_called_once_with(expected_event)
        mock_response_writer.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_done_event_without_usage(self, sse_writer, mock_response_writer):
        """Test sending a done event without usage info."""
        await sse_writer.send_done()

        expected_data = {"status": "completed"}
        expected_event = (
            "event: done\n"
            f"data: {json.dumps(expected_data)}\n"
            "\n"
        )
        mock_response_writer.write.assert_called_once_with(expected_event)
        mock_response_writer.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_done_event_with_usage(self, sse_writer, mock_response_writer):
        """Test sending a done event with usage info."""
        usage_info = {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30}

        await sse_writer.send_done(usage_info)

        expected_data = {"status": "completed", "usage": usage_info}
        expected_event = (
            "event: done\n"
            f"data: {json.dumps(expected_data)}\n"
            "\n"
        )
        mock_response_writer.write.assert_called_once_with(expected_event)
        mock_response_writer.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_error_event(self, sse_writer, mock_response_writer):
        """Test sending an error event."""
        await sse_writer.send_error("NotFound", "Task not found", {"task_id": "tsk_123"})

        expected_data = {
            "code": "NotFound",
            "message": "Task not found",
            "details": {"task_id": "tsk_123"}
        }
        expected_event = (
            "event: error\n"
            f"data: {json.dumps(expected_data)}\n"
            "\n"
        )
        mock_response_writer.write.assert_called_once_with(expected_event)
        mock_response_writer.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_error_event_without_details(self, sse_writer, mock_response_writer):
        """Test sending an error event without details."""
        await sse_writer.send_error("InvalidInput", "Invalid input format")

        expected_data = {
            "code": "InvalidInput",
            "message": "Invalid input format"
        }
        expected_event = (
            "event: error\n"
            f"data: {json.dumps(expected_data)}\n"
            "\n"
        )
        mock_response_writer.write.assert_called_once_with(expected_event)
        mock_response_writer.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_heartbeat(self, sse_writer, mock_response_writer):
        """Test sending a heartbeat."""
        await sse_writer.send_heartbeat()

        expected_heartbeat = ": keep-alive\n\n"
        mock_response_writer.write.assert_called_once_with(expected_heartbeat)
        mock_response_writer.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_event_when_closed(self, sse_writer, mock_response_writer):
        """Test that events are not sent when writer is closed."""
        sse_writer.mark_closed()

        await sse_writer.send_info({"status": "test"})

        # Should not attempt to write
        mock_response_writer.write.assert_not_called()
        mock_response_writer.flush.assert_not_called()

    @pytest.mark.asyncio
    async def test_send_heartbeat_when_closed(self, sse_writer, mock_response_writer):
        """Test that heartbeats are not sent when writer is closed."""
        sse_writer.mark_closed()

        await sse_writer.send_heartbeat()

        # Should not attempt to write
        mock_response_writer.write.assert_not_called()
        mock_response_writer.flush.assert_not_called()

    @pytest.mark.asyncio
    async def test_write_error_marks_writer_closed(self, sse_writer, mock_response_writer):
        """Test that write errors mark the writer as closed."""
        mock_response_writer.write.side_effect = Exception("Connection closed")

        with pytest.raises(Exception):
            await sse_writer.send_info({"status": "test"})

        assert sse_writer.is_closed

    @pytest.mark.asyncio
    async def test_flush_error_marks_writer_closed(self, sse_writer, mock_response_writer):
        """Test that flush errors mark the writer as closed."""
        mock_response_writer.flush.side_effect = Exception("Connection closed")

        with pytest.raises(Exception):
            await sse_writer.send_info({"status": "test"})

        assert sse_writer.is_closed

    def test_is_closed_property(self, sse_writer):
        """Test the is_closed property."""
        # Initially not closed
        assert not sse_writer.is_closed

        # After marking closed
        sse_writer.mark_closed()
        assert sse_writer.is_closed

    @pytest.mark.asyncio
    async def test_multiple_events_sequence(self, sse_writer, mock_response_writer):
        """Test sending multiple events in sequence."""
        # Send multiple events
        await sse_writer.send_info({"status": "waiting"})
        await sse_writer.send_data("Hello")
        await sse_writer.send_data(" world")
        await sse_writer.send_done()

        # Verify all events were written
        assert mock_response_writer.write.call_count == 4
        assert mock_response_writer.flush.call_count == 4

        # Check the sequence of calls
        calls = mock_response_writer.write.call_args_list

        # First call should be info event
        assert "event: info" in calls[0][0][0]
        assert "status" in calls[0][0][0]

        # Second call should be first data event
        assert "event: data" in calls[1][0][0]
        assert "Hello" in calls[1][0][0]

        # Third call should be second data event
        assert "event: data" in calls[2][0][0]
        assert " world" in calls[2][0][0]

        # Fourth call should be done event
        assert "event: done" in calls[3][0][0]
        assert "completed" in calls[3][0][0]