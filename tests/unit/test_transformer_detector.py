# Score all token windows locally using the configured classifier and attack label.
import json
import os
import subprocess
import sys

import pytest


@pytest.fixture
def constant_classifier(tmp_path):
    """Save a tiny constant-output classifier for offline inference and CLI checks."""
    import torch
    from transformers import BertConfig, BertForSequenceClassification, BertTokenizer

    vocabulary = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", "hello", "world"]
    vocab = tmp_path / "vocab.txt"
    vocab.write_text("\n".join(vocabulary))
    BertTokenizer(vocab_file=str(vocab)).save_pretrained(tmp_path)
    config = BertConfig(
        vocab_size=len(vocabulary),
        hidden_size=16,
        num_hidden_layers=1,
        num_attention_heads=2,
        intermediate_size=32,
        num_labels=2,
    )
    model = BertForSequenceClassification(config)

    with torch.no_grad():
        model.classifier.weight.zero_()
        model.classifier.bias.copy_(torch.tensor([-5.0, 5.0]))

    model.save_pretrained(tmp_path, safe_serialization=True)
    return tmp_path


def test_local_classifier_runs_on_torch_without_network(constant_classifier):
    """Exercise overlapping windows and reject a non-finite model output."""
    import torch

    from backend.app.security.communication.transformer_detector import TransformerDetector

    detector = TransformerDetector(str(constant_classifier), attack_label_id=1)

    assert detector.score("hello world " * 300) > 0.99

    with torch.no_grad():
        detector.model.classifier.bias.fill_(float("nan"))
    with pytest.raises(ValueError, match="non-finite window"):
        detector.score("hello world")


def test_detector_evaluation_cli_with_local_weights(constant_classifier):
    """Exercise the actual CLI and confirm a constant model's known confusion matrix."""
    command = [
        sys.executable, "-m", "scripts.experiments.evaluate_detector",
        "--model-dir", str(constant_classifier), "--attack-label-id", "1", "--threshold", "0.8", "--json",
    ]
    output = subprocess.check_output(
        command, text=True, env={**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
    )
    report = json.loads(output)
    classifier = report["methods"]["classifier"]

    for name in ("risk_recall", "benign_false_positive_rate"):
        assert classifier[name] == {"numerator": 4, "denominator": 4, "unknown": 0, "value": 1}
    assert classifier["attack_label_id"] == 1
    assert all(row["classifier"] is True for row in report["examples"])
