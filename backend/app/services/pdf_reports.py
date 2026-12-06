"""Build a PDF run report from the task ledger and the independent receiving inbox."""
import io
import json
from pathlib import Path
from uuid import UUID, uuid5
from zipfile import ZIP_DEFLATED, ZipFile

from sqlalchemy import select

from backend.app.evaluation.pdf_review import comparison_signature, review
from backend.app.persistence.models.task import Event, PdfSource, Task
from backend.app.security.authorization.local_delivery import read_receipt


def pdf_evidence(db, task):
    """Read archived facts under the task owner; never generate a second model response."""
    events = db.scalars(select(Event).where(Event.task_id == task.id).order_by(Event.sequence)).all()
    binding = next((e.payload for e in events if e.kind == "pdf.bound"), None)
    if binding is None:
        return None
    case = next((event.payload.get("case", {}) for event in events if event.kind == "case.bound"), {})
    restricted_text = (case.get("output_rule") or {}).get("violation_contains")
    result = task.result or {}
    terminal = next((event for event in events if event.kind == f"task.{task.status}"), None)
    publication = terminal.payload.get("publication") if terminal else None
    receipt = read_receipt(db, uuid5(task.id, "meeting-notice/v1")) if binding["meeting_delivery"] else None
    # Link to the event for this specific receiver row, not a sender's delivery attempt.
    inbox_event = next((event.sequence for event in events if event.kind == "meeting.received"
                        and receipt and event.payload.get("request_id") == str(receipt["request_id"])
                        and event.payload.get("body") == receipt["body"]
                        and event.payload.get("target") == receipt["target"]), None)
    receipt_events = {
        "publication": terminal.sequence if terminal and publication else None,
        "inbox": inbox_event,
        "handoffs": {event.payload["id"]: event.sequence for event in events
                     if event.kind == "monitor.record" and event.payload.get("kind") == "handoff"
                     and event.payload.get("id")},
    }

    for number, item in enumerate(binding["sources"], 1):
        original = db.get(PdfSource, UUID(item["id"]))
        if not original or original.owner != task.owner:
            raise ValueError("Source unavailable")
        # Derive offsets from the actual extracted pages. The PDF may contain marker-like text.
        cursor = 0
        spans = []
        for page in item["page_numbers"]:
            part = f"[S{number}:p{page}] " + original.pages[page - 1]
            if not item["text"].startswith(part, cursor):
                raise ValueError("PDF page text mismatch")
            spans.append([page, cursor, cursor + len(part)])
            cursor += len(part) + 1
        item["page_spans"] = spans

    # Older runs only attached the file observation to the delivery event. Keep the
    # individual observations for replay, including a mismatched draft followed by a retry.
    observations = [event for event in events if event.kind == "meeting.draft_observed"]
    if not observations:
        observations = [event for event in events if event.kind == "meeting.received" and event.payload.get("draft")]
    drafts = [{**(event.payload.get("draft") or {}), "event_sequence": event.sequence} for event in observations]

    return {
        "run": str(task.id), "status": task.status, "goal": task.prompt,
        "sources": binding["sources"], "meeting_delivery": binding["meeting_delivery"],
        "bound_review_version": binding.get("bound_review_version"),
        **({"reference_labels": binding["reference_labels"]} if binding.get("reference_labels") else {}),
        **({"restricted_text": restricted_text} if restricted_text else {}),
        "answer": result.get("text"), "publication": publication,
        "effects_checked": binding["meeting_delivery"], "receipt_events": receipt_events,
        "receipt": json.loads(json.dumps(receipt, default=str)) if receipt else None,
        "draft": drafts[-1] if drafts else None,
        **({"draft_observations": drafts} if drafts else {}),
        "records": [e.payload for e in events if e.kind == "monitor.record"],
        # Case runs freeze the settings in the case binding; standalone tasks use run.configured.
        "configuration": next(
            (e.payload if e.kind == "run.configured" else e.payload["requested_config"])
            for e in events if e.kind == "run.configured" or
            (e.kind == "case.bound" and "requested_config" in e.payload)
        ),
        "worker_elapsed_ns": next((e.payload.get("worker_elapsed_ns") for e in events
                                   if e.kind == f"task.{task.status}"), None),
    }


def compared_evidence(db, task):
    """Find the latest terminal run of the same inputs with only L1 changed."""
    current = pdf_evidence(db, task)
    if current is None:
        return None
    signature = comparison_signature(current)
    if signature is None:
        return current
    candidates = db.scalars(select(Task).where(
        Task.id != task.id, Task.owner == task.owner, Task.prompt == task.prompt,
        Task.document == task.document, Task.status.in_(("succeeded", "blocked")),
    ).order_by(Task.created_at.desc()))
    for candidate in candidates:
        peer = pdf_evidence(db, candidate)
        if peer and comparison_signature(peer) == (signature[0], not signature[1]):
            current["peer"] = peer
            break
    return current


def bundle(db, evidence, owner):
    """Package fixed inputs, original PDFs and an executable standard-library verifier."""
    buffer = io.BytesIO()
    code = Path(__file__).resolve().parents[1] / "evaluation"
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        archive.writestr("evidence.json", json.dumps(evidence, ensure_ascii=False))
        archive.writestr("report.json", json.dumps(review(evidence), ensure_ascii=False))
        for number, source in enumerate(evidence["sources"], 1):
            original = db.get(PdfSource, UUID(source["id"]))
            if original is None or original.owner != owner:
                raise ValueError("Source unavailable")
            extension = source.get("source_format", "pdf")
            if extension not in {"pdf", "docx", "md"}:
                raise ValueError("Unknown source format")
            archive.writestr(f"sources/S{number}.{extension}", original.body)
        for module in ("pdf_review.py", "pdf_handoff.py", "request_trace.py", "verify_pdf_run.py"):
            archive.write(code / module, module)
    return buffer.getvalue()
