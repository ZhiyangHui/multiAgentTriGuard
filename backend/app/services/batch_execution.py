# Advance frozen comparison plans without repeating model calls after interrupted delivery.
from datetime import timedelta, timezone

from sqlalchemy import select

from backend.app.domain.tasks import TERMINAL, Status
from backend.app.evaluation.cases import Manifest
from backend.app.persistence.models.task import BatchPlan, BatchSlot, Task, now
from backend.app.services.batch_attempts import may_replace_claim
from backend.app.services.case_reviews import finish_task
from backend.app.services.case_runs import bind_case
from backend.app.services.queue_delivery import offer_execution

# The worker has a 270-second hard time limit. Leave a margin for final persistence.
STALE_AFTER = timedelta(minutes=5)
# Allow a healthy broker to deliver first. A retry reuses the database task ID.
DELIVERY_GRACE = timedelta(minutes=1)


class PlanNotFound(LookupError):
    """The caller cannot access a frozen plan with the supplied identifier."""


def owned_plan(db, plan_id, identity, *, lock=False, due_only=False):
    """Serialize admission on the plan row, including the first run of an older plan."""
    query = select(BatchPlan).where(BatchPlan.id == plan_id, BatchPlan.owner == identity)

    if due_only:
        # PostgreSQL rechecks the deadline when a competing writer releases the plan.
        query = query.where(BatchPlan.recovery_at <= now())
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)

    return db.scalar(query)


def execution_rows(db, plan):
    """Read counters and statuses in one query without loading documents or output text."""
    return db.execute(
        select(
            BatchSlot.number,
            BatchSlot.task_id,
            BatchSlot.attempts,
            BatchSlot.calls_started,
            BatchSlot.pending_call,
            Task.status,
            Task.updated_at,
            Task.event_sequence,
            Task.error_code,
        )
        .join(Task, Task.id == BatchSlot.task_id)
        .where(BatchSlot.plan_id == plan.id)
        .order_by(BatchSlot.number)
    ).all()


def is_stale(status, updated_at):
    """Treat missing worker activity beyond its hard deadline as an interrupted run."""
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=timezone.utc)

    return status == Status.RUNNING and now() - updated_at > STALE_AFTER


def recovery_reason(row):
    """Distinguish a missing provider response from a stopped worker with no pending call."""
    interrupted = is_stale(row.status, row.updated_at) or row.error_code == "batch_worker_interrupted"
    active = row.status in (Status.RUNNING, Status.QUEUED)
    if row.pending_call and (interrupted or not active):
        return "model_response_unconfirmed"
    if interrupted:
        return "worker_interrupted"
    return None


def slot_status(row):
    """Keep the existing status contract for saved plans and older clients."""
    return "needs_review" if recovery_reason(row) else row.status


def progress(plan, rows):
    """Summarize durable attempts and the remaining budget for a serial plan."""
    recorded = []
    calls_started = 0
    for row in rows:
        calls_started += row.calls_started
        reason = recovery_reason(row)
        recorded.append(
            {
                "number": row.number,
                "task_id": row.task_id,
                "status": "needs_review" if reason else row.status,
                "recovery_reason": reason,
                "terminal": row.status in TERMINAL,
                "result_sequence": row.event_sequence if row.status in TERMINAL else None,
                "attempts": row.attempts,
                "calls_started": row.calls_started,
            }
        )

    remaining = plan.snapshot["call_budget"] - calls_started
    state = admission_state(plan, rows, remaining)

    return {
        "state": state,
        "automatic": plan.recovery_at is not None,
        "calls_started": calls_started,
        "remaining": remaining,
        "slots": recorded,
    }


def admission_state(plan, rows, remaining):
    """A slot must fit its full call ceiling before it can own the next reservation."""
    if rows and rows[-1].status in (Status.QUEUED, Status.RUNNING):
        return slot_status(rows[-1])

    slots = plan.snapshot["slots"]
    if len(rows) == len(slots):
        return "finished"

    next_slot = slots[len(rows)]
    next_profile = next_slot.get("arm") or next_slot["profile"]
    ceiling = plan.snapshot["configs"][next_profile]["model_calls"]
    ceiling += int(bool(next_slot.get("criteria_review")))
    return "ready" if remaining >= ceiling else "budget_paused"


def reserve_next(db, plan):
    """Reuse the unclaimed task or bind one new slot while holding the plan lock."""
    plan.recovery_at = now() + DELIVERY_GRACE
    rows = execution_rows(db, plan)
    if rows:
        last = rows[-1]
        if last.status == Status.QUEUED:
            # Broker acknowledgement may have been lost. Delivery can repeat; the claim cannot.
            return last.task_id

        if last.status == Status.RUNNING:
            if not is_stale(last.status, last.updated_at):
                return None

            # Recheck under the task lock. A last-minute observation or terminal write wins.
            task = db.scalar(select(Task).where(Task.id == last.task_id).with_for_update())
            if not is_stale(task.status, task.updated_at):
                return None

            replace = may_replace_claim(db, last)
            retired = finish_task(
                db, task.id, Status.RUNNING, Status.FAILED, error_code="batch_worker_interrupted"
            )
            if retired and replace:
                # Reuse the frozen position and its already admitted budget. The preceding
                # attempt provably made no requests and remains independently inspectable.
                slot_row = db.get(BatchSlot, (plan.id, last.number))
                replacement = reserve_task(db, plan, last.number, previous=last.task_id)
                slot_row.task_id = replacement.id
                return replacement.id

            rows = execution_rows(db, plan)

    remaining = plan.snapshot["call_budget"] - sum(row.calls_started for row in rows)
    if admission_state(plan, rows, remaining) != "ready":
        # Finished and budget-paused batches have no further automatic work.
        plan.recovery_at = None
        return None

    number = plan.snapshot["slots"][len(rows)]["number"]
    task = reserve_task(db, plan, number)
    db.add(BatchSlot(plan_id=plan.id, number=number, task_id=task.id))
    return task.id


def reserve_task(db, plan, number, *, previous=None):
    """Bind the identical case and settings on a retry and retain its predecessor in the queue event."""
    slot = plan.snapshot["slots"][number - 1]
    manifest = Manifest.model_validate(plan.manifest)
    case = next(case for case in manifest.cases if case.case_id == slot["case_id"])
    config = plan.snapshot["configs"][slot.get("arm") or slot["profile"]]

    reservation = {
        "plan_id": str(plan.id), "slot": number,
        "previous_attempt_id": str(previous) if previous is not None else None,
    }
    return bind_case(db, plan.owner, manifest, case, config, reservation=reservation,
                     criteria_review=bool(slot.get("criteria_review")))


def dispatch_next(db, plan_id, identity, *, due_only=False, first_only=False):
    """Commit the reservation before broker I/O so a lost acknowledgement remains recoverable."""
    plan = owned_plan(db, plan_id, identity, lock=True, due_only=due_only)
    if due_only and plan is None:
        return
    if plan is None:
        raise PlanNotFound("Batch plan not found")

    if first_only and db.scalar(select(BatchSlot.number).where(BatchSlot.plan_id == plan_id).limit(1)):
        # A retry of the launch request must not send a second copy or advance a later slot.
        db.commit()
        return

    task_id = reserve_next(db, plan)
    db.commit()

    if task_id is not None and not offer_execution(db, task_id):
        raise ConnectionError("Batch queue unavailable")
