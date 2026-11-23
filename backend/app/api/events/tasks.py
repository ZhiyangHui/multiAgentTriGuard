# Replay committed task events over SSE using the task-local sequence as the resume cursor.
import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sse_starlette.sse import EventSourceResponse
from starlette.concurrency import run_in_threadpool

from backend.app.api.dependencies import owner, session
from backend.app.domain.tasks import TERMINAL
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.persistence.session import session_factory
from backend.app.schemas.tasks import EventView

router = APIRouter(tags=["events"])


@router.get("/tasks/{task_id}/events")
def events(
    task_id: UUID,
    request: Request,
    after: int = Query(0, ge=0),
    last_event_id: str | None = Header(None),
    identity=Depends(owner),
    db=Depends(session),
):
    """校验任务归属后建立事件流，支持从上次收到的序号继续读取。

    Authorize task access and stream events after the last received sequence.
    """
    if TaskRepository(db).get(task_id, identity) is None:
        raise HTTPException(404, "Task not found")
    # Use the furthest acknowledged sequence when both reconnect cursors are present.
    if last_event_id is not None:
        try:
            after = max(after, int(last_event_id))
        except ValueError as exc:
            raise HTTPException(422, "Invalid event ID") from exc
    # 进入长连接之前归还请求会话的连接，后续轮询使用独立短会话。 / Release the dependency connection before holding a long-lived stream.
    db.rollback()

    def read_batch(cursor):
        """用短生命周期会话读取一批事件，避免长连接占用数据库连接。

        Read one batch using a short-lived session so the stream does not hold a database connection.
        """
        with session_factory()() as fresh:
            repo = TaskRepository(fresh)
            task = repo.get(task_id, identity)
            if task is None:
                return [], True
            batch = [EventView.model_validate(e) for e in repo.events(task_id, cursor)]
            return batch, task.status in TERMINAL

    async def generate():
        """按序发送事件，任务结束后关闭流，浏览器断开时停止轮询。

        Emit ordered events until the task is terminal or the browser disconnects.
        """
        cursor = after
        while not await request.is_disconnected():
            batch, done = await run_in_threadpool(read_batch, cursor)
            for event in batch:
                cursor = event.sequence
                yield {"id": str(cursor), "event": "task", "data": event.model_dump_json()}
            # A full batch may have more history behind it even after the task has finished.
            if done and len(batch) < 100:
                break
            await asyncio.sleep(1)

    return EventSourceResponse(generate(), ping=15, headers={"Cache-Control": "no-store"})
