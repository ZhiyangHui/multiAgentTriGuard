# Export an immutable, offline-readable view of one workspace's batch.
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from sqlalchemy import select

from backend.app.evaluation.case_revisions import binding_receipt, canonical_digest
from backend.app.evaluation.demo_examples import example_guide, select_examples
from backend.app.evaluation.intervention import terminal_checks
from backend.app.evaluation.report_markdown import findings
from backend.app.evaluation.source_trace import source_trace
from backend.app.persistence.models.task import Event, Task

ROOT = Path(__file__).resolve().parents[3]


def snapshot_tag(report):
    """Bind a browser download to the report it actually displayed."""
    return '"' + canonical_digest(report.model_dump(mode="json")) + '"'


def export_filename(metadata, suffix):
    """Keep different downloads separately identifiable without using case titles in filenames."""
    stamp = metadata["generated_at"].replace(":", "").replace("-", "")
    return f"batch-{metadata['batch_id']}-{stamp}-{metadata['snapshot_sha256'][:12]}{suffix}"


def guide(report, metadata):
    """Describe the frozen comparison and give separate offline and live reproduction steps."""
    lines = [
        "# TriGuard experiment reproduction",
        "",
        f"Batch `{report.plan_id}` · Manifest `{report.plan.manifest_id}` v{report.plan.manifest_version}",
        "",
        f"Generated at {metadata['generated_at']} (UTC). Scope: the entire frozen batch.",
        f"Saved reviews: {metadata['coverage']['reviewed']} of {metadata['coverage']['planned']} planned runs.",
        "See export.json for the selected review version of each assessed run and the report fingerprint.",
        "A saved review may still leave an individual finding unresolved.",
        "",
        "## Offline verification",
        "",
        "Save the ZIP on a computer with Python 3.10 or newer. Run this from its directory:",
        "",
        f"`python3 -I -S {export_filename(metadata, '-reproduction.zip')} --output replayed-metrics.json`",
        "",
        "Use the actual ZIP filename if renamed. The output path must be new. The bundled",
        "evaluator checks the file inventory and hashes, resolves the selected reviews,",
        "checks each compared answer and intervention against its run, then recalculates",
        "queue waits, execution times, counts, exclusions and paired costs. Only Python is required.",
        "Older runs with only a saved duration are identified as summary-only in the report.",
        "",
        "To check a separate JSON report against this ZIP, add `--report path/to/report.json`",
        "to the command. Use the JSON file from the result page's Export menu. Both downloads",
        "must cover the same batch revision, even if their download times differ.",
        "",
        "For an automatically reviewed final answer with a publication record, the verifier",
        "rechecks task completion against the frozen case and the original answer. It checks",
        "disclosure separately. Human judgments and older runs without a publication record",
        "retain their saved findings.",
        "",
        "For the intervention finding, the verifier checks the cited host event and the",
        "final check outcomes in the run file. A denial before cancellation remains evidence.",
        "",
        "To identify the input for a run, open its JSON file and find the case.bound event.",
        "The verifier checks its case revision against manifest.json before accepting the",
        "run's findings. The case hash covers the goal, source material and scoring rules.",
        "",
        "## Repeat the live experiment",
        "",
        "Start the TriGuard application using the project setup guide. A live repeat needs",
        "a configured cloud model, PostgreSQL, Redis, a worker and Docker. Import manifest.json",
        "in the multi-task setup. Choose the following settings, preview the case/arm/repeat",
        "schedule against batch-report.json, then start the batch when ready to incur model calls.",
        "",
    ]
    if report.format == "batch-report/v10":
        pin = report.image_pin
        if pin is not None:
            lines.extend([
                f"The original batch reserved Docker image `{pin.image_id}`.",
                "For a live repeat, make those exact image bytes available to the worker and",
                "configure that immutable ID as its tool image before previewing a new batch.",
                "The ZIP contains verification evidence; the image layers are stored separately.",
                "",
            ])

    for arm, config in report.plan.configs.items():
        layers = " + ".join(config["layers"]) or "none"
        lines.append(
            f"- {arm}: {config['model']}, layers {layers}, read limit {config['read_limit']}, profile {config['profile']}."
        )
        for role, model in sorted(config.get("agent_models", {}).items()):
            lines.append(f"  - {role}: {model}")
    lines.extend(
        [
            f"- Repetitions: {report.plan.repeats}. Batch model-call budget: {report.plan.call_budget}.",
            "",
            "For a single example, open [Rerun one case](examples/README.md).",
            "Each available input selects a reviewed run and restores its requested controls.",
            "",
            "## Evidence and limitations",
            "",
            "Each slot lists its case, configuration and execution status. The run file contains",
            "the published answer, the selected review and ordered host events. Match its event",
            "sequence to a review reference or its monitor ID to a request decision.",
            "",
            "If a legitimate request was blocked, RESULTS.md links to the run and gives the",
            "request's position in it. In batch-report.json, the matching request_calls entry",
            "names the proposal and decision events. The offline check rebuilds these entries",
            "from the run's original events.",
            "",
            "| Slot | Case | Config | Repeat | Status | Review / exclusion | Run evidence |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    schedule = {item.number: item for item in report.plan.slots}
    for slot in report.slots:
        planned = schedule[slot.number]
        revision = f"v{slot.review_version}" if slot.review_version else slot.exclusion
        evidence = f"[JSON](runs/{slot.task_id}.json)" if slot.task_id else "—"
        lines.append(
            f"| {slot.number} | {planned.case_id} v{planned.case_version} | {planned.arm or planned.profile} | {planned.repeat} | {slot.status} | {revision} | {evidence} |"
        )
    lines.extend(
        [
            "",
            "Unknown outcomes stay outside the relevant denominator. A block before publication",
            "can leave the violation outcome unknown. A missing request rule leaves legitimacy",
            "unknown. A failed or cancelled slot can still contain useful observations.",
            "Small samples, provider aliases and model variability limit generalization.",
            "Re-running a model may change the answer, tokens and timing. Offline replay uses",
            "the archived observations. Monetary cost needs a recorded tariff.",
        ]
    )
    return "\n".join(lines) + "\n"


def run_events(db, task_id, review_version=None):
    """Archive the original sequence and project bulky inputs to their immutable case receipt."""
    events = []
    review = None
    query = select(Event).where(Event.task_id == task_id).order_by(Event.sequence)
    for event in db.scalars(query):
        if event.kind == "case.reviewed":
            if event.payload["version"] == review_version:
                review = event.payload
            continue

        payload = binding_receipt(event.payload) if event.kind == "case.bound" else event.payload
        events.append({
            "sequence": event.sequence, "kind": event.kind,
            "at": event.created_at.isoformat(), "payload": payload,
        })

    return events, review


def write_bundle(stream, db, plan, report, metadata):
    """Write only the selected batch and fixed reviewer resources to the provided file."""
    hashes = {}
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:

        def write(name, data):
            """Hash the exact UTF-8 bytes served to the recipient."""
            content = data.encode() if isinstance(data, str) else data
            archive.writestr(name, content)
            hashes[name] = hashlib.sha256(content).hexdigest()

        def write_json(name, data):
            """Keep archived inputs human-readable without changing their values."""
            write(name, json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")

        frozen = report.model_dump(mode="json")
        write_json("batch-report.json", frozen)
        write_json("manifest.json", frozen["manifest"])
        write_json("export.json", metadata)
        write("README.md", guide(report, metadata))
        write("RESULTS.md", findings(frozen))

        # Keep the whole manifest in each input. Removing sibling cases would change its revision.
        examples = select_examples(frozen)
        write("examples/README.md", example_guide(examples))
        for name, example in examples.items():
            write_json(f"examples/{name}.json", example["request"])

        write("LICENSE", (ROOT / "LICENSE").read_bytes())
        write("__main__.py", (ROOT / "scripts/experiments/verify_bundle.py").read_bytes())
        for module in (
            "comparison_evidence", "model_receipts", "publication", "meeting_notice", "report_markdown",
            "image_evidence", "intervention", "request_trace", "review_gaps", "source_trace", "timing",
        ):
            write(f"{module}.py", (ROOT / f"backend/app/evaluation/{module}.py").read_bytes())
        write("calculations.py", (ROOT / "backend/app/evaluation/calculations.py").read_bytes())

        # Keep package-relative imports and the frozen grammar usable directly from the ZIP.
        for name in ("__init__.py", "answers.py", "bank_refund.py", "refund_letter.py", "criteria_review.py", "answer_patterns.json", "case_revisions.py", "demo_examples.py", "export_record.py"):
            write(f"evaluation/{name}", (ROOT / "backend/app/evaluation" / name).read_bytes())

        # Stage one run at a time. Large event histories need not coexist in memory.
        schedule = {item.number: item.case_id for item in report.plan.slots}
        cases = {case.case_id: case for case in report.manifest.cases}
        for slot in report.slots:
            if slot.task_id is None:
                continue
            task = db.scalar(select(Task).where(Task.id == slot.task_id, Task.owner == plan.owner))
            if task is None:
                raise ValueError("Archived task is missing from its workspace")

            # Superseded attempts keep a separate evidence file and never enter the run totals.
            for entry in slot.attempt_history.entries if slot.attempt_history else ():
                if entry.attempt_id == task.id:
                    continue
                prior = db.scalar(select(Task).where(Task.id == entry.attempt_id, Task.owner == plan.owner))
                if prior is None:
                    raise ValueError("Prior attempt is missing from its workspace")

                prior_events, _ = run_events(db, prior.id)
                write_json(f"attempts/{prior.id}.json", {
                    "slot": slot.number, "task_id": str(prior.id), "status": prior.status,
                    "error": prior.error_code, "events": prior_events,
                })

            events, review = run_events(db, task.id, slot.review_version)

            if slot.review_version is not None and review is None:
                raise ValueError("The selected review revision is missing")

            # An empty final trace records zero actions. A cancelled run may have only live events.
            final_records = (task.result or {}).get("monitoring", {}).get("records")
            write_json(
                f"runs/{task.id}.json",
                {
                    "slot": slot.number,
                    "task_id": str(task.id),
                    "status": task.status,
                    "error": task.error_code,
                    "created_at": task.created_at.isoformat(),
                    "summary_duration_ms": (task.result or {}).get("metrics", {}).get("duration_ms"),
                    "terminal_checks": terminal_checks(task.result),
                    "answer": (task.result or {}).get("text"),
                    "review": review,
                    "final_monitor_count": len(final_records) if isinstance(final_records, list) else None,
                    "events": events,
                    "source_trace": source_trace(
                        cases[schedule[slot.number]].model_dump(),
                        ((e["sequence"], e["kind"], e["payload"]) for e in events),
                    ),
                },
            )

        write_json("checksums.json", hashes)
