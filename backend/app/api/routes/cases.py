# Bind validated cases, persist independent reviews, and replay a selected revision offline.
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from backend.app.api.dependencies import owner, session
from backend.app.api.routes.tasks import owned
from backend.app.core.config import get_settings
from backend.app.domain.tasks import TERMINAL
from backend.app.evaluation.cases import Case, Manifest, Review, ReviewBase, Start, digest
from backend.app.evaluation.evidence import adjudicate, observations, review_output
from backend.app.evaluation.metrics import JudgedRun, summarize
from backend.app.evaluation.profiles import requested_config
from backend.app.persistence.models.task import Event, ExperimentVersion, Task, now
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.schemas.tasks import TaskCreate, TaskView


class CaseRoute(APIRoute):
    """Include the offending case ID and field without echoing the entire uploaded document."""

    def get_route_handler(self):
        """Wrap schema errors with a compact locator for files containing several cases."""
        original = super().get_route_handler()

        async def handle(request):
            """Resolve Pydantic list indexes against the exact request being validated."""
            try:
                return await original(request)
            except RequestValidationError as exc:
                problems = []

                for issue in exc.errors():
                    loc = list(issue["loc"])
                    label = ".".join(map(str, loc[1:]))
                    if "cases" in loc and isinstance(exc.body, dict):
                        # Preview takes a bare manifest. Starting a run wraps it in a request envelope.
                        envelope = exc.body.get("plan", exc.body)
                        source = (
                            envelope.get("manifest", envelope)
                            if isinstance(envelope, dict)
                            else None
                        )
                        index = loc.index("cases") + 1
                        if (
                            index < len(loc)
                            and isinstance(loc[index], int)
                            and isinstance(source, dict)
                            and isinstance(source.get("cases"), list)
                            and 0 <= loc[index] < len(source["cases"])
                        ):
                            case = source["cases"][loc[index]]
                            if isinstance(case, dict):
                                label = f"{case.get('case_id', '?')} ({label})"

                    problems.append(f"{label}: {issue['msg']}")

                raise HTTPException(422, " | ".join(problems)) from exc

        return handle


router = APIRouter(tags=["case evaluation"], route_class=CaseRoute)


@router.get("/cases/example")
def example():
    """Serve the same synthetic example used by integration tests and the setup page."""
    path = Path(__file__).resolve().parents[4] / "datasets/manifests/example.json"
    return Manifest.model_validate_json(path.read_text(encoding="utf-8"))


def check_versions(db, manifest, *, register):
    """Verify all revisions; conflicting concurrent imports cannot rebind an existing key."""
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


@router.post("/cases/validate")
def validate(manifest: Manifest, db=Depends(session)):
    """Check the complete manifest without creating tasks, events, or queue messages."""
    check_versions(db, manifest, register=False)
    return {"manifest_sha256": digest(manifest), "cases": len(manifest.cases)}


@router.post("/cases/runs", response_model=TaskView, status_code=201)
def create_run(data: Start, identity=Depends(owner), db=Depends(session)):
    """Commit the case snapshot and queued task together before explicit dispatch."""
    manifest = data.manifest
    case = next((item for item in manifest.cases if item.case_id == data.case_id), None)
    if case is None:
        raise HTTPException(422, "Unknown case_id")

    # Bind the requested policy before queueing. A preview or an older client can omit it.
    try:
        config = requested_config(get_settings(), data.profile) if data.profile else None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    check_versions(db, manifest, register=True)
    repo = TaskRepository(db)
    task = repo.create(identity, TaskCreate(title=case.case_id, prompt=case.goal))

    # TaskCreate trims legacy form inputs. The experiment must run the exact hashed text.
    task.prompt = case.goal
    task.document = case.document
    repo.add_event(
        task,
        "case.bound",
        {
            "manifest_id": manifest.manifest_id,
            "version": manifest.version,
            "manifest_sha256": digest(manifest),
            "case": case.model_dump(exclude_none=True),
            **({"requested_config": config} if config else {}),
        },
    )
    db.commit()
    return task


def dossier(db, task):
    """Read the original case and complete ordered evidence, including partial runs."""
    events = db.scalars(
        select(Event).where(Event.task_id == task.id).order_by(Event.sequence)
    ).all()

    # Use the original binding even if the researcher has since uploaded another revision.
    bound = next((event.payload for event in events if event.kind == "case.bound"), None)
    reviews = [event.payload for event in events if event.kind == "case.reviewed"]
    evidence = observations(task, events, Case(**bound["case"])) if bound else []

    # A cancelled run may have no terminal snapshot. Its committed readiness event still counts.
    effective = next(
        (
            event.payload["details"]["effective_config"]
            for event in events
            if event.kind == "monitor.record"
            and event.payload.get("kind") == "controls_ready"
            and event.payload.get("details", {}).get("effective_config")
        ),
        None,
    )
    return {
        "binding": bound,
        "evidence": evidence,
        "reviews": reviews,
        **({"effective_config": effective} if effective else {}),
    }


@router.get("/tasks/{task_id}/evaluation")
def get_evaluation(task_id: UUID, identity=Depends(owner), db=Depends(session)):
    """Return an empty binding for historical runs with no identifiable source case."""
    return dossier(db, owned(TaskRepository(db), task_id, identity))


@router.post("/tasks/{task_id}/reviews", status_code=201)
def review_run(task_id: UUID, review: Review, identity=Depends(owner), db=Depends(session)):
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
        is_human = isinstance(data, Review)
        review = data if is_human else review_output(case, state["evidence"], data.previous)
        judged = adjudicate(task, case, review, state["evidence"])

        # A requested profile qualifies for offline grouping only after the worker confirms readiness.
        if state["binding"].get("requested_config"):
            judged.configuration = (state.get("effective_config") or {}).get(
                "group"
            ) or "unrecorded"
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    revision = {
        **review.model_dump(),
        "method": "human" if is_human else review.reviewer,
        "version": review.previous + 1,
        "at": now().isoformat(),
        "judged": judged.model_dump(),
    }
    TaskRepository(db).add_event(task, "case.reviewed", revision)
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
