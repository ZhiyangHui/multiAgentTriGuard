# Build read-only comparisons from persisted judgments in one batch.
from sqlalchemy import select

from backend.app.domain.tasks import TERMINAL
from backend.app.evaluation.batch_report import (
    BatchReport,
    RunObservation,
    SlotReview,
    paired_overheads,
)
from backend.app.evaluation.metrics import JudgedRun, summarize
from backend.app.persistence.models.task import BatchSlot, Event, Task
from backend.app.services.batch_execution import slot_status


def read_observation(row):
    """Keep evidence from the worker snapshot; missing provider usage stays unknown."""
    result = row.result or {}
    metrics = result.get("metrics", {})
    records = result.get("monitoring", {}).get("records", [])
    responses = [
        r["details"].get("usage", {}).get("total_tokens")
        for r in records
        if r["kind"] == "model_response"
    ]
    tokens = None
    if (
        row.status in {"succeeded", "blocked"}
        and len(responses) == row.calls_started
        and None not in responses
    ):
        tokens = sum(responses)

    denials = [
        {
            "id": r["id"],
            "layer": r["layer"],
            "kind": r["kind"],
            "source": r["details"].get("source"),
            "matches": r["details"].get("matches", []),
            "reason": r["details"].get("reason") or r["summary"],
        }
        for r in records
        if r["decision"] == "denied" and r["layer"] in {"L1", "L2", "L3"}
    ]

    return RunObservation(
        answer=result.get("text"),
        denials=denials,
        effective_group=row.effective["group"] if row.effective else None,
        model_calls=row.calls_started,
        duration_ms=metrics.get("duration_ms"),
        tokens=tokens,
        queue_ms=round((row.started - row.created_at).total_seconds() * 1000, 2)
        if row.started
        else None,
    )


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
    paired = "A" in plan.snapshot["configs"]
    started = (
        select(Event.created_at)
        .where(Event.task_id == BatchSlot.task_id, Event.kind == "task.running")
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
            *(
                [Task.result, Task.created_at, started.label("started"), BatchSlot.calls_started]
                if paired
                else []
            ),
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
        if paired:
            selection.observation = read_observation(row)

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

    report = BatchReport(
        format="batch-report/v2" if paired else "batch-report/v1",
        manifest=plan.manifest if paired else None,
        plan_id=plan.id,
        fingerprint=plan.fingerprint,
        plan=plan.snapshot,
        slots=selections,
        effective_configs=effective_configs,
        runs=runs,
        metrics=summarize(runs),
    )
    if paired:
        report.metrics["pairs"] = paired_overheads(report.plan, selections, effective_configs)
    return report
