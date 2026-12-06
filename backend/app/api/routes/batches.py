# Preview frozen batch plans and admit work only on explicit start.
import json
import logging
from datetime import datetime, timezone
from functools import partial
from tempfile import TemporaryFile
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, case, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from starlette.background import BackgroundTask

from backend.app.api.dependencies import owner, session
from backend.app.api.manifest_validation import CaseRoute
from backend.app.api.routes.cases import check_versions
from backend.app.core.config import get_settings
from backend.app.domain.tasks import TERMINAL
from backend.app.evaluation.batch_report import BatchReport, ExportedBatchReport
from backend.app.evaluation.batches import (
    BatchProgress,
    BatchSummary,
    Confirmation,
    PlanInput,
    PreviewResponse,
    SavedPlan,
    preview,
)
from backend.app.evaluation.calculations import BatchImageMismatch, ReviewMembershipError
from backend.app.evaluation.cases import digest
from backend.app.evaluation.export_record import export_record
from backend.app.persistence.models.task import BatchPlan, BatchSlot, Task
from backend.app.services.batch_execution import (
    PlanNotFound,
    dispatch_next,
    execution_rows,
    owned_plan,
    progress,
)
from backend.app.services.batch_report import build_report
from backend.app.services.queue_delivery import latest_delivery
from backend.app.services.reproduction import export_filename, snapshot_tag, write_bundle

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/batches", tags=["batch plans"], route_class=CaseRoute)


def plan_view(row, identity):
    """Return saved slot assignments only within the submitting workspace."""
    if row is None or row.owner != identity:
        raise HTTPException(404, "Batch plan not found")

    return {"id": row.id, "fingerprint": row.fingerprint, "plan": row.snapshot}


def waiting_delivery(db, plan_id):
    """Find the receipt for the waiting slot without loading every slot in the batch."""
    waiting_task = (
        select(BatchSlot.task_id)
        .join(Task, Task.id == BatchSlot.task_id)
        .where(BatchSlot.plan_id == plan_id, Task.status == "queued")
        .order_by(BatchSlot.number.desc())
        .limit(1)
        .scalar_subquery()
    )
    return latest_delivery(db, waiting_task)


def validate_preview(plan: PlanInput, db, identity) -> PreviewResponse:
    """Validate every case and resolve approved configurations without reserving revisions."""
    check_versions(db, plan.manifest, identity, register=False)

    try:
        snapshot = preview(plan, get_settings())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    return PreviewResponse(fingerprint=digest(snapshot), plan=snapshot)


def batch_summaries(identity):
    """Share workspace-scoped execution counts with the experiment history."""
    # Keep saved plans visible even before their first task is admitted.
    activity = (
        select(
            BatchSlot.plan_id,
            func.count(case((Task.status.in_(TERMINAL), 1))).label("ended"),
            func.max(Task.updated_at).label("last_activity"),
        )
        .join(Task, Task.id == BatchSlot.task_id)
        .join(BatchPlan, BatchPlan.id == BatchSlot.plan_id)
        .where(and_(BatchPlan.owner == identity, Task.owner == identity))
        .group_by(BatchSlot.plan_id)
        .subquery()
    )
    return (
        select(
            BatchPlan.id,
            BatchPlan.snapshot["manifest_id"].as_string().label("manifest_id"),
            BatchPlan.snapshot["manifest_version"].as_string().label("version"),
            func.json_array_length(BatchPlan.snapshot["slots"]).label("planned"),
            func.coalesce(activity.c.ended, 0).label("ended"),
            activity.c.last_activity,
        )
        .outerjoin(activity, activity.c.plan_id == BatchPlan.id)
        .where(BatchPlan.owner == identity)
    )


@router.get("", response_model=list[BatchSummary])
def list_batches(identity=Depends(owner), db=Depends(session)):
    """List saved plans, including those without any execution records yet."""
    summaries = batch_summaries(identity).subquery()
    query = select(summaries).order_by(summaries.c.last_activity.desc().nulls_last(), summaries.c.id)
    return db.execute(query).mappings().all()


@router.post("/preview", response_model=PreviewResponse)
def preview_batch(plan: PlanInput, identity=Depends(owner), db=Depends(session)):
    """Return the resolved schedule and its confirmation token."""
    return validate_preview(plan, db, identity)


@router.get("/{plan_id}", response_model=SavedPlan)
def get_plan(plan_id: UUID, identity=Depends(owner), db=Depends(session)):
    """Recover the frozen plan even when the host configuration later changes."""
    result = plan_view(db.get(BatchPlan, plan_id), identity)
    result["queue_delivery"] = waiting_delivery(db, plan_id)
    return result


@router.put("/{plan_id}", response_model=SavedPlan)
def freeze_plan(
    plan_id: UUID, body: Confirmation, identity=Depends(owner), db=Depends(session), start: bool = False,
):
    """Commit all revision bindings and the plan atomically; repeated saves reuse the same ID."""
    existing = db.get(BatchPlan, plan_id)

    # A retry reads the saved settings even if the host has changed since the first save.
    if existing is None:
        candidate = validate_preview(body.plan, db, identity)
        if candidate.fingerprint != body.fingerprint:
            raise HTTPException(409, "Batch preview changed")

        # Bind revisions and insert the plan in the same transaction. A conflict rolls both back.
        check_versions(db, body.plan.manifest, identity, register=True)
        insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
        db.execute(
            insert(BatchPlan)
            .values(
                id=plan_id,
                owner=identity,
                fingerprint=body.fingerprint,
                manifest=body.plan.manifest.model_dump(),
                snapshot=candidate.plan.model_dump(),
            )
            .on_conflict_do_nothing(index_elements=["id"])
        )
        existing = db.get(BatchPlan, plan_id)

    result = plan_view(existing, identity)

    # Compare both values even after a concurrent insert or a retry following a lost response.
    same_preview = existing.fingerprint == body.fingerprint
    same_inputs = existing.snapshot["input_digest"] == digest(body.plan)
    if not (same_preview and same_inputs):
        raise HTTPException(409, "Batch plan ID already used")

    if start:
        # Freeze the plan and reserve its first task in the same transaction. By the
        # time broker I/O begins, recovery owns the run even if the browser disconnects.
        try:
            dispatch_next(db, plan_id, identity, first_only=True)
        except ConnectionError:
            logger.warning("First delivery deferred for batch %s", plan_id)
    else:
        db.commit()

    # A repeated confirmation reports the original slot without offering it again.
    result["queue_delivery"] = waiting_delivery(db, plan_id)
    return result


@router.get("/{plan_id}/progress", response_model=BatchProgress)
def batch_progress(plan_id: UUID, identity=Depends(owner), db=Depends(session)):
    """Read progress without submitting work when a saved plan is opened."""
    plan = owned_plan(db, plan_id, identity)
    if plan is None:
        raise HTTPException(404, "Batch plan not found")

    rows = execution_rows(db, plan)
    summary = progress(plan, rows)

    # A serial batch has at most one waiting slot. Historical outcomes never
    # describe a later slot, and reading progress must never trigger delivery.
    if summary["state"] == "queued":
        summary["queue_delivery"] = latest_delivery(db, rows[-1].task_id)
    return summary


@router.post("/{plan_id}/resume", response_model=BatchProgress)
def resume_batch(plan_id: UUID, identity=Depends(owner), db=Depends(session)):
    """Start a saved plan or continue from its durable task claims after interruption."""
    try:
        dispatch_next(db, plan_id, identity)
    except PlanNotFound as exc:
        raise HTTPException(404, "Batch plan not found") from exc
    except ConnectionError as exc:
        raise HTTPException(503, "Batch queue unavailable") from exc

    return batch_progress(plan_id, identity, db)


def report_snapshot(db, plan_id, identity):
    """Read slot counters and their corresponding events at the same committed instant."""
    if db.get_bind().dialect.name == "postgresql":
        db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    plan = owned_plan(db, plan_id, identity)
    if plan is None:
        raise HTTPException(404, "Batch plan not found")

    try:
        report = build_report(db, plan)
    except BatchImageMismatch as exc:
        logger.warning("Batch %s has conflicting image evidence: %s", plan.id, exc)
        raise HTTPException(409, "The tool environment could not be verified for this batch.") from exc
    except ReviewMembershipError as exc:
        # Block both the live totals and the download from this inconsistent snapshot.
        logger.warning("Batch %s has conflicting review records: %s", plan.id, exc)
        raise HTTPException(409, "A saved review conflicts with the run records. Batch totals are unavailable.") from exc

    return plan, report


@router.get("/{plan_id}/report", response_model=BatchReport)
def get_batch_report(
    plan_id: UUID, response: Response, identity=Depends(owner), db=Depends(session)
):
    """Return the frozen plan and latest saved judgments without running or scoring any task."""
    _, report = report_snapshot(db, plan_id, identity)
    response.headers["ETag"] = snapshot_tag(report)
    return report


def export_snapshot(db, plan_id, identity, if_match):
    """Pin both download formats to the snapshot used for the visible results."""
    plan, report = report_snapshot(db, plan_id, identity)
    stamp = datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    metadata = export_record(report.model_dump(mode="json"), stamp)
    tag = '"' + metadata["snapshot_sha256"] + '"'
    if if_match is not None and if_match != tag:
        raise HTTPException(412, "Batch results changed. Refresh before downloading.")

    return plan, report, metadata, tag


@router.get("/{plan_id}/report/download", response_model=ExportedBatchReport)
def download_batch_report(
    plan_id: UUID,
    if_match: str | None = Header(None),
    identity=Depends(owner),
    db=Depends(session),
):
    """Download a readable batch report with its issuance time and exact review selection."""
    _, report, metadata, _ = export_snapshot(db, plan_id, identity, if_match)
    document = {**report.model_dump(mode="json"), "export_metadata": metadata}
    filename = export_filename(metadata, ".json")

    return Response(
        json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
    )


@router.get(
    "/{plan_id}/reproduction",
    response_class=StreamingResponse,
    responses={
        200: {"content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}}}
    },
)
def download_reproduction(
    plan_id: UUID,
    if_match: str | None = Header(None),
    identity=Depends(owner),
    db=Depends(session),
):
    """Export a consistent read-only snapshot, optionally pinned to the visible report."""
    plan, report, metadata, tag = export_snapshot(db, plan_id, identity, if_match)

    # The temporary file bounds memory usage and survives only for this response.
    stream = TemporaryFile()
    try:
        write_bundle(stream, db, plan, report, metadata)
        stream.seek(0)
    except BaseException:
        stream.close()
        raise

    filename = export_filename(metadata, "-reproduction.zip")
    return StreamingResponse(
        iter(partial(stream.read, 65536), b""),
        media_type="application/zip",
        headers={
            "ETag": tag,
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
        background=BackgroundTask(stream.close),
    )
