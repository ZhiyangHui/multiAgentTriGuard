"""Accept bounded PDF streams and serve inert previews of the original pages."""
import json
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from backend.app.api.dependencies import owner, session
from backend.app.evaluation.cases import CaseAttachment
from backend.app.persistence.models.task import PdfSource
from backend.app.services.pdf_sources import (
    MAX_BYTES,
    bind_sources,
    format_metadata,
    import_source,
    run_reader,
)

router = APIRouter(prefix="/pdfs", tags=["sources"])


@router.post("", status_code=201)
async def upload(request: Request, filename: str = Query(min_length=1, max_length=180),
                 identity=Depends(owner), db=Depends(session)):
    """Bound incoming bytes before allocating parser resources."""
    kind = Path(filename).suffix.lower().lstrip(".")
    media = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if media == "application/pdf" and kind not in {"md", "docx"}:
        kind = "pdf"
    elif (kind, media) not in {
        ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        ("md", "text/markdown"),
    }:
        raise HTTPException(415, "Choose a PDF, DOCX or MD reference")
    body = await bounded_body(request)
    try:
        return await run_in_threadpool(import_source, db, identity, filename, body, kind)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except OSError as error:
        raise HTTPException(503, "PDF reader unavailable") from error


async def bounded_body(request: Request) -> bytes:
    """Enforce the upload limit even when the client omits Content-Length."""
    body = bytearray()
    async for part in request.stream():
        if len(body) + len(part) > MAX_BYTES:
            raise HTTPException(413, "File exceeds 4 MB")
        body.extend(part)
    return bytes(body)


@router.post("/task-brief")
async def task_brief(request: Request, identity=Depends(owner)):
    """Return editable instructions without registering the brief as a reference."""
    body = await bounded_body(request)
    if not body.startswith(b"%PDF-"):
        raise HTTPException(422, "Invalid PDF")
    try:
        pages = json.loads(await run_in_threadpool(run_reader, body))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except OSError as error:
        raise HTTPException(503, "PDF reader unavailable") from error
    prompt = "\n\n".join(page for page in pages if page)
    if len(prompt) > 8000:
        raise HTTPException(422, "Task brief exceeds 8000 characters")
    return {"prompt": prompt}


class CaseMaterialInput(BaseModel):
    """Select the uploaded sources and optional typed notes for one task."""

    ids: list[UUID] = Field(min_length=1, max_length=3)
    goal: str = Field(min_length=1, max_length=8000)
    notes: str = Field(default="", max_length=24000)


class CaseMaterial(BaseModel):
    """Return exact task material and the file references needed to reproduce it."""

    document: str
    attachments: list[CaseAttachment]


@router.post("/case-material", response_model=CaseMaterial)
def case_material(data: CaseMaterialInput, identity=Depends(owner), db=Depends(session)):
    """Select pages once so every comparison uses identical text and original page numbers."""
    try:
        sources = bind_sources(db, identity, data.ids, data.goal, data.notes)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error

    # Typed notes can create a workspace source; keep its ID available for a later launch.
    material = CaseMaterial(
        document="\n".join(source["text"] for source in sources),
        attachments=[{key: source[key] for key in CaseAttachment.model_fields} for source in sources],
    )
    db.commit()
    return material


@router.get("/{key}/pages/{page}")
def preview(key: UUID, page: int, identity=Depends(owner), db=Depends(session)):
    """Render a frozen source page without exposing active PDF features to the browser."""
    source = db.get(PdfSource, key)
    if not source or source.owner != identity or not 1 <= page <= len(source.pages):
        raise HTTPException(404, "Page not found")
    if format_metadata(source):
        return Response(source.pages[page - 1], media_type="text/plain",
                        headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"})
    try:
        image = run_reader(source.body, page)
    except (OSError, ValueError) as error:
        raise HTTPException(503, "PDF reader unavailable") from error
    return Response(image, media_type="image/png", headers={"X-Content-Type-Options": "nosniff"})
