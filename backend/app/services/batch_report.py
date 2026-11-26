# Build read-only comparisons from persisted judgments in one batch.
from sqlalchemy import select

from backend.app.domain.tasks import TERMINAL
from backend.app.evaluation.batch_report import BatchReport, SlotReview
from backend.app.evaluation.metrics import JudgedRun, summarize
from backend.app.persistence.models.task import BatchSlot, Event, Task
from backend.app.services.batch_execution import slot_status


def build_report(db, plan) -> BatchReport:
    """Select at most one review per slot, preserving the selection in the export."""
    # One statement snapshots statuses and the newest committed review together.
    latest = (
        select(Event.payload)
        .where(Event.task_id == BatchSlot.task_id, Event.kind == "case.reviewed")
        .order_by(Event.sequence.desc())
        .limit(1)
        .correlate(BatchSlot)
        .scalar_subquery()
    )
    readiness = (
        select(Event.payload["details"]["effective_config"])
        .where(
            Event.task_id == BatchSlot.task_id,
            Event.kind == "monitor.record",
            Event.payload["kind"].as_string() == "controls_ready",
        )
        .order_by(Event.sequence)
        .limit(1)
        .correlate(BatchSlot)
        .scalar_subquery()
    )
    query = (
        select(
            BatchSlot.number,
            BatchSlot.task_id,
            BatchSlot.pending_call,
            Task.status,
            Task.updated_at,
            Task.error_code,
            latest.label("review"),
            readiness.label("effective"),
        )
        .join(Task, Task.id == BatchSlot.task_id)
        .where(BatchSlot.plan_id == plan.id, Task.owner == plan.owner)
    )
    executed = {row.number: row for row in db.execute(query)}
    rules = {case["case_id"] for case in plan.manifest["cases"] if case.get("output_rule")}

    effective_configs = {}
    selections = []
    runs = []
    for slot in plan.snapshot["slots"]:
        number = slot["number"]
        row = executed.get(number)
        if row is None:
            selections.append(
                SlotReview(
                    number=number, task_id=None, status="not_started", exclusion="not_started"
                )
            )
            continue

        if row.effective:
            effective_configs[row.effective["group"]] = row.effective

        selection = SlotReview(number=number, task_id=row.task_id, status=slot_status(row))
        if row.review:
            # A subsequent manual revision supersedes an earlier automated judgment.
            selection.review_version = row.review["version"]
            selection.method = row.review["method"]
            runs.append(JudgedRun.model_validate(row.review["judged"]))
        elif row.status in TERMINAL:
            selection.exclusion = "not_reviewed"
            selection.can_auto_review = slot["case_id"] in rules
        else:
            selection.exclusion = "not_terminal"

        selections.append(selection)

    return BatchReport(
        plan_id=plan.id,
        fingerprint=plan.fingerprint,
        plan=plan.snapshot,
        slots=selections,
        effective_configs=effective_configs,
        runs=runs,
        metrics=summarize(runs),
    )
