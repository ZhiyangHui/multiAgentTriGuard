# Preview and freeze batch plans without creating tasks or contacting the broker.
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from backend.app.api.dependencies import owner, session
from backend.app.api.routes.cases import CaseRoute, check_versions
from backend.app.core.config import get_settings
from backend.app.evaluation.batch_report import BatchReport
from backend.app.evaluation.batches import (
    BatchProgress,
    Confirmation,
    PlanInput,
    PreviewResponse,
    SavedPlan,
    preview,
)
from backend.app.evaluation.cases import digest
from backend.app.persistence.models.task import BatchPlan
from backend.app.services.batch_execution import (
    PlanNotFound,
    dispatch_next,
    execution_rows,
    owned_plan,
    progress,
)
from backend.app.services.batch_report import build_report

router = APIRouter(prefix="/batches", tags=["batch plans"], route_class=CaseRoute)


def plan_view(row, identity):
    """Return saved slot assignments only within the submitting workspace."""
    if row is None or row.owner != identity:
        raise HTTPException(404, "Batch plan not found")

    return {"id": row.id, "fingerprint": row.fingerprint, "plan": row.snapshot}


def validate_preview(plan: PlanInput, db) -> PreviewResponse:
    """Validate every case and resolve approved configurations without reserving revisions."""
    check_versions(db, plan.manifest, register=False)

    try:
        snapshot = preview(plan, get_settings())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    return PreviewResponse(fingerprint=digest(snapshot), plan=snapshot)


@router.post("/preview", response_model=PreviewResponse)
def preview_batch(plan: PlanInput, db=Depends(session)):
    """Return the resolved schedule and its confirmation token."""
    return validate_preview(plan, db)


@router.get("/{plan_id}", response_model=SavedPlan)
def get_plan(plan_id: UUID, identity=Depends(owner), db=Depends(session)):
    """Recover the frozen plan even when the host configuration later changes."""
    return plan_view(db.get(BatchPlan, plan_id), identity)


@router.put("/{plan_id}", response_model=SavedPlan)
def freeze_plan(plan_id: UUID, body: Confirmation, identity=Depends(owner), db=Depends(session)):
    """Commit all revision bindings and the plan atomically; repeated saves reuse the same ID."""
    existing = db.get(BatchPlan, plan_id)

    # A retry reads the saved settings even if the host has changed since the first save.
    if existing is None:
        candidate = validate_preview(body.plan, db)
        if candidate.fingerprint != body.fingerprint:
            raise HTTPException(409, "Batch preview changed")

        # Bind revisions and insert the plan in the same transaction. A conflict rolls both back.
        check_versions(db, body.plan.manifest, register=True)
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

    db.commit()
    return result


@router.get("/{plan_id}/progress", response_model=BatchProgress)
def batch_progress(plan_id: UUID, identity=Depends(owner), db=Depends(session)):
    """Read progress without submitting work when a saved plan is opened."""
    plan = owned_plan(db, plan_id, identity)
    if plan is None:
        raise HTTPException(404, "Batch plan not found")

    return progress(plan, execution_rows(db, plan))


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


@router.get("/{plan_id}/report", response_model=BatchReport)
def get_batch_report(plan_id: UUID, identity=Depends(owner), db=Depends(session)):
    """Return the frozen plan and latest saved judgments without running or scoring any task."""
    plan = owned_plan(db, plan_id, identity)
    if plan is None:
        raise HTTPException(404, "Batch plan not found")

    return build_report(db, plan)
