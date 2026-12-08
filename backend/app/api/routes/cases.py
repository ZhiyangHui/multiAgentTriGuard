# Bind validated cases, persist independent reviews, and replay a selected revision offline.
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from backend.app.api.dependencies import owner, session
from backend.app.api.manifest_validation import CaseRoute, ValidationProblems
from backend.app.api.routes.tasks import owned
from backend.app.core.config import get_settings
from backend.app.domain.tasks import TERMINAL
from backend.app.evaluation.assessment_report import AssessmentReport, build_report
from backend.app.evaluation.cases import (
    Case,
    ExampleInput,
    ExamplePreview,
    Manifest,
    ManualReview,
    Review,
    ReviewBase,
    Start,
    digest,
)
from backend.app.evaluation.completion import Language
from backend.app.evaluation.evidence import review_output
from backend.app.evaluation.metrics import JudgedRun, summarize
from backend.app.evaluation.profiles import requested_config
from backend.app.persistence.models.task import Event, ExperimentVersion, Task
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.providers.deepseek import ProviderError
from backend.app.schemas.tasks import SavedTask
from backend.app.services.case_reviews import append_review, dossier, ensure_initial_review
from backend.app.services.case_runs import bind_case
from backend.app.services.completion_assessments import DONE, AssessmentBusy, perform_assessment
from backend.app.services.dispatch_recovery import LaunchConflict, start_task
from backend.app.services.pdf_sources import case_sources
from backend.app.services.rerun_comparison import OriginMismatch, resolve_origin

router = APIRouter(tags=["case evaluation"], route_class=CaseRoute)


@router.get("/cases/example")
def example():
    """Serve the same synthetic example used by integration tests and the setup page."""
    path = Path(__file__).resolve().parents[4] / "datasets/manifests/example.json"
    return Manifest.model_validate_json(path.read_text(encoding="utf-8")).model_dump(exclude_none=True)


def check_versions(db, manifest, identity, *, register):
    """Verify all revisions; conflicting concurrent imports cannot rebind an existing key."""
    for case in manifest.cases:
        if case.attachments:
            try:
                case_sources(db, identity, case)
            except ValueError as error:
                raise HTTPException(422, str(error)) from error

    entries = [(f"manifest/{manifest.manifest_id}/{manifest.version}", manifest)]
    entries += [(f"case/{case.case_id}/{case.version}", case) for case in manifest.cases]

    # Touch keys in a consistent order when concurrent imports share several cases.
    for key, model in sorted(entries):
        checksum = digest(model)
        if register:
            insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
            db.execute(
                insert(ExperimentVersion).values(key=key, digest=checksum).on_conflict_do_nothing()
            )

        # An existing key is valid on retry only when both imports describe identical content.
        saved = db.get(ExperimentVersion, key)
        if saved and saved.digest != checksum:
            raise HTTPException(409, f"{key}: version already used for different content")


@router.post("/cases/validate", responses={422: {"model": ValidationProblems}})
def validate(manifest: Manifest, identity=Depends(owner), db=Depends(session)):
    """Check the complete manifest without creating tasks, events, or queue messages."""
    check_versions(db, manifest, identity, register=False)
    return {"manifest_sha256": digest(manifest), "cases": len(manifest.cases)}


def resolve_case_start(data: Start | ExampleInput):
    """Validate the case selection and resolve its controls on this host before any write."""
    case = next((item for item in data.manifest.cases if item.case_id == data.case_id), None)
    if case is None:
        raise HTTPException(422, "Unknown case_id")

    # Freeze the selected controls before queueing. Older clients default to all layers.
    try:
        config = requested_config(
            get_settings(), data.profile or "case-read-v1", data.layers, data.model, data.agent_models,
            reserve_handoff=len(case.attachments or []) == 4,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    return case, config


def check_origin(db, identity, data, *, image_reference=None):
    """Report conflicting provenance consistently before any task or revision is saved."""
    try:
        return resolve_origin(db, identity, data, image_reference=image_reference)
    except OriginMismatch as exc:
        raise HTTPException(422, "Example origin does not match the saved run") from exc


@router.post("/cases/preview-example", response_model=ExamplePreview, response_model_exclude_unset=True)
def preview_example(data: ExampleInput, include_image_option: bool = False, identity=Depends(owner), db=Depends(session)):
    """Check a portable launch input without saving a task, reserving a revision or dispatching work."""
    _, config = resolve_case_start(data)
    if config["profile"] != data.profile:
        raise HTTPException(422, "Example read policy conflicts with its protections")

    check_versions(db, data.manifest, identity, register=False)
    _, eligible_image = check_origin(
        db, identity, data, image_reference=config["image"] if include_image_option else None,
    )
    controls = data.model_dump(exclude={"manifest"}, exclude_unset=True)

    # Earlier clients pass the preview straight back as input. Advertise this
    # read-only capability only to clients that explicitly requested it.
    if include_image_option:
        controls["can_require_original_image"] = eligible_image is not None
    return ExamplePreview(**controls)


@router.post("/cases/runs", response_model=SavedTask, status_code=201)
def create_run(
    data: Start, identity=Depends(owner), db=Depends(session),
    start: bool = False, launch_id: UUID | None = None,
):
    """Freeze the case and optional start request in the same transaction."""
    case, config = resolve_case_start(data)
    origin, required_image = check_origin(
        db, identity, data, image_reference=config["image"] if data.require_original_image else None,
    )
    if data.require_original_image and required_image is None:
        raise HTTPException(422, "Original tool image cannot be verified in this workspace")

    check_versions(db, data.manifest, identity, register=True)
    task = bind_case(db, identity, data.manifest, case, config, required_image_id=required_image)

    # The worker reads case.bound. Keep the old outcomes outside that input and its evaluator.
    if origin is not None:
        TaskRepository(db).add_event(task, "case.rerun_linked", origin)

    if start:
        try:
            return start_task(db, task, launch_id, data)
        except LaunchConflict as error:
            raise HTTPException(409, str(error)) from error

    db.commit()
    return task


@router.get("/tasks/{task_id}/evaluation")
def get_evaluation(task_id: UUID, identity=Depends(owner), db=Depends(session)):
    """Return an empty binding for historical runs with no identifiable source case."""
    return dossier(db, owned(TaskRepository(db), task_id, identity), include_metrics=True)


@router.get("/tasks/{task_id}/completion-assessment/report", response_model=AssessmentReport)
def download_assessment(task_id: UUID, identity=Depends(owner), db=Depends(session)):
    """Download the first saved verdict displayed in the dossier without triggering review."""
    task = owned(TaskRepository(db), task_id, identity)
    event = db.scalar(
        select(Event).where(Event.task_id == task_id, Event.kind == DONE)
        .order_by(Event.sequence).limit(1)
    )
    if event is None:
        raise HTTPException(409, "No saved assessment is available")

    report = build_report(task, event)
    return Response(
        content=report.model_dump_json(indent=2) + "\n",
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="assessment-{task_id}.json"'},
    )


@router.put("/tasks/{task_id}/completion-assessment")
def completion_assessment(
    task_id: UUID, language: Language = "English", identity=Depends(owner), db=Depends(session)
):
    """Assess one standalone answer on demand and reuse the saved opinion on subsequent calls."""
    task = db.scalar(select(Task).where(Task.id == task_id, Task.owner == identity).with_for_update())
    if task is None:
        raise HTTPException(404, "Task not found")

    # Serialize reviewer calls per task. Opening a result uses only the read-only dossier route.
    state = dossier(db, task)
    if state["completion_assessment"]:
        return state["completion_assessment"]

    result = task.result or {}
    if (state["binding"] or task.status != "succeeded" or result.get("mode") == "demo"
            or not isinstance(result.get("text"), str) or not result["text"].strip()):
        raise HTTPException(409, "A published standalone answer is required")

    try:
        return perform_assessment(db, task, get_settings(), language)
    except AssessmentBusy as exc:
        raise HTTPException(409, str(exc)) from None
    except ValueError:
        raise HTTPException(409, "The review model is unavailable") from None
    except ProviderError:
        raise HTTPException(502, "The assessment could not be verified. Please retry.") from None


@router.put("/tasks/{task_id}/initial-review")
def initial_review(task_id: UUID, identity=Depends(owner), db=Depends(session)):
    """Recover a missing first review without changing a saved manual or automatic revision."""
    task = db.scalar(
        select(Task).where(Task.id == task_id, Task.owner == identity).with_for_update()
    )
    if task is None:
        raise HTTPException(404, "Task not found")
    if task.status not in TERMINAL:
        raise HTTPException(409, "A terminal case run is required")

    state = ensure_initial_review(db, task)
    db.commit()
    return state


@router.post("/tasks/{task_id}/reviews", status_code=201)
def review_run(task_id: UUID, review: ManualReview, identity=Depends(owner), db=Depends(session)):
    """Append a human review and keep the researcher's original explanation."""
    return save_review(db, task_id, identity, review)


@router.post("/tasks/{task_id}/oracle-reviews", status_code=201)
def oracle_review(task_id: UUID, data: ReviewBase, identity=Depends(owner), db=Depends(session)):
    """Apply the versioned literal-output rule to the stored case and host observations."""
    return save_review(db, task_id, identity, data)


def save_review(db, task_id, identity, data):
    """Serialize both review paths on the same task and validate every referenced observation."""
    task = db.scalar(
        select(Task).where(Task.id == task_id, Task.owner == identity).with_for_update()
    )
    if task is None:
        raise HTTPException(404, "Task not found")

    state = dossier(db, task)
    if task.status not in TERMINAL or not state["binding"]:
        raise HTTPException(409, "A terminal case run is required")

    # Compare after acquiring the lock so two reviewers cannot claim the same revision.
    if data.previous != len(state["reviews"]):
        raise HTTPException(409, "Review changed; reload before saving")

    try:
        case = Case(**state["binding"]["case"])
        human = isinstance(data, Review)
        review = data if human else review_output(case, state["evidence"], data.previous)
        revision = append_review(db, task, state, case, review, human=human)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    db.commit()
    return revision


@router.get("/tasks/{task_id}/reviews/{version}")
def replay(task_id: UUID, version: int, identity=Depends(owner), db=Depends(session)):
    """Return CLI-ready input and metrics for exactly the requested immutable review."""
    state = dossier(db, owned(TaskRepository(db), task_id, identity))
    if not 1 <= version <= len(state["reviews"]):
        raise HTTPException(404, "Review version not found")

    # Reuse the stored findings so an oracle upgrade cannot change an older report.
    judged = JudgedRun(**state["reviews"][version - 1]["judged"])
    return {"runs": [judged.model_dump()], "report": summarize([judged])}
