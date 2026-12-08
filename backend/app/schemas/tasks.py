# Keep submitted task inputs separate from public task, detail, and event representations.
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from backend.app.domain.tasks import QueueDelivery, Status
from backend.app.evaluation.completion import Language
from backend.app.evaluation.profiles import AgentModels, Layer, Profile
from backend.app.schemas.model_usage import ModelUsage


class TaskCreate(BaseModel):
    """Constrain task input and reject extra identity or permission fields."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=160)
    prompt: str = Field(min_length=1, max_length=8000)
    document: str = Field(default="", max_length=24000)


class ExperimentTask(TaskCreate):
    """Accept experiment choices separately from the stored task input."""

    model: str | None = Field(default=None, min_length=1, max_length=128)
    agent_models: AgentModels | None = None
    layers: list[Layer] | None = None
    meeting_delivery: Literal[True] | None = None
    pdf_ids: list[UUID] | None = Field(default=None, min_length=1, max_length=4)
    assessment_language: Language = "English"
    profile: Profile = "case-read-v1"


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


class SavedTask(TaskView):
    """Include the queue receipt for a waiting task when one was recorded."""

    queue_delivery: QueueDelivery | None = None


class IsolationFailure(BaseModel):
    """Identify a failed host check by stage, container reference and event number."""

    stage: Literal[
        "image_lookup", "container_start", "settings_check",
        "input_staging", "boundary_check", "container_cleanup",
    ]
    reference: str = Field(pattern=r"^triguard-[0-9a-f]{32}$")
    event_sequence: int = Field(ge=1)


class TaskDetail(SavedTask):
    """Expose persisted inputs for one experiment without expanding task list responses."""

    prompt: str
    document: str
    # The task row and its newest event are committed in the same transaction.
    event_sequence: int = Field(ge=0, description="Latest event sequence committed for this task.")
    has_bound_references: bool = False
    model_usage: ModelUsage | None = None
    isolation_failures: list[IsolationFailure] = Field(default_factory=list)


class EventView(BaseModel):
    """Define replayable event sequence, type, payload, and timestamp."""

    model_config = ConfigDict(from_attributes=True)
    sequence: int
    kind: str
    payload: dict
    created_at: datetime
