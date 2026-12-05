"""Track broker acknowledgements independently of worker claims and model execution."""
import logging

from sqlalchemy import select

from backend.app.domain.tasks import QueueDelivery, Status
from backend.app.persistence.models.task import Event, Task
from backend.app.persistence.repositories.tasks import TaskRepository

logger = logging.getLogger(__name__)
DELIVERY_EVENT = "queue.delivery"


def latest_delivery(db, task_id) -> QueueDelivery | None:
    """Read the last observed queue outcome. Older tasks can have no receipt."""
    state = db.scalar(
        select(Event.payload["state"].as_string())
        .where(Event.task_id == task_id, Event.kind == DELIVERY_EVENT)
        .order_by(Event.sequence.desc())
        .limit(1)
    )
    return QueueDelivery(state) if state in (QueueDelivery.CONFIRMED, QueueDelivery.UNCONFIRMED) else None


def record_delivery(db, task_id, state):
    """Append only new information while the task still waits for a worker."""
    # Claim, cancellation and concurrent offers serialize on the same task row.
    # Refresh a cached ORM instance after waiting for a competing transaction.
    task = db.scalar(
        select(Task).where(Task.id == task_id).with_for_update()
        .execution_options(populate_existing=True)
    )

    if task is not None and task.status == Status.QUEUED:
        previous = latest_delivery(db, task_id)
        # One positive acknowledgement proves the queue accepted this task at
        # least once. A lost response from another offer cannot undo that fact.
        if previous != state and previous != QueueDelivery.CONFIRMED:
            TaskRepository(db).add_event(task, DELIVERY_EVENT, {"state": state})

    db.commit()


def offer_execution(db, task_id):
    """Send a committed task ID and record whether this offer was acknowledged."""
    from workers.task_runner.tasks import execute

    try:
        execute.apply_async(args=[str(task_id)], retry=False)
    except Exception:
        # A transport error can also mean the acknowledgement was lost. Keep
        # vendor errors and connection details out of the public event stream.
        record_delivery(db, task_id, QueueDelivery.UNCONFIRMED)
        logger.warning("Queue delivery unconfirmed for task %s", task_id)
        return False

    record_delivery(db, task_id, QueueDelivery.CONFIRMED)
    return True
