# Replay committed task events over SSE using the task-local sequence as the resume cursor.
import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sse_starlette.sse import EventSourceResponse
from starlette.concurrency import run_in_threadpool

from backend.app.api.dependencies import owner, session
from backend.app.domain.tasks import TERMINAL
from backend.app.persistence.repositories.tasks import EVENT_PAGE_SIZE, TaskRepository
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
    """Authorize task access and stream events after the last received sequence."""
    if TaskRepository(db).owned_status(task_id, identity) is None:
        raise HTTPException(404, "Task not found")

    # Use the furthest acknowledged sequence when both reconnect cursors are present.
    if last_event_id is not None:
        try:
            after = max(after, int(last_event_id))
        except ValueError as exc:
            raise HTTPException(422, "Invalid event ID") from exc

    # Release the dependency connection before holding a long-lived stream.
    db.rollback()

    def read_batch(cursor):
        """Read one batch using a short-lived session so the stream does not hold a database connection."""
        with session_factory()() as fresh:
            repo = TaskRepository(fresh)
            status = repo.owned_status(task_id, identity)
            if status is None:
                return [], True

            batch = [EventView.model_validate(e) for e in repo.events(task_id, cursor)]
            return batch, status in TERMINAL

    async def generate():
        """Emit ordered events until the task is terminal or the browser disconnects."""
        cursor = after

        while not await request.is_disconnected():
            batch, done = await run_in_threadpool(read_batch, cursor)

            for event in batch:
                cursor = event.sequence
                yield {"id": str(cursor), "event": "task", "data": event.model_dump_json()}

            # Drain saved pages immediately. Only poll after catching up to live work.
            if len(batch) == EVENT_PAGE_SIZE:
                continue
            if done:
                break

            await asyncio.sleep(1)

    return EventSourceResponse(generate(), ping=15, headers={"Cache-Control": "no-store"})
