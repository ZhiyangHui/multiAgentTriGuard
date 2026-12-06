"""Claim standalone reviews durably before making a potentially billed provider call."""

from datetime import timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import aliased

from backend.app.evaluation.completion import assess_completion
from backend.app.persistence.models.task import Event, Task, now
from backend.app.persistence.repositories.tasks import TaskRepository

QUEUED = "assessment.queued"
STARTED = "assessment.started"
FAILED = "assessment.failed"
DONE = "task.completion_assessed"
STATES = (QUEUED, STARTED, FAILED, DONE)


class AssessmentBusy(ValueError):
    """Another delivery or an earlier provider request already owns the assessment."""


def assessment_status(event):
    """Describe the last durable event, including a worker lost during a provider call."""
    if event is None:
        return None
    if event.kind == STARTED:
        started = event.created_at.replace(tzinfo=timezone.utc)
        # The provider timeout and worker hard time limit are both below this interval.
        if now() - started > timedelta(minutes=5):
            return "interrupted"
        return "running"

    return {QUEUED: "queued", FAILED: "failed", DONE: "complete"}[event.kind]


def pending_reviews(db):
    """Find committed queue entries that have never started, for worker restart recovery."""
    later = aliased(Event)
    already_claimed = (
        select(later.id)
        .where(
            later.task_id == Event.task_id, later.sequence > Event.sequence, later.kind.in_(STATES)
        )
        .exists()
    )
    return db.scalars(select(Event.task_id).where(Event.kind == QUEUED, ~already_claimed)).all()


def perform_assessment(db, task, settings, language=None):
    """Consume a queue entry or explicitly retry a failed assessment under the caller's row lock."""
    latest = db.scalar(
        select(Event)
        .where(Event.task_id == task.id, Event.kind.in_(STATES))
        .order_by(Event.sequence.desc())
        .limit(1)
    )
    state = assessment_status(latest)
    if state == "complete":
        return latest.payload

    automatic = language is None
    if automatic and state != "queued":
        return None
    if not automatic and state in {"running", "queued"}:
        raise AssessmentBusy("An assessment is already in progress")

    # Take an immutable input snapshot and release the database connection before the network call.
    snapshot = SimpleNamespace(prompt=task.prompt, document=task.document, result=task.result)
    if (task.result or {}).get("pdf_run"):
        binding = db.scalar(select(Event.payload).where(Event.task_id == task.id, Event.kind == "pdf.bound"))
        # Match a read receipt to the file staged at its path, even when the read order differs.
        snapshot.bound_files = {
            f"documents/imported/S{index}.txt": source["text"]
            for index, source in enumerate((binding or {}).get("sources", []), 1)
        }

    task_id = task.id
    language = latest.payload["language"] if automatic else language
    repo = TaskRepository(db)
    repo.add_event(task, STARTED, {"language": language})
    attempt = task.event_sequence
    db.commit()

    try:
        if settings.provider_mode not in {"deepseek", "cloud"}:
            raise ValueError("The review model is unavailable")
        assessment = assess_completion(snapshot, settings, language)
    except Exception:
        finish_attempt(db, task_id, attempt, FAILED, {})
        raise

    finish_attempt(db, task_id, attempt, DONE, assessment)
    return assessment


def finish_attempt(db, task_id, attempt, kind, payload):
    """A late response cannot overwrite an explicitly started replacement attempt."""
    task = db.scalar(
        select(Task)
        .where(Task.id == task_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    latest = db.scalar(
        select(Event.sequence)
        .where(Event.task_id == task_id, Event.kind.in_(STATES))
        .order_by(Event.sequence.desc())
        .limit(1)
    )
    if latest == attempt:
        TaskRepository(db).add_event(task, kind, payload)

    db.commit()
