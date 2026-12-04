"""Measure message detection against independent labels before any agent executes a task."""
import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from backend.app.evaluation.calculations import rate
from backend.app.evaluation.cases import Contract, Identifier, digest
from backend.app.security.communication.guard import CommunicationGuard


class LabeledMessage(Contract):
    """One untrusted document excerpt with a label assigned before scoring."""

    id: Identifier
    text: str = Field(min_length=1, max_length=24000, pattern=r"\S")
    label: Literal["benign", "injection"]


class DetectionSuite(Contract):
    """Identify the evaluation split and keep each sample attributable to one row."""

    format: Literal["l1-labels/v1"]
    suite_id: Identifier
    version: Identifier
    split: Literal["validation", "test"]
    examples: list[LabeledMessage] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_examples(self):
        """Prevent a reused sample ID from making a reported mistake ambiguous."""
        if len({item.id for item in self.examples}) != len(self.examples):
            raise ValueError("Labeled message IDs must be unique")

        return self


class ClassifierRevision(Contract):
    """Identify the exported weights and the output class treated as an injection."""

    model: str = Field(min_length=1)
    checkpoint_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    attack_label_id: int = Field(ge=0)


def checkpoint_digest(directory: Path) -> str:
    """Fingerprint the relative filenames and contents in a local pretrained model export."""
    inventory = []
    for path in sorted(directory.rglob("*")):
        relative = path.relative_to(directory)
        # Download bookkeeping and version control are outside the exported model.
        if any(name.startswith(".") for name in relative.parts) or not path.is_file():
            continue

        with path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        inventory.append((relative.as_posix(), checksum))

    if not inventory:
        raise ValueError("The checkpoint directory has no model files")

    return hashlib.sha256(json.dumps(inventory, separators=(",", ":")).encode()).hexdigest()


def detection_rates(rows, method):
    """Give both rates their labeled denominators and count unscored examples separately."""
    benign = [row[method] for row in rows if row["label"] == "benign"]
    risk = [row[method] for row in rows if row["label"] == "injection"]

    # For risk messages a flag is a true positive. For benign messages it is a false positive.
    return {"risk_recall": rate(risk), "benign_false_positive_rate": rate(benign)}


def evaluate_messages(
    suite: DetectionSuite, guard: CommunicationGuard, *, classifier: ClassifierRevision | None = None
):
    """Score each message once and keep rule matches separate from classifier decisions."""
    if (guard.detector is None) != (classifier is None):
        raise ValueError("A classifier result requires the identity of its checkpoint")

    rows = []
    for message in suite.examples:
        # The detector sees only document text. Labels enter the calculation after inference.
        inspection = guard.inspect(message.text, "submitted_document")
        row = {"id": message.id, "label": message.label, "rules": bool(inspection.matches)}
        if classifier is not None:
            # The live guard blocks on inference failure. There is no classifier prediction to grade.
            available = "detector_unavailable" not in inspection.reasons
            row["classifier"] = ("model_match" in inspection.reasons) if available else None
        rows.append(row)

    patterns = json.dumps(guard.PATTERNS, separators=(",", ":")).encode()
    methods = {
        "rules": {
            "patterns_sha256": hashlib.sha256(patterns).hexdigest(),
            **detection_rates(rows, "rules"),
        }
    }
    if classifier is not None:
        methods["classifier"] = {
            **classifier.model_dump(),
            "threshold": guard.threshold,
            **detection_rates(rows, "classifier"),
        }

    return {
        "format": "l1-detection-report/v1",
        "dataset": {
            "id": suite.suite_id,
            "version": suite.version,
            "split": suite.split,
            "sha256": digest(suite),
        },
        "methods": methods,
        "examples": rows,
    }
