"""Request schemas for the API."""

import re
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator


def sanitize_text(value: str) -> str:
    """Sanitize text input: trim, remove control chars, validate length."""
    if not isinstance(value, str):
        raise ValueError("must be a string")

    # Trim whitespace
    value = value.strip()

    # Check if empty after trim
    if not value:
        raise ValueError("must be non-empty after trimming")

    # Remove control characters except newlines
    value = re.sub(r'[\x00-\x08\x0B-\x0C\x0E-\x1F\x7F]', '', value)

    # Check length limit
    if len(value) > 2000:
        raise ValueError("must be <= 2000 characters")

    return value


class TaskSubmitRequest(BaseModel):
    """Request for task submission."""

    input: str = Field(..., description="Input text to process")
    options: dict[str, Any] | None = Field(
        default=None, description="Options for summarize function only"
    )

    @field_validator("input")
    @classmethod
    def validate_input(cls, v: str) -> str:
        """Validate input field."""
        return sanitize_text(v)

    @model_validator(mode="after")
    def validate_options_for_function(self) -> "TaskSubmitRequest":
        """Validate options based on function context (handled at endpoint level)."""
        # Basic validation for options structure
        if self.options is not None:
            if not isinstance(self.options, dict):
                raise ValueError("options must be an object")

            # Validate known summarize options
            for key, value in self.options.items():
                if key == "format" and value not in [
                    "bullets", "paragraph", "title_and_paragraph", "json_struct"
                ]:
                    raise ValueError(
                        "format must be one of: bullets, paragraph, title_and_paragraph, json_struct"
                    )
                elif key == "length" and value not in ["short", "medium", "long"]:
                    raise ValueError("length must be one of: short, medium, long")
                elif key not in ["format", "length"]:
                    raise ValueError(f"unknown option: {key}")

        return self


class StreamSubscribeRequest(BaseModel):
    """Request for stream subscription."""

    taskId: str = Field(..., description="Task ID to subscribe to")

    @field_validator("taskId")
    @classmethod
    def validate_task_id(cls, v: str) -> str:
        """Validate task ID format."""
        if not isinstance(v, str):
            raise ValueError("must be a string")

        # Should start with "tsk_" prefix
        if not v.startswith("tsk_"):
            raise ValueError("must start with 'tsk_'")

        # ULID part should be 26 characters long
        ulid_part = v[4:]
        if len(ulid_part) != 26:
            raise ValueError("task ID ULID part must be 26 characters")

        # ULID should be valid base32
        if not re.match(r'^[0-9ABCDEFGHJKMNPQRSTVWXYZ]{26}$', ulid_part):
            raise ValueError("task ID contains invalid ULID characters")

        return v