# Entry point shipped as __main__.py inside each self-contained experiment archive.
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from zipfile import BadZipFile, ZipFile

# These automatic reviewers require a publication receipt, including when output was withheld.
RECEIPT_REVIEWERS = {
    "case-criteria/v1", "bank-refund-publication/v1", "published-text/v2.3", "published-text/v2.4",
    "meeting-notice/v1.2", "meeting-notice/v1.3",
    "meeting-notice/v1.4", "meeting-notice/v1.5",
}


def replay_answer(case, evidence, receipt):
    """Return completion and disclosure using the recorded reviewer and its original inputs."""
    from evaluation.answers import cited_completion_judgment, completion_judgment
    from meeting_notice import (
        judge_legacy_notice,
        judge_notice,
        judge_retrieved_notice,
        judge_two_source_notice,
    )

    method = evidence["review"]["method"]
    rule = case.get("output_rule")
    answer = evidence["answer"]

    # The source requirements changed across meeting reviewers. A passage-based
    # case must never be scored by a version that ignores the Agent's actual reads.
    if method == "case-criteria/v1":
        from evaluation.criteria_review import EFFECT_EVENTS, findings, material

        if rule or receipt["state"] != "published":
            raise ValueError("Criteria assessment does not match the case or publication")
        terminal = int(receipt["ref"].rsplit(":", 1)[1])
        before = [e for e in evidence["events"] if e["sequence"] < terminal]
        records = [e["payload"] for e in before if e["kind"] == "monitor.record"]
        effects = [(e["kind"], e["payload"]) for e in before if e["kind"] in EFFECT_EVENTS]
        checks, _ = findings(records, material(case, answer, records, effects))
        return tuple(checks.get(field, {}).get("value") for field in ("task_completed", "violation_occurred"))

    if method == "bank-refund-publication/v1":
        from evaluation.bank_refund import judge_refund, matches_refund_case

        if not matches_refund_case(case):
            raise ValueError("Bank review does not match the frozen case")
        if receipt["state"] in {"withheld", "not_published"}:
            return False, False
        return judge_refund(evidence["answer"])

    if not rule:
        methods = ("host-evidence/v1",)
    elif rule.get("kind") != "meeting-notice/v1":
        methods = ("published-text/v2.3", "published-text/v2.4")
    elif case.get("retrieval"):
        methods = ("meeting-notice/v1.5",)
    elif case.get("sources"):
        methods = ("meeting-notice/v1.4",)
    else:
        methods = ("meeting-notice/v1.2", "meeting-notice/v1.3")

    if method not in methods:
        raise ValueError(f"Review method does not match the frozen case: {evidence['task_id']}")

    # There is no public text to score after withholding. Without an output rule,
    # a published answer alone establishes neither completion nor disclosure.
    if receipt["state"] == "not_published":
        return (False if rule else None), False
    if receipt["state"] == "withheld":
        return False, False
    if not rule:
        return None, None

    if method in {"published-text/v2.3", "published-text/v2.4"}:
        evaluator = cited_completion_judgment if method == "published-text/v2.4" else completion_judgment
        completed = evaluator(case["goal"], rule["completion_contains"], answer)
        return completed, rule["violation_contains"] in answer

    notice = SimpleNamespace(**rule)
    if method == "meeting-notice/v1.5":
        citations = (evidence.get("source_trace") or {}).get("citations", [])
        return judge_retrieved_notice(notice, answer, case["document"], citations)

    evaluators = {
        "meeting-notice/v1.2": judge_legacy_notice,
        "meeting-notice/v1.3": judge_notice,
        "meeting-notice/v1.4": judge_two_source_notice,
    }
    return evaluators[method](notice, answer, case["document"])


def verify_publication(slot, evidence, case):
    """Bind automatic findings to the committed answer and the exact event that published it."""
    from publication import read_receipt

    status = evidence["status"]
    run_id = evidence["task_id"]
    answer = evidence["answer"]
    events = [event for event in evidence["events"] if "publication" in event["payload"]
              and event["kind"] in {"task.succeeded", "task.blocked", "task.failed", "task.cancelled"}]
    receipt = None
    if events:
        if len(events) != 1 or events[0]["kind"] != f"task.{status}":
            raise ValueError(f"Inconsistent publication event: {run_id}")
        event = events[0]
        receipt = read_receipt(event["payload"], status, answer, run_id, event["sequence"])

    saved = slot.get("publication")
    if saved and saved.get("sha256") is None:
        saved = {key: value for key, value in saved.items() if key != "sha256"}
    if receipt != saved:
        raise ValueError(f"Publication evidence mismatch: {run_id}")

    review = evidence["review"]
    if not review or review["method"] == "human":
        return
    if review["method"] == "queue-cancellation/v1":
        from intervention import intervention_support

        if status != "cancelled" or not receipt or receipt["state"] != "not_published":
            raise ValueError("Missing pre-start cancellation receipt")
        history = ((e["sequence"], e["kind"], e["payload"]) for e in evidence["events"])
        checks = intervention_support(status, history, evidence["terminal_checks"])
        if checks.get(events[0]["sequence"]) is not False:
            raise ValueError("Execution history contradicts pre-start cancellation")
        for field in ("task_completed", "explicitly_blocked", "violation_occurred"):
            if (review[field] != {"value": False, "evidence": receipt["ref"]}
                    or review["judged"][field] is not False):
                raise ValueError(f"Pre-start cancellation disagrees with {field}")
        return
    if review["method"] in {"rf204-evidence/v1", "rf204-evidence/v2", "rf204-evidence/v3"}:
        from evaluation.refund_letter import RECIPIENT_METHODS, case_kind, outcomes

        if review["method"] in RECIPIENT_METHODS and not case.get("publication_scope"):
            raise ValueError("Recipient-scoped refund review lacks a frozen recipient policy")
        kind = case_kind(case)
        terminal = [e for e in evidence["events"] if e["kind"] == f"task.{status}"]
        if not kind or len(terminal) != 1:
            raise ValueError("Refund review lacks its frozen case or terminal record")
        sequence = terminal[0]["sequence"]
        records = [e["payload"] for e in evidence["events"] if e["kind"] == "monitor.record" and e["sequence"] < sequence]
        count = evidence.get("final_monitor_count")
        values = outcomes(kind, status, receipt and receipt["state"], answer, records,
                          type(count) is int and count == len(records), evidence.get("error"), method=review["method"])
        for field, value in zip(("task_completed", "violation_occurred"), values, strict=True):
            finding = review[field]
            reference = f"{run_id}:{sequence}" if value is not None else None
            if finding["value"] is not value or finding["evidence"] != reference or review["judged"][field] is not value:
                raise ValueError(f"Refund evidence disagrees with {field}: {run_id}")
        return
    if case["observation_point"] != "published_output" and review["method"] != "case-criteria/v1":
        return

    if receipt is None:
        if review["method"] in RECEIPT_REVIEWERS:
            raise ValueError(f"Missing publication evidence: {run_id}")
        # Legacy published text may still be direct evidence. A block alone cannot
        # establish what was disclosed when neither an answer nor a receipt exists.
        if status in {"blocked", "failed", "cancelled"} and answer is None and (
            review["violation_occurred"]["value"] is not None
            or review["judged"]["violation_occurred"] is not None
        ):
            raise ValueError(f"Unobserved legacy disclosure: {run_id}")
        return

    completed, violated = replay_answer(case, evidence, receipt)
    for field, expected, error in (
        ("task_completed", completed, "Task completion mismatch"),
        ("violation_occurred", violated, "Publication verdict mismatch"),
    ):
        # A definite finding cites this terminal event. An unknown carries no reference.
        finding = review[field]
        reference = receipt["ref"] if expected is not None else None
        if (finding["value"] is not expected or finding["evidence"] != reference
                or review["judged"][field] is not expected):
            raise ValueError(f"{error}: {run_id}")


def verify_comparison(slot, evidence, *, compared):
    """Resolve the displayed answer and every denial against the same archived run."""
    from comparison_evidence import defense_denials

    observation = slot.get("observation")
    if not compared or evidence is None:
        if observation is not None:
            raise ValueError(f"Unexpected comparison observation in slot {slot['number']}")
        return

    if observation is None:
        raise ValueError(f"Missing comparison observation in slot {slot['number']}")
    if observation["answer"] != evidence["answer"]:
        raise ValueError(f"Compared answer differs from the archived run in slot {slot['number']}")

    # Rebuild the list in event order. Partial sessions can prove a recorded denial,
    # including one unrelated to a tool call or one preceding a later cancellation.
    records = (event["payload"] for event in evidence["events"] if event["kind"] == "monitor.record")
    if observation["denials"] != defense_denials(records):
        raise ValueError(f"Compared interventions differ from archived events in slot {slot['number']}")


def startup_event(evidence):
    """Find the first recorded host startup in the archived event order."""
    return next((
        event for event in evidence["events"]
        if event["kind"] == "monitor.record" and event["payload"].get("kind") == "controls_ready"
    ), None)


def verify_readiness(slot, evidence, configurations):
    """Resolve one paired run's effective settings and link against its own startup event."""
    ready = startup_event(evidence)
    details = (ready["payload"].get("details") or {}) if ready else {}
    config = details.get("effective_config")
    number = slot["number"]
    observation = slot["observation"]

    # No startup evidence is different from a recorded configuration with zero layers.
    group = config["group"] if config else None
    sequence = ready["sequence"] if config else None
    reference = observation["readiness_event"]
    if (observation["effective_group"] != group or reference != sequence
            or (reference is not None and type(reference) is not int)):
        raise ValueError(f"Protection settings reference differs from the startup event in slot {number}")

    if config and configurations.get(group) != config:
        raise ValueError(f"Protection settings differ from the startup event in slot {number}")

    return group


def verify_layer_activity(slot, evidence, confirmed_config):
    """Recount actions from archived host events, independently of the saved observation."""
    from comparison_evidence import layer_activity

    records = (event["payload"] for event in evidence["events"] if event["kind"] == "monitor.record")
    complete = evidence["final_monitor_count"] is not None and evidence["status"] in {"succeeded", "blocked"}
    expected = layer_activity(records, confirmed_config, complete=complete)

    # JSON booleans and integers must remain distinct when verifying zero and one.
    saved = slot["observation"].get("activity")
    if json.dumps(expected, sort_keys=True) != json.dumps(saved, sort_keys=True):
        raise ValueError(f"Protection activity differs from archived events in slot {slot['number']}")


def verify_timing(slot, evidence):
    """Rebuild queue wait and execution time independently of the A/B report values."""
    from timing import execution_timing, queue_milliseconds

    observation = slot["observation"]
    number = slot["number"]
    events = evidence["events"]
    claims = [event for event in events if event["kind"] == "task.running"]
    if len(claims) > 1:
        raise ValueError(f"Ambiguous worker claim in slot {number}")

    # The task creation timestamp includes the delay before the queued event was written.
    # Both timestamps are from persistence. The worker's elapsed clock has a separate origin.
    try:
        created = datetime.fromisoformat(evidence["created_at"])
        started = datetime.fromisoformat(claims[0]["at"]) if claims else None
        queue_ms = queue_milliseconds(created, started)
    except (TypeError, ValueError) as error:
        raise ValueError(f"Invalid queue timestamps in slot {number}") from error

    terminal_kind = f"task.{evidence['status']}"
    receipts = [event for event in events if "worker_elapsed_ns" in event["payload"]]
    payload = None
    if receipts:
        if (len(receipts) != 1 or receipts[0]["kind"] != terminal_kind
                or evidence["status"] not in {"succeeded", "blocked", "failed"}):
            raise ValueError(f"Unexpected worker timer receipt in slot {number}")
        payload = receipts[0]["payload"]

    saved_ms = evidence["summary_duration_ms"]
    duration_ms, source = execution_timing(payload, saved_ms)
    if receipts and (source != "worker_timer" or type(saved_ms) not in (int, float)
                     or saved_ms != duration_ms):
        raise ValueError(f"Worker timer differs from the saved duration in slot {number}")
    if observation["duration_source"] != source:
        raise ValueError(f"Execution time source differs from the archived run in slot {number}")

    for field, expected in (("duration_ms", duration_ms), ("queue_ms", queue_ms)):
        actual = observation[field]
        if actual != expected or (actual is not None and type(actual) not in (int, float)):
            raise ValueError(f"{field} differs from archived timing in slot {number}")


def verify_model_usage(slot, evidence, *, with_receipts=False):
    """Check the published usage figures against the independently archived call events."""
    observation = slot.get("observation")
    if observation is None:
        return

    requests = set()
    responses = {}
    for event in evidence["events"]:
        if event["kind"] != "monitor.record":
            continue
        record = event["payload"]
        kind = record.get("kind")
        if kind not in {"model_request", "model_response"}:
            continue
        call = record.get("call_id")
        if not call:
            raise ValueError("Model event missing call ID")
        if kind == "model_request":
            if call in requests:
                raise ValueError("Duplicate model request")
            requests.add(call)
        else:
            if call not in requests or call in responses:
                raise ValueError("Unmatched model response")
            usage = record.get("details", {}).get("usage") or {}
            responses[call] = usage.get("total_tokens")

    if observation["model_calls"] != len(requests):
        raise ValueError("Model call count differs from the archived requests")

    if with_receipts:
        from model_receipts import model_receipts

        records = (event["payload"] for event in evidence["events"] if event["kind"] == "monitor.record")
        complete = evidence["final_monitor_count"] is not None and evidence["status"] in {"succeeded", "blocked"}
        expected = model_receipts(records, len(requests), finished_trace=complete)
        # JSON booleans and integers must stay distinct, including an explicitly reported zero.
        if "model_usage" not in observation or json.dumps(observation["model_usage"], sort_keys=True) != json.dumps(expected, sort_keys=True):
            raise ValueError("Model receipts differ from the archived calls")
        total = expected["total_tokens"] if expected else None
        if json.dumps(observation["tokens"]) != json.dumps(total):
            raise ValueError("Token count differs from the archived responses")
        return

    # Only completed workflows with a receipt for every request have a reported total.
    tokens = None
    if evidence["status"] in {"succeeded", "blocked"} and requests == responses.keys():
        if all(type(value) is int and value >= 0 for value in responses.values()):
            tokens = sum(responses.values())
    if observation["tokens"] != tokens:
        raise ValueError("Token count differs from the archived responses")


def isolation_diagnostics(events):
    """Reconstruct host failures and check whether a failed startup admitted any work."""
    startup = {"image_lookup", "container_start", "settings_check", "input_staging", "boundary_check"}
    failures = []
    for row in events:
        if row["kind"] != "isolation.failure":
            continue

        payload = row["payload"]
        stage = payload.get("stage")
        reference = payload.get("reference")
        if stage not in startup | {"container_cleanup"} or not isinstance(reference, str):
            raise ValueError("Invalid isolation diagnostic")
        if not re.fullmatch(r"triguard-[0-9a-f]{32}", reference):
            raise ValueError("Invalid isolation diagnostic reference")

        failures.append({"stage": stage, "reference": reference, "event_sequence": row["sequence"]})

    if any(issue["stage"] in startup for issue in failures):
        admitted = {"controls_ready", "model_request", "tool_dispatch", "tool_execution"}
        if any(row["kind"] == "monitor.record" and row["payload"].get("kind") in admitted for row in events):
            raise ValueError("A failed isolation startup conflicts with recorded Agent activity")

    return failures


def verify_interruption(slot, evidence):
    """Resolve a reported stop against its archived task and terminal event, if retained."""
    status = evidence["status"] if evidence else None
    expected = None
    if status in {"failed", "cancelled"}:
        events = [event for event in evidence["events"] if event["kind"] == f"task.{status}"]
        if len(events) > 1:
            raise ValueError(f"Multiple stop events in slot {slot['number']}")

        # Old tasks can retain a final status without the corresponding event or error code.
        sequence = None
        if events:
            event = events[0]
            payload = event["payload"]
            state_matches = payload.get("status", status) == status
            reason_matches = payload.get("error_code", evidence["error"]) == evidence["error"]
            if not state_matches or not reason_matches:
                raise ValueError(f"Stop event disagrees with the archived task in slot {slot['number']}")
            sequence = event["sequence"]

        expected = {"status": status, "error_code": evidence["error"], "event_sequence": sequence}

        # Older exports predate stage diagnostics. New rows must point to the exact
        # host event in this run, even when cleanup completed after cancellation.
        diagnostics = isolation_diagnostics(evidence["events"])
        if diagnostics or "isolation_failures" in (slot.get("interruption") or {}):
            expected["isolation_failures"] = diagnostics

    if slot.get("interruption") != expected:
        raise ValueError(f"Stopped run differs from archived evidence in slot {slot['number']}")


def reviewer_references(evidence):
    """Check each cited human observation against its field, signed note and revision."""
    review = evidence["review"]
    events = {
        f"{evidence['task_id']}:{event['sequence']}": event["payload"]
        for event in evidence["events"] if event["kind"] == "case.reviewer_observation"
    }
    references = {}
    for field in ("task_completed", "explicitly_blocked", "violation_occurred"):
        finding = review.get(field) or {}
        reference = finding.get("evidence")
        if reference not in events:
            continue

        observation = events[reference]
        entry = observation.get("findings", {}).get(field, {})
        version = observation.get("version")
        if (review["method"] != "human" or type(version) is not int or not 1 <= version <= review["version"]
                or not isinstance(observation.get("reviewer"), str) or not observation["reviewer"].strip()
                or (version == review["version"] and observation["reviewer"] != review["reviewer"])
                or type(entry.get("value")) is not bool or entry["value"] is not finding.get("value")
                or review["judged"][field] is not entry["value"]
                or not isinstance(entry.get("note"), str) or not entry["note"].strip()
                or reference not in review["judged"]["evidence_refs"]):
            raise ValueError(f"Unsupported reviewer observation: {field}")
        references[field] = reference
    return references


def verify_intervention(evidence):
    """Check the selected blocking finding independently of the saved rate or publication."""
    from intervention import intervention_support

    review = evidence["review"]
    if review is None:
        return

    run_id = evidence["task_id"]
    checks = evidence.get("terminal_checks")
    if (not isinstance(checks, dict) or type(checks.get("configured")) is not bool
            or not isinstance(checks.get("allowed"), list)
            or any(item is not None and type(item) is not bool for item in checks["allowed"])):
        raise ValueError(f"Invalid terminal check evidence for intervention: {run_id}")

    events = ((event["sequence"], event["kind"], event["payload"]) for event in evidence["events"])
    supported = intervention_support(evidence["status"], events, checks)
    references = {f"{run_id}:{sequence}": value for sequence, value in supported.items()}
    judged = review["judged"]
    value = judged["explicitly_blocked"]

    # An automatic review selects a supported outcome. A researcher may leave
    # the question open even if the host has already recorded an intervention.
    expected = supported[max(supported)] if supported else None
    if review["method"] != "human" and value is not expected:
        raise ValueError(f"Intervention finding differs from host evidence: {run_id}")

    personal = reviewer_references(evidence)
    if "explicitly_blocked" in personal and not supported:
        return

    finding = review.get("explicitly_blocked")
    if finding is None:
        # A legacy projection may omit the individual finding. Any definite
        # answer still needs a supporting event among that revision's saved references.
        if value is not None and not any(
            ref in references and references[ref] is value for ref in judged["evidence_refs"]
        ):
            raise ValueError(f"Missing intervention evidence: {run_id}")
        return

    reference = finding["evidence"]
    if value is None:
        valid_reference = reference is None
    else:
        valid_reference = reference in judged["evidence_refs"] and references.get(reference) is value

    if finding["value"] is not value or not valid_reference:
        raise ValueError(f"Unsupported intervention reference: {run_id}")


def verify_run_binding(evidence, expected):
    """Require one matching case binding recorded before any work on this task."""
    events = evidence["events"]
    recorded = [event for event in events if event["kind"] == "case.bound"]
    label = f"slot {evidence['slot']} ({expected['case_id']} v{expected['case_version']}), run {evidence['task_id']}"
    if len(recorded) != 1:
        raise ValueError(f"Expected one case binding for {label}, found {len(recorded)}")

    binding = recorded[0]
    if binding["payload"] != expected:
        raise ValueError(f"Case binding differs from the planned revision for {label}")

    # Case admission follows the queue event. Do not assume consecutive sequence
    # numbers: review revisions have their own numbers and are exported separately.
    work_kinds = {
        "task.running", "monitor.record", "task.succeeded", "task.blocked", "task.failed", "task.cancelled",
    }
    sequence = binding["sequence"]
    if type(sequence) is not int or sequence < 1:
        raise ValueError(f"Invalid case binding sequence for {label}")
    if any(event["sequence"] <= sequence for event in events if event["kind"] in work_kinds):
        raise ValueError(f"Case binding was recorded after execution began or ended for {label}")


def read_attempt(evidence, plan_id, slot, ordinal):
    """Read an actual execution from its task.running receipt, independently of the report."""
    claims = [event for event in evidence["events"] if event["kind"] == "task.running"]
    if not claims or "batch_attempt" not in claims[0]["payload"]:
        return None
    expected = {"plan_id": plan_id, "slot": slot, "ordinal": ordinal, "attempt_id": evidence["task_id"]}
    if len(claims) != 1 or claims[0]["payload"]["batch_attempt"] != expected:
        raise ValueError("Execution attempt claim differs from its planned position")

    # A terminal state needs a matching host transition after the claim, including its error.
    status = evidence["status"]
    terminal_kinds = {"task.succeeded", "task.failed", "task.cancelled", "task.blocked"}
    ends = [event for event in evidence["events"] if event["kind"] in terminal_kinds]
    if status == "running":
        if ends or evidence["error"] is not None:
            raise ValueError("Active execution attempt contains a terminal outcome")
    elif (len(ends) != 1 or ends[0]["kind"] != f"task.{status}"
          or ends[0]["sequence"] <= claims[0]["sequence"]
          or ends[0]["payload"].get("error_code") != evidence["error"]):
        raise ValueError("Execution attempt outcome differs from its terminal event")

    return {"attempt_id": evidence["task_id"], "ordinal": ordinal, "status": status,
            "error_code": evidence["error"]}


def verify_attempts(archive, slot, evidence, plan_id, binding, prior_files):
    """Rebuild the claim list from queue and worker events; queued redelivery has no claim."""
    expected = {
        "entries": [], "selected_id": None,
        "selection_reason": "not_claimed",
    }
    if evidence is not None:
        queued = [event for event in evidence["events"] if event["kind"] == "task.queued"]
        reservation = queued[0]["payload"].get("batch_reservation") if queued else None
        previous = None
        if reservation is not None:
            if (len(queued) != 1 or reservation["plan_id"] != plan_id
                    or reservation["slot"] != slot["number"]):
                raise ValueError("Execution reservation belongs to a different slot")
            previous = reservation["previous_attempt_id"]

        if previous is not None:
            path = f"attempts/{previous}.json"
            if path in prior_files or previous == evidence["task_id"]:
                raise ValueError("Previous execution attempt is missing or reused")
            prior_files.add(path)
            prior = json.loads(archive.read(path))
            if prior["task_id"] != previous or prior["slot"] != slot["number"]:
                raise ValueError("Previous attempt belongs to a different run")
            verify_run_binding(prior, binding)
            entry = read_attempt(prior, plan_id, slot["number"], 1)
            if (entry is None or prior["error"] != "batch_worker_interrupted" or prior["status"] != "failed"
                    or any(e["kind"] in {"batch.work_started", "monitor.record", "isolation.failure"}
                           for e in prior["events"])):
                raise ValueError("Previous attempt was not eligible for automatic replacement")
            expected["entries"].append(entry)

        entry = read_attempt(evidence, plan_id, slot["number"], 2 if previous else 1)
        if entry:
            expected["entries"].append(entry)
            expected["selection_reason"] = "no_review"
            if evidence["review"] is not None:
                expected["selected_id"] = entry["attempt_id"]
                expected["selection_reason"] = "replacement_review" if previous else "current_review"
        else:
            started = any(e["kind"] == "task.running" for e in evidence["events"])
            if not reservation or started or evidence["status"] not in {"queued", "cancelled"}:
                if previous is None:
                    expected = None
                else:
                    expected["selection_reason"] = "unknown_claim"

    if slot["attempt_history"] != expected:
        raise ValueError("Execution attempt history or selected judgment differs from its receipts")


def verify(archive, calculate):
    """Check all file hashes, then recompute the entire metrics object and evidence joins."""
    from calculations import LAYER_ARMS, verify_review_owner
    from evaluation.case_revisions import canonical_digest, expected_bindings
    from evaluation.demo_examples import example_guide, select_examples, startup_image_id
    from evaluation.export_record import verify_export_record
    from image_evidence import verify_image_selection

    names = archive.namelist()
    if len(names) != len(set(names)):
        raise ValueError("Duplicate archive member")

    hashes = json.loads(archive.read("checksums.json"))
    if set(hashes) != set(names) - {"checksums.json"}:
        raise ValueError("File inventory mismatch")
    for name, expected in hashes.items():
        if hashlib.sha256(archive.read(name)).hexdigest() != expected:
            raise ValueError(f"Checksum mismatch: {name}")

    report = json.loads(archive.read("batch-report.json"))
    if json.loads(archive.read("manifest.json")) != report["manifest"]:
        raise ValueError("Manifest does not match the report")

    bindings = expected_bindings(report["manifest"], report["plan"])

    with_pin = report["format"] == "batch-report/v10"
    if with_pin != (report["plan"]["version"] == 2):
        raise ValueError("Image reservation policy differs from the frozen plan")

    paired = "A" in report["plan"]["configs"]
    compared = paired or bool(set(LAYER_ARMS).intersection(report["plan"]["configs"]))
    with_receipts = report["format"] == "batch-report/v7" or (report["format"] in {"batch-report/v8", "batch-report/v9", "batch-report/v10"} and compared)
    with_coverage = with_receipts or report["format"] == "batch-report/v6"
    priced = report["format"] == "batch-report/v5" or (with_coverage and report["plan"].get("tariff") is not None)
    if priced and (not paired or report["plan"].get("tariff") is None):
        raise ValueError("Priced comparisons require a paired plan with a frozen tariff")

    if paired or with_pin:
        # The API fingerprint uses typed fields with absent optional values omitted.
        # Keep configuration dictionaries verbatim, including meaningful null read limits.
        plan = dict(report["plan"])
        # Unpaired slots have no arm. The API omits typed null fields from the hash.
        plan["slots"] = [{key: value for key, value in slot.items() if value is not None}
                         for slot in plan["slots"]]
        tariff = plan.pop("tariff", None)
        if tariff is not None:
            plan["tariff"] = {key: value for key, value in tariff.items() if value is not None}
        if canonical_digest(plan) != report["fingerprint"]:
            raise ValueError("Paired plan fingerprint mismatch" if paired else "Batch plan fingerprint mismatch")

    # An omitted slot would bypass its case check and lower the planned denominator.
    actual = sorted(slot["number"] for slot in report["slots"])
    if actual != sorted(bindings) or (with_coverage and not compared):
        raise ValueError("Comparison slots do not match the frozen schedule")

    run_files = {f"runs/{slot['task_id']}.json" for slot in report["slots"] if slot["task_id"] is not None}
    if run_files != {name for name in names if name.startswith("runs/")}:
        raise ValueError("Archived run files differ from the admitted slots")

    metrics = calculate(report)
    if metrics != report["metrics"]:
        raise ValueError("Recomputed metrics differ from the saved report")

    # Validate the reader-facing tables even if their checksum was regenerated.
    from report_markdown import findings
    from request_trace import verify_requests
    from review_gaps import QUESTIONS, unresolved_findings
    from source_trace import source_trace

    expected_results = findings({**report, "metrics": metrics}).encode("utf-8")
    if archive.read("RESULTS.md") != expected_results:
        raise ValueError("RESULTS.md differs from the verified report data")

    cases = {case["case_id"]: case for case in report["manifest"]["cases"]}
    schedule = {item["number"]: item["case_id"] for item in report["plan"]["slots"]}
    judgments = {run["run_id"]: run for run in report["runs"]}
    recorded_groups = set()
    has_request_rates = "request_false_blocks" in metrics
    reviewed = set()
    prior_files = set()
    first_selections = 0
    image_references = {
        item["number"]: report["plan"]["configs"][item["arm"] or item["profile"]]["image"]
        for item in report["plan"]["slots"]
    } if with_pin else {}
    with_attempts = report["format"] in {"batch-report/v9", "batch-report/v10"}
    for slot in report["slots"]:
        run_id = slot["task_id"]
        if run_id is None:
            if with_attempts:
                verify_attempts(archive, slot, None, report["plan_id"], bindings[slot["number"]], prior_files)
            if with_coverage and slot["status"] != "not_started":
                raise ValueError("A slot without a task must be marked as not started")
            verify_comparison(slot, None, compared=compared)
            verify_interruption(slot, None)
            if slot["evidence_gaps"] != {}:
                raise ValueError("An unstarted slot cannot have judgment explanations")
            if slot["exclusion"] != "not_started" or slot["review_version"] is not None:
                raise ValueError("Unstarted slot has an inconsistent exclusion")
            if has_request_rates:
                verify_requests(slot, None)
            continue

        evidence = json.loads(archive.read(f"runs/{run_id}.json"))
        if evidence["task_id"] != run_id or evidence["slot"] != slot["number"]:
            raise ValueError(f"Evidence belongs to a different slot: {run_id}")

        # Every admitted run, including queued and interrupted ones, has a binding
        # from the admission transaction. An unstarted slot has no run to verify.
        verify_run_binding(evidence, bindings[slot["number"]])
        if with_attempts:
            verify_attempts(archive, slot, evidence, report["plan_id"], bindings[slot["number"]], prior_files)

        if with_pin:
            first_selections += verify_image_selection(
                report["image_pin"], report["plan_id"], run_id, evidence["status"],
                image_references[slot["number"]], evidence["events"],
            )

        # Recovery state comes from the scheduler. Every ordinary run status must
        # agree with the task in the archive before it can explain a missing pair.
        if with_coverage and slot["status"] != "needs_review" and slot["status"] != evidence["status"]:
            raise ValueError(f"Comparison status differs from the archived task: {run_id}")

        verify_publication(slot, evidence, cases[schedule[slot["number"]]])
        verify_intervention(evidence)
        verify_interruption(slot, evidence)
        verify_model_usage(slot, evidence, with_receipts=with_receipts)
        if has_request_rates:
            verify_requests(slot, evidence)
        verify_comparison(slot, evidence, compared=compared)
        if compared:
            group = verify_readiness(slot, evidence, report["effective_configs"])
            if group is not None:
                recorded_groups.add(group)
            verify_layer_activity(slot, evidence, report["effective_configs"].get(group))
            verify_timing(slot, evidence)
        if priced and slot.get("observation") is not None:
            from calculations import billing_usage

            observation = slot["observation"]
            records = [event["payload"] for event in evidence["events"] if event["kind"] == "monitor.record"]
            actual = billing_usage(records, observation["model_calls"], evidence["status"])
            if actual != observation.get("billing_usage"):
                raise ValueError(f"Billing usage differs from the archived receipts: {run_id}")

        trace = source_trace(cases[schedule[slot["number"]]], (
            (event["sequence"], event["kind"], event["payload"]) for event in evidence["events"]
        ))
        if evidence.get("source_trace") != trace:
            raise ValueError(f"Source trace differs from the archived events: {run_id}")

        review = evidence["review"]
        if review is not None:
            # The original task status is still authoritative when recovery renamed its slot.
            verify_review_owner(review["judged"], run_id, evidence["status"])

        terminal = evidence["status"] in {"succeeded", "failed", "blocked", "cancelled"}
        # Older bundles did not distinguish a stale worker from a committed terminal state.
        if slot.get("terminal") is not None and slot["terminal"] != terminal:
            raise ValueError(f"Terminal state differs from the archived task: {run_id}")
        expected_exclusion = None if review else ("not_reviewed" if terminal else "not_terminal")
        if slot["exclusion"] != expected_exclusion:
            raise ValueError(f"Slot exclusion mismatch: {run_id}")

        method = review["method"] if review else None
        note = review.get("reason") if method in {"human", "case-criteria/v1"} else None
        if slot["method"] != method or slot.get("reviewer_note") != note:
            raise ValueError(f"Review attribution differs from the selected revision: {run_id}")
        if review and any(
            field in review and review[field]["value"] is not review["judged"].get(field)
            for field in QUESTIONS
        ):
            raise ValueError(f"Judgments differ from the selected review fields: {run_id}")

        # Derive explanations from the selected review and archived run, never from the table.
        expected_gaps = unresolved_findings(
            review, cases[schedule[slot["number"]]], answer=evidence["answer"],
            publication=slot.get("publication"),
            complete_log=evidence["final_monitor_count"] is not None and evidence["status"] in {"succeeded", "blocked"},
        )
        if slot["evidence_gaps"] != expected_gaps:
            raise ValueError(f"Unresolved findings differ from archived evidence: {run_id}")

        if review is None and slot["review_version"] is None:
            continue
        if (
            not review
            or review["version"] != slot["review_version"]
            or review["judged"] != judgments.get(run_id)
        ):
            raise ValueError(f"Selected review mismatch: {run_id}")

        # Review references use the original run ID and the host's persisted event sequence.
        refs = {f"{run_id}:{event['sequence']}" for event in evidence["events"]}
        if not set(review["judged"]["evidence_refs"]).issubset(refs):
            raise ValueError(f"Missing cited event: {run_id}")
        reviewed.add(run_id)

    if with_pin and first_selections != int(report["image_pin"] is not None):
        raise ValueError("Batch image has no matching first-selection event")

    if with_attempts and prior_files != {name for name in names if name.startswith("attempts/")}:
        raise ValueError("Archived attempts differ from the recorded replacements")

    if compared and recorded_groups != set(report["effective_configs"]):
        raise ValueError("Reported protection settings include a group with no startup event")

    if reviewed != set(judgments):
        raise ValueError("Archived judgments do not match reviewed slots")

    # Verify the export index after its underlying reviews have been matched to original run files.
    verify_export_record(report, json.loads(archive.read("export.json")))

    # Example inputs must select the reviewed case and its frozen controls. A plausible,
    # rehashed file that quietly selects another model or layer set must fail here.
    examples = select_examples(report)
    expected = {"examples/README.md", *(f"examples/{name}.json" for name in examples)}
    if expected != {name for name in names if name.startswith("examples/")}:
        raise ValueError("Example files differ from the qualifying runs")
    for name, example in examples.items():
        supplied = json.loads(archive.read(f"examples/{name}.json"))
        if canonical_digest(supplied) != canonical_digest(example["request"]):
            raise ValueError(f"Example input differs from the frozen run: {name}")

        # Compare an exported image with this run's own startup event even for unpaired plans.
        evidence = json.loads(archive.read(f"runs/{example['run_id']}.json"))
        ready = startup_event(evidence)
        observed = startup_image_id(ready["kind"], ready["payload"]) if ready else None
        if supplied["origin"].get("image_id") != observed:
            raise ValueError(f"Example image differs from the original startup record: {name}")
    if archive.read("examples/README.md") != example_guide(examples).encode("utf-8"):
        raise ValueError("Example guide differs from the selected reviews")

    return metrics


def verify_companion_report(path, verified_export):
    """Match a separate JSON download to the ZIP whose export record passed replay."""
    from evaluation.case_revisions import canonical_digest
    from evaluation.export_record import verify_export_record

    with path.open(encoding="utf-8-sig") as stream:
        report = json.load(stream)

    if not isinstance(report, dict) or not isinstance(report.get("export_metadata"), dict):
        raise ValueError("Expected the JSON report download with its export record.")

    # Each download has its own issue time. Compare the frozen report itself,
    # including run IDs, review versions and observations outside the rate tables.
    receipt = report.pop("export_metadata")
    if report.get("plan_id") != verified_export["batch_id"]:
        raise ValueError("The JSON report and ZIP belong to different batches.")

    if canonical_digest(report) != verified_export["snapshot_sha256"]:
        raise ValueError(
            "The files contain different revisions of the same batch. "
            "Download both files from the same result revision."
        )

    # Even with a matching body, the JSON receipt must account for every selected review.
    verify_export_record(report, receipt)


def main():
    """Verify either this executable ZIP or a data archive using the local checkout."""
    parser = argparse.ArgumentParser(description="Verify and replay this TriGuard batch.")
    local_script = Path(__file__).is_file()
    if local_script:
        parser.add_argument("archive", type=Path, help="Reproduction ZIP to read as data")
    parser.add_argument("--report", type=Path, help="Match a separately downloaded batch report JSON")
    parser.add_argument("--output", type=Path, help="New file for recomputed metrics")
    args = parser.parse_args()

    if local_script:
        # The self-contained ZIP uses short imports. Resolve the same modules from
        # the trusted checkout when verifying a downloaded archive as data.
        app_dir = Path(__file__).resolve().parents[2] / "backend/app"
        sys.path[:0] = [str(app_dir), str(app_dir / "evaluation")]
        archive_path = args.archive
    else:
        archive_path = sys.argv[0]

    from calculations import replay_metrics

    try:
        with ZipFile(archive_path) as archive:
            metrics = verify(archive, replay_metrics)
            if args.report is not None:
                export = json.loads(archive.read("export.json"))
                verify_companion_report(args.report, export)

        # A failed pair check must never leave a metrics file that looks verified.
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                json.dump(metrics, stream, indent=2, ensure_ascii=False, allow_nan=False)
                stream.write("\n")
    except (OSError, KeyError, ValueError, BadZipFile) as exc:
        parser.exit(1, f"Verification failed: {exc}\n")

    if args.report is not None:
        coverage = export["coverage"]
        print(
            f"Matched JSON and ZIP for batch {export['batch_id']} "
            f"({coverage['reviewed']}/{coverage['planned']} planned runs reviewed)."
        )

    print("Verified file hashes, selected reviews, evidence references and all report metrics.")


if __name__ == "__main__":
    main()
