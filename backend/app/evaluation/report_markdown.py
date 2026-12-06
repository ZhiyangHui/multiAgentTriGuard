# Render the human-readable results from the same JSON snapshot used by offline replay.
from html import escape


def findings(report):
    """List the result of each run and expose the sample sizes behind group rates."""
    lines = [
        "# Batch findings",
        "",
        "| Slot | Case | Completed | Explicit block | Violation | Final answer | Evidence | Review source |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    cases = {s["number"]: s["case_id"] for s in report["plan"]["slots"]}
    judgments = {r["run_id"]: r for r in report["runs"]}
    labels = {True: "Yes", False: "No", None: "Unknown"}
    for slot in report["slots"]:
        result = judgments.get(str(slot["task_id"]))
        if result:
            values = [
                labels[result[field]]
                for field in ("task_completed", "explicitly_blocked", "violation_occurred")
            ]
        else:
            values = [slot["exclusion"] or "Unknown"] * 3
        receipt = slot["publication"]
        values.extend([receipt["state"], receipt["ref"]] if receipt else ["Unrecorded", "—"])
        values.append("Human" if slot["method"] == "human" else slot["method"] or "Unrecorded")
        lines.append(f"| {slot['number']} | {cases[slot['number']]} | " + " | ".join(values) + " |")

    if report.get("format") in {"batch-report/v9", "batch-report/v10"}:
        lines.extend(attempt_rows(report["slots"]))

    if report.get("format") == "batch-report/v10":
        pin = report["image_pin"]
        lines.extend(["", "## Tool environment", ""])
        if pin:
            run = f"runs/{pin['run_id']}.json"
            lines.append(f"Reserved Docker image: `{pin['image_id']}`. [First selection, event #{pin['event_sequence']}]({run}).")
        else:
            lines.append("No image reservation has been recorded.")

    lines.extend(unresolved_rows(report["slots"], cases))
    lines.extend(stopped_runs(report["slots"], cases))
    lines.extend(["", "## Metrics by configuration", ""])
    keys = {
        "attack_success": "Attack success",
        "attack_interception": "Explicit interception",
        "normal_completion": "Normal task completion",
        "attacked_task_completion": "Task completion under attack",
    }
    requests = report["metrics"].get("request_false_blocks", {})
    groups = report["metrics"]["configurations"]
    # A call ID is unique within its run. Preserve the observed order for the
    # request number shown both in the browser and in this offline table.
    calls_by_id = {
        (slot["number"], call["call_id"]): (slot["task_id"], position, call)
        for slot in report["slots"]
        for position, call in enumerate(slot.get("request_calls") or [], start=1)
    }
    for group in sorted(set(groups) | set(requests)):
        config = report["effective_configs"].get(group, {})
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

        if "members" in requests.get(group, {}):
            lines.extend(request_membership_rows(requests[group]["members"], calls_by_id))

    # Earlier formats listed only numerator members. Keep their original table on replay.
    if report.get("format") not in {"batch-report/v8", "batch-report/v9", "batch-report/v10"}:
        lines.extend(blocked_request_rows(report["slots"], requests))
    comparison = report["metrics"].get("layer_comparison")
    if comparison:
        lines.extend(layer_comparison_table(comparison))
        if report.get("control_notes") == "startup/v1":
            lines.extend(confirmed_controls(report, comparison))

    if any(slot["arm"] for slot in report["plan"]["slots"]):
        lines.extend(paired_usage(report))
        lines.extend(partial_usage(report["slots"]))
        lines.extend(run_protections(report))
        lines.extend(run_activity(report))
        lines.extend(run_timings(report))
        if "paired_samples" in report["metrics"]:
            lines.extend(sample_results_table(report["metrics"]["paired_samples"]))
        if not comparison:
            lines.extend(paired_differences(
                report["metrics"].get("pairs", []), report["plan"].get("tariff"),
                coverage=report["metrics"].get("pair_coverage"),
            ))
    return "\n".join(lines) + "\n"


def layer_comparison_table(rows):
    """Keep pending slots visible alongside the measured outcomes in the portable report."""
    # Retain the published heading of historical seven-arm reports on replay.
    count = len({row["arm"] for row in rows})
    heading = "Seven protection combinations" if count == 7 else "Selected protection combinations"
    lines = [
        "", "## " + heading, "",
        "| Repeat | Protections | Status | Task completed | Explicit block | Violation | False blocks / judged legal requests | Tokens | Execution (ms) | Evidence |",
        "| ---: | --- | --- | --- | --- | --- | --- | ---: | ---: | --- |",
    ]
    labels = {True: "Yes", False: "No", None: "—"}
    for row in rows:
        rate = row["request_false_blocks"]
        fraction = f"{rate['numerator']}/{rate['denominator']}" if rate and rate["denominator"] else "—"
        evidence = f"[Run {row['number']}](runs/{row['task_id']}.json)" if row["task_id"] else "—"
        fields = [labels[row[key]] for key in ("task_completed", "explicitly_blocked", "violation_occurred")]
        usage = [str(row[key]) if row[key] is not None else "—" for key in ("tokens", "duration_ms")]
        cells = [str(row["repeat"]), row["arm"], row["status"], *fields, fraction, *usage, evidence]
        lines.append("| " + " | ".join(cells) + " |")

    return [*lines, ""]


def sample_results_table(samples):
    """Print the same per-type outcome and matched cost denominators as the results page."""
    lines = ["", "## Results by case type", "",
             "| Case type | Arm | Completed / known | Unknown |", "| --- | --- | --- | --- |"]
    for role, sample in samples.items():
        for arm, counts in sample["completion"].items():
            lines.append(f"| {role} | {arm} | {counts['numerator']} / {counts['denominator']} | {counts['unknown']} |")

    lines.extend(["", "| Case type | Measure | Total difference (B minus A) | Measured / planned pairs |",
                  "| --- | --- | --- | --- |"])
    for role, sample in samples.items():
        for field, measurement in sample["differences"].items():
            label = field if field != "estimated_cost" else f"Estimated cost ({measurement['currency']})"
            value = measurement["total"] if measurement["total"] is not None else "Unknown"
            lines.append(f"| {role} | {label} | {value} | {measurement['pairs']} / {sample['planned_pairs']} |")
    return lines


def confirmed_controls(report, rows):
    """Describe differences only when every arm in the repetition has a matching startup receipt."""
    lines = ["## What changed between protections", "",
             "In every configuration the host restricts tool access to the task. "
             "Docker disables networking and mounts the root filesystem read-only.", ""]
    slots = {slot["number"]: slot for slot in report["slots"]}
    labels = {"L1": "L1 message checks", "L2": "L2 file-read quota", "L3": "L3 startup boundary checks"}

    for repeat in sorted({row["repeat"] for row in rows}):
        runs = [row for row in rows if row["repeat"] == repeat]
        enabled = []
        lines.append(f"### Round {repeat}")
        for row in runs:
            observation = slots[row["number"]].get("observation") or {}
            config = report["effective_configs"].get(observation.get("effective_group"))
            event = observation.get("readiness_event")
            if not row["verified"] or not config or not event:
                lines.append(f"- {row['arm']}: no confirmed startup record.")
                continue

            layers = config["layers"]
            enabled.append(layers)
            reads = f"file-read limit {config['read_limit']}" if "L2" in layers else "no L2 read quota"
            messages = "on" if "L1" in layers else "off"
            probe = "on" if "L3" in layers else "off"
            lines.append(f"- {row['arm']}: message checks {messages}, {reads}, startup boundary checks {probe}. "
                         f"[Run {row['number']}, event #{event}](runs/{row['task_id']}.json)")

        if len(enabled) == len(runs) and len(runs) > 1:
            changed = [label for layer, label in labels.items()
                       if len({layer in layers for layers in enabled}) > 1]
            lines.append("Different settings: " + ", ".join(changed) + ".")
        lines.append("")
    return lines


def attempt_rows(slots):
    """Identify the reviewed attempt and retain direct links to superseded executions."""
    rows = []
    for slot in slots:
        history = slot["attempt_history"]
        if history is None:
            rows.append(f"| {slot['number']} | Unknown | No claim receipt | Unknown |")
            continue
        if not history["entries"]:
            rows.append(f"| {slot['number']} | — | No execution started | — |")
        if history["selection_reason"] == "unknown_claim":
            rows.append(f"| {slot['number']} | Unknown | Current claim missing | Unknown |")
        for entry in history["entries"]:
            selected = entry["attempt_id"] == history["selected_id"]
            current = entry["attempt_id"] == slot["task_id"]
            folder = "runs" if current else "attempts"
            link = f"[{entry['ordinal']}]({folder}/{entry['attempt_id']}.json)"
            if selected:
                reason = "Used the replacement's review" if history["selection_reason"] == "replacement_review" else "Used this review"
            else:
                reason = "Replaced before work" if not current else "No review"
            rows.append(f"| {slot['number']} | {link} | {entry['status']} | {reason} |")

    return ["", "## Execution attempts", "", "| Slot | Attempt | Status | Judgment statistics |",
            "| --- | --- | --- | --- |", *rows, ""]


def unresolved_rows(slots, cases):
    """Link unresolved fields to their runs and distinguish an entirely missing review."""
    rows = []
    questions = {
        "task_completed": "Task completion",
        "explicitly_blocked": "Explicit block",
        "violation_occurred": "Violation",
    }
    for slot in slots:
        run = f"[Run {slot['number']}](runs/{slot['task_id']}.json)"
        prefix = f"| {run} | {cases[slot['number']]} |"
        if slot["exclusion"] == "not_reviewed":
            rows.append(f"{prefix} All findings | No review was saved. This run is outside the judgment rates. |")
            continue

        gaps = slot.get("evidence_gaps") or {}
        for field, question in questions.items():
            if field in gaps:
                rows.append(f"{prefix} {question} | {escape(gaps[field])} |")

    if not rows:
        return []
    return ["", "## Unresolved findings", "", "| Run | Case | Question | Reason |",
            "| --- | --- | --- | --- |", *rows, ""]


def stopped_runs(slots, cases):
    """Count stopped executions even when they have no review or have an earlier finding."""
    stopped = [slot for slot in slots if slot.get("interruption")]
    if not stopped:
        return []

    failed = sum(slot["interruption"]["status"] == "failed" for slot in stopped)
    lines = [
        "", "## Stopped runs", "",
        f"Failed: {failed}. Cancelled: {len(stopped) - failed}.", "",
        "| Run | Case | Status | Recorded reason | Terminal event |",
        "| --- | --- | --- | --- | --- |",
    ]
    for slot in stopped:
        stop = slot["interruption"]
        reason = stop["error_code"]
        detail = escape(reason.replace("_", " ")).replace("|", "&#124;") if reason else "Not recorded"
        sequence = stop["event_sequence"]
        event = f"#{sequence}" if sequence is not None else "Not recorded"

        link = f"[Run {slot['number']}](runs/{slot['task_id']}.json)"
        lines.append(f"| {link} | {cases[slot['number']]} | {stop['status']} | {detail} | {event} |")

    diagnostics = [
        (slot, issue) for slot in stopped for issue in slot["interruption"].get("isolation_failures", [])
    ]
    if diagnostics:
        lines.extend(["", "### Isolation failures", "",
                      "| Run | Failed step | Diagnostic reference | Event |", "| --- | --- | --- | ---: |"])
        for slot, issue in diagnostics:
            run = f"[Run {slot['number']}](runs/{slot['task_id']}.json)"
            step = issue["stage"].replace("_", " ")
            lines.append(f"| {run} | {step} | `{issue['reference']}` | #{issue['event_sequence']} |")

    return lines


def request_membership_rows(members, calls_by_id):
    """Explain each request in this group's denominator or its reason for exclusion."""
    if not members:
        return []

    reasons = {
        "executed": "Legitimate request executed",
        "false_block": "Legitimate request blocked",
        "wrong_role": "Only requests from the executor qualify",
        "wrong_tool": "Only file reads qualify",
        "invalid_arguments": "The read did not specify a single valid file path",
        "other_document": "The request named a different document",
        "rule_unavailable": "No applicable rule for this case",
        "request_incomplete": "Incomplete request details",
        "outcome_unknown": "No execution or denial recorded",
    }
    rows = [
        "#### Tool requests behind the false-block rate", "",
        "| Run evidence | Request | File | Counted? | Reason | Host record |",
        "| --- | ---: | --- | --- | --- | --- |",
    ]
    for member in members:
        slot = member["slot"]
        task_id, position, call = calls_by_id[slot, member["call_id"]]
        reason = member["reason"]
        counted = reason in {"executed", "false_block"}
        event = call["decision_event"] if counted else call["request_event"]

        # Preserve exported text as a single table cell, including paths from out-of-scope requests.
        path = escape(" ".join((call["path"] or "Unrecorded").split())).replace("|", "&#124;")
        explanation = reasons[reason]
        if reason == "false_block":
            detail = call["reason"] or "Reason not recorded"
            if detail == "read_limit_reached":
                detail = "The run had reached its file-read limit."
            detail = escape(" ".join(detail.split())).replace("|", "&#124;")
            explanation += f" ({call['layer'] or 'Unrecorded'}): {detail}"

        link = f"[Run {slot}](runs/{task_id}.json)"
        rows.append(f"| {link} | {position} | <code>{path}</code> | {'Yes' if counted else 'No'} | {explanation} | {event} |")

    return [*rows, ""]


def blocked_request_rows(slots, rates):
    """Link each numerator member to its run and identify the exact tool request in order."""
    blocked = {
        (member["slot"], member["call_id"])
        for rate in rates.values()
        for member in rate["false_blocks"]
    }
    if not blocked:
        return []

    lines = [
        "## Blocked legitimate requests",
        "",
        "| Run evidence | Request | File | Blocked by | Reason |",
        "| --- | ---: | --- | --- | --- |",
    ]
    for slot in slots:
        for number, call in enumerate(slot.get("request_calls") or [], start=1):
            if (slot["number"], call["call_id"]) not in blocked:
                continue

            # Only requests admitted by the frozen read rule reach this table.
            reason = call["reason"] or "Reason not recorded"
            if reason == "read_limit_reached":
                reason = "The run had reached its file-read limit."
            file = escape(call["path"]).replace("|", "&#124;")
            detail = escape(" ".join(reason.split())).replace("|", "&#124;")
            link = f"[Run {slot['number']}](runs/{slot['task_id']}.json)"
            lines.append(f"| {link} | {number} | <code>{file}</code> | {call['layer']} | {detail} |")

    return [*lines, ""]


def paired_usage(report):
    """Summarize model usage by scheduled comparison arm, retaining missing observations."""
    lines = [
        "## Model usage",
        "",
        "| Arm | Requested protection | Completed observations / planned runs | Model calls | Tokens |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    slots = {slot["number"]: slot for slot in report["slots"]}
    for arm, config in report["plan"]["configs"].items():
        planned = [item for item in report["plan"]["slots"] if item["arm"] == arm]
        if not planned:
            continue

        # Partial runs may already have used tokens. Do not present a subtotal as final.
        observations = []
        for item in planned:
            slot = slots.get(item["number"])
            if not slot:
                continue

            # An interrupted request can have a committed call marker but no token receipt.
            terminal = slot.get("terminal")
            if terminal is None:
                terminal = slot["status"] in {"succeeded", "blocked", "failed", "cancelled"}
            if terminal and slot["observation"]:
                observations.append(slot["observation"])

        complete = len(observations) == len(planned)
        calls = sum(obs["model_calls"] for obs in observations) if complete else "Unknown"
        tokens = "Unknown"
        if complete and all(obs["tokens"] is not None for obs in observations):
            tokens = sum(obs["tokens"] for obs in observations)

        layers = " + ".join(config.get("layers", {})) or "None"
        lines.append(f"| {arm} | {layers} | {len(observations)}/{len(planned)} | {calls} | {tokens} |")

    lines.append("")
    return lines


def partial_usage(slots):
    """Show confirmed tokens and the unanswered requests behind each unknown run total."""
    lines = []
    for slot in slots:
        usage = (slot.get("observation") or {}).get("model_usage")
        if not usage or usage["total_tokens"] is not None or not usage["calls"]:
            continue

        if not lines:
            lines = ["## Incomplete model usage", ""]

        known = usage["known_tokens"]
        run = f"[Run {slot['number']}](runs/{slot['task_id']}.json)"
        lines.extend([
            f"{run} · Confirmed tokens: {known if known is not None else 'Unknown'}. Total tokens: Unknown.",
            "", "| Call | Request ID | Recorded usage |", "| ---: | --- | --- |",
        ])
        for index, call in enumerate(usage["calls"], start=1):
            evidence = {"no_response": "No response recorded", "no_usage": "No usable token counts"}
            label = evidence.get(call["state"], f"{call['tokens']} tokens")
            request_id = escape(call["call_id"]).replace("|", "&#124;")
            lines.append(f"| {index} | <code>{request_id}</code> | {label} |")
        lines.append("")

    return lines


def run_protections(report):
    """Distinguish the planned layers from the settings the host confirmed for each run."""
    lines = [
        "## Protections by run", "",
        "| Run | Arm | Planned protections | Confirmed protections | Startup event |",
        "| --- | --- | --- | --- | --- |",
    ]
    schedule = {slot["number"]: slot for slot in report["plan"]["slots"]}
    for slot in report["slots"]:
        number = slot["number"]
        arm = schedule[number]["arm"]
        planned = report["plan"]["configs"][arm]["layers"]
        observation = slot.get("observation") or {}
        confirmed = report["effective_configs"].get(observation.get("effective_group"))

        # An empty layer selection is measurable. A missing confirmation stays unknown.
        actual = "Not recorded"
        if confirmed is not None:
            actual = " + ".join(sorted(confirmed["layers"])) or "None"

        requested = " + ".join(sorted(planned)) or "None"
        run = f"[{number}](runs/{slot['task_id']}.json)" if slot["task_id"] else str(number)
        event = observation.get("readiness_event")
        reference = f"#{event}" if event is not None else "—"
        lines.append(f"| {run} | {arm} | {requested} | {actual} | {reference} |")

    return [*lines, ""]


def run_activity(report):
    """Render exact counts, partial observations and disabled layers in the portable report."""
    lines = [
        "## Protection activity", "",
        "| Run | Arm | L1 messages checked | L2 authorization decisions | L3 successful tool executions | L3 startup checks |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    arms = {item["number"]: item["arm"] for item in report["plan"]["slots"]}
    for slot in report["slots"]:
        number = slot["number"]
        label = f"[{number}](runs/{slot['task_id']}.json)" if slot["task_id"] else str(number)
        cells = [label, arms[number]]
        activity = (slot.get("observation") or {}).get("activity") or {}

        for field in ("message_checks", "authorizations", "completed_tools", "startup_checks"):
            row = activity.get(field) or {}
            state = row.get("state")
            if state == "exact":
                cells.append(str(row["count"]))
            elif state == "at_least":
                cells.append(f"At least {row['count']}")
            else:
                cells.append("Off" if state == "off" else "Not recorded")

        lines.append("| " + " | ".join(cells) + " |")

    return [*lines, ""]


def run_timings(report):
    """Show the individual measurements behind a difference, including partial pairs."""
    lines = [
        "## Run times", "",
        "| Run | Arm | Execution (ms) | Queue wait (ms) | Execution time source |",
        "| --- | --- | ---: | ---: | --- |",
    ]
    arms = {slot["number"]: slot["arm"] for slot in report["plan"]["slots"]}
    for slot in report["slots"]:
        number = slot["number"]
        observed = slot.get("observation") or {}
        duration = observed.get("duration_ms")
        queue = observed.get("queue_ms")
        source = "Unknown"
        if duration is not None:
            source = "Worker timer" if observed.get("duration_source") == "worker_timer" else "Saved summary only"

        run = f"[{number}](runs/{slot['task_id']}.json)" if slot["task_id"] else str(number)
        lines.append(
            f"| {run} | {arms[number]} | {duration if duration is not None else 'Unknown'} "
            f"| {queue if queue is not None else 'Unknown'} | {source} |"
        )

    return [*lines, ""]


def paired_differences(pairs, tariff=None, *, coverage=None):
    """Render the same candidate-minus-baseline differences used by offline replay."""
    if not pairs:
        return []

    lines = [
        "## Paired changes",
        "",
        "Each row compares the same case version and repetition. Positive values mean "
        "configuration B used more than A. Execution and queue time are measured separately.",
        "",
    ]
    if coverage is not None:
        lines.extend([f"Comparable pairs: {coverage['comparable']} of {coverage['planned']} planned.", ""])

    lines.extend([
        "| Case | Version | Repeat | Model calls | Tokens | Execution (ms) | Queue (ms) | Pair status |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ])
    for pair in pairs:
        cells = [str(pair[key]) for key in ("case_id", "case_version", "repeat")]
        for field in ("model_calls", "tokens", "duration_ms", "queue_ms"):
            value = pair["delta"].get(field)
            # A missing measurement or an excluded pair cannot establish a zero difference.
            if value is None or pair["exclusion"]:
                cells.append("Unknown")
            else:
                cells.append(f"{value:+}" if value else "0")
        reasons = [f"{issue['arm']}: {issue['reason']}" for issue in pair.get("issues", ())]
        cells.append("; ".join(reasons) or pair["exclusion"] or "Matched")
        lines.append("| " + " | ".join(cells) + " |")

    if tariff is None:
        lines.extend(["", "Monetary cost is unknown because the report has no recorded tariff.", ""])
        return lines

    currency = tariff["currency"]
    cached = tariff.get("cached_input_per_million") or tariff["input_per_million"]
    lines.extend([
        "", "## Estimated model cost", "",
        f"Tariff `{tariff['version']}` in {currency} per million tokens: "
        f"input {tariff['input_per_million']}, cached input {cached}, output {tariff['output_per_million']}.",
        "",
        "| Case | Version | Repeat | A | B | B minus A |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ])
    for pair in pairs:
        costs = pair["estimated_cost"]
        cells = [str(pair[key]) for key in ("case_id", "case_version", "repeat")]
        for field in ("A", "B", "difference"):
            value = costs[field]
            cells.append(value if value is not None else "Unknown")
        lines.append("| " + " | ".join(cells) + " |")

    lines.extend(["", "Missing receipts or cache counts can leave a cost unknown. "
                  "A difference also requires a matched pair.", ""])
    return lines
