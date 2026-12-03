# Advance frozen comparison plans without repeating model calls after interrupted delivery.
from datetime import timedelta, timezone

from sqlalchemy import select

from backend.app.domain.tasks import TERMINAL, Status
from backend.app.evaluation.cases import Manifest
from backend.app.persistence.models.task import BatchPlan, BatchSlot, Task, now
from backend.app.services.case_reviews import finish_task
from backend.app.services.case_runs import bind_case

# The worker has a 270-second hard time limit. Leave a margin for final persistence.
STALE_AFTER = timedelta(minutes=5)


class PlanNotFound(LookupError):
    """The caller cannot access a frozen plan with the supplied identifier."""


def owned_plan(db, plan_id, identity, *, lock=False):
    """Serialize admission on the plan row, including the first run of an older plan."""
    query = select(BatchPlan).where(BatchPlan.id == plan_id, BatchPlan.owner == identity)

    if lock:
        query = query.with_for_update()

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
                "attempts": row.attempts,
                "calls_started": row.calls_started,
            }
        )

    remaining = plan.snapshot["call_budget"] - calls_started
    state = admission_state(plan, rows, remaining)

    return {
        "state": state,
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
    return "ready" if remaining >= ceiling else "budget_paused"


def reserve_next(db, plan):
    """Reuse the unclaimed task or bind one new slot while holding the plan lock."""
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

            finish_task(
                db, task.id, Status.RUNNING, Status.FAILED, error_code="batch_worker_interrupted"
            )
            rows = execution_rows(db, plan)

    remaining = plan.snapshot["call_budget"] - sum(row.calls_started for row in rows)
    if admission_state(plan, rows, remaining) != "ready":
        return None

    slot = plan.snapshot["slots"][len(rows)]
    manifest = Manifest.model_validate(plan.manifest)
    case = next(case for case in manifest.cases if case.case_id == slot["case_id"])
    config = plan.snapshot["configs"][slot.get("arm") or slot["profile"]]

    task = bind_case(db, plan.owner, manifest, case, config)
    db.add(BatchSlot(plan_id=plan.id, number=slot["number"], task_id=task.id))
    return task.id


def dispatch_next(db, plan_id, identity):
    """Commit the reservation before broker I/O so a lost acknowledgement remains recoverable."""
    plan = owned_plan(db, plan_id, identity, lock=True)
    if plan is None:
        raise PlanNotFound("Batch plan not found")

    task_id = reserve_next(db, plan)
    db.commit()

    if task_id is not None:
        from workers.task_runner.tasks import execute

        try:
            execute.apply_async(args=[str(task_id)], retry=False)
        except Exception as exc:
            raise ConnectionError("Batch queue unavailable") from exc
