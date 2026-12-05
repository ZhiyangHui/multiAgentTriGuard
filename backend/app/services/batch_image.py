"""Reserve the Docker image once per batch before launching any comparison container."""

from sqlalchemy import and_, or_, select

from backend.app.domain.tasks import Status
from backend.app.evaluation.calculations import LOCAL_IMAGE_ID, BatchImageMismatch
from backend.app.evaluation.image_evidence import IMAGE_EVENTS, verify_image_selection
from backend.app.persistence.models.task import BatchPlan, Event, Task
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.security.sandbox.docker import SandboxUnavailable


def require_local_image(image_id, lookup, *, unavailable):
    """Require the recorded Docker ID before container creation, without a tag lookup or pull."""
    if not isinstance(image_id, str) or not LOCAL_IMAGE_ID.fullmatch(image_id):
        raise SandboxUnavailable("sandbox_invalid_response")

    try:
        available = lookup(image_id)
    except SandboxUnavailable as exc:
        raise SandboxUnavailable(unavailable) from exc

    if available != image_id:
        raise SandboxUnavailable(unavailable)
    return image_id


def select_batch_image(factory, plan_id, task_id, reference, lookup):
    """Return the immutable local image ID. Only the first resolution may consult a tag."""
    with factory() as db:
        saved = db.scalar(select(BatchPlan.image_pin).where(BatchPlan.id == plan_id))

    # Do not hold database locks while the Docker daemon responds. A second claimant
    # must use the winning reservation even if the tag changed during its own lookup.
    candidate = None
    if saved is None:
        candidate = lookup(reference)
        if not LOCAL_IMAGE_ID.fullmatch(candidate):
            raise SandboxUnavailable("sandbox_invalid_response")

    with factory.begin() as db:
        plan = db.scalar(select(BatchPlan).where(BatchPlan.id == plan_id).with_for_update())
        task = db.scalar(select(Task).where(Task.id == task_id).with_for_update())
        if task.status != Status.RUNNING:
            raise RuntimeError("task_no_longer_running")

        first = plan.image_pin is None
        image_id = candidate if first else plan.image_pin["image_id"]
        receipt = {"plan_id": str(plan_id), "image": reference, "image_id": image_id, "first": first}
        TaskRepository(db).add_event(task, "batch.image_selected", receipt)
        if first:
            plan.image_pin = {
                "image_id": image_id, "run_id": str(task_id), "event_sequence": task.event_sequence,
            }

    if candidate != image_id:
        # A restarted worker can use a different Docker daemon. It must have the exact
        # saved image available locally, even if the original tag still resolves.
        return require_local_image(image_id, lookup, unavailable="batch_image_unavailable")

    return image_id


def verify_run_images(db, plan, executed):
    """Use the same evidence as ZIP replay, reading all admitted slots in one indexed query."""
    receipts = {}
    if executed:
        query = (
            select(Event.task_id, Event.sequence, Event.kind, Event.payload)
            .where(
                Event.task_id.in_([row.task_id for row in executed.values()]),
                or_(Event.kind == "batch.image_selected", and_(
                    Event.kind == "monitor.record", Event.payload["kind"].as_string().in_(IMAGE_EVENTS),
                )),
            )
            .order_by(Event.task_id, Event.sequence)
        )
        for event in db.execute(query).mappings():
            receipts.setdefault(event["task_id"], []).append(event)

    first_selections = 0
    for slot in plan.snapshot["slots"]:
        row = executed.get(slot["number"])
        if row is None:
            continue
        config = plan.snapshot["configs"][slot.get("arm") or slot["profile"]]
        try:
            first_selections += verify_image_selection(
                plan.image_pin, str(plan.id), str(row.task_id), row.status,
                config["image"], receipts.get(row.task_id, ()),
            )
        except ValueError as exc:
            raise BatchImageMismatch(str(exc)) from exc

    if first_selections != int(plan.image_pin is not None):
        raise BatchImageMismatch("Batch image has no matching first-selection event")
