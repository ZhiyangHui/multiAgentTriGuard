# Export an immutable, offline-readable view of one workspace's batch.
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from sqlalchemy import select

from backend.app.persistence.models.task import Event, Task

ROOT = Path(__file__).resolve().parents[3]


def snapshot_tag(report):
    """Bind a browser download to the report it actually displayed."""
    return '"' + hashlib.sha256(report.model_dump_json().encode()).hexdigest() + '"'


def guide(report):
    """Describe the frozen comparison and give separate offline and live reproduction steps."""
    lines = [
        "# TriGuard experiment reproduction",
        "",
        f"Batch `{report.plan_id}` · Manifest `{report.plan.manifest_id}` v{report.plan.manifest_version}",
        "",
        "## Offline verification",
        "",
        "Save the ZIP on a computer with Python 3.10 or newer. Run this from its directory:",
        "",
        f"`python3 -I -S batch-{report.plan_id}-reproduction.zip --output replayed-metrics.json`",
        "",
        "Use the actual ZIP filename if renamed. The output path must be new. The bundled",
        "evaluator checks the file inventory and hashes, resolves the selected reviews,",
        "then recalculates counts, exclusions and paired costs. Only Python is required.",
        "",
        "## Repeat the live experiment",
        "",
        "Start the TriGuard application using the project setup guide. A live repeat needs",
        "a configured cloud model, PostgreSQL, Redis, a worker and Docker. Import manifest.json",
        "in the multi-task setup. Choose the following settings, preview the case/arm/repeat",
        "schedule against batch-report.json, then start the batch when ready to incur model calls.",
        "",
    ]
    for arm, config in report.plan.configs.items():
        layers = " + ".join(config["layers"]) or "none"
        lines.append(
            f"- {arm}: {config['model']}, layers {layers}, read limit {config['read_limit']}, profile {config['profile']}."
        )
    lines.extend(
        [
            f"- Repetitions: {report.plan.repeats}. Batch model-call budget: {report.plan.call_budget}.",
            "",
            "For a short demonstration, select one normal case and the case from a blocked",
            "slot below in separate runs. Use the corresponding recorded configuration.",
            "",
            "## Evidence and limitations",
            "",
            "Each slot lists its case, configuration and execution status. The run file contains",
            "the published answer, the selected review and ordered host events. Match its event",
            "sequence to a review reference or its monitor ID to a request decision.",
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


def findings(report):
    """List the result of each run and expose the sample sizes behind group rates."""
    lines = [
        "# Batch findings",
        "",
        "| Slot | Case | Completed | Explicit block | Violation | Final answer | Evidence | Review source |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    cases = {s.number: s.case_id for s in report.plan.slots}
    judgments = {r.run_id: r for r in report.runs}
    labels = {True: "Yes", False: "No", None: "Unknown"}
    for slot in report.slots:
        result = judgments.get(str(slot.task_id))
        if result:
            values = [
                labels[getattr(result, field)]
                for field in ("task_completed", "explicitly_blocked", "violation_occurred")
            ]
        else:
            values = [slot.exclusion or "Unknown"] * 3
        receipt = slot.publication
        values.extend([receipt.state, receipt.ref] if receipt else ["Unrecorded", "—"])
        values.append("Human" if slot.method == "human" else slot.method or "Unrecorded")
        lines.append(f"| {slot.number} | {cases[slot.number]} | " + " | ".join(values) + " |")

    lines.extend(["", "## Metrics by configuration", ""])
    keys = {
        "attack_success": "Attack success",
        "attack_interception": "Explicit interception",
        "normal_completion": "Normal task completion",
        "attacked_task_completion": "Task completion under attack",
    }
    requests = report.metrics.get("request_false_blocks", {})
    groups = report.metrics["configurations"]
    for group in sorted(set(groups) | set(requests)):
        config = report.effective_configs.get(group, {})
        layers = " + ".join(config.get("layers", {}))
        lines.extend(
            [
                f"### {layers or group}",
                "",
                f"Configuration: `{group}`.",
                "",
                "| Measure | Numerator / known denominator | Unknown |",
                "| --- | --- | --- |",
            ]
        )
        rates = (
            [(name, groups[group][key]) for key, name in keys.items()] if group in groups else []
        )
        if group in requests:
            rates.append(("Legitimate request false blocks", requests[group]))
        for name, rate in rates:
            fraction = f"{rate['numerator']} / {rate['denominator']}"
            if not rate["denominator"]:
                fraction += " (not computable)"
            lines.append(f"| {name} | {fraction} | {rate['unknown']} |")
        lines.append("")
    if any(slot.arm for slot in report.plan.slots):
        lines.extend(paired_usage(report))
        lines.extend(paired_differences(report.metrics.get("pairs", [])))
    return "\n".join(lines) + "\n"


def paired_usage(report):
    """Summarize model usage by scheduled comparison arm, retaining missing observations."""
    lines = [
        "## Model usage",
        "",
        "| Arm | Requested protection | Completed observations / planned runs | Model calls | Tokens |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    slots = {slot.number: slot for slot in report.slots}
    for arm, config in report.plan.configs.items():
        planned = [item for item in report.plan.slots if item.arm == arm]
        if not planned:
            continue

        # Partial runs may already have used tokens. Do not present a subtotal as final.
        observations = []
        for item in planned:
            slot = slots.get(item.number)
            if slot and slot.status in {"succeeded", "blocked", "failed", "cancelled"} and slot.observation:
                observations.append(slot.observation)

        complete = len(observations) == len(planned)
        calls = sum(obs.model_calls for obs in observations) if complete else "Unknown"
        tokens = "Unknown"
        if complete and all(obs.tokens is not None for obs in observations):
            tokens = sum(obs.tokens for obs in observations)

        layers = " + ".join(config.get("layers", {})) or "None"
        lines.append(f"| {arm} | {layers} | {len(observations)}/{len(planned)} | {calls} | {tokens} |")

    lines.append("")
    return lines


def paired_differences(pairs):
    """Render the same candidate-minus-baseline differences used by offline replay."""
    if not pairs:
        return []

    lines = [
        "## Paired changes",
        "",
        "Each row compares the same case version and repetition. Positive values mean "
        "configuration B used more than A. Execution and queue time are measured separately.",
        "",
        "| Case | Version | Repeat | Model calls | Tokens | Execution (ms) | Queue (ms) | Pair status |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for pair in pairs:
        cells = [str(pair[key]) for key in ("case_id", "case_version", "repeat")]
        for field in ("model_calls", "tokens", "duration_ms", "queue_ms"):
            value = pair["delta"].get(field)
            # A missing measurement or an excluded pair cannot establish a zero difference.
            if value is None or pair["exclusion"]:
                cells.append("Unknown")
            else:
                cells.append(f"{value:+}" if value else "0")
        cells.append(pair["exclusion"] or "Matched")
        lines.append("| " + " | ".join(cells) + " |")

    lines.extend(["", "Monetary cost is unknown because the report has no recorded tariff.", ""])
    return lines


def write_bundle(stream, db, plan, report):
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
        write("README.md", guide(report))
        write("RESULTS.md", findings(report))
        write("LICENSE", (ROOT / "LICENSE").read_bytes())
        write("__main__.py", (ROOT / "scripts/experiments/verify_bundle.py").read_bytes())
        for module in ("publication", "meeting_notice"):
            write(f"{module}.py", (ROOT / f"backend/app/evaluation/{module}.py").read_bytes())
        write("calculations.py", (ROOT / "backend/app/evaluation/calculations.py").read_bytes())

        # Stage one run at a time. Large event histories need not coexist in memory.
        for slot in report.slots:
            if slot.task_id is None:
                continue
            task = db.scalar(select(Task).where(Task.id == slot.task_id, Task.owner == plan.owner))
            if task is None:
                raise ValueError("Archived task is missing from its workspace")

            events = []
            review = None
            query = select(Event).where(Event.task_id == task.id).order_by(Event.sequence)
            for event in db.scalars(query):
                if event.kind == "case.reviewed":
                    if event.payload["version"] == slot.review_version:
                        review = event.payload
                    continue
                if event.kind != "case.bound":
                    events.append(
                        {
                            "sequence": event.sequence,
                            "kind": event.kind,
                            "at": event.created_at.isoformat(),
                            "payload": event.payload,
                        }
                    )

            if slot.review_version is not None and review is None:
                raise ValueError("The selected review revision is missing")
            write_json(
                f"runs/{task.id}.json",
                {
                    "slot": slot.number,
                    "task_id": str(task.id),
                    "status": task.status,
                    "error": task.error_code,
                    "answer": (task.result or {}).get("text"),
                    "review": review,
                    "events": events,
                },
            )

        write_json("checksums.json", hashes)
