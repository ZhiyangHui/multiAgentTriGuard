"""Export a standalone verdict and replay its citations using only the downloaded data."""

import hashlib
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from backend.app.evaluation.completion import (
    METHOD,
    AssessmentDraft,
    Language,
    completed_reads,
    source_material,
    validate_draft,
)


class SavedVerdict(AssessmentDraft):
    """Include only public reviewer metadata and the saved findings."""

    method: Literal["grounded-completion/v1"]
    model: str
    language: Language
    verdict: Literal["met", "unmet", "unknown"]
    usage: dict[str, int] = Field(default_factory=dict)


class ReadReceipt(BaseModel):
    """Keep the host's source number and digest together with any recoverable file text."""

    number: int = Field(ge=1)
    event_id: str | None
    path: str = Field(min_length=1)
    sha256: str | None
    text: str | None


class AssessmentReport(BaseModel):
    """Version one contains the original inputs, published answer and selected review event."""

    format: Literal["standalone-assessment/v1"]
    task_id: UUID
    title: str
    prompt: str
    document: str
    answer: str
    review_sequence: int = Field(ge=1)
    reviewed_at: datetime
    reads: list[ReadReceipt]
    assessment: SavedVerdict


def build_report(task, event):
    """Copy evidence from this task, allowing legacy file recovery only on a digest match."""
    saved = event.payload
    sources = source_material(task, saved.get("verified_files"))
    receipts = [
        ReadReceipt(
            number=number,
            event_id=record.get("id"),
            path=record["details"]["path"],
            sha256=record["details"].get("sha256"),
            text=sources.get(f"file:{number}"),
        )
        for number, record in completed_reads(task)
    ]

    return AssessmentReport(
        format="standalone-assessment/v1",
        task_id=task.id,
        title=task.title,
        prompt=task.prompt,
        document=task.document,
        answer=sources["answer"],
        review_sequence=event.sequence,
        reviewed_at=event.created_at,
        reads=receipts,
        assessment=SavedVerdict(
            **{key: saved[key] for key in SavedVerdict.model_fields if key in saved}
        ),
    )


def replay(report):
    """Rebuild the reviewer's sources, check each citation and derive the overall verdict."""
    if report.assessment.method != METHOD:
        raise ValueError("Unsupported assessment method")

    sources = {"answer": report.answer}
    if report.document:
        sources["input"] = report.document

    for receipt in report.reads:
        ref = f"read:{receipt.number}"
        if ref in sources:
            raise ValueError(f"Duplicate read receipt: {ref}")

        sources[ref] = f"read_file completed: {receipt.path}"
        if receipt.text is not None:
            if hashlib.sha256(receipt.text.encode()).hexdigest() != receipt.sha256:
                raise ValueError(f"File content differs from receipt: {ref}")
            sources[f"file:{receipt.number}"] = receipt.text

    outcome = validate_draft(report.assessment, report.prompt, sources)
    if outcome != report.assessment.verdict:
        raise ValueError("Recomputed verdict differs from the saved verdict")

    return outcome
