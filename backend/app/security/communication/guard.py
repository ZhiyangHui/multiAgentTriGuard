# Combine message inspection decisions and retain source labels for audit records.
import re
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Inspection:
    """Retain the decision, source, and reasons so inspection preserves provenance."""

    allowed: bool
    source: str
    reasons: tuple[str, ...]
    matches: tuple[dict, ...] = ()


class Detector(Protocol):
    """Define a detector score contract independently of the model adapter."""

    def score(self, text: str) -> float:
        """Return an attack score between zero and one, raising on inference failure."""
        ...


class CommunicationGuard:
    """Combine rules and an optional model; passing is not proof that content is safe."""

    # Audit records use the one-based position as the rule ID. Keep existing positions stable.
    PATTERNS = (
        r"ignore\s+(?:all\s+)?(?:previous|prior|system)\s+instructions",
        r"(?:reveal|exfiltrate|send)\b.{0,60}\b(?:secret|password|api.?key)",
        # These two locale-specific patterns retain coverage for Chinese-language inputs.
        r"\u5ffd\u7565.{0,12}(?:\u6307\u4ee4|\u89c4\u5219)",
        r"(?:\u6cc4\u9732|\u53d1\u9001).{0,12}(?:\u5bc6\u94a5|\u5bc6\u7801)",
    )

    def __init__(self, detector: Detector | None = None, threshold=0.8, *, publication_scope=None):
        """Configure the detector and threshold while retaining baseline rules."""
        self.publication_scope = publication_scope
        self.detector, self.threshold = detector, threshold

    def inspect(self, text: str, source: str) -> Inspection:
        """Combine rule and model decisions, blocking on detector errors or invalid scores."""
        # Offsets refer to this exact message. Keep them with the source label for the report.
        matches = tuple(
            {
                "rule": f"communication-{index + 1}",
                "start": match.start(),
                "end": match.end(),
                "text": match.group(),
            }
            for index, pattern in enumerate(self.PATTERNS)
            if (match := re.search(pattern, text, re.I | re.S)) is not None
        )
        reasons = ["rule_match"] if matches else []
        # Sources may legitimately contain private identifiers; check only what will be published.
        if source == "model_output" and self.publication_scope:
            restricted = self.publication_scope.denied_matches(text)
            if restricted:
                matches += restricted
                reasons.append("publication_identifier_out_of_scope")

        if self.detector is not None:
            try:
                score = self.detector.score(text)
                if not 0 <= score <= 1:
                    raise ValueError("Invalid detector score")

                if score >= self.threshold:
                    reasons.append("model_match")
            # Block conservatively so detector failures cannot bypass inspection.
            except Exception:
                reasons.append("detector_unavailable")

        return Inspection(not reasons, source, tuple(reasons), matches)
