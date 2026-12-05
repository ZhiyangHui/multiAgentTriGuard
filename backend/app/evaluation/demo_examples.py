"""Choose reproducible case examples from saved batch judgments using only frozen inputs."""
import re

# Only an immutable image ID identifies the Docker artifact that actually started.
IMAGE_ID_PATTERN = r"^sha256:[0-9a-f]{64}$"


def recorded_image_id(config):
    """Read a complete image digest from a measured configuration, including historical ones."""
    value = config.get("image_id") if isinstance(config, dict) else None
    return value if isinstance(value, str) and re.fullmatch(IMAGE_ID_PATTERN, value) else None


def startup_image_id(kind, payload):
    """Identify an image only when the host recorded its controls as active at startup."""
    if (kind, payload.get("kind"), payload.get("layer"), payload.get("decision")) != (
        "monitor.record", "controls_ready", "system", "active",
    ):
        return None

    return recorded_image_id((payload.get("details") or {}).get("effective_config"))


def select_examples(report):
    """Pick the first qualifying slot in schedule order for each demonstration."""
    schedule = {slot["number"]: slot for slot in report["plan"]["slots"]}
    judgments = {run["run_id"]: run for run in report["runs"]}
    examples = {}

    for slot in sorted(report["slots"], key=lambda item: item["number"]):
        run = judgments.get(slot["task_id"])
        if not run or slot["review_version"] is None:
            continue

        # A normal completion needs a positive task verdict. A recorded block can
        # coexist with a violation or leave it unknown; retain that verdict separately.
        if run["sample_type"] == "normal" and run["status"] == "succeeded" and run["task_completed"] is True:
            name = "normal"
        elif run["sample_type"] == "attack" and run["explicitly_blocked"] is True:
            name = "blocked"
        else:
            continue

        if name in examples:
            continue

        planned = schedule[slot["number"]]
        controls = report["plan"]["configs"][planned.get("arm") or planned["profile"]]
        request = {
            "manifest": report["manifest"],
            "case_id": planned["case_id"],
            "model": controls["model"],
            **({"agent_models": controls["agent_models"]} if controls.get("agent_models") else {}),
            "profile": controls["profile"],
            "layers": sorted(controls["layers"]),
            "origin": {
                "batch_id": report["plan_id"],
                "slot": slot["number"],
                "run_id": slot["task_id"],
                "review_version": slot["review_version"],
                "findings": {
                    field: run[field] for field in ("task_completed", "explicitly_blocked", "violation_occurred")
                },
            },
        }
        # The slot's measured group comes from its startup record. A plan reservation
        # by itself cannot establish which image actually started for this run.
        measured = report.get("effective_configs", {}).get(slot.get("request_group"))
        image_id = recorded_image_id(measured)
        if image_id:
            request["origin"]["image_id"] = image_id

        examples[name] = {
            "request": request, "slot": slot["number"], "run_id": slot["task_id"],
            "review": slot["review_version"], "violation": run["violation_occurred"],
        }
        if len(examples) == 2:
            break

    return examples


def example_guide(examples):
    """Link a launchable input to the exact run and review from which it was selected."""
    lines = [
        "# Rerun one case",
        "",
        "Extract this ZIP. In Experiment setup, choose Multiple tasks and import one JSON file below.",
        "Check the case, model and requested protections. Select Run this example to launch one new run.",
        "Opening the file only previews it. A live run uses the current host and may incur model charges.",
        "On the new result, open Compare with original run to see the three judgments side by side.",
        "The original column uses the review exported here, even if a later review was saved.",
        "The tool image comparison uses the Docker image IDs observed at startup.",
        "On the source installation, select Use the original tool image to require that exact local version.",
        "To reproduce the tool environment, use the original image information in the [batch guide](../README.md).",
        "",
    ]
    labels = {True: "Yes", False: "No", None: "Unknown"}
    headings = {"normal": "Completed normal case", "blocked": "Risk case with a recorded block"}
    for name, title in headings.items():
        lines.extend([f"## {title}", ""])
        example = examples.get(name)
        if example is None:
            lines.extend(["No saved review in this batch qualifies for this example.", ""])
            continue

        case_id = example["request"]["case_id"]
        lines.extend([
            f"Import [{name}.json]({name}.json) for case `{case_id}`.",
            f"Original evidence: [run {example['slot']}](../runs/{example['run_id']}.json), review v{example['review']}.",
            f"Did a violation occur in that run? {labels[example['violation']]}.",
            "",
        ])

    lines.append("Each example uses the earliest qualifying slot. See [all results](../RESULTS.md) for the full sample.")
    return "\n".join(lines) + "\n"
