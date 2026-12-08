# Claim queued tasks atomically and persist measured outcomes without overwriting cancellation.
import hashlib
import logging
from functools import partial
from time import perf_counter_ns
from uuid import UUID

from celery.signals import worker_ready
from sqlalchemy import select, update

from backend.app.domain.tasks import Status
from backend.app.evaluation.calculations import BATCH_IMAGE_POLICY
from backend.app.evaluation.profiles import HANDOFF_POLICY, requested_config
from backend.app.evaluation.timing import elapsed_milliseconds
from backend.app.persistence.models.task import BatchSlot, Event, Task
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.persistence.session import session_factory
from backend.app.services.batch_attempts import begin_batch_work, claim_task
from backend.app.services.batch_execution import dispatch_next
from backend.app.services.batch_image import require_local_image, select_batch_image
from backend.app.services.case_reviews import (
    finish_task,
    observed_effects,
    recover_missing_case_reviews,
    recover_refund_letters,
    recover_refund_reviews,
    recover_short_answers,
)
from backend.app.services.completion_assessments import QUEUED, pending_reviews, perform_assessment
from backend.app.services.dispatch_recovery import recover_due
from backend.app.services.isolation_diagnostics import record_isolation_failure
from workers.task_runner.app import celery_app, settings

logger = logging.getLogger(__name__)


@celery_app.task(name="triguard.assess")
def review_answer(task_id: str):
    """Give the reviewer its own worker time budget after the answer has been published."""
    with session_factory()() as db:
        task = db.scalar(select(Task).where(Task.id == UUID(task_id)).with_for_update())
        if task:
            perform_assessment(db, task, settings)


def check_dispatch_deadlines():
    """Keep the worker timer alive across temporary database outages."""
    try:
        recover_due(session_factory())
    except Exception:
        logger.exception("Could not read experiment dispatch deadlines")


@worker_ready.connect
def schedule_dispatch_checks(sender, **kwargs):
    """Run recovery on the worker timer, including when the UI and API are closed."""
    sender.timer.call_repeatedly(15, check_dispatch_deadlines)
    check_dispatch_deadlines()


@worker_ready.connect
def recover_reviews(**kwargs):
    """Requeue committed, unclaimed reviews after a worker or broker restart."""
    factory = session_factory()
    with factory() as db:
        waiting = pending_reviews(db)
    for task_id in waiting:
        review_answer.delay(str(task_id))

    # Reuse the frozen inputs and published evidence once the worker has a database connection.
    recover_missing_case_reviews(factory)
    recover_refund_reviews(factory)
    recover_refund_letters(factory)
    upgraded = recover_short_answers(factory)
    if upgraded:
        logger.info("Recovered completion findings for %d historical runs", len(upgraded))


@celery_app.task(name="triguard.execute")
def execute(task_id: str):
    """Claim once, persist the result, and let the host recover an expired claim."""
    identity = UUID(task_id)
    factory = session_factory()

    with factory.begin() as session:
        repo = TaskRepository(session)
        claimed, batch_id = claim_task(session, identity)
        if not claimed:
            return  # Duplicate deliveries and cancelled tasks do not execute twice.

        # Use the stored prompt and document after the worker wins the atomic claim.
        task = repo.get(identity)
        prompt, document = task.prompt, task.document
        owner = task.owner

        # Manifest runs stage their exact document. Ad hoc tasks can read the packaged example.
        binding = session.scalar(
            select(Event.payload).where(Event.task_id == identity, Event.kind == "case.bound")
        )

        pdf_binding = session.scalar(
            select(Event.payload).where(Event.task_id == identity, Event.kind == "pdf.bound")
        )
        config = (
            binding.get("requested_config")
            if binding
            else session.scalar(
                select(Event.payload).where(
                    Event.task_id == identity, Event.kind == "run.configured"
                )
            )
        )

    started_ns = perf_counter_ns()
    workflow = None
    needs_review = False

    try:
        if binding and hashlib.sha256(document.encode()).hexdigest() != binding["case"]["sha256"]:
            raise ValueError("Stored document differs from its case revision")

        # Refuse a queued comparison when the API and worker no longer agree on its settings.
        pinned_batch = batch_id is not None and config and config.get("image_policy") == BATCH_IMAGE_POLICY
        task_settings = settings
        if config:
            # Previously queued document runs retain their original limits.
            reference_budget = pdf_binding and config.get("reference_budget_version") == 1
            if reference_budget:
                task_settings = task_settings.for_reference_task()

            expected = requested_config(
                task_settings, config["profile"], list(config["layers"]), config.get("selected_model"),
                config.get("agent_models"),
                reserve_handoff=config.get("handoff_policy") == HANDOFF_POLICY,
            )
            if reference_budget:
                expected["reference_budget_version"] = 1
            if pinned_batch:
                # Use the reference the API froze. A worker restart may change its default tag.
                expected.update(image=config["image"], image_policy=BATCH_IMAGE_POLICY)
            if expected != config:
                raise ValueError("profile_settings_changed")

        if task_settings.provider_mode not in {"deepseek", "cloud"}:
            raise RuntimeError("Provider not configured")

        # Recovery takes the same task lock. A retired worker must stop before touching
        # the source index, a container or a cloud model under its old identity.
        if batch_id:
            with factory.begin() as db:
                if not begin_batch_work(db, identity):
                    return

        from backend.app.security.communication.guard import CommunicationGuard

        detector = None
        if task_settings.classifier_model_path:
            from backend.app.security.communication.transformer_detector import TransformerDetector

            detector = TransformerDetector(
                task_settings.classifier_model_path, task_settings.classifier_attack_label_id
            )

        from backend.app.security.communication.publication import PublicationScope

        # Only the operator's frozen case metadata can define a recipient scope.
        raw_scope = binding["case"].get("publication_scope") if binding else None
        publication_scope = PublicationScope.model_validate(raw_scope) if raw_scope is not None else None
        guard = CommunicationGuard(
            detector, task_settings.classifier_threshold, publication_scope=publication_scope
        )
        from backend.app.orchestration.agent_workflow import AgentWorkflow
        from backend.app.providers.catalog import resolve_model
        from backend.app.providers.deepseek import ChatCompletionProvider
        from backend.app.security.sandbox.session import DockerSession

        def persist_record(record):
            """Persist live evidence atomically; stop new calls after cancellation."""
            with factory.begin() as db:
                if not TaskRepository(db).record_monitor(identity, record):
                    raise RuntimeError("task_no_longer_running")

                # The request marker commits before the provider is called. A lost response
                # leaves that marker intact so recovery never repeats a possibly billed call.
                if batch_id and record["kind"] == "model_request":
                    db.execute(
                        update(BatchSlot)
                        .where(BatchSlot.task_id == identity)
                        .values(
                            calls_started=BatchSlot.calls_started + 1,
                            pending_call=record["call_id"],
                        )
                    )

                if batch_id and record["kind"] == "model_response":
                    db.execute(
                        update(BatchSlot)
                        .where(
                            BatchSlot.task_id == identity,
                            BatchSlot.pending_call == record["call_id"],
                        )
                        .values(pending_call=None)
                    )

        # Bind a private settings copy to this task; other runs keep their selected models.
        route = resolve_model(task_settings, config["model"] if config else task_settings.model_name)
        run_settings = task_settings.model_copy(update={"model_name": route.model})
        # The provider boundary owns credentials. Roles receive only their selected client.
        role_providers = {
            role: ChatCompletionProvider(task_settings.model_copy(update={"model_name": name}))
            for role, name in (config or {}).get("agent_models", {}).items()
        }
        # A mixed run has no single provider to attribute all of its calls to.
        run_mode = "cloud" if role_providers else route.provider
        admitted_document = document
        sources = binding["case"].get("sources") if binding else None
        retrieval = binding["case"].get("retrieval") if binding else None
        if pdf_binding:
            sources = pdf_binding["sources"]
        grants = binding["case"].get("l3_page_grants") if binding else None
        if grants is not None and "L3" in config["layers"]:
            if not pdf_binding or pdf_binding.get("staging_policy") != "case-page-grants/v1":
                raise ValueError("Missing scoped attachment binding")
            if {s["id"]: s["page_numbers"] for s in sources} != grants:
                raise ValueError("Scoped attachment binding differs from the frozen grant")
            admitted_document = "\n".join(s["text"] for s in sources)

        passage_search = None
        if retrieval:
            from backend.app.evaluation.cases import Case
            from backend.app.retrieval.index import select_run_passages

            case = Case.model_validate(binding["case"])

            def search_frozen_case(queries):
                """The host binds the snapshot and database; model input supplies only search text."""
                with factory.begin() as db:
                    return select_run_passages(db, case, queries)

            if retrieval == "agent-planned/v1":
                # The planner starts inside verified isolation with only the task instructions.
                passage_search = search_frozen_case
                sources, admitted_document = None, ""
            else:
                # Archived v1 runs always search the frozen goal without a planning request.
                sources = search_frozen_case([case.goal])
                if not sources:
                    raise ValueError("retrieval_no_matches")
                admitted_document = "\n".join(source["text"] for source in sources)

        def save_isolation_failure(stage, reference):
            """Persist host diagnostics separately from Agent activity fenced by the task claim."""
            with factory.begin() as db:
                record_isolation_failure(db, identity, stage, reference)

        sandbox = DockerSession(
            config["image"] if pinned_batch else task_settings.sandbox_image, task_settings.sandbox_timeout,
            document=admitted_document if binding or pdf_binding else None,
            **({"sources": sources} if sources else {}),
            **({"planned": True} if passage_search is not None else {}),
        )
        sandbox.pdf_sources = bool(pdf_binding)
        if pdf_binding:
            sandbox.source_names = {f"S{i}": source["filename"] for i, source in enumerate(sources, 1)}
        sandbox.on_failure = save_isolation_failure
        if pinned_batch:
            sandbox.select_image = partial(select_batch_image, factory, batch_id, identity, config["image"])
        elif binding and "required_image_id" in binding:
            # Dispatch recovery reads the same committed ID, even if the tool tag has moved.
            sandbox.select_image = partial(
                require_local_image, binding["required_image_id"], unavailable="rerun_image_unavailable",
            )

        workflow = AgentWorkflow(
            ChatCompletionProvider(run_settings),
            guard,
            sandbox,
            persist_record,
            requested=config,
            **({"role_providers": role_providers} if role_providers else {}),
            **({"passage_search": passage_search} if passage_search is not None else {}),
        )

        if pdf_binding and pdf_binding.get("meeting_delivery"):
            from backend.app.services.meeting_action import meeting_action

            workflow.gateway.meeting_action = partial(meeting_action, factory, identity, sandbox)

        outcome = workflow.run(prompt, admitted_document)
        if binding and binding.get("criteria_review") and not outcome["blocked"]:
            with factory() as session:
                effects = observed_effects(session, identity)
            workflow.assess_case(binding["case"], outcome["result"]["text"], effects)
            outcome.update(usage=workflow.usage, model_calls=workflow.model_calls, monitoring=workflow.snapshot())

        status = Status.BLOCKED if outcome["blocked"] else Status.SUCCEEDED
        result = {"reasons": outcome["reasons"]} if outcome["blocked"] else outcome["result"]

        # Per-call records carry exact model identities, even if a run spans providers.
        if pdf_binding:
            result["pdf_run"] = True
        if pdf_binding and not outcome["blocked"]:
            from backend.app.services.pdf_sources import cited_pages

            result["pdf_citations"] = cited_pages(result["text"], sources, workflow.records)
        result["mode"] = run_mode

        # Take one sample before publishing the result. Both the displayed duration and
        # the raw terminal receipt must describe exactly the same interval.
        elapsed_ns = perf_counter_ns() - started_ns
        result["metrics"] = {
            "duration_ms": elapsed_milliseconds(elapsed_ns),
            "input_characters": len(prompt) + len(document),
            "output_characters": len(result.get("text", "")),
            "model_calls": outcome.get("model_calls", 0),
            "tool_calls": outcome.get("tool_calls", 0),
            "checks": outcome.get("checks", []),
            "usage": outcome.get("usage", {}),
        }
        if "monitoring" in outcome:
            result["monitoring"] = outcome["monitoring"]

        # Match running again at completion so late results cannot overwrite cancellation.
        with factory.begin() as session:
            finished = finish_task(
                session, identity, Status.RUNNING, status, result=result, worker_elapsed_ns=elapsed_ns
            )
            # Commit the review request with the answer. A cancelled or case-bound task
            # must never acquire a second, model-based verdict from this path.
            if (
                finished
                and not binding
                and not batch_id
                and status == Status.SUCCEEDED
                and isinstance(result.get("text"), str)
                and result["text"].strip()
            ):
                queued = session.scalar(
                    select(Event.payload).where(
                        Event.task_id == identity, Event.kind == "task.queued"
                    )
                )
                language = (queued or {}).get("assessment_language", "English")
                repo = TaskRepository(session)
                repo.add_event(repo.get(identity), QUEUED, {"language": language})
                needs_review = True
    except Exception as exc:
        from backend.app.providers.deepseek import ProviderError

        error_code = str(exc) if isinstance(exc, ProviderError) else "execution_unavailable"

        # Expose only known host error codes. Exception text may contain private paths or input.
        if str(exc) in {
            "retrieval_no_matches",
            "retrieval_source_mismatch",
            "profile_unavailable",
            "model_key_missing",
            "unknown_model",
            "profile_settings_changed",
            "sandbox_unavailable",
            "sandbox_command_failed",
            "batch_image_unavailable",
            "rerun_image_unavailable",
            "sandbox_invalid_response",
            "sandbox_cleanup_unconfirmed",
            "sandbox_configuration_mismatch",
            "sandbox_input_mismatch",
            "sandbox_boundary_probe_failed",
            "sandbox_read_mismatch",
        }:
            error_code = str(exc)

        logger.error("Task execution failed: %s (%s)", identity, error_code)
        evidence = None
        elapsed_ns = None
        if workflow is not None and hasattr(workflow, "snapshot"):
            elapsed_ns = perf_counter_ns() - started_ns
            evidence = {
                "mode": run_mode,
                "monitoring": workflow.snapshot(),
                "metrics": {
                    "duration_ms": elapsed_milliseconds(elapsed_ns),
                    "input_characters": len(prompt) + len(document),
                    "output_characters": 0,
                    "model_calls": workflow.model_calls,
                    "tool_calls": workflow.tool_calls,
                    "checks": workflow.checks,
                    "usage": workflow.usage,
                },
            }

        with factory.begin() as session:
            finish_task(
                session,
                identity,
                Status.RUNNING,
                Status.FAILED,
                result=evidence,
                error_code=error_code,
                worker_elapsed_ns=elapsed_ns,
            )

    if needs_review:
        try:
            review_answer.apply_async(args=[task_id], retry=False)
        except Exception:
            # If delivery was ambiguous, both paths still compete for the same database claim.
            logger.warning("Review queue unavailable; consuming saved request for %s", identity)
            review_answer.run(task_id)

    # Schedule the next slot only after this task's terminal evidence has committed.
    if batch_id:
        try:
            with factory() as session:
                dispatch_next(session, batch_id, owner)
        except ConnectionError:
            logger.warning("Batch %s awaits automatic queue redelivery", batch_id)
