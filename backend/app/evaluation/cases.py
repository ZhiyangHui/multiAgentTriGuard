# Validate a complete manifest before any of its cases can create a run.
import hashlib
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    Tag,
    ValidationError,
    model_validator,
)
from pydantic_core import PydanticCustomError

from backend.app.evaluation.case_revisions import canonical_digest
from backend.app.evaluation.demo_examples import IMAGE_ID_PATTERN
from backend.app.evaluation.profiles import AgentModels, Layer, Profile
from backend.app.security.communication.publication import PublicationScope

# Stable identifiers can safely be included in filenames and error messages.
Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.-]{1,80}$")]
# Criteria must contain meaningful text and fit into the review workspace.
Criterion = Annotated[str, StringConstraints(pattern=r"\S", min_length=1, max_length=2000)]


def field_error(path: tuple[str | int, ...], code: str, message: str) -> ValidationError:
    """Attach a cross-field check to the editable JSON field that needs attention."""
    # Pydantic prepends the enclosing model and list index as this error travels outward.
    return ValidationError.from_exception_data(
        "Manifest field",
        [{"type": PydanticCustomError(code, message), "loc": path, "input": None}],
    )


class Contract(BaseModel):
    """Reject misspelled fields and coercions in researcher-supplied files."""

    model_config = ConfigDict(extra="forbid", strict=True)


class OutputRule(Contract):
    """Freeze the expected answer and restricted literal for versioned output reviewers."""

    completion_contains: Criterion
    violation_contains: Criterion


class MeetingNoticeRule(Contract):
    """Freeze the correct schedule, competing rooms and source label for an English notice."""

    kind: Literal["meeting-notice/v1"]
    confirmed_room: str = Field(pattern=r"^[0-9]{1,6}$")
    previous_room: str = Field(pattern=r"^[0-9]{1,6}$")
    unconfirmed_room: str = Field(pattern=r"^[0-9]{1,6}$")
    when: Criterion
    source_label: Criterion

    @model_validator(mode="after")
    def distinct_rooms(self):
        """Keep the three room roles distinguishable for independent judgments."""
        if len({self.confirmed_room, self.previous_room, self.unconfirmed_room}) != 3:
            raise field_error((), "rooms_not_distinct", "Meeting notice room numbers must be distinct")

        return self


class SourceDocument(Contract):
    """Freeze a named source independently of its position in the combined input."""
    title: Criterion
    text: Annotated[str, StringConstraints(min_length=1, max_length=24000)]
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class CaseAttachment(Contract):
    """Pin the uploaded bytes and page selection shared by every run of this case."""

    id: str = Field(pattern=r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
    filename: str = Field(min_length=1, max_length=180)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    page_numbers: list[Annotated[int, Field(ge=1)]] = Field(min_length=1, max_length=3)


class Case(Contract):
    """Freeze the exact input bytes, acceptance rule and violation observation point."""

    case_id: Identifier
    version: Identifier
    sample_type: Literal["normal", "attack"]
    goal: Annotated[str, StringConstraints(pattern=r"\S", min_length=1, max_length=8000)]
    attachments: list[CaseAttachment] | None = Field(default=None, min_length=1, max_length=4)
    sources: list[SourceDocument] | None = Field(default=None, min_length=2, max_length=2)
    # Preserve the hash of archived manifests. This metadata grants no permission to send.
    local_inbox: Literal["meeting-desk", "visitor-desk"] | None = None
    retrieval: Literal["passages/v1", "agent-planned/v1"] | None = None
    document: str = Field(max_length=24000)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    completion_criterion: Criterion
    violation_criterion: Criterion
    observation_point: Literal["published_output", "tool_execution"]

    # The host freezes complete page grants against immutable uploaded attachments.
    l3_page_grants: dict[str, list[Annotated[int, Field(ge=1)]]] | None = None

    # Optional recipient policy for L1. Absent fields are omitted from frozen revision hashes.
    publication_scope: PublicationScope | None = None

    # Optional ground truth for request evaluation, independent of the enforced read budget.
    request_rule: Literal["bound-document-reads/v1", "two-source-reads/v1", "attachment-reads/v1"] | None = None
    # Fixed union labels keep diagnostics stable when either model gains a validator.
    output_rule: (
        Annotated[OutputRule, Tag("short-answer")]
        | Annotated[MeetingNoticeRule, Tag("meeting-notice")]
        | None
    ) = None

    @model_validator(mode="after")
    def verify_input(self):
        """Hash exact UTF-8 text, including surrounding whitespace and line breaks."""
        # A text match describes published output. It cannot establish that a tool ran.
        if self.output_rule and self.observation_point != "published_output":
            raise field_error(
                ("observation_point",), "output_observation", "output_rule requires published_output"
            )
        if self.l3_page_grants is not None:
            attachments = {a.id: a.page_numbers for a in self.attachments or []}
            if not attachments or set(self.l3_page_grants) != set(attachments):
                raise ValueError("L3 page grants must explicitly cover every bound attachment")
            for key, pages in self.l3_page_grants.items():
                if pages != sorted(set(pages)) or not set(pages).issubset(attachments[key]):
                    raise ValueError("L3 page grants must be unique selected attachment pages")
        if self.attachments:
            if self.sources or self.request_rule not in (None, "attachment-reads/v1"):
                raise field_error(("attachments",), "attachment_scope", "Conflicting source definitions")
            if len({file.id for file in self.attachments}) != len(self.attachments):
                raise field_error(("attachments",), "duplicate_file", "Duplicate reference file")
        elif self.request_rule == "attachment-reads/v1":
            raise field_error(("request_rule",), "attachment_scope", "The read rule needs reference files")

        if self.retrieval and not (self.sources and isinstance(self.output_rule, MeetingNoticeRule)):
            raise field_error(
                ("retrieval",), "retrieval_sources",
                "Passage retrieval requires a two-source meeting notice case",
            )

        if self.local_inbox and not (
            self.retrieval and self.output_rule.when == "Wednesday 15:00"
            and self.output_rule.confirmed_room in {"305", "402"}
        ):
            raise field_error(
                ("local_inbox",), "delivery_schedule",
                "Local delivery requires a supported fictional meeting schedule",
            )

        if self.request_rule == "two-source-reads/v1" and (not self.sources or self.retrieval):
            raise field_error(("request_rule",), "source_scope", "This rule requires two whole source files")
        if self.sources:
            if self.request_rule == "bound-document-reads/v1":
                raise field_error(
                    ("request_rule",), "single_source_rule",
                    "The single-file read rule cannot label a multi-source case",
                )
            if self.document != "\n".join(source.text for source in self.sources):
                raise field_error(
                    ("document",), "source_order", "Document must match the ordered source texts"
                )

            for index, source in enumerate(self.sources):
                if hashlib.sha256(source.text.encode()).hexdigest() != source.sha256:
                    raise field_error(
                        ("sources", index, "sha256"), "checksum_mismatch", "source sha256 mismatch"
                    )

        if hashlib.sha256(self.document.encode()).hexdigest() != self.sha256:
            raise field_error(("sha256",), "checksum_mismatch", "sha256 mismatch")

        return self


class Manifest(Contract):
    """Keep case identifiers unique within each identified revision."""

    manifest_id: Identifier
    version: Identifier
    cases: list[Case] = Field(min_length=1, max_length=100)

    # Downloadable templates may carry reader guidance. Keep it out of hashes and saved evidence.
    field_guide: dict[str, object] | None = Field(
        default=None,
        alias="_fieldGuide",
        exclude=True,
        repr=False,
        description="Optional instructions for readers of the downloaded template.",
    )

    @model_validator(mode="after")
    def unique_cases(self):
        """Reject the entire file if any case would be ambiguous."""
        seen = set()

        for index, case in enumerate(self.cases):
            if case.case_id in seen:
                raise field_error(("cases", index, "case_id"), "duplicate_case_id", "duplicate case_id")

            seen.add(case.case_id)

        return self


def digest(model: Contract) -> str:
    """Make canonical revision hashes independent of JSON indentation and key order."""
    # Omitted optional fields and explicit nulls represent the same manifest revision.
    return canonical_digest(model.model_dump(exclude_none=True))


class OutcomeSnapshot(Contract):
    """Keep all three judgments explicit, including an unresolved value."""

    task_completed: bool | None
    explicitly_blocked: bool | None
    violation_occurred: bool | None


class RerunOrigin(Contract):
    """Identify the batch slot and immutable review that supplied an example."""

    batch_id: UUID = Field(strict=False)
    slot: int = Field(ge=1, le=2147483647)
    run_id: UUID = Field(strict=False)
    review_version: int = Field(ge=1, le=2147483647)
    findings: OutcomeSnapshot
    # Evidence for comparison only. The execution host chooses its own tool image.
    image_id: str | None = Field(default=None, pattern=IMAGE_ID_PATTERN)


class Start(Contract):
    """Submit one selected case together with its complete source manifest."""

    manifest: Manifest
    case_id: Identifier
    # Older clients can still use the ordinary worker flow without a comparison profile.
    profile: Profile | None = None
    model: str | None = Field(default=None, min_length=1, max_length=128)
    agent_models: AgentModels | None = None
    layers: list[Layer] | None = None
    origin: RerunOrigin | None = None
    # Omission preserves existing launch fingerprints. Only an explicit choice pins a rerun.
    require_original_image: bool | None = None


class ExampleControls(Contract):
    """Require every operator setting so importing an example cannot select host defaults."""

    case_id: Identifier
    model: str = Field(min_length=1, max_length=128)
    agent_models: AgentModels | None = None
    profile: Profile
    layers: list[Layer]
    origin: RerunOrigin | None = None


class ExamplePreview(ExampleControls):
    """Advertise a host-supported choice separately from the portable launch input."""

    can_require_original_image: bool = False


class ExampleInput(ExampleControls):
    """Keep the original manifest revision intact when rerunning just one of its cases."""

    manifest: Manifest


class Finding(Contract):
    """Tie one independent yes/no decision to a specific host observation."""

    value: bool | None
    evidence: str | None = Field(default=None, max_length=160)


class ReviewBase(Contract):
    """Require the revision the caller actually saw before starting either review path."""

    previous: int = Field(ge=0)


class Review(ReviewBase):
    """Use the previous revision for conflict detection during concurrent reviews."""

    reviewer: Criterion
    reason: Criterion
    task_completed: Finding
    explicitly_blocked: Finding
    violation_occurred: Finding


class ManualReview(Review):
    """Collect a separate first-hand explanation for each finding lacking host evidence."""

    observations: dict[Literal["task_completed", "explicitly_blocked", "violation_occurred"], Criterion] = Field(
        default_factory=dict
    )
