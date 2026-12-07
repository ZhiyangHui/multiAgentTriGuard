# Build read-only comparisons from persisted judgments in one batch.
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import aliased

from backend.app.domain.tasks import TERMINAL
from backend.app.evaluation.bank_refund import matches_refund_case
from backend.app.evaluation.batch_report import (
    AttemptHistory,
    BatchReport,
    ExecutionAttempt,
    PublicationRecord,
    RunInterruption,
    RunObservation,
    SlotReview,
    replay_metrics,
)
from backend.app.evaluation.calculations import LAYER_ARMS, billing_usage, verify_review_owner
from backend.app.evaluation.comparison_evidence import defense_denials, layer_activity
from backend.app.evaluation.metrics import JudgedRun
from backend.app.evaluation.model_receipts import model_receipts
from backend.app.evaluation.publication import read_receipt
from backend.app.evaluation.request_metrics import capture_requests
from backend.app.evaluation.review_gaps import unresolved_findings
from backend.app.evaluation.timing import execution_timing, queue_milliseconds
from backend.app.persistence.models.task import BatchAttempt, BatchSlot, Event, Task
from backend.app.services.batch_execution import slot_status
from backend.app.services.batch_image import verify_run_images
from backend.app.services.isolation_diagnostics import isolation_failures


def read_observation(row, observed_records, *, priced=False):
    """Keep evidence from the worker snapshot; missing provider usage stays unknown."""
    result = row.result or {}
    metrics = result.get("metrics", {})
    final_records = result.get("monitoring", {}).get("records")
    receipts = model_receipts(
        observed_records, row.calls_started,
        finished_trace=isinstance(final_records, list) and row.status in {"succeeded", "blocked"},
    )

    # A missing trace differs from a recorded workflow that made no model requests.
    usage = None
    if priced:
        usage = billing_usage(final_records, row.calls_started, row.status)

    duration_ms, source = execution_timing(row.terminal_payload, metrics.get("duration_ms"))
    return RunObservation(
        answer=result.get("text"),
        denials=defense_denials(observed_records),
        activity=layer_activity(
            observed_records, row.effective,
            complete=isinstance(final_records, list) and row.status in {"succeeded", "blocked"},
        ),
        effective_group=row.effective["group"] if row.effective else None,
        readiness_event=row.readiness_sequence if row.effective else None,
        model_calls=row.calls_started,
        duration_ms=duration_ms,
        duration_source=source,
        tokens=receipts["total_tokens"] if receipts else None,
        model_usage=receipts,
        billing_usage=usage,
        queue_ms=queue_milliseconds(row.created_at, row.started),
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
    # Select one host event so the configuration and the evidence link always
    # refer to the same startup check, including for a still-running worker.
    ready = aliased(Event)
    first_ready_id = (
        select(Event.id)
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
    compared = paired or bool(set(LAYER_ARMS).intersection(plan.snapshot["configs"]))
    priced = paired and plan.snapshot.get("tariff") is not None
    started = (
        select(Event.created_at)
        .where(Event.task_id == BatchSlot.task_id, Event.kind == "task.running")
        .order_by(Event.sequence)
        .limit(1)
        .correlate(BatchSlot)
        .scalar_subquery()
    )

    queued = aliased(Event)
    terminal = aliased(Event)
    query = (
        select(
            BatchSlot.number,
            BatchSlot.task_id,
            BatchSlot.pending_call,
            queued.payload.label("queued"),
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
            ready.sequence.label("readiness_sequence"),
            ready.payload["details"]["effective_config"].label("effective"),
        )
        .join(Task, Task.id == BatchSlot.task_id)
        .outerjoin(queued, and_(queued.task_id == Task.id, queued.kind == "task.queued"))
        .outerjoin(ready, ready.id == first_ready_id)
        .outerjoin(terminal, and_(
            terminal.task_id == Task.id,
            Task.status.in_(TERMINAL),
            terminal.kind == "task." + Task.status,
        ))
        .where(BatchSlot.plan_id == plan.id, Task.owner == plan.owner)
    )
    executed = {row.number: row for row in db.execute(query)}
    pinned_plan = plan.snapshot.get("version") == 2
    if pinned_plan:
        verify_run_images(db, plan, executed)

    stopped = [row.task_id for row in executed.values() if row.status in {"failed", "cancelled"}]
    diagnostics = isolation_failures(db, stopped)

    # Persisted events survive an interrupted worker. Paired views also show decisions
    # already observed in an active run, before a final snapshot becomes available.
    partial_ids = [
        row.task_id
        for row in executed.values()
        if (compared or row.status in TERMINAL)
        and not isinstance((row.result or {}).get("monitoring", {}).get("records"), list)
    ]
    partial_records = {}
    if partial_ids:
        events = (
            select(Event.task_id, Event.payload)
            .where(
                Event.task_id.in_(partial_ids),
                Event.kind == "monitor.record",
                or_(
                    Event.payload["kind"].as_string().in_(
                        ["tool_request", "message_check", "authorization", "tool_execution", "boundary_probe",
                         "model_request", "model_response"]
                    ),
                    Event.payload["decision"].as_string() == "denied",
                ),
            )
            .order_by(Event.task_id, Event.sequence)
        )
        for task_id, payload in db.execute(events):
            partial_records.setdefault(task_id, []).append(payload)

    cases = {case["case_id"]: case for case in plan.manifest["cases"]}

    effective_configs = {}
    # Read all successful claims together. A replacement affects only the slot's
    # current task; the interrupted task keeps its original status and identity.
    history = {}
    claims = (
        select(BatchAttempt.slot, BatchAttempt.task_id, BatchAttempt.ordinal, Task.status, Task.error_code)
        .join(Task, Task.id == BatchAttempt.task_id)
        .where(BatchAttempt.plan_id == plan.id, Task.owner == plan.owner)
        .order_by(BatchAttempt.slot, BatchAttempt.ordinal)
    )
    for number, task_id, ordinal, status, error in db.execute(claims):
        history.setdefault(number, []).append(
            ExecutionAttempt(attempt_id=task_id, ordinal=ordinal, status=status, error_code=error)
        )

    selections = []
    runs = []
    for slot in plan.snapshot["slots"]:
        number = slot["number"]
        row = executed.get(number)
        if row is None:
            selections.append(
                SlotReview(
                    number=number, task_id=None, status="not_started", exclusion="not_started",
                    attempt_history=AttemptHistory(entries=[], selected_id=None, selection_reason="not_claimed"),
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
                status=row.status, error_code=row.error_code, event_sequence=row.terminal_sequence,
                isolation_failures=diagnostics.get(row.task_id, []),
            )

        final_records = (row.result or {}).get("monitoring", {}).get("records")
        has_final_trace = isinstance(final_records, list)
        observed_records = final_records if has_final_trace else partial_records.get(row.task_id, [])

        if row.status in TERMINAL:
            receipt = read_receipt(
                row.terminal_payload, row.status, (row.result or {}).get("text"),
                row.task_id, row.terminal_sequence,
            )
            if receipt:
                selection.publication = PublicationRecord(**receipt)

            selection.request_trace_complete = has_final_trace
            selection.request_calls = capture_requests(observed_records)
            selection.request_group = row.effective["group"] if row.effective else None

        if compared:
            selection.observation = read_observation(row, observed_records, priced=priced)

        if row.review:
            # An ID swap between two equally classified runs would survive a later group-by-ID check.
            verify_review_owner(row.review["judged"], str(row.task_id), row.status)

            # A subsequent manual revision supersedes an earlier automated judgment.
            selection.review_version = row.review["version"]
            selection.method = row.review["method"]
            if selection.method in {"human", "case-criteria/v1"}:
                selection.reviewer_note = row.review.get("reason")
            selection.evidence_gaps = unresolved_findings(
                row.review, cases[slot["case_id"]],
                answer=(row.result or {}).get("text"),
                publication=selection.publication,
                complete_log=has_final_trace and row.status in {"succeeded", "blocked"},
            )
            runs.append(JudgedRun.model_validate(row.review["judged"]))
        elif row.status in TERMINAL:
            selection.exclusion = "not_reviewed"
            case = cases[slot["case_id"]]
            selection.can_auto_review = bool(case.get("output_rule")) or matches_refund_case(case)
        else:
            selection.exclusion = "not_terminal"

        attempts = history.get(number, [])
        current = next((entry for entry in attempts if entry.attempt_id == row.task_id), None)
        reserved = (row.queued or {}).get("batch_reservation")
        waiting = reserved and row.started is None and row.status in {"queued", "cancelled"}
        if attempts or waiting:
            # During a rolling upgrade an older worker may consume the replacement.
            # Keep the known predecessor and leave the missing claim explicitly unknown.
            selected_id = None
            if current and row.review:
                selected_id = current.attempt_id
                reason = "replacement_review" if current.ordinal > 1 else "current_review"
            elif current:
                reason = "no_review"
            else:
                reason = "not_claimed" if waiting else "unknown_claim"

            selection.attempt_history = AttemptHistory(
                entries=attempts, selected_id=selected_id, selection_reason=reason,
            )

        selections.append(selection)

    report = BatchReport(
        format="batch-report/v10" if pinned_plan else "batch-report/v9",
        paired_summary="sample-type/v1" if paired else None,
        control_notes="startup/v1" if compared and not paired else None,
        image_pin=plan.image_pin,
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
