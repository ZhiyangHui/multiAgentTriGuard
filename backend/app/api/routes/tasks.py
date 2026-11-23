# Expose task lifecycle operations and keep queue delivery separate from task creation.
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from backend.app.api.dependencies import owner, session
from backend.app.domain.tasks import Status
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.schemas.tasks import TaskCreate, TaskDetail, TaskView

router = APIRouter(prefix="/tasks", tags=["tasks"])


def owned(repo, task_id, identity):
    """只返回当前身份的任务，其他情况统一视为不存在。

    Return only tasks owned by the caller; conceal inaccessible tasks behind 404.
    """
    task = repo.get(task_id, identity)
    if task is None:
        raise HTTPException(404, "Task not found")
    return task


@router.post("", response_model=TaskView, status_code=201)
def create(data: TaskCreate, identity=Depends(owner), db=Depends(session)):
    """保存任务及初始事件，队列投递由单独的开始操作完成。

    Persist the task and its initial event; dispatch is a separate user action.
    """
    task = TaskRepository(db).create(identity, data)
    db.commit()
    return task


@router.get("", response_model=list[TaskView])
def listing(identity=Depends(owner), db=Depends(session)):
    """读取当前身份最近的任务，不返回其他主体的数据。

    List recent tasks belonging to the authenticated identity.
    """
    return TaskRepository(db).list(identity)


@router.get("/{task_id}", response_model=TaskDetail)
def detail(task_id: UUID, identity=Depends(owner), db=Depends(session)):
    """返回经过归属校验的单个任务详情。

    Return one task after checking ownership.
    """
    return owned(TaskRepository(db), task_id, identity)


@router.post("/{task_id}/dispatch", status_code=202)
def dispatch(task_id: UUID, identity=Depends(owner), db=Depends(session)):
    """将等待中的任务发往队列；投递失败时保留任务供再次尝试。

    Dispatch a queued task while retaining its record if the broker is unavailable.
    """
    task = owned(TaskRepository(db), task_id, identity)
    if task.status != Status.QUEUED:
        raise HTTPException(409, "Only queued tasks can be dispatched")
    # 创建与投递分开，队列不可用时仍保留任务记录以便补投。 / Explicit dispatch leaves a recoverable queued record if the broker is unavailable.
    from workers.task_runner.tasks import execute

    try:
        execute.apply_async(args=[str(task_id)], retry=False)
    except Exception as exc:
        raise HTTPException(503, "Queue unavailable; task retained, retry dispatch") from exc
    return {"task_id": str(task_id), "message": "Dispatched"}


@router.post("/{task_id}/cancel", response_model=TaskView)
def cancel(task_id: UUID, identity=Depends(owner), db=Depends(session)):
    """原子地取消可取消的任务，状态竞争交给调用方刷新处理。

    Cancel an eligible task atomically and report concurrent state changes to the caller.
    """
    repo = TaskRepository(db)
    task = owned(repo, task_id, identity)
    if task.status not in {Status.QUEUED, Status.RUNNING}:
        raise HTTPException(409, "Task is already terminal")
    if not repo.transition(task_id, task.status, Status.CANCELLED):
        raise HTTPException(409, "Task state changed; refresh and retry")
    db.commit()
    return repo.get(task_id)
