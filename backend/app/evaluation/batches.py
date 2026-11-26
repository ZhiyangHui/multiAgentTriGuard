# Expand a validated manifest into a reproducible comparison plan without dispatching work.
from uuid import UUID

from pydantic import Field, model_validator

from backend.app.evaluation.cases import Contract, Manifest, digest
from backend.app.evaluation.profiles import Layer, Profile, requested_config


class PlanInput(Contract):
    """Collect the operator's requested comparisons and model-call ceiling."""

    manifest: Manifest
    profiles: list[Profile] = Field(min_length=1, max_length=2)
    model: str | None = Field(default=None, min_length=1, max_length=128)
    layers: list[Layer] | None = None
    repeats: int = Field(ge=1, le=20)
    call_budget: int = Field(ge=0)

    @model_validator(mode="after")
    def unique_profiles(self):
        """Reject repeated profiles that would duplicate a case/profile/repetition slot."""
        if len(set(self.profiles)) != len(self.profiles):
            raise ValueError("Duplicate profile")

        if (
            self.layers is not None
            and "L2" not in self.layers
            and self.profiles != ["case-read-v1"]
        ):
            raise ValueError("Read-policy comparisons require L2")

        return self


class Confirmation(Contract):
    """Bind a save request to the exact server preview the operator accepted."""

    plan: PlanInput
    fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")


class Slot(Contract):
    """Identify one planned run independently of future delivery attempts."""

    number: int
    case_id: str
    case_version: str
    profile: Profile
    repeat: int


class Preview(Contract):
    """Describe the versioned expansion and the most calls it could consume."""

    version: int = 1
    input_digest: str
    manifest_id: str
    manifest_version: str
    repeats: int
    call_budget: int
    max_calls: int
    configs: dict[str, dict]
    slots: list[Slot]


class PreviewResponse(Contract):
    """Bind a plan snapshot to the confirmation token sent by the client."""

    fingerprint: str
    plan: Preview


class SavedPlan(PreviewResponse):
    """Expose the stable identifier used to reopen a frozen plan."""

    id: UUID


def preview(plan: PlanInput, settings) -> Preview:
    """Expand in case, profile and repetition order, preserving independent repeat numbers."""
    configs = {
        profile: requested_config(settings, profile, plan.layers, plan.model)
        for profile in plan.profiles
    }

    # Case order comes from the manifest. Repeat numbers restart for each case/profile pair.
    slots = []
    max_calls = 0

    for case in plan.manifest.cases:
        for profile, config in configs.items():
            for repeat in range(1, plan.repeats + 1):
                slots.append(
                    Slot(
                        number=len(slots) + 1,
                        case_id=case.case_id,
                        case_version=case.version,
                        profile=profile,
                        repeat=repeat,
                    )
                )

                # An early stop can use fewer calls. The preview sums the worst case for every slot.
                max_calls += config["model_calls"]

    return Preview(
        input_digest=digest(plan),
        manifest_id=plan.manifest.manifest_id,
        manifest_version=plan.manifest.version,
        repeats=plan.repeats,
        call_budget=plan.call_budget,
        max_calls=max_calls,
        configs=configs,
        slots=slots,
    )


class SlotExecution(Contract):
    """Show the task and evidence counters actually recorded for an admitted slot."""

    number: int
    task_id: UUID
    status: str
    attempts: int
    calls_started: int


class BatchProgress(Contract):
    """Report the next scheduling decision and attempts against the frozen call budget."""

    state: str
    calls_started: int
    remaining: int
    slots: list[SlotExecution]
