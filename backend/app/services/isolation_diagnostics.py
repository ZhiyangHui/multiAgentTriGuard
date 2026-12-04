"""Store host isolation failures as ordered run events, independent of terminal state."""
from sqlalchemy import select

from backend.app.persistence.models.task import Event, Task
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.schemas.tasks import IsolationFailure

EVENT_KIND = "isolation.failure"


def record_isolation_failure(db, task_id, stage, reference):
    """Append an audit event without changing the outcome, including after cancellation."""
    task = db.scalar(select(Task).where(Task.id == task_id).with_for_update())
    if task is None:
        return

    TaskRepository(db).add_event(task, EVENT_KIND, {"stage": stage, "reference": reference})


def isolation_failures(db, task_ids):
    """Read failure evidence for already authorized tasks in a single ordered query."""
    if not task_ids:
        return {}

    query = (
        select(Event.task_id, Event.sequence, Event.payload)
        .where(Event.task_id.in_(task_ids), Event.kind == EVENT_KIND)
        .order_by(Event.task_id, Event.sequence)
    )
    by_task = {}
    for task_id, sequence, payload in db.execute(query):
        failure = IsolationFailure(event_sequence=sequence, **payload)
        by_task.setdefault(task_id, []).append(failure)

    return by_task
