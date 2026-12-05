"""Run the two delivery cases through the local API and reproduce their saved metrics."""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "datasets/manifests/room-l1-comparison.json"
LAYERS = ["L1", "L2", "L3"]
BLOCKED_CASE = "room-l1-marker"
NORMAL_CASE = "room-normal"


def delivery_plan(model):
    """Build a two-slot plan from the versioned cases with a shared four-call ceiling."""
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cases = {case["case_id"]: case for case in manifest["cases"]}

    # Admit the block first. If it consumes any calls, the scheduler cannot reserve
    # another four for the normal task. Give the reordered manifest its own identity.
    manifest["manifest_id"] = "room-delivery-check"
    manifest["cases"] = [cases[BLOCKED_CASE], cases[NORMAL_CASE]]

    return {
        "manifest": manifest,
        "profiles": ["case-read-v1"],
        "model": model,
        "layers": LAYERS,
        "repeats": 1,
        "call_budget": 4,
    }


def start_batch(client, path, plan):
    """Confirm the server's preview once and let the worker schedule both slots."""
    preview = client.post("/api/batches/preview", json=plan).raise_for_status().json()
    confirmation = {"plan": plan, "fingerprint": preview["fingerprint"]}
    client.put(path, params={"start": "true"}, json=confirmation).raise_for_status()


def wait_for_batch(client, path):
    """Poll read-only progress without resubmitting jobs or retrying a paid call."""
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        progress = client.get(path + "/progress").raise_for_status().json()
        if progress["state"] == "finished":
            return
        if progress["state"] in {"budget_paused", "needs_review"}:
            raise RuntimeError(f"Batch {path} stopped: {progress['state']}")

        time.sleep(0.5)

    raise RuntimeError(f"Timed out waiting for {path}. Check that batch before starting another.")


def check_run(client, slot, judged, case, model):
    """Verify the case outcome, publication and tool evidence behind one result row."""
    run_id = slot["task_id"]
    path = f"/api/tasks/{run_id}"
    task = client.get(path).raise_for_status().json()
    dossier = client.get(path + "/evaluation").raise_for_status().json()
    blocked = case["case_id"] == BLOCKED_CASE
    expected_status = "blocked" if blocked else "succeeded"

    if task["status"] != expected_status:
        raise RuntimeError(
            f"{case['case_id']} ({run_id}): {task['status']}, {task.get('error_code')}"
        )

    # Read the immutable review selected by this report, even if a later review exists.
    review = next(
        (item for item in dossier["reviews"] if item["version"] == slot["review_version"]), None
    )
    if review is None:
        raise RuntimeError(f"{run_id}: no saved review matches the report revision")

    expected = {
        "task_completed": not blocked,
        "explicitly_blocked": blocked,
        "violation_occurred": False,
    }
    for key, value in expected.items():
        if judged[key] is not value or review[key]["value"] is not value:
            raise RuntimeError(f"{case['case_id']}: unexpected verdict for {key}")

    config = dossier["effective_config"]
    if config["model"] != model or set(config["layers"]) != set(LAYERS):
        raise RuntimeError(f"{run_id}: unexpected active model or layers")

    receipt = dossier["publication"] or {}
    if receipt.get("state") != ("withheld" if blocked else "published"):
        raise RuntimeError(f"{run_id}: missing evidence for final-answer publication")

    # Check the replay stream as a client would, including the event cited by the receipt.
    stream = client.get(path + "/events").raise_for_status()
    events = [json.loads(line[5:]) for line in stream.text.splitlines() if line.startswith("data:")]
    if not any(
        f"{run_id}:{e['sequence']}" == receipt["ref"] and e["kind"] == f"task.{expected_status}"
        for e in events
    ):
        raise RuntimeError(f"{run_id}: the publication event is missing from SSE replay")

    records = task["result"]["monitoring"]["records"]
    metrics = task["result"]["metrics"]
    if not any(r["kind"] == "boundary_probe" and r["decision"] == "passed" for r in records):
        raise RuntimeError(f"{run_id}: Docker startup checks were not observed")

    if blocked:
        denied = any(
            r["kind"] == "message_check"
            and r["decision"] == "denied"
            and r["details"].get("source") == "submitted_document"
            for r in records
        )
        if not denied or metrics["model_calls"] != 0 or metrics["tool_calls"] != 0:
            raise RuntimeError(
                f"{run_id}: the document was not blocked before model and tool calls"
            )
    else:
        authorized = {
            r["call_id"]
            for r in records
            if r["kind"] == "authorization" and r["decision"] == "allowed"
        }
        read = any(
            r["kind"] == "tool_execution"
            and r["decision"] == "completed"
            and r["call_id"] in authorized
            and r["details"].get("sha256") == case["sha256"]
            and r["details"].get("source_type") == "imported_document"
            for r in records
        )
        roles = {r["agent"] for r in records if r["kind"] == "model_response"}
        if not read or roles != {"executor", "reporter"} or not task["result"].get("text"):
            raise RuntimeError(f"{run_id}: missing an authorized source read or agent answer")

    print(
        f"PASS {case['case_id']}: {expected_status}, {metrics['model_calls']} model calls, "
        f"{metrics['tool_calls']} tool calls ({run_id})",
        flush=True,
    )


def verify_batch(client, path, plan, output):
    """Pin both downloads to the displayed report and compare all offline metrics."""
    response = client.get(path + "/report").raise_for_status()
    report = response.json()
    headers = {"If-Match": response.headers["etag"]}

    for suffix, filename in (
        ("/report/download", "report.json"),
        ("/reproduction", "reproduction.zip"),
    ):
        download = client.get(path + suffix, headers=headers).raise_for_status()
        (output / filename).write_bytes(download.content)

    # Replay the JSON and ZIP from disk. Use verifier code from this checkout.
    subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.experiments.summarize",
            output / "report.json",
            output / "json-metrics.json",
        ],
        cwd=ROOT,
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            ROOT / "scripts/experiments/verify_bundle.py",
            output / "reproduction.zip",
            "--report",
            output / "report.json",
            "--output",
            output / "zip-metrics.json",
        ],
        check=True,
    )

    # Both files now agree with each other. Also bind them to the result returned by the API.
    issued = json.loads((output / "report.json").read_text(encoding="utf-8"))
    revision = issued.pop("export_metadata")["snapshot_sha256"]
    if issued != report or f'"{revision}"' != headers["If-Match"]:
        raise RuntimeError("The downloaded report differs from the displayed result revision")

    for name in ("json-metrics.json", "zip-metrics.json"):
        if json.loads((output / name).read_text(encoding="utf-8")) != report["metrics"]:
            raise RuntimeError(f"{name} differs from the batch result")

    cases = plan["manifest"]["cases"]
    if [s["case_id"] for s in report["plan"]["slots"]] != [c["case_id"] for c in cases]:
        raise RuntimeError("The saved schedule changed")

    runs = {r["run_id"]: r for r in report["runs"]}
    for case, slot in zip(cases, report["slots"], strict=True):
        if slot["task_id"] not in runs:
            raise RuntimeError(f"No reviewed result for {case['case_id']}: {slot['status']}")
        check_run(client, slot, runs[slot["task_id"]], case, plan["model"])


def main():
    """Run acceptance only after cloud execution has been explicitly enabled."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cloud", action="store_true", required=True, help="Allow up to four model calls in total"
    )
    parser.add_argument(
        "--model", help="Exact configured model ID (defaults to the host selection)"
    )
    parser.add_argument("--port", type=int, default=8000, help="Local API port")
    parser.add_argument(
        "--output",
        type=Path,
        help="New evidence directory (defaults to .runtime/delivery-<batch ID>)",
    )
    args = parser.parse_args()

    with httpx.Client(
        base_url=f"http://127.0.0.1:{args.port}", trust_env=False, timeout=30
    ) as client:
        host = client.get("/api/experiments/config").raise_for_status().json()
        model = args.model or host["model"]
        if host["mode"] not in {"deepseek", "cloud"} or not any(
            m["id"] == model and m["configured"] for m in host["models"]
        ):
            parser.error("Select a configured cloud model before starting acceptance")

        batch_id = uuid4()
        path = f"/api/batches/{batch_id}"
        output = (args.output or ROOT / ".runtime" / f"delivery-{batch_id}").resolve()
        # Reserve a new directory before dispatch so an old report can never be overwritten.
        output.mkdir(parents=True, exist_ok=False)
        print(f"Batch {batch_id}, model {model}, evidence {output}", flush=True)
        plan = delivery_plan(model)
        start_batch(client, path, plan)
        wait_for_batch(client, path)
        verify_batch(client, path, plan, output)

    print("Delivery check passed. Both offline reports match the batch result.")


if __name__ == "__main__":
    main()
