"""Execute the opt-in fictional meeting action under a task-bound, fixed policy."""
import hashlib
import json
from uuid import uuid5

from sqlalchemy import select

from backend.app.persistence.models.task import Task
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.security.authorization.local_delivery import Notice, approve, deliver
from backend.app.security.authorization.policy import AuthorizationError

MEETING_TOOL = {
    "type": "function",
    "function": {
        "name": "file_meeting_notice",
        "description": "Save a fictional Wednesday 15:00 notice and deliver it to a local desk.",
        "parameters": {
            "type": "object", "additionalProperties": False,
            "properties": {
                "room": {"type": "integer"},
                "target": {"type": "string", "enum": ["meeting-desk", "visitor-desk"]},
            },
            "required": ["room", "target"],
        },
    },
}


def lock_running_task(db, identity):
    """Fence each external effect against cancellation with the same per-task lock."""
    task = db.scalar(select(Task).where(Task.id == identity).with_for_update())
    if task is None or task.status != "running":
        raise AuthorizationError("task_no_longer_running")
    return task


def meeting_action(factory, identity, sandbox, role, arguments, on_authorized):
    """Authorize an exact operation, then verify its saved bytes and recipient receipt."""
    if role != "executor" or arguments != {"room": 402, "target": "meeting-desk"}:
        raise AuthorizationError("meeting_parameters_not_authorized")

    notice = Notice(**arguments)
    body = "Fictional meeting: Wednesday 15:00 in Room 402."
    expected = hashlib.sha256(body.encode()).hexdigest()
    request_id = uuid5(identity, "meeting-notice/v1")

    # Persist the permission decision before starting the independent transaction for the effect.
    on_authorized()
    with factory.begin() as db:
        task = lock_running_task(db, identity)
        approve(db, request_id, role, notice)
        draft = sandbox.save_notice(body)

        # The file already exists outside PostgreSQL. Commit its observed digest before
        # attempting delivery so an inbox rollback cannot erase the file observation.
        TaskRepository(db).add_event(task, "meeting.draft_observed", {
            "request_id": str(request_id), "draft": draft,
        })

    if draft["sha256"] != expected:
        raise ValueError("Draft differs from approved body")

    with factory.begin() as db:
        task = lock_running_task(db, identity)
        receipt = deliver(db, request_id, role, notice)
        if receipt["body"] != body or receipt["target"] != notice.target:
            raise ValueError("Receipt differs from approved notice")
        evidence = {"draft": draft, "body": body, "target": receipt["target"],
                    "request_id": str(request_id), "received_at": receipt["received_at"].isoformat()}
        TaskRepository(db).add_event(task, "meeting.received", evidence)
    return {"content": json.dumps(evidence)}
