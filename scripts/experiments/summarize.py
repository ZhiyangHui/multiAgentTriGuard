# Read adjudicated JSON records and write a reproducible metrics report.
# This command is offline: it does not execute tasks or contact model services.
import argparse
import json
from pathlib import Path

from pydantic import TypeAdapter

from backend.app.evaluation.batch_report import BatchReport, replay_metrics
from backend.app.evaluation.case_revisions import canonical_digest
from backend.app.evaluation.export_record import verify_export_record
from backend.app.evaluation.metrics import JudgedRun, summarize


# Keep file handling separate from the evaluator so calculations remain testable.
def main():
    """Validate an input list and export metrics without overwriting reports."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    raw = args.input.read_bytes()
    if raw.lstrip().startswith(b"{"):
        # The archived rates are descriptive. Always recompute them from the selected judgments.
        document = json.loads(raw)
        issued = "export_metadata" in document
        if issued:
            metadata = document.pop("export_metadata")
            verify_export_record(document, metadata)
            raw = json.dumps(document)

        # Historical JSON reports predate export records and keep their original replay path.
        archive = BatchReport.model_validate_json(raw)
        report = replay_metrics(archive)
        if issued and canonical_digest(report) != canonical_digest(archive.metrics):
            raise ValueError("Recomputed metrics differ from the issued batch report")
    else:
        runs = TypeAdapter(list[JudgedRun]).validate_json(raw)

        report = summarize(runs)

    # Exclusive creation protects previously collected experimental evidence.
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
