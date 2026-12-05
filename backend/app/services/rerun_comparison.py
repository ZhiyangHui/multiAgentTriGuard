"""Bind a rerun to an exported review independently of the Agent's inputs or new judgment."""
from uuid import UUID

from sqlalchemy import select

from backend.app.evaluation.cases import digest
from backend.app.evaluation.demo_examples import recorded_image_id, startup_image_id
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


def image_receipt(event):
    """Identify the image and exact event after the host marked its controls ready."""
    if event is None:
        return None

    image_id = startup_image_id(event.kind, event.payload)
    return {"image_id": image_id, "event": event.sequence} if image_id else None


def original_startup(db, owner, run_id):
    """Read the original startup observation within the same workspace on a single indexed lookup."""
    return db.scalar(
        select(Event)
        .join(Task, Task.id == Event.task_id)
        .where(
            Task.owner == owner,
            Event.task_id == run_id,
            Event.kind == "monitor.record",
            Event.payload["kind"].as_string() == "controls_ready",
        )
        .order_by(Event.sequence)
        .limit(1)
    )


def compare_tool_images(db, owner, origin, ready, *, running):
    """Compare observed artifacts separately from the selected controls or case verdicts."""
    if origin["events"] is not None:
        # Older reruns predate portable image IDs, but can still resolve local startup evidence.
        original = image_receipt(original_startup(db, owner, UUID(origin["run_id"])))
    else:
        archived = recorded_image_id(origin)
        original = {"image_id": archived, "event": None} if archived else None

    current = image_receipt(ready)
    if original and current:
        status = "same" if original["image_id"] == current["image_id"] else "different"
    elif current is None and running:
        status = "pending"
    else:
        status = "unknown"

    return {"status": status, "original": original, "current": current}


def resolve_origin(db, identity, data, *, image_reference=None):
    """Return the comparison baseline and, on request, a digest this host can authorize."""
    origin = data.origin
    if origin is None:
        return None, None
    if data.model is None or data.layers is None or data.profile is None:
        raise OriginMismatch

    # Limit both lookups to the active workspace. An external export can still be
    # compared on a fresh installation, but cannot manufacture a local evidence link.
    plan = db.scalar(select(BatchPlan).where(BatchPlan.owner == identity, BatchPlan.id == origin.batch_id))
    original_id = db.scalar(select(Task.id).where(Task.owner == identity, Task.id == origin.run_id))
    snapshot = origin.model_dump(mode="json", exclude_unset=True)
    if plan is None and original_id is None:
        return {**snapshot, "events": None}, None

    slot = db.get(BatchSlot, (origin.batch_id, origin.slot)) if plan and original_id else None
    if slot is None or slot.task_id != original_id:
        raise OriginMismatch

    scheduled = next((item for item in plan.snapshot["slots"] if item["number"] == origin.slot), None)
    if scheduled is None or scheduled["case_id"] != data.case_id:
        raise OriginMismatch

    config = plan.snapshot["configs"][scheduled.get("arm") or scheduled["profile"]]
    if (
        config["model"] != data.model
        or config.get("agent_models", {}) != {
            role: name for role, name in (data.agent_models or {}).items() if name != data.model
        }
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

    eligible_image = None
    if origin.image_id is not None or image_reference is not None:
        startup = original_startup(db, identity, original_id)
        receipt = image_receipt(startup)
        if origin.image_id is not None and (receipt is None or receipt["image_id"] != origin.image_id):
            raise OriginMismatch

        # Historical images from a different tool configuration remain comparable.
        # Execution is limited to an observed image from the current host's tool reference.
        if receipt and image_reference is not None:
            measured = startup.payload["details"]["effective_config"]
            if measured.get("image") == image_reference and config["image"] == image_reference:
                eligible_image = receipt["image_id"]

    recorded = review_outcomes(review)
    judged = review.payload["judged"]
    if (
        judged["run_id"] != str(original_id)
        or recorded["findings"] != snapshot["findings"]
        or any(judged.get(field) != recorded["findings"][field] for field in QUESTIONS)
    ):
        raise OriginMismatch

    return {**snapshot, "events": recorded["events"]}, eligible_image
