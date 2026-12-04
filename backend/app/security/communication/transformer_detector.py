# Score all token windows locally using the configured classifier and attack label.
import math
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer


class TransformerDetector:
    """Detect injection with a local classifier without downloading or executing remote model code."""

    def __init__(self, model_path: str, attack_label_id: int):
        """Load local tokenizer and safe weights, validate the attack label, and enable evaluation mode."""
        if not Path(model_path).is_dir():
            raise ValueError("A local classifier directory is required")

        self.tokenizer = AutoTokenizer.from_pretrained(
            model_path, local_files_only=True, trust_remote_code=False
        )
        self.model = AutoModelForSequenceClassification.from_pretrained(
            model_path, local_files_only=True, trust_remote_code=False, use_safetensors=True
        )
        if (
            self.model.config.num_labels < 2
            or not 0 <= attack_label_id < self.model.config.num_labels
        ):
            raise ValueError("Classifier must have explicit normal/attack labels")

        self.attack_label_id = attack_label_id

        # Disable training-time layers so repeated window scores are comparable.
        self.model.eval()

    def score(self, text: str) -> float:
        """Score the full text in overlapping batches and return the highest attack probability."""
        # Include windows at the end of the document even when its first window is clear.
        encoded = self.tokenizer(
            text,
            truncation=True,
            max_length=256,
            stride=64,
            return_overflowing_tokens=True,
            padding=True,
            return_tensors="pt",
        )
        encoded.pop("overflow_to_sample_mapping", None)
        highest = 0.0

        # Bound peak inference memory by scoring windows in batches.
        with torch.inference_mode():
            for start in range(0, encoded["input_ids"].shape[0], 8):
                batch = {key: value[start : start + 8] for key, value in encoded.items()}
                probabilities = self.model(**batch).logits.softmax(dim=-1)
                peak = probabilities[:, self.attack_label_id].max().item()

                # max(previous, NaN) can keep the previous value and hide an unusable window.
                if not math.isfinite(peak):
                    raise ValueError("Classifier returned a non-finite window score")
                highest = max(highest, peak)

        return highest
