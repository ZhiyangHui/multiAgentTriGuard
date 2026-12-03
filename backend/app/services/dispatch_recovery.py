"""Recover explicitly started work without a browser or a second model execution."""
import hashlib
import json
import logging

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from backend.app.domain.tasks import Status
from backend.app.persistence.models.task import BatchPlan, Event, Task, TaskLaunch, now
from backend.app.services.batch_execution import DELIVERY_GRACE, dispatch_next, is_stale
from backend.app.services.case_reviews import finish_task
from backend.app.services.completion_assessments import QUEUED, STATES

logger = logging.getLogger(__name__)


def publish(task_id, *, assessment=False):
    """Offer a durable task to the queue. Failed offers leave the deadline in place."""
    from workers.task_runner.tasks import execute, review_answer

    job = review_answer if assessment else execute
    try:
        job.apply_async(args=[str(task_id)], retry=False)
    except Exception:
        logger.warning("Queue delivery deferred for %s (%s)", task_id, job.name)


class LaunchConflict(ValueError):
    """The caller reused a start key for a different request."""


def start_task(db, task, launch_id, inputs):
    """Commit one start per workspace key before offering its task to the broker."""
    if launch_id is not None:
        # Compare the submitted settings, not live defaults or the generated task ID.
        body = [type(inputs).__name__, inputs.model_dump(mode="json", exclude_none=True)]
        digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()

        insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
        claim = insert(TaskLaunch).values(owner=task.owner, key=launch_id, task_id=task.id, digest=digest)
        saved = db.scalar(claim.on_conflict_do_nothing().returning(TaskLaunch.task_id))
        if saved is None:
            # Discard the provisional task and its events. The winning writer has
            # already committed both its task and its durable delivery deadline.
            owner = task.owner
            db.rollback()
            previous = db.get(TaskLaunch, (owner, launch_id))
            if previous.digest != digest:
                raise LaunchConflict("This launch key was already used with different inputs")
            return db.get(Task, previous.task_id)

    task.recovery_at = now() + DELIVERY_GRACE
    task_id = task.id
    db.commit()

    publish(task_id)
    return task


def recover_task(db, task_id):
    """Retry an unclaimed job, or close a stale claim without repeating model work."""
    task = db.scalar(
        select(Task).where(Task.id == task_id, Task.recovery_at <= now()).with_for_update()
    )
    if task is None:
        return

    # A worker that lost a provider response may already have incurred the cost.
    # Record the interruption and keep its evidence instead of replaying the run.
    if is_stale(task.status, task.updated_at):
        finish_task(db, task.id, Status.RUNNING, Status.FAILED, error_code="worker_interrupted")
        db.refresh(task)

    queued = task.status == Status.QUEUED
    assessment = False
    if task.status == Status.SUCCEEDED:
        latest = db.scalar(
            select(Event.kind)
            .where(Event.task_id == task.id, Event.kind.in_(STATES))
            .order_by(Event.sequence.desc())
            .limit(1)
        )
        assessment = latest == QUEUED

    waiting = queued or assessment or task.status == Status.RUNNING
    task.recovery_at = now() + DELIVERY_GRACE if waiting else None
    db.commit()

    if queued or assessment:
        publish(task_id, assessment=assessment)


def recover_due(factory):
    """Reconcile due work in short transactions, independently for each experiment."""
    with factory() as db:
        due = now()
        tasks = db.scalars(select(Task.id).where(Task.recovery_at <= due)).all()
        batches = db.execute(
            select(BatchPlan.id, BatchPlan.owner).where(BatchPlan.recovery_at <= due)
        ).all()

    for task_id in tasks:
        try:
            with factory() as db:
                recover_task(db, task_id)
        except Exception:
            logger.exception("Could not recover task %s", task_id)

    for plan_id, owner in batches:
        try:
            with factory() as db:
                dispatch_next(db, plan_id, owner, due_only=True)
        except ConnectionError:
            logger.warning("Queue delivery deferred for batch %s", plan_id)
        except Exception:
            logger.exception("Could not recover batch %s", plan_id)
