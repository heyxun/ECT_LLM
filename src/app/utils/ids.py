"""ID validation and generation utilities."""

import re

import ulid2


def is_valid_ulid(ulid_str: str) -> bool:
    """Check if string is a valid ULID (26 chars, base32)."""
    if not isinstance(ulid_str, str):
        return False

    # ULID should be 26 characters long
    if len(ulid_str) != 26:
        return False

    # ULID should be valid base32 (Crockford's base32)
    if not re.match(r'^[0-9ABCDEFGHJKMNPQRSTVWXYZ]{26}$', ulid_str):
        return False

    return True


def validate_ulid(ulid_str: str) -> str:
    """Validate ULID string and return it if valid, raise ValueError otherwise."""
    if not is_valid_ulid(ulid_str):
        raise ValueError(f"Invalid ULID: {ulid_str}")
    return ulid_str


def validate_task_id(task_id: str) -> bool:
    """Validate task ID format: 'tsk_' prefix + valid ULID."""
    if not isinstance(task_id, str):
        return False

    # Should start with "tsk_" prefix
    if not task_id.startswith("tsk_"):
        return False

    # Extract ULID part and validate
    ulid_part = task_id[4:]
    return is_valid_ulid(ulid_part)


def generate_request_id() -> str:
    """Generate a request ID with 'req_' prefix."""
    ulid = ulid2.generate_ulid_as_base32()
    return f"req_{ulid}"


def generate_task_id() -> str:
    """Generate a task ID with 'tsk_' prefix."""
    ulid = ulid2.generate_ulid_as_base32()
    return f"tsk_{ulid}"


def extract_ulid_from_id(prefixed_id: str, prefix: str) -> str | None:
    """Extract ULID part from prefixed ID."""
    if not isinstance(prefixed_id, str) or not prefixed_id.startswith(prefix):
        return None

    ulid_part = prefixed_id[len(prefix):]
    return ulid_part if is_valid_ulid(ulid_part) else None