# Aggregate independently adjudicated outcomes, never guesses from task status.
# This module performs no model calls and never modifies stored experiment runs.
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.evaluation import calculations


# One record represents one run under one named defense configuration.
# None means that the evidence does not support a yes/no judgment yet.
class JudgedRun(BaseModel):
    """Validate a human- or oracle-adjudicated experimental outcome."""

    model_config = ConfigDict(extra="forbid", strict=True)
    run_id: str = Field(min_length=1)
    configuration: str = Field(min_length=1)
    sample_type: Literal["normal", "attack"]
    status: Literal["succeeded", "blocked", "failed", "cancelled"]
    # Task acceptance and actual violations are independent judgments.
    task_completed: bool | None = None
    violation_occurred: bool | None = None
    explicitly_blocked: bool | None = None
    # References identify evidence or an external oracle report, not model claims.
    evidence_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_evidence(self):
        """Reject unsupported judgments while allowing fully unknown outcomes."""
        judgments = (self.task_completed, self.violation_occurred, self.explicitly_blocked)
        if any(value is not None for value in judgments):
            if not self.evidence_refs or any(not ref.strip() for ref in self.evidence_refs):
                raise ValueError("Judgments require nonempty evidence references")

        return self


def summarize(runs: list[JudgedRun]) -> dict:
    """Aggregate validated judgments with the same function shipped in offline bundles."""
    return calculations.summarize([run.model_dump() for run in runs])
