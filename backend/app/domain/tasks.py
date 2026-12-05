# Define the lifecycle shared by the HTTP handlers, database transitions, and workers.
from enum import StrEnum


class QueueDelivery(StrEnum):
    """Describe a broker offer without treating it as proof that a worker started."""

    UNCONFIRMED = "unconfirmed"
    CONFIRMED = "confirmed"


class Status(StrEnum):
    """Define the task lifecycle states shared by persistence and interfaces."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    BLOCKED = "blocked"
    FAILED = "failed"
    CANCELLED = "cancelled"


# SSE readers can close after replaying the final committed batch for these states.
TERMINAL = {Status.SUCCEEDED, Status.BLOCKED, Status.FAILED, Status.CANCELLED}
ALLOWED = {
    Status.QUEUED: {Status.RUNNING, Status.CANCELLED},
    Status.RUNNING: TERMINAL,
}


def validate_transition(before: Status, after: Status) -> None:
    """Reject backward transitions and terminal restarts without changing any state."""
    if after not in ALLOWED.get(before, set()):
        raise ValueError(f"Invalid transition: {before} -> {after}")
