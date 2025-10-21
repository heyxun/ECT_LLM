"""Test ID validation and generation utilities."""


from src.app.utils.ids import (
    extract_ulid_from_id,
    generate_request_id,
    generate_task_id,
    is_valid_ulid,
    validate_task_id,
)


class TestULIDValidation:
    """Test ULID validation."""

    def test_valid_ulid(self):
        """Test valid ULID validation."""
        valid_ulid = "01J6Q9D7XNDW8A3M6R1C2V5BHY"
        assert is_valid_ulid(valid_ulid) is True

    def test_invalid_ulid_length(self):
        """Test ULID with invalid length."""
        assert is_valid_ulid("too_short") is False
        assert is_valid_ulid("01J6Q9D7XNDW8A3M6R1C2V5BHYextra") is False

    def test_invalid_ulid_characters(self):
        """Test ULID with invalid characters."""
        # Contains lowercase letters
        assert is_valid_ulid("01J6Q9D7XNDW8A3M6R1C2V5Bhz") is False
        # Contains invalid characters
        assert is_valid_ulid("01J6Q9D7XNDW8A3M6R1C2V5BHI") is False

    def test_non_string_input(self):
        """Test non-string inputs."""
        assert is_valid_ulid(None) is False
        assert is_valid_ulid(123) is False
        assert is_valid_ulid([]) is False


class TestTaskIDValidation:
    """Test task ID validation."""

    def test_valid_task_id(self):
        """Test valid task ID."""
        valid_task_id = "tsk_01J6Q9D7XNDW8A3M6R1C2V5BHY"
        assert validate_task_id(valid_task_id) is True

    def test_invalid_task_id_prefix(self):
        """Test task ID with wrong prefix."""
        assert validate_task_id("req_01J6Q9D7XNDW8A3M6R1C2V5BHY") is False
        assert validate_task_id("01J6Q9D7XNDW8A3M6R1C2V5BHY") is False
        assert validate_task_id("abc_01J6Q9D7XNDW8A3M6R1C2V5BHY") is False

    def test_invalid_task_id_ulid(self):
        """Test task ID with invalid ULID part."""
        assert validate_task_id("tsk_invalid") is False
        assert validate_task_id("tsk_01J6Q9D7XNDW8A3M6R1C2V5Bhz") is False

    def test_non_string_task_id(self):
        """Test non-string task ID."""
        assert validate_task_id(None) is False
        assert validate_task_id(123) is False


class TestIDGeneration:
    """Test ID generation."""

    def test_generate_request_id(self):
        """Test request ID generation."""
        request_id = generate_request_id()
        assert request_id.startswith("req_")
        assert len(request_id) == 30  # 4 + 26
        assert is_valid_ulid(request_id[4:]) is True

    def test_generate_task_id(self):
        """Test task ID generation."""
        task_id = generate_task_id()
        assert task_id.startswith("tsk_")
        assert len(task_id) == 30  # 4 + 26
        assert is_valid_ulid(task_id[4:]) is True

    def test_unique_ids(self):
        """Test generated IDs are unique."""
        request_ids = [generate_request_id() for _ in range(10)]
        task_ids = [generate_task_id() for _ in range(10)]

        assert len(set(request_ids)) == 10
        assert len(set(task_ids)) == 10


class TestULIDExtraction:
    """Test ULID extraction from prefixed IDs."""

    def test_extract_valid_task_id(self):
        """Test extracting ULID from valid task ID."""
        task_id = "tsk_01J6Q9D7XNDW8A3M6R1C2V5BHY"
        ulid = extract_ulid_from_id(task_id, "tsk_")
        assert ulid == "01J6Q9D7XNDW8A3M6R1C2V5BHY"

    def test_extract_valid_request_id(self):
        """Test extracting ULID from valid request ID."""
        request_id = "req_01J6Q9D7XNDW8A3M6R1C2V5BHY"
        ulid = extract_ulid_from_id(request_id, "req_")
        assert ulid == "01J6Q9D7XNDW8A3M6R1C2V5BHY"

    def test_extract_invalid_prefix(self):
        """Test extracting ULID with wrong prefix."""
        task_id = "tsk_01J6Q9D7XNDW8A3M6R1C2V5BHY"
        ulid = extract_ulid_from_id(task_id, "req_")
        assert ulid is None

    def test_extract_invalid_ulid(self):
        """Test extracting ULID from invalid prefixed ID."""
        invalid_id = "tsk_invalid"
        ulid = extract_ulid_from_id(invalid_id, "tsk_")
        assert ulid is None

    def test_extract_non_string(self):
        """Test extracting from non-string input."""
        ulid = extract_ulid_from_id(None, "tsk_")
        assert ulid is None