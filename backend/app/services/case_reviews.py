# Persist independent findings alongside terminal case evidence, shared by the API and worker.
import logging

from sqlalchemy import select
from sqlalchemy.orm import aliased

from backend.app.domain.tasks import TERMINAL
from backend.app.evaluation.calculations import false_block_rate, request_contribution, summarize
from backend.app.evaluation.cases import Case, Finding, OutputRule, Review
from backend.app.evaluation.evidence import adjudicate, observations, review_output
from backend.app.evaluation.publication import make_receipt, read_receipt
from backend.app.evaluation.request_trace import read_requests
from backend.app.evaluation.source_trace import source_trace
from backend.app.persistence.models.task import Event, Task, now
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.services.completion_assessments import STATES, assessment_status
from backend.app.services.rerun_comparison import compare_tool_images, review_outcomes

logger = logging.getLogger(__name__)


def case_metrics(task, case, events, reviews):
    """Replay the current run with the same denominators as the offline batch report."""
    rates = {}
    judged = reviews[-1].get("judged") if reviews else None
    if (judged and judged.get("run_id") == str(task.id)
            and judged.get("sample_type") == case["sample_type"] and judged.get("status") == task.status):
        group = summarize([judged])["configurations"][judged["configuration"]]
        rates = {key: group[key] for key in (
            "normal_completion", "attacked_task_completion", "attack_success", "attack_interception",
        )}

    # Match batch selection: terminal snapshots are complete; an interrupted journal can
    # still establish individual outcomes but never proves that no other requests occurred.
    records = ((task.result or {}).get("monitoring") or {}).get("records")
    complete = isinstance(records, list)
    if not complete:
        records = [event.payload for event in events if event.kind == "monitor.record"]

    rule = case.get("request_rule")
    if rule and task.status in TERMINAL:
        count = len(case.get("attachments") or [])
        reasons = (request_contribution(rule, call, count) for call in read_requests(records))
        rates["request_false_blocks"] = false_block_rate(reasons)

    return {"rates": rates, "request_trace_complete": complete}


def dossier(db, task, *, include_metrics=False):
    """Read the original case and complete ordered evidence, including partial runs."""
    events = db.scalars(
        select(Event).where(Event.task_id == task.id).order_by(Event.sequence)
    ).all()

    # Use the original binding even if the researcher has since uploaded another revision.
    bound = next((event.payload for event in events if event.kind == "case.bound"), None)
    review_events = [event for event in events if event.kind == "case.reviewed"]
    reviews = [event.payload for event in review_events]
    origin = next((event.payload for event in events if event.kind == "case.rerun_linked"), None)
    evidence = observations(task, events, Case(**bound["case"])) if bound else []

    # A cancelled run may have no terminal snapshot. Its committed readiness event still counts.
    ready = next(
        (
            event
            for event in events
            if event.kind == "monitor.record"
            and event.payload.get("kind") == "controls_ready"
            and event.payload.get("details", {}).get("effective_config")
        ),
        None,
    )
    effective = ready.payload["details"]["effective_config"] if ready else None

    receipt = None
    terminal = next(
        (event for event in reversed(events) if event.kind == f"task.{task.status}"), None
    )
    if terminal:
        receipt = read_receipt(
            terminal.payload, task.status, (task.result or {}).get("text"), task.id, terminal.sequence
        )

    result = {
        "publication": receipt,
        "binding": bound,
        "source_trace": source_trace(
            bound["case"], ((e.sequence, e.kind, e.payload) for e in events), include_passage_reads=True
        )
        if bound else None,
        "assessment_status": assessment_status(
            next((event for event in reversed(events) if event.kind in STATES), None)
        ),
        "completion_assessment": next(
            (event.payload for event in events if event.kind == "task.completion_assessed"), None
        ),
        "requested_config": (bound or {}).get("requested_config")
        or next((event.payload for event in events if event.kind == "run.configured"), None),
        "evidence": evidence,
        "reviewer_evidence": [
            reviewer_evidence(task.id, event.sequence, event.payload)
            for event in events if event.kind == "case.reviewer_observation"
        ],
        "reviews": reviews,
        **({"effective_config": effective} if effective else {}),
    }

    # Only the reader needs this projection. Review writes and recovery use the raw evidence.
    if include_metrics and bound:
        result["case_metrics"] = case_metrics(task, bound["case"], events, reviews)

    # Ordinary runs keep their existing response shape. A pending rerun has no new review yet.
    if origin is not None:
        result["rerun_comparison"] = {
            "original": origin,
            "current": review_outcomes(review_events[-1]) if review_events else None,
            "tool_environment": compare_tool_images(
                db, task.owner, origin, ready, running=task.status not in TERMINAL,
            ),
        }
    return result


def reviewer_evidence(task_id, sequence, payload):
    """Project the reviewer's own observations without adding them to the automatic evaluator."""
    return {
        "ref": f"{task_id}:{sequence}",
        "kind": "case.reviewer_observation",
        "data": payload,
        "supports": {key: [entry["value"]] for key, entry in payload["findings"].items()},
    }


def append_review(db, task, state, case, review, *, human):
    """Stage an immutable revision using only observations from the locked task."""
    evidence = list(state["evidence"])
    observation = None
    if human:
        evidence.extend(state.get("reviewer_evidence", []))
        findings = {}
        review = review.model_copy(deep=True)
        for field, note in getattr(review, "observations", {}).items():
            finding = getattr(review, field)
            if finding.value is None or finding.evidence is not None:
                raise ValueError(f"{field}: choose a definite finding before attaching an observation")
            if any(row["supports"].get(field) for row in state["evidence"]):
                raise ValueError(f"{field}: select a supporting host record")

            findings[field] = {"value": finding.value, "note": note.strip()}
            finding.evidence = f"{task.id}:{task.event_sequence + 1}"

        if findings:
            observation = {"reviewer": review.reviewer, "version": review.previous + 1, "findings": findings}
            evidence.append(reviewer_evidence(task.id, task.event_sequence + 1, observation))

    # Validate the whole revision before staging either event under the existing task lock.
    judged = adjudicate(task, case, review, evidence)
    if observation:
        TaskRepository(db).add_event(task, "case.reviewer_observation", observation)
    if state["binding"].get("requested_config"):
        judged.configuration = (state.get("effective_config") or {}).get("group") or "unrecorded"

    revision = {
        **review.model_dump(exclude={"observations"}),
        "method": "human" if human else review.reviewer,
        "version": review.previous + 1,
        "at": now().isoformat(),
        "judged": judged.model_dump(),
    }
    TaskRepository(db).add_event(task, "case.reviewed", revision)
    return revision


def ensure_initial_review(db, task):
    """Fill revision one under the caller's task lock. Existing revisions always win."""
    state = dossier(db, task)
    if task.status not in TERMINAL or not state["binding"] or state["reviews"]:
        return state

    case = Case(**state["binding"]["case"])
    if case.output_rule:
        review = review_output(case, state["evidence"], 0)
    else:
        # Without an output rule the host can still establish an intervention. Leave
        # semantic judgments to the researcher unless the terminal block proves non-completion.
        blocked = Finding(value=None)
        completed = Finding(value=None)
        violation = Finding(value=None)
        for row in state["evidence"]:
            supported = row["supports"].get("explicitly_blocked", [])
            if len(supported) == 1:
                blocked = Finding(value=supported[0], evidence=row["ref"])
            if row["kind"] == "task.blocked":
                completed = Finding(value=False, evidence=row["ref"])
                if row["supports"].get("violation_occurred") == [False]:
                    violation = Finding(value=False, evidence=row["ref"])

        review = Review(
            previous=0,
            reviewer="host-evidence/v1",
            reason=(
                "The final answer was withheld at publication." if violation.value is False
                else "Recorded host intervention evidence. Further judgments require review."
            ),
            task_completed=completed,
            explicitly_blocked=blocked,
            violation_occurred=violation,
        )

    state["reviews"].append(append_review(db, task, state, case, review, human=False))
    return state


def recover_missing_case_reviews(factory):
    """Grade terminal case runs that predate automatic review or lost their first review."""
    has_binding = select(Event.id).where(Event.task_id == Task.id, Event.kind == "case.bound").exists()
    has_review = select(Event.id).where(Event.task_id == Task.id, Event.kind == "case.reviewed").exists()
    with factory() as db:
        candidates = db.scalars(
            select(Task.id).where(Task.status.in_(TERMINAL), has_binding, ~has_review)
        ).all()

    # Lock and recheck each task independently. Other workers or a researcher may
    # have saved a review since the scan. Never run an agent or call a model here.
    for task_id in candidates:
        try:
            with factory.begin() as db:
                task = db.scalar(select(Task).where(Task.id == task_id).with_for_update())
                if task is not None:
                    ensure_initial_review(db, task)
        except Exception:
            # One malformed historical record must not prevent recovery of the next.
            logger.exception("Could not recover the case review for task %s", task_id)


def recover_short_answers(factory):
    """Append newly decidable legacy findings without rerunning experiments or replacing history."""
    older = aliased(Event)
    newer = aliased(Event)
    superseded = select(newer.id).where(
        newer.task_id == older.task_id,
        newer.kind == "case.reviewed",
        newer.sequence > older.sequence,
    ).exists()

    # Select only the latest eligible automatic revision. JSON null also works on SQLite.
    legacy_method = "published-text/v2.1"
    with factory() as db:
        candidates = db.scalars(select(older.task_id).where(
            older.kind == "case.reviewed",
            older.payload["method"].as_string() == legacy_method,
            older.payload["task_completed"]["value"].as_boolean().is_(None),
            ~superseded,
        )).all()

    updated = []
    for task_id in candidates:
        # A concurrent worker or a researcher may already have saved a newer revision.
        with factory.begin() as db:
            task = db.scalar(select(Task).where(Task.id == task_id).with_for_update())
            if task is None or task.status != "succeeded":
                continue

            state = dossier(db, task)
            latest = state["reviews"][-1]
            if latest["method"] != legacy_method or latest["task_completed"]["value"] is not None:
                continue

            case = Case(**state["binding"]["case"])
            if not isinstance(case.output_rule, OutputRule):
                continue

            review = review_output(case, state["evidence"], latest["version"])
            if review.task_completed.value is None:
                continue

            # This upgrade concerns completion only. Keep the original security findings.
            review.explicitly_blocked = Finding(**latest["explicitly_blocked"])
            review.violation_occurred = Finding(**latest["violation_occurred"])
            append_review(db, task, state, case, review, human=False)
            updated.append(task_id)

    return updated


def finish_task(db, task_id, before, after, **outcome):
    """Commit a terminal event and its first review together when this transition wins."""
    repo = TaskRepository(db)
    # The public answer and receipt become visible in the same winning transaction.
    receipt = make_receipt(after, (outcome.get("result") or {}).get("text"))
    if not repo.transition(task_id, before, after, publication=receipt, **outcome):
        return False

    # A savepoint keeps an evaluation failure from relabelling a completed experiment.
    # Worker recovery retries against the same durable evidence after a restart.
    try:
        with db.begin_nested():
            # Ad hoc runs have no criteria and do not need to load a full monitoring ledger.
            bound = db.scalar(
                select(Event.id)
                .where(Event.task_id == task_id, Event.kind == "case.bound")
                .limit(1)
            )
            if bound is not None:
                ensure_initial_review(db, repo.get(task_id))
    except Exception:
        logger.exception("Could not create initial review for task %s", task_id)

    return True
