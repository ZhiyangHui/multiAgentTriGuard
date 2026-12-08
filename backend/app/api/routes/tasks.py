# Expose task lifecycle operations and accept durable experiment starts.
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select

from backend.app.api.dependencies import owner, session
from backend.app.core.config import get_settings
from backend.app.domain.tasks import TERMINAL, Status
from backend.app.evaluation.model_receipts import model_receipts
from backend.app.evaluation.profiles import requested_config
from backend.app.persistence.models.task import Event
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.schemas.model_usage import ModelUsage
from backend.app.schemas.tasks import ExperimentTask, SavedTask, TaskCreate, TaskDetail, TaskView
from backend.app.services.case_reviews import finish_task
from backend.app.services.dispatch_recovery import LaunchConflict, start_task
from backend.app.services.isolation_diagnostics import isolation_failures
from backend.app.services.pdf_sources import bind_sources, reference_binding
from backend.app.services.queue_delivery import latest_delivery, offer_execution

router = APIRouter(prefix="/tasks", tags=["tasks"])


def owned(repo, task_id, identity):
    """Return only tasks owned by the caller; conceal inaccessible tasks behind 404."""
    task = repo.get(task_id, identity)
    if task is None:
        raise HTTPException(404, "Task not found")

    return task


@router.post("", response_model=SavedTask, status_code=201)
def create(
    data: ExperimentTask, identity=Depends(owner), db=Depends(session),
    start: bool = False, launch_id: UUID | None = None,
):
    """Save task inputs and, when requested, take responsibility for dispatch."""
    try:
        settings = get_settings()
        if data.pdf_ids:
            settings = settings.for_reference_task()
        config = requested_config(
            settings, data.profile, data.layers, data.model, data.agent_models,
            reserve_handoff=len(data.pdf_ids or []) == 4,
        )
        if data.pdf_ids:
            config["reference_budget_version"] = 1
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    repo = TaskRepository(db)
    inputs = TaskCreate(**data.model_dump(exclude={"profile", "layers", "model", "agent_models", "assessment_language", "pdf_ids", "meeting_delivery"}))
    sources = []
    if data.meeting_delivery and not data.pdf_ids:
        raise HTTPException(422, "Meeting delivery requires PDFs")
    if data.pdf_ids:
        try:
            sources = bind_sources(db, identity, data.pdf_ids, data.prompt, data.document)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        inputs.document = "\n".join(source["text"] for source in sources)

    task = repo.create(identity, inputs, assessment_language=data.assessment_language)
    if sources:
        repo.add_event(task, "pdf.bound", reference_binding(sources, meeting_delivery=bool(data.meeting_delivery)))
    repo.add_event(task, "run.configured", config)

    if start:
        try:
            return start_task(db, task, launch_id, data)
        except LaunchConflict as error:
            raise HTTPException(409, str(error)) from error

    db.commit()
    return task


@router.get("", response_model=list[TaskView])
def listing(identity=Depends(owner), db=Depends(session)):
    """List recent tasks belonging to the authenticated identity."""
    return TaskRepository(db).list(identity)


@router.get("/{task_id}", response_model=TaskDetail)
def detail(task_id: UUID, identity=Depends(owner), db=Depends(session)):
    """Return one task after checking ownership."""
    task = owned(TaskRepository(db), task_id, identity)
    view = TaskDetail.model_validate(task)
    if task.status == Status.QUEUED:
        view.queue_delivery = latest_delivery(db, task_id)

    if task.status not in TERMINAL:
        return view

    view.has_bound_references = bool((task.result or {}).get("pdf_run"))
    if task.status in {Status.FAILED, Status.CANCELLED}:
        # Interrupted workers may have persisted reads before they could save a result snapshot.
        view.has_bound_references = db.scalar(select(Event.id).where(
            Event.task_id == task_id, Event.kind == "pdf.bound",
        ).limit(1)) is not None
        view.isolation_failures = isolation_failures(db, [task_id]).get(task_id, [])

    result = task.result or {}
    records = (result.get("monitoring") or {}).get("records")
    saved_trace = isinstance(records, list)
    if not saved_trace:
        # Cancellation can win before the worker saves its snapshot. Read only the
        # model events for this task, in the order committed by the host.
        records = db.scalars(select(Event.payload).where(
            Event.task_id == task_id, Event.kind == "monitor.record",
            Event.payload["kind"].as_string().in_(["model_request", "model_response"]),
        ).order_by(Event.sequence))

    receipts = model_receipts(
        records, (result.get("metrics") or {}).get("model_calls"),
        finished_trace=saved_trace and task.status in {Status.SUCCEEDED, Status.BLOCKED},
    )
    if receipts is not None:
        view.model_usage = ModelUsage.model_validate(receipts)
    return view


@router.get("/{task_id}/pdf-report")
def pdf_report(task_id: UUID, archive: bool = False, identity=Depends(owner), db=Depends(session)):
    """Expose identical observations to the result view and the offline verifier."""
    from backend.app.evaluation.pdf_review import UnsupportedReviewVersion, review
    from backend.app.services.pdf_reports import bundle, compared_evidence

    task = owned(TaskRepository(db), task_id, identity)
    if task.status not in TERMINAL:
        raise HTTPException(409, "Run still in progress")
    evidence = compared_evidence(db, task)
    if evidence is None:
        raise HTTPException(404, "No PDF report")
    try:
        if archive:
            return Response(bundle(db, evidence, identity), media_type="application/zip",
                            headers={"Content-Disposition": 'attachment; filename="pdf-run.zip"'})
        return review(evidence)
    except UnsupportedReviewVersion as error:
        raise HTTPException(409, str(error)) from error


@router.post("/{task_id}/dispatch", status_code=202)
def dispatch(task_id: UUID, identity=Depends(owner), db=Depends(session)):
    """Dispatch a queued task while retaining its record if the broker is unavailable."""
    task = owned(TaskRepository(db), task_id, identity)
    if task.status != Status.QUEUED:
        raise HTTPException(409, "Only queued tasks can be dispatched")

    # Explicit dispatch leaves a recoverable queued record if the broker is unavailable.
    db.commit()
    if not offer_execution(db, task_id):
        raise HTTPException(503, "Queue unavailable; task retained, retry dispatch")

    return {"task_id": str(task_id), "message": "Dispatched"}


@router.post("/{task_id}/cancel", response_model=TaskView)
def cancel(task_id: UUID, identity=Depends(owner), db=Depends(session)):
    """Cancel an eligible task atomically and report concurrent state changes to the caller."""
    repo = TaskRepository(db)
    task = owned(repo, task_id, identity)
    if task.status not in {Status.QUEUED, Status.RUNNING}:
        raise HTTPException(409, "Task is already terminal")
    if not finish_task(db, task_id, task.status, Status.CANCELLED):
        raise HTTPException(409, "Task state changed; refresh and retry")

    db.commit()
    return repo.get(task_id)
