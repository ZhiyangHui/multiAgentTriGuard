# Define the lifecycle shared by the HTTP handlers, database transitions, and workers.
from enum import StrEnum


class Status(StrEnum):
    """定义任务生命周期的状态名称，供存储和接口共同使用。

    Define the task lifecycle states shared by persistence and interfaces.
    """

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
    """拒绝状态回退和终态重启，合法迁移不产生副作用。

    Reject backward transitions and terminal restarts without changing any state.
    """
    if after not in ALLOWED.get(before, set()):
        raise ValueError(f"Invalid transition: {before} -> {after}")
