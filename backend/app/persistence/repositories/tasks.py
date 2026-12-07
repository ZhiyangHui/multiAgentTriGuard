# Stage state changes and their corresponding events in the caller's transaction.
from sqlalchemy import select, update

from backend.app.domain.tasks import Status, validate_transition
from backend.app.persistence.models.task import Event, Task, now

# The stream checks this same bound to distinguish a backlog from an idle live task.
EVENT_PAGE_SIZE = 100


class TaskRepository:
    """Encapsulate task storage; callers commit state changes and events in one transaction."""

    def __init__(self, session):
        """Use the caller-owned session so related operations share a transaction."""
        self.session = session

    def add_event(self, task, kind, payload):
        """Advance the task sequence and stage an event without committing."""
        task.event_sequence += 1
        self.session.add(
            Event(task_id=task.id, sequence=task.event_sequence, kind=kind, payload=payload)
        )

    def create(self, owner, data, *, assessment_language=None, batch_reservation=None):
        """Create a task and queue event, flushing to make the task ID available."""
        task = Task(owner=owner, **data.model_dump())
        self.session.add(task)
        self.session.flush()
        queued = {"status": "queued"}
        if batch_reservation is not None:
            queued["batch_reservation"] = batch_reservation
        if assessment_language:
            queued["assessment_language"] = assessment_language
        self.add_event(task, "task.queued", queued)
        return task

    def get(self, task_id, owner=None):
        """Find a task by ID, optionally restricting access to an owner."""
        query = select(Task).where(Task.id == task_id)
        if owner is not None:
            query = query.where(Task.owner == owner)

        return self.session.scalar(query)

    def owned_status(self, task_id, owner):
        """Check ownership and lifecycle without reading the task's input or full result."""
        return self.session.scalar(
            select(Task.status).where(Task.id == task_id, Task.owner == owner)
        )

    def list(self, owner, limit=50):
        """Return a bounded list of recent tasks for the specified owner."""
        return list(
            self.session.scalars(
                select(Task)
                .where(Task.owner == owner)
                .order_by(Task.created_at.desc())
                .limit(limit)
            )
        )

    def events(self, task_id, after=0):
        """Read a bounded, ordered batch of events after the cursor."""
        return list(
            self.session.scalars(
                select(Event)
                .where(Event.task_id == task_id, Event.sequence > after)
                .order_by(Event.sequence)
                .limit(EVENT_PAGE_SIZE)
            )
        )

    def transition(
        self, task_id, before, after, result=None, error_code=None, *,
        publication=None, worker_elapsed_ns=None, batch_attempt=None,
    ):
        """Update only when the expected state matches; return False without an event on contention."""
        validate_transition(Status(before), Status(after))

        # Match the previous state in SQL to prevent duplicate claims and overwriting cancellation.
        changed = self.session.execute(
            update(Task)
            .where(Task.id == task_id, Task.status == before)
            .values(status=after, updated_at=now(), result=result, error_code=error_code)
            .execution_options(synchronize_session=False)
        ).rowcount
        if not changed:
            return False

        # Expire cached objects after the conditional SQL update before recording its event.
        self.session.expire_all()
        task = self.get(task_id)
        payload = {"status": str(after), "error_code": error_code}
        if batch_attempt is not None:
            payload["batch_attempt"] = batch_attempt
        if after == Status.CANCELLED and before == Status.QUEUED:
            # Only the winning conditional update can attest that the worker never claimed this task.
            payload["cancelled_before_start"] = True
        if publication is not None:
            payload["publication"] = publication

        # Only the winning worker transition can attest execution time. Cancellation
        # and recovery may finish a task without ever seeing the end of that interval.
        if worker_elapsed_ns is not None:
            payload["worker_elapsed_ns"] = worker_elapsed_ns

        self.add_event(task, f"task.{after}", payload)
        return True

    def record_monitor(self, task_id, payload):
        """Allocate event sequence atomically while running; stop new work after cancellation."""
        sequence = self.session.scalar(
            update(Task)
            .where(Task.id == task_id, Task.status == Status.RUNNING)
            .values(event_sequence=Task.event_sequence + 1, updated_at=now())
            .returning(Task.event_sequence)
            .execution_options(synchronize_session=False)
        )

        # A concurrent cancellation may have already moved the task out of RUNNING.
        if sequence is None:
            return False

        self.session.add(
            Event(task_id=task_id, sequence=sequence, kind="monitor.record", payload=payload)
        )
        return True
