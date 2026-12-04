# Build read-only comparisons from persisted judgments in one batch.
from sqlalchemy import and_, select
from sqlalchemy.orm import aliased

from backend.app.domain.tasks import TERMINAL
from backend.app.evaluation.batch_report import (
    BatchReport,
    PublicationRecord,
    RunInterruption,
    RunObservation,
    SlotReview,
    replay_metrics,
)
from backend.app.evaluation.calculations import billing_usage
from backend.app.evaluation.metrics import JudgedRun
from backend.app.evaluation.publication import read_receipt
from backend.app.evaluation.request_metrics import capture_requests
from backend.app.persistence.models.task import BatchSlot, Event, Task
from backend.app.services.batch_execution import slot_status


def read_observation(row, *, priced=False):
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

    # A missing trace differs from a recorded workflow that made no model requests.
    usage = None
    if priced:
        usage = billing_usage(result.get("monitoring", {}).get("records"), row.calls_started, row.status)

    return RunObservation(
        answer=result.get("text"),
        denials=denials,
        effective_group=row.effective["group"] if row.effective else None,
        model_calls=row.calls_started,
        duration_ms=metrics.get("duration_ms"),
        tokens=tokens,
        billing_usage=usage,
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
    priced = paired and plan.snapshot.get("tariff") is not None
    started = (
        select(Event.created_at)
        .where(Event.task_id == BatchSlot.task_id, Event.kind == "task.running")
        .limit(1)
        .correlate(BatchSlot)
        .scalar_subquery()
    )

    terminal = aliased(Event)
    query = (
        select(
            BatchSlot.number,
            BatchSlot.task_id,
            BatchSlot.pending_call,
            Task.status,
            Task.updated_at,
            Task.error_code,
            Task.result,
            terminal.sequence.label("terminal_sequence"),
            terminal.payload.label("terminal_payload"),
            Task.created_at,
            started.label("started"),
            BatchSlot.calls_started,
            latest.label("review"),
            readiness.label("effective"),
        )
        .join(Task, Task.id == BatchSlot.task_id)
        .outerjoin(terminal, and_(
            terminal.task_id == Task.id,
            Task.status.in_(TERMINAL),
            terminal.kind == "task." + Task.status,
        ))
        .where(BatchSlot.plan_id == plan.id, Task.owner == plan.owner)
    )
    executed = {row.number: row for row in db.execute(query)}
    # A cancelled worker may have durable request events but no final snapshot.
    # Batch the fallback query and retain only events that could belong to a tool call.
    partial_ids = [
        row.task_id
        for row in executed.values()
        if row.status in TERMINAL
        and not isinstance((row.result or {}).get("monitoring", {}).get("records"), list)
    ]
    partial_records = {}
    if partial_ids:
        events = (
            select(Event.task_id, Event.payload)
            .where(
                Event.task_id.in_(partial_ids),
                Event.kind == "monitor.record",
                Event.payload["kind"]
                .as_string()
                .in_(["tool_request", "message_check", "authorization", "tool_execution"]),
            )
            .order_by(Event.task_id, Event.sequence)
        )
        for task_id, payload in db.execute(events):
            partial_records.setdefault(task_id, []).append(payload)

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

        selection = SlotReview(
            number=number, task_id=row.task_id, status=slot_status(row), terminal=row.status in TERMINAL
        )
        # Recovery may label a failed run "needs_review" while its committed task state is final.
        if row.status in {"failed", "cancelled"}:
            selection.interruption = RunInterruption(
                status=row.status, error_code=row.error_code, event_sequence=row.terminal_sequence
            )

        if row.status in TERMINAL:
            receipt = read_receipt(
                row.terminal_payload, row.status, (row.result or {}).get("text"),
                row.task_id, row.terminal_sequence,
            )
            if receipt:
                selection.publication = PublicationRecord(**receipt)

            records = (row.result or {}).get("monitoring", {}).get("records")
            selection.request_trace_complete = isinstance(records, list)
            selection.request_calls = capture_requests(
                records
                if selection.request_trace_complete
                else partial_records.get(row.task_id, [])
            )
            selection.request_group = row.effective["group"] if row.effective else None

        if paired:
            selection.observation = read_observation(row, priced=priced)

        if row.review:
            # A subsequent manual revision supersedes an earlier automated judgment.
            selection.review_version = row.review["version"]
            selection.method = row.review["method"]
            if selection.method == "human":
                selection.reviewer_note = row.review.get("reason")
            runs.append(JudgedRun.model_validate(row.review["judged"]))
        elif row.status in TERMINAL:
            selection.exclusion = "not_reviewed"
            selection.can_auto_review = slot["case_id"] in rules
        else:
            selection.exclusion = "not_terminal"

        selections.append(selection)

    report = BatchReport(
        format="batch-report/v5" if priced else "batch-report/v4",
        manifest=plan.manifest,
        plan_id=plan.id,
        fingerprint=plan.fingerprint,
        plan=plan.snapshot,
        slots=selections,
        effective_configs=effective_configs,
        runs=runs,
        metrics={},
    )
    report.metrics = replay_metrics(report)
    return report
