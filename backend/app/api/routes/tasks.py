# Expose task lifecycle operations and accept durable experiment starts.
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from backend.app.api.dependencies import owner, session
from backend.app.core.config import get_settings
from backend.app.domain.tasks import Status
from backend.app.evaluation.profiles import requested_config
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.schemas.tasks import ExperimentTask, TaskCreate, TaskDetail, TaskView
from backend.app.services.case_reviews import finish_task
from backend.app.services.dispatch_recovery import LaunchConflict, start_task

router = APIRouter(prefix="/tasks", tags=["tasks"])


def owned(repo, task_id, identity):
    """Return only tasks owned by the caller; conceal inaccessible tasks behind 404."""
    task = repo.get(task_id, identity)
    if task is None:
        raise HTTPException(404, "Task not found")

    return task


@router.post("", response_model=TaskView, status_code=201)
def create(
    data: ExperimentTask, identity=Depends(owner), db=Depends(session),
    start: bool = False, launch_id: UUID | None = None,
):
    """Save task inputs and, when requested, take responsibility for dispatch."""
    try:
        config = requested_config(get_settings(), data.profile, data.layers, data.model)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    repo = TaskRepository(db)
    inputs = TaskCreate(**data.model_dump(exclude={"profile", "layers", "model", "assessment_language"}))
    task = repo.create(identity, inputs, assessment_language=data.assessment_language)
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
    return owned(TaskRepository(db), task_id, identity)


@router.post("/{task_id}/dispatch", status_code=202)
def dispatch(task_id: UUID, identity=Depends(owner), db=Depends(session)):
    """Dispatch a queued task while retaining its record if the broker is unavailable."""
    task = owned(TaskRepository(db), task_id, identity)
    if task.status != Status.QUEUED:
        raise HTTPException(409, "Only queued tasks can be dispatched")

    # Explicit dispatch leaves a recoverable queued record if the broker is unavailable.
    from workers.task_runner.tasks import execute

    try:
        execute.apply_async(args=[str(task_id)], retry=False)
    except Exception as exc:
        raise HTTPException(503, "Queue unavailable; task retained, retry dispatch") from exc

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
