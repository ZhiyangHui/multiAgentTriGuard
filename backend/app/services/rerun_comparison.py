"""Bind a rerun to an exported review independently of the Agent's inputs or new judgment."""
from sqlalchemy import select

from backend.app.evaluation.cases import digest
from backend.app.evaluation.review_gaps import QUESTIONS
from backend.app.persistence.models.task import BatchPlan, BatchSlot, Event, Task


class OriginMismatch(ValueError):
    """A local record contradicts the source claimed by the example file."""


def review_outcomes(event):
    """Return saved values with links to their observations or the review that recorded uncertainty."""
    fields = event.payload
    prefix = f"{event.task_id}:"
    events = {}
    findings = {}
    for field in QUESTIONS:
        # Early reviews kept the outcome in judged without a per-question observation.
        finding = fields.get(field) or {}
        findings[field] = finding.get("value", fields["judged"].get(field))
        reference = finding.get("evidence") or ""
        sequence = reference.removeprefix(prefix)
        # Unknown findings can lack an observation. Their exact review remains inspectable.
        events[field] = int(sequence) if reference.startswith(prefix) and sequence.isdecimal() else event.sequence

    return {"findings": findings, "events": events}


def resolve_origin(db, identity, data):
    """Validate local provenance at preview and again at launch. Imported-only values stay labeled."""
    origin = data.origin
    if origin is None:
        return None
    if data.model is None or data.layers is None or data.profile is None:
        raise OriginMismatch

    # Limit both lookups to the active workspace. An external export can still be
    # compared on a fresh installation, but cannot manufacture a local evidence link.
    plan = db.scalar(select(BatchPlan).where(BatchPlan.owner == identity, BatchPlan.id == origin.batch_id))
    original_id = db.scalar(select(Task.id).where(Task.owner == identity, Task.id == origin.run_id))
    snapshot = origin.model_dump(mode="json")
    if plan is None and original_id is None:
        return {**snapshot, "events": None}

    slot = db.get(BatchSlot, (origin.batch_id, origin.slot)) if plan and original_id else None
    if slot is None or slot.task_id != original_id:
        raise OriginMismatch

    scheduled = next((item for item in plan.snapshot["slots"] if item["number"] == origin.slot), None)
    if scheduled is None or scheduled["case_id"] != data.case_id:
        raise OriginMismatch

    config = plan.snapshot["configs"][scheduled.get("arm") or scheduled["profile"]]
    if (
        config["model"] != data.model
        or config["profile"] != data.profile
        or sorted(config["layers"]) != sorted(data.layers)
    ):
        raise OriginMismatch

    binding = db.scalar(select(Event.payload).where(Event.task_id == original_id, Event.kind == "case.bound"))
    review = db.scalar(select(Event).where(
        Event.task_id == original_id, Event.kind == "case.reviewed",
        Event.payload["version"].as_integer() == origin.review_version,
    ))
    if not binding or binding["manifest_sha256"] != digest(data.manifest) or review is None:
        raise OriginMismatch

    original_case = binding["case"]
    if (original_case["case_id"], original_case["version"]) != (data.case_id, scheduled["case_version"]):
        raise OriginMismatch

    recorded = review_outcomes(review)
    judged = review.payload["judged"]
    if (
        judged["run_id"] != str(original_id)
        or recorded["findings"] != snapshot["findings"]
        or any(judged.get(field) != recorded["findings"][field] for field in QUESTIONS)
    ):
        raise OriginMismatch

    return {**snapshot, "events": recorded["events"]}
