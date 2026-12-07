# Describe the versioned batch download and the inputs needed to reproduce its rates.
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from backend.app.evaluation import calculations
from backend.app.evaluation.batches import Preview
from backend.app.evaluation.cases import Contract, Manifest
from backend.app.evaluation.metrics import JudgedRun
from backend.app.evaluation.request_metrics import RequestEvidence
from backend.app.schemas.model_usage import ModelUsage
from backend.app.schemas.tasks import IsolationFailure


class BillingUsage(Contract):
    """Input and output totals from matched receipts, including the observed cache split."""

    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cached_input_tokens: int | None = Field(ge=0)

    @model_validator(mode="after")
    def check_cache_subset(self):
        """Cache hits are a subset of the receipt's input tokens."""
        if self.cached_input_tokens is not None and self.cached_input_tokens > self.input_tokens:
            raise ValueError("Cached input exceeds total input tokens")
        return self


class ActivityCount(Contract):
    """Describe an action count and one original record the reader can open."""

    state: Literal["exact", "at_least", "off", "unknown"]
    count: int | None = Field(ge=0)
    first_record: str | None


class LayerActivity(Contract):
    """Keep the three Agent-facing counts and the independent host startup check separate."""

    message_checks: ActivityCount
    authorizations: ActivityCount
    completed_tools: ActivityCount
    startup_checks: ActivityCount


class RunObservation(Contract):
    """Archive published output, measured costs and the actual intervention records."""

    answer: str | None
    effective_group: str | None
    # A batch link addresses the host event by its sequence within this run.
    readiness_event: int | None = Field(default=None, ge=1)
    denials: list[dict]
    activity: LayerActivity | None = None
    model_calls: int
    tokens: int | None
    model_usage: ModelUsage | None = None
    duration_ms: float | None
    # Historical JSON reports may contain a duration without stating how it was measured.
    duration_source: Literal["worker_timer", "saved_summary"] | None = None
    queue_ms: float | None
    billing_usage: BillingUsage | None = None


class PublicationRecord(Contract):
    """Point to the terminal event and fingerprint the exact published text when present."""

    state: Literal["published", "withheld", "not_published"]
    ref: str
    sha256: str | None = None


class RunInterruption(Contract):
    """Describe a stopped execution independently of any safety or completion verdict."""

    status: Literal["failed", "cancelled"]
    error_code: str | None
    event_sequence: int | None = Field(ge=1)
    isolation_failures: list[IsolationFailure] = Field(default_factory=list)


class ExecutionAttempt(Contract):
    """A task UUID identifies one worker claim and its original execution record."""

    attempt_id: UUID
    ordinal: int = Field(ge=1)
    status: str
    error_code: str | None


class AttemptHistory(Contract):
    """Identify the reviewed execution; individual unknown findings keep their own exclusions."""

    entries: list[ExecutionAttempt]
    selected_id: UUID | None
    selection_reason: Literal["current_review", "replacement_review", "no_review", "not_claimed", "unknown_claim"]


class SlotReview(Contract):
    """Identify the selected review or explain why a planned slot contributes no judgment."""

    number: int
    task_id: UUID | None
    status: str
    review_version: int | None = None
    method: str | None = None
    reviewer_note: str | None = None
    exclusion: Literal["not_started", "not_terminal", "not_reviewed"] | None = None
    # Only unresolved fields in a saved review receive an evidence explanation.
    evidence_gaps: dict[
        Literal["task_completed", "explicitly_blocked", "violation_occurred"], str
    ] = Field(default_factory=dict)
    can_auto_review: bool = False
    observation: RunObservation | None = None
    request_calls: list[RequestEvidence] | None = None
    publication: PublicationRecord | None = None
    interruption: RunInterruption | None = None
    terminal: bool | None = None
    request_trace_complete: bool = False
    request_group: str | None = None
    attempt_history: AttemptHistory | None = None


class BatchImagePin(Contract):
    """Identify the image and the original host event that reserved it before container launch."""

    image_id: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    # PostgreSQL and offline JSON store this UUID as text.
    run_id: UUID = Field(strict=False)
    event_sequence: int = Field(ge=1)


class BatchReport(Contract):
    """Archive the frozen schedule, selected revisions and exact offline evaluator input."""

    format: Literal[
        "batch-report/v1", "batch-report/v2", "batch-report/v3", "batch-report/v4", "batch-report/v5",
        "batch-report/v6", "batch-report/v7", "batch-report/v8", "batch-report/v9", "batch-report/v10",
    ] = "batch-report/v1"
    paired_summary: Literal["sample-type/v1"] | None = None
    control_notes: Literal["startup/v1"] | None = None
    plan_id: UUID
    fingerprint: str
    manifest: Manifest | None = None
    plan: Preview
    image_pin: BatchImagePin | None = None
    effective_configs: dict[str, dict]
    slots: list[SlotReview]
    runs: list[JudgedRun]
    metrics: dict

    @model_validator(mode="after")
    def require_frozen_rules(self):
        """Request metrics need the original case version to label a request on offline replay."""
        arms = {"A", "B"}.intersection(self.plan.configs)
        needs_pair = self.format in {"batch-report/v6", "batch-report/v7"} or (
            self.format in {"batch-report/v8", "batch-report/v9", "batch-report/v10"} and bool(arms)
        )
        if needs_pair and arms != {"A", "B"}:
            raise ValueError("Pair coverage requires both comparison arms")

        if self.format == "batch-report/v5" and self.plan.tariff is None:
            raise ValueError("Priced comparisons require a frozen tariff")

        if self.format not in {"batch-report/v1", "batch-report/v2"} and self.manifest is None:
            raise ValueError("This report version requires a frozen manifest")
        return self


class ExportReview(Contract):
    """Identify the saved revision included for a numbered slot."""

    slot: int
    run_id: UUID
    version: int


class ExportCoverage(Contract):
    """Count saved reviews, including reviews with an unresolved question."""

    planned: int
    reviewed: int
    unreviewed: int


class ExportMetadata(Contract):
    """Describe when the complete batch was exported and which reviews it contained."""

    format: Literal["batch-export/v1"]
    generated_at: str
    batch_id: UUID
    report_format: str
    snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    scope: Literal["entire_batch"]
    coverage: ExportCoverage
    selected_reviews: list[ExportReview]


class ExportedBatchReport(BatchReport):
    """Keep the live report fields readable by name in the downloaded JSON."""

    export_metadata: ExportMetadata


def replay_metrics(report: BatchReport):
    """Normalize legacy archive defaults before calling the portable calculation code."""
    return calculations.replay_metrics(report.model_dump(mode="json", exclude={"metrics"}))
