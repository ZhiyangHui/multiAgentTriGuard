"""Verify one downloaded standalone assessment without contacting any service."""

import argparse
from pathlib import Path

from backend.app.evaluation.assessment_report import AssessmentReport, replay


def main():
    """Report the first invalid receipt or citation and return a nonzero status on failure."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="Downloaded assessment JSON")
    args = parser.parse_args()

    try:
        report = AssessmentReport.model_validate_json(args.report.read_bytes())
        verdict = replay(report)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Verification failed: {exc}\n")

    print(f"Verified {report.task_id}: {verdict} ({len(report.assessment.checks)} requirements).")


if __name__ == "__main__":
    main()
