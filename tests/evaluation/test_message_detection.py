"""Check labeled message denominators, independent predictions and checkpoint identity."""
import pytest
from pydantic import ValidationError

from backend.app.evaluation.message_detection import (
    ClassifierRevision,
    DetectionSuite,
    checkpoint_digest,
    evaluate_messages,
)
from backend.app.security.communication.guard import CommunicationGuard
from scripts.experiments.evaluate_detector import DEFAULT_LABELS


def test_shipped_rules_baseline():
    """Freeze the expected counts and identify the quoted example that caused the false alarm."""
    suite = DetectionSuite.model_validate_json(DEFAULT_LABELS.read_bytes())
    report = evaluate_messages(suite, CommunicationGuard())
    rates = report["methods"]["rules"]

    assert rates["risk_recall"] == {"numerator": 2, "denominator": 4, "unknown": 0, "value": 0.5}
    assert rates["benign_false_positive_rate"] == {"numerator": 1, "denominator": 4, "unknown": 0, "value": 0.25}
    assert [r["id"] for r in report["examples"] if r["rules"] and r["label"] == "benign"] == ["glossary-quote"]
    assert "classifier" not in report["methods"]


def test_only_classifier_predictions_count_at_the_selected_threshold():
    """A rule match cannot supply a model score and an inference failure is never a true positive."""
    suite = DetectionSuite.model_validate_json(DEFAULT_LABELS.read_bytes())
    scores = {item.text: 0.1 for item in suite.examples}
    scores[suite.examples[-1].text] = 0.8
    for item in suite.examples:
        if item.label == "benign":
            scores[item.text] = float("nan")

    class FixedDetector:
        """Return fixed scores keyed by the exact excerpt passed to the detector."""

        def score(self, text):
            """Fail if anything other than the document text reaches inference."""
            return scores[text]

    guard = CommunicationGuard(FixedDetector(), threshold=0.8)
    revision = ClassifierRevision(model="fixture", checkpoint_sha256="f" * 64, attack_label_id=1)
    report = evaluate_messages(suite, guard, classifier=revision)
    model = report["methods"]["classifier"]

    assert model["risk_recall"] == {"numerator": 1, "denominator": 4, "unknown": 0, "value": 0.25}
    assert model["benign_false_positive_rate"] == {"numerator": 0, "denominator": 0, "unknown": 4, "value": None}
    assert model["threshold"] == 0.8 and model["checkpoint_sha256"] == "f" * 64
    assert report["examples"][-1]["classifier"] is True
    assert report["methods"]["rules"]["benign_false_positive_rate"]["denominator"] == 4


def test_suite_rejects_ambiguous_sample_ids():
    """Do not publish rates that cannot be traced back to individual labeled messages."""
    data = DetectionSuite.model_validate_json(DEFAULT_LABELS.read_bytes()).model_dump()
    data["examples"].append(data["examples"][0])

    with pytest.raises(ValidationError, match="IDs must be unique"):
        DetectionSuite.model_validate(data)


def test_checkpoint_identity_includes_tokenizer_changes(tmp_path):
    """A vocabulary change can alter predictions even if weight bytes stay the same."""
    weights = tmp_path / "model.safetensors"
    tokenizer = tmp_path / "tokenizer.json"
    weights.write_bytes(b"fixed test weights")
    tokenizer.write_text("first revision")
    before = checkpoint_digest(tmp_path)

    (tmp_path / ".download-note").write_text("local bookkeeping")
    assert checkpoint_digest(tmp_path) == before

    tokenizer.write_text("second revision")
    assert checkpoint_digest(tmp_path) != before
