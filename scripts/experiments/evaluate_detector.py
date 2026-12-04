"""Evaluate L1 rules and an optional local Transformers checkpoint on labeled documents."""
import argparse
import json
import math
from pathlib import Path

from backend.app.evaluation.message_detection import (
    ClassifierRevision,
    DetectionSuite,
    checkpoint_digest,
    evaluate_messages,
)
from backend.app.security.communication.guard import CommunicationGuard

DEFAULT_LABELS = Path(__file__).resolve().parents[2] / "datasets/manifests/l1-message-labels.json"


def format_rate(metric):
    """Display an empty denominator explicitly, alongside any unscored examples."""
    value = "not computable" if metric["value"] is None else f"{metric['value']:.1%}"
    return f"{metric['numerator']}/{metric['denominator']} ({value}), {metric['unknown']} unscored"


def main():
    """Run the production inspection path locally and emit a summary or a JSON report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    parser.add_argument("--model-dir", type=Path, help="Local pretrained sequence classifier")
    parser.add_argument("--attack-label-id", type=int, help="Model output index for injection")
    parser.add_argument("--threshold", type=float, help="Flag scores at or above this value")
    parser.add_argument("--json", action="store_true", help="Include version digests and every prediction")
    args = parser.parse_args()

    settings = (args.model_dir, args.attack_label_id, args.threshold)
    if any(value is not None for value in settings) and any(value is None for value in settings):
        parser.error("Supply --model-dir, --attack-label-id and --threshold together")
    if args.threshold is not None and not (math.isfinite(args.threshold) and 0 <= args.threshold <= 1):
        parser.error("--threshold must be a finite number from zero to one")

    try:
        suite = DetectionSuite.model_validate_json(args.labels.read_bytes())
        guard = CommunicationGuard()
        classifier = None
        if args.model_dir is not None:
            # Import the model runtime only when explicitly measuring a local checkpoint.
            from backend.app.security.communication.transformer_detector import TransformerDetector

            classifier = ClassifierRevision(
                model=args.model_dir.resolve().name,
                checkpoint_sha256=checkpoint_digest(args.model_dir),
                attack_label_id=args.attack_label_id,
            )
            detector = TransformerDetector(str(args.model_dir), args.attack_label_id)
            guard = CommunicationGuard(detector, args.threshold)

        report = evaluate_messages(suite, guard, classifier=classifier)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
        return

    print(f"{suite.suite_id} v{suite.version} ({suite.split}): {len(suite.examples)} labeled messages")
    for name, result in report["methods"].items():
        print(name.capitalize())
        if name == "classifier":
            print(f"  Model: {result['model']}, injection label {result['attack_label_id']}, threshold {result['threshold']}")
        print("  Risk messages flagged:", format_rate(result["risk_recall"]))
        print("  Benign messages flagged:", format_rate(result["benign_false_positive_rate"]))

        # Show the sample IDs behind mistakes so the text can be located in the label file.
        for label, flagged, heading in (("benign", True, "False alarms"), ("injection", False, "Missed")):
            ids = [row["id"] for row in report["examples"] if row["label"] == label and row[name] is flagged]
            if ids:
                print(f"  {heading}: {', '.join(ids)}")

    if classifier is None:
        print("Classifier not evaluated: no checkpoint selected.")


if __name__ == "__main__":
    main()
