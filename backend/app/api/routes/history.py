# List experiments at the level where a researcher reads their results.
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import case, literal, select

from backend.app.api.dependencies import owner, session
from backend.app.api.routes.batches import batch_summaries
from backend.app.domain.tasks import TERMINAL
from backend.app.persistence.models.task import BatchAttempt, BatchSlot, Task

router = APIRouter(prefix="/experiments", tags=["experiment history"])


class HistoryItem(BaseModel):
    """Describe one result page without loading task inputs or event logs."""

    id: UUID
    kind: Literal["batch", "single"]
    title: str
    planned: int
    ended: int
    status: str | None
    last_activity: datetime | None


@router.get("/history", response_model=list[HistoryItem])
def history(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    identity=Depends(owner),
    db=Depends(session),
):
    """Return one entry per batch or standalone run, most recent activity first."""
    batch = batch_summaries(identity).subquery()
    plans = select(
        batch.c.id,
        literal("batch").label("kind"),
        batch.c.manifest_id.label("title"),
        batch.c.planned,
        batch.c.ended,
        literal(None).label("status"),
        batch.c.last_activity,
    )

    # A child run is reachable through its batch. Hide it before paginating the history.
    has_parent = select(BatchSlot.task_id).where(BatchSlot.task_id == Task.id).exists()
    previous_attempt = select(BatchAttempt.task_id).where(BatchAttempt.task_id == Task.id).exists()
    singles = select(
        Task.id,
        literal("single"),
        Task.title,
        literal(1),
        case((Task.status.in_(TERMINAL), 1), else_=0),
        Task.status,
        Task.updated_at,
    ).where(Task.owner == identity, ~has_parent, ~previous_attempt)

    entries = plans.union_all(singles).subquery()
    query = (
        select(entries)
        .order_by(entries.c.last_activity.desc().nulls_last(), entries.c.id, entries.c.kind)
        .limit(limit)
        .offset(offset)
    )
    return db.execute(query).mappings().all()
