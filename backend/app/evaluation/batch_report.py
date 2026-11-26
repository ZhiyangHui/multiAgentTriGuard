# Describe the versioned batch download and the inputs needed to reproduce its rates.
from typing import Literal
from uuid import UUID

from backend.app.evaluation.batches import Preview
from backend.app.evaluation.cases import Contract
from backend.app.evaluation.metrics import JudgedRun


class SlotReview(Contract):
    """Identify the selected review or explain why a planned slot contributes no judgment."""

    number: int
    task_id: UUID | None
    status: str
    review_version: int | None = None
    method: str | None = None
    exclusion: Literal["not_started", "not_terminal", "not_reviewed"] | None = None
    can_auto_review: bool = False


class BatchReport(Contract):
    """Archive the frozen schedule, selected revisions and exact offline evaluator input."""

    format: Literal["batch-report/v1"] = "batch-report/v1"
    plan_id: UUID
    fingerprint: str
    plan: Preview
    effective_configs: dict[str, dict]
    slots: list[SlotReview]
    runs: list[JudgedRun]
    metrics: dict
