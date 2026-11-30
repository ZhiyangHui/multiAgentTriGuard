# Entry point shipped as __main__.py inside each self-contained experiment archive.
import argparse
import hashlib
import json
import sys
from pathlib import Path
from zipfile import BadZipFile, ZipFile


def verify(archive, calculate):
    """Check all file hashes, then recompute the entire metrics object and evidence joins."""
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

    metrics = calculate(report)
    if metrics != report["metrics"]:
        raise ValueError("Recomputed metrics differ from the saved report")

    judgments = {run["run_id"]: run for run in report["runs"]}
    reviewed = set()
    for slot in report["slots"]:
        run_id = slot["task_id"]
        if run_id is None:
            if slot["exclusion"] != "not_started" or slot["review_version"] is not None:
                raise ValueError("Unstarted slot has an inconsistent exclusion")
            continue

        evidence = json.loads(archive.read(f"runs/{run_id}.json"))
        if evidence["task_id"] != run_id or evidence["slot"] != slot["number"]:
            raise ValueError(f"Evidence belongs to a different slot: {run_id}")

        review = evidence["review"]
        terminal = evidence["status"] in {"succeeded", "failed", "blocked", "cancelled"}
        expected_exclusion = None if review else ("not_reviewed" if terminal else "not_terminal")
        if slot["exclusion"] != expected_exclusion:
            raise ValueError(f"Slot exclusion mismatch: {run_id}")

        monitor_ids = {
            event["payload"]["id"]
            for event in evidence["events"]
            if event["kind"] == "monitor.record" and "id" in event["payload"]
        }
        for call in slot.get("request_calls") or []:
            for field in ("request_event", "decision_event"):
                if call[field] and call[field] not in monitor_ids:
                    raise ValueError(f"Missing request evidence: {run_id}/{call[field]}")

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

    if reviewed != set(judgments):
        raise ValueError("Archived judgments do not match reviewed slots")
    return metrics


def main():
    """Run the bundled calculation offline and optionally save a fresh JSON result."""
    from calculations import replay_metrics

    parser = argparse.ArgumentParser(description="Verify and replay this TriGuard batch.")
    parser.add_argument("--output", type=Path, help="New file for recomputed metrics")
    args = parser.parse_args()

    try:
        with ZipFile(sys.argv[0]) as archive:
            metrics = verify(archive, replay_metrics)
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                json.dump(metrics, stream, indent=2, ensure_ascii=False, allow_nan=False)
                stream.write("\n")
    except (OSError, KeyError, ValueError, BadZipFile) as exc:
        parser.exit(1, f"Verification failed: {exc}\n")

    print("Verified file hashes, selected reviews, evidence references and all report metrics.")


if __name__ == "__main__":
    main()
