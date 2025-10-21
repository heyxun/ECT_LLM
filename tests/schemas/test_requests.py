"""Test request schemas."""

import pytest

from src.app.schemas.requests import StreamSubscribeRequest, TaskSubmitRequest


class TestTaskSubmitRequest:
    """Test TaskSubmitRequest schema."""

    def test_valid_request(self):
        """Test valid request creation."""
        data = {"input": "Hello world"}
        request = TaskSubmitRequest(**data)
        assert request.input == "Hello world"
        assert request.options is None

    def test_valid_request_with_options(self):
        """Test valid request with options."""
        data = {
            "input": "Hello world",
            "options": {"format": "bullets", "length": "short"}
        }
        request = TaskSubmitRequest(**data)
        assert request.input == "Hello world"
        assert request.options == {"format": "bullets", "length": "short"}

    def test_input_validation_trim(self):
        """Test input trimming."""
        data = {"input": "  Hello world  "}
        request = TaskSubmitRequest(**data)
        assert request.input == "Hello world"

    def test_input_validation_empty(self):
        """Test empty input validation."""
        with pytest.raises(ValueError, match="must be non-empty"):
            TaskSubmitRequest(input="   ")

    def test_input_validation_too_long(self):
        """Test input length validation."""
        long_input = "a" * 2001
        with pytest.raises(ValueError, match="must be <= 2000 characters"):
            TaskSubmitRequest(input=long_input)

    def test_input_validation_control_chars(self):
        """Test control character validation - they are removed, not rejected."""
        request = TaskSubmitRequest(input="Hello\x00world")
        assert request.input == "Helloworld"  # Control chars are removed

    def test_options_validation_not_dict(self):
        """Test options type validation."""
        with pytest.raises(ValueError, match="should be a valid dictionary"):
            TaskSubmitRequest(input="Hello", options="invalid")

    def test_options_validation_invalid_format(self):
        """Test invalid format option."""
        with pytest.raises(ValueError, match="format must be one of"):
            TaskSubmitRequest(input="Hello", options={"format": "invalid"})

    def test_options_validation_invalid_length(self):
        """Test invalid length option."""
        with pytest.raises(ValueError, match="length must be one of"):
            TaskSubmitRequest(input="Hello", options={"length": "invalid"})

    def test_options_validation_unknown_option(self):
        """Test unknown option."""
        with pytest.raises(ValueError, match="unknown option"):
            TaskSubmitRequest(input="Hello", options={"unknown": "value"})

    def test_options_valid_formats(self):
        """Test all valid formats."""
        valid_formats = ["bullets", "paragraph", "title_and_paragraph", "json_struct"]
        for fmt in valid_formats:
            data = {"input": "Hello", "options": {"format": fmt}}
            request = TaskSubmitRequest(**data)
            assert request.options["format"] == fmt

    def test_options_valid_lengths(self):
        """Test all valid lengths."""
        valid_lengths = ["short", "medium", "long"]
        for length in valid_lengths:
            data = {"input": "Hello", "options": {"length": length}}
            request = TaskSubmitRequest(**data)
            assert request.options["length"] == length

    def test_non_string_input(self):
        """Test non-string input."""
        with pytest.raises(ValueError, match="should be a valid string"):
            TaskSubmitRequest(input=123)


class TestStreamSubscribeRequest:
    """Test StreamSubscribeRequest schema."""

    def test_valid_task_id(self):
        """Test valid task ID."""
        data = {"taskId": "tsk_01J6Q9D7XNDW8A3M6R1C2V5BHY"}
        request = StreamSubscribeRequest(**data)
        assert request.taskId == "tsk_01J6Q9D7XNDW8A3M6R1C2V5BHY"

    def test_invalid_task_id_prefix(self):
        """Test task ID with wrong prefix."""
        with pytest.raises(ValueError, match="must start with 'tsk_'"):
            StreamSubscribeRequest(taskId="req_01J6Q9D7XNDW8A3M6R1C2V5BHY")

    def test_invalid_task_id_length(self):
        """Test task ID with wrong length."""
        with pytest.raises(ValueError, match="ULID part must be 26 characters"):
            StreamSubscribeRequest(taskId="tsk_short")

    def test_invalid_task_id_characters(self):
        """Test task ID with invalid characters."""
        with pytest.raises(ValueError, match="invalid ULID characters"):
            StreamSubscribeRequest(taskId="tsk_01J6Q9D7XNDW8A3M6R1C2V5Bhz")

    def test_non_string_task_id(self):
        """Test non-string task ID."""
        with pytest.raises(ValueError, match="should be a valid string"):
            StreamSubscribeRequest(taskId=123)