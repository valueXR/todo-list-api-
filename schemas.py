from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _validate_non_blank_title(value: str) -> str:
    """Strip surrounding whitespace and reject blank-only titles."""
    stripped = value.strip()
    if not stripped:
        raise ValueError("Title cannot be empty or whitespace only")
    if len(stripped) > 200:
        raise ValueError("Title must be at most 200 characters")
    return stripped


class TodoCreate(BaseModel):
    """Request payload for creating a new todo."""

    title: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Required title for the todo (max 200 characters).",
        examples=["Buy groceries"],
    )
    description: str | None = Field(
        default=None,
        description="Optional detailed description of the todo.",
        examples=["Milk, eggs, and whole-grain bread"],
    )
    completed: bool = Field(
        default=False,
        description="Whether the todo has been completed.",
    )
    due_date: datetime | None = Field(
        default=None,
        description="Optional ISO-8601 due date/time.",
        examples=["2026-12-31T18:00:00Z"],
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return _validate_non_blank_title(value)


class TodoUpdate(BaseModel):
    """Request payload for partially updating an existing todo."""

    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        description="Updated title (cannot be null or blank).",
    )
    description: str | None = Field(
        default=None,
        description="Updated description (pass null to clear).",
    )
    completed: bool | None = Field(
        default=None,
        description="Updated completion status (cannot be null).",
    )
    due_date: datetime | None = Field(
        default=None,
        description="Updated due date/time (pass null to clear).",
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_non_blank_title(value)

    @field_validator("title", "completed", mode="before")
    @classmethod
    def reject_explicit_null_for_non_nullable(cls, value: object, info: object) -> object:
        # Optional fields in PATCH may be omitted, but explicit JSON `null`
        # for non-nullable columns (`title`, `completed`) must return 422.
        if value is None:
            field_name = getattr(info, "field_name", "field")
            raise ValueError(f"{field_name} cannot be null")
        return value


class TodoResponse(BaseModel):
    """Response representation of a todo item."""

    id: int
    title: str
    description: str | None
    completed: bool
    due_date: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ErrorDetail(BaseModel):
    """Individual field or validation issue within an error response."""

    field: str | None = None
    message: str
    type: str | None = None


class ErrorBody(BaseModel):
    """Structured error payload shared across all API error responses."""

    code: str
    message: str
    status: int
    details: list[ErrorDetail] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    """Consistent top-level JSON envelope for all API errors."""

    error: ErrorBody
