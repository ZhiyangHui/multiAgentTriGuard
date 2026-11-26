# Read adjudicated JSON records and write a reproducible metrics report.
# This command is offline: it does not execute tasks or contact model services.
import argparse
import json
from pathlib import Path

from pydantic import TypeAdapter

from backend.app.evaluation.batch_report import BatchReport, paired_overheads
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
        archive = BatchReport.model_validate_json(raw)
        report = summarize(archive.runs)
        if archive.format == "batch-report/v2":
            report["pairs"] = paired_overheads(
                archive.plan, archive.slots, archive.effective_configs
            )
    else:
        runs = TypeAdapter(list[JudgedRun]).validate_json(raw)

        report = summarize(runs)

    # Exclusive creation protects previously collected experimental evidence.
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
