# Bind an imported case to a task for single and batch execution.
from backend.app.evaluation.bank_refund import matches_refund_case
from backend.app.evaluation.cases import digest
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.schemas.tasks import TaskCreate
from backend.app.services.pdf_sources import case_sources, reference_binding


def bind_case(db, identity, manifest, case, config, *, reservation=None, required_image_id=None, criteria_review=None):
    """Create a queued task and its immutable case evidence in the caller's transaction."""
    scoped = case.l3_page_grants is not None and "L3" in config["layers"]
    sources = case_sources(db, identity, case, scoped=scoped)
    if criteria_review is None:
        criteria_review = case.output_rule is None and not matches_refund_case(case.model_dump())

    repo = TaskRepository(db)
    task = repo.create(identity, TaskCreate(title=case.case_id, prompt=case.goal), batch_reservation=reservation)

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
            **({"criteria_review": True} if criteria_review else {}),
            **({"requested_config": config} if config else {}),
            # This optional digest comes from the original host startup event, never a file field.
            **({"required_image_id": required_image_id} if required_image_id is not None else {}),
        },
    )
    if sources:
        material = reference_binding(sources, meeting_delivery=False)
        if scoped:
            material["staging_policy"] = "case-page-grants/v1"
        repo.add_event(task, "pdf.bound", material)

    return task
