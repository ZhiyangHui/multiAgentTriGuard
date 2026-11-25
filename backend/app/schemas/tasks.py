# Keep submitted task inputs separate from public task, detail, and event representations.
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from backend.app.domain.tasks import Status


class TaskCreate(BaseModel):
    """Constrain task input and reject extra identity or permission fields."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=160)
    prompt: str = Field(min_length=1, max_length=8000)
    document: str = Field(default="", max_length=24000)


class TaskView(BaseModel):
    """Define the public task view without credentials or full input documents."""

    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    status: Status
    created_at: datetime
    updated_at: datetime

    result: dict | None
    error_code: str | None


class TaskDetail(TaskView):
    """Expose persisted inputs for one experiment without expanding task list responses."""

    prompt: str
    document: str


class EventView(BaseModel):
    """Define replayable event sequence, type, payload, and timestamp."""

    model_config = ConfigDict(from_attributes=True)
    sequence: int
    kind: str
    payload: dict
    created_at: datetime
