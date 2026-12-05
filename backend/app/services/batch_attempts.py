"""Tie each worker claim to its slot and guard the point before any external work begins."""
from sqlalchemy import select

from backend.app.domain.tasks import Status
from backend.app.persistence.models.task import BatchAttempt, BatchSlot, Event, Task, now
from backend.app.persistence.repositories.tasks import TaskRepository


def claim_task(db, task_id):
    """Return (claimed, batch_id). Duplicate deliveries cannot allocate an attempt number."""
    slot = db.scalar(select(BatchSlot).where(BatchSlot.task_id == task_id))
    receipt = None
    if slot is not None:
        receipt = {
            "plan_id": str(slot.plan_id), "slot": slot.number,
            "ordinal": slot.attempts + 1, "attempt_id": str(task_id),
        }

    repo = TaskRepository(db)
    if not repo.transition(task_id, Status.QUEUED, Status.RUNNING, batch_attempt=receipt):
        return False, None

    if receipt is None:
        return True, None

    # The winning transition holds the task lock until the receipt and index commit together.
    slot.attempts = receipt["ordinal"]
    db.add(BatchAttempt(task_id=task_id, plan_id=slot.plan_id, slot=slot.number, ordinal=slot.attempts))
    return True, slot.plan_id


def begin_batch_work(db, task_id):
    """Fence late workers before retrieval, Docker startup or any provider request."""
    task = db.scalar(select(Task).where(Task.id == task_id).with_for_update())
    if task.status != Status.RUNNING:
        return False

    task.updated_at = now()
    TaskRepository(db).add_event(task, "batch.work_started", {})
    return True


def may_replace_claim(db, row):
    """Allow one automatic replacement only while the original task is locked and untouched."""
    if row.attempts != 1 or row.calls_started or row.pending_call:
        return False

    # An indexed claim proves this worker implements the pre-work fence. Old workers
    # cannot supply that proof. Even a single work marker makes replay ineligible.
    claim = db.get(BatchAttempt, row.task_id)
    if claim is None or claim.ordinal != 1:
        return False

    activity = db.scalar(
        select(Event.id).where(
            Event.task_id == row.task_id,
            Event.kind.in_(("batch.work_started", "monitor.record", "isolation.failure")),
        ).limit(1)
    )
    return activity is None
