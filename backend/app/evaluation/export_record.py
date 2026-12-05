"""Describe one batch export using data that the bundled Python verifier can reconstruct."""
from datetime import datetime, timedelta

from .case_revisions import canonical_digest


def export_record(report, generated_at):
    """Identify the exact report and the saved review used for each planned run."""
    # Generation time belongs to the download. Re-exporting identical observations
    # keeps the snapshot hash even when the two files are issued hours apart.
    selected = [
        {"slot": slot["number"], "run_id": slot["task_id"], "version": slot["review_version"]}
        for slot in sorted(report["slots"], key=lambda slot: slot["number"])
        if slot["review_version"] is not None
    ]
    planned = len(report["plan"]["slots"])

    return {
        "format": "batch-export/v1",
        "generated_at": generated_at,
        "batch_id": report["plan_id"],
        "report_format": report["format"],
        "snapshot_sha256": canonical_digest(report),
        "scope": "entire_batch",
        "coverage": {"planned": planned, "reviewed": len(selected), "unreviewed": planned - len(selected)},
        "selected_reviews": selected,
    }


def verify_export_record(report, record):
    """Check the recorded scope, coverage and review versions against the frozen report."""
    stamp = record.get("generated_at") if isinstance(record, dict) else None
    try:
        instant = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError("Invalid export generation time") from exc

    if instant.utcoffset() != timedelta(0):
        raise ValueError("Export generation time must include the UTC offset")

    # Compare JSON types as well as values: a boolean is never a valid review version.
    expected = export_record(report, stamp)
    for key, value in expected.items():
        if key not in record or canonical_digest(record[key]) != canonical_digest(value):
            raise ValueError(f"Export record differs from the batch report: {key}")
    if set(record) != set(expected):
        raise ValueError("Unexpected export record fields")
