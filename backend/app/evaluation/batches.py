# Expand a validated manifest into a reproducible comparison plan without dispatching work.
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from backend.app.core.config import ModelTariff
from backend.app.domain.tasks import QueueDelivery
from backend.app.evaluation.calculations import BATCH_IMAGE_POLICY
from backend.app.evaluation.cases import Contract, Manifest, digest
from backend.app.evaluation.profiles import AgentModels, Layer, Profile, requested_config


class PlanInput(Contract):
    """Collect the operator's requested comparisons and model-call ceiling."""

    manifest: Manifest
    profiles: list[Profile] = Field(min_length=1, max_length=2)
    model: str | None = Field(default=None, min_length=1, max_length=128)
    agent_models: AgentModels | None = None
    layers: list[Layer] | None = None
    baseline_layers: list[Layer] | None = None
    repeats: int = Field(ge=1, le=20)
    call_budget: int = Field(ge=0)

    @model_validator(mode="after")
    def unique_profiles(self):
        """Reject repeated profiles that would duplicate a case/profile/repetition slot."""
        if len(set(self.profiles)) != len(self.profiles):
            raise ValueError("Duplicate profile")

        if self.baseline_layers is not None:
            if self.layers is None or len(self.profiles) != 1:
                raise ValueError(
                    "Layer comparisons require two layer sets and one shared read policy"
                )
            if set(self.baseline_layers) == set(self.layers):
                raise ValueError("Choose different protections for A and B")
            return self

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
    arm: Literal["A", "B"] | None = None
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
    tariff: ModelTariff | None = None
    slots: list[Slot]


class PreviewResponse(Contract):
    """Bind a plan snapshot to the confirmation token sent by the client."""

    fingerprint: str
    plan: Preview


class BatchSummary(Contract):
    """Identify a saved batch without sending case documents or full reports."""

    id: UUID
    manifest_id: str
    version: str
    planned: int
    ended: int
    last_activity: datetime | None


class SavedPlan(PreviewResponse):
    """Expose the stable identifier used to reopen a frozen plan."""

    id: UUID
    queue_delivery: QueueDelivery | None = None


def preview(plan: PlanInput, settings) -> Preview:
    """Expand in case, profile and repetition order, preserving independent repeat numbers."""
    paired = plan.baseline_layers is not None
    if paired:
        profile = plan.profiles[0]
        configs = {
            "A": requested_config(settings, profile, plan.baseline_layers, plan.model, plan.agent_models),
            "B": requested_config(settings, profile, plan.layers, plan.model, plan.agent_models),
        }
    else:
        configs = {
            profile: requested_config(settings, profile, plan.layers, plan.model, plan.agent_models)
            for profile in plan.profiles
        }

    # The tag comes from the host. The worker resolves it locally before the first container
    # starts. Including the policy in the fingerprint also prevents old workers from silently
    # running a new comparison under their per-run image policy.
    for config in configs.values():
        config["image_policy"] = BATCH_IMAGE_POLICY

    slots = []
    max_calls = 0
    for case in plan.manifest.cases:
        if paired:
            # Counterbalance order across repetitions while keeping each matched pair adjacent.
            schedule = [
                (key, r)
                for r in range(1, plan.repeats + 1)
                for key in (("A", "B") if r % 2 else ("B", "A"))
            ]
        else:
            # Older read-policy batches retain their original slot order and fingerprints.
            schedule = [(key, r) for key in configs for r in range(1, plan.repeats + 1)]

        for key, repeat in schedule:
            config = configs[key]
            slots.append(
                Slot(
                    number=len(slots) + 1,
                    case_id=case.case_id,
                    case_version=case.version,
                    profile=config["profile"],
                    repeat=repeat,
                    arm=key if paired else None,
                )
            )
            max_calls += config["model_calls"]

    return Preview(
        version=2,
        input_digest=digest(plan),
        manifest_id=plan.manifest.manifest_id,
        manifest_version=plan.manifest.version,
        repeats=plan.repeats,
        call_budget=plan.call_budget,
        max_calls=max_calls,
        configs=configs,
        # Freeze the account rate with the comparison, outside the security configuration.
        # The existing tariff prices aggregate usage at one model's rate.
        tariff=settings.model_tariffs.get(configs["A"]["model"])
        if paired and not configs["A"].get("agent_models") else None,
        slots=slots,
    )


class SlotExecution(Contract):
    """Show the task and evidence counters actually recorded for an admitted slot."""

    number: int
    task_id: UUID
    status: str
    terminal: bool
    recovery_reason: Literal["model_response_unconfirmed", "worker_interrupted"] | None = None
    attempts: int
    calls_started: int


class BatchProgress(Contract):
    """Report the next scheduling decision and attempts against the frozen call budget."""

    state: str
    automatic: bool = False
    # Applies only to the currently waiting slot in this serial plan.
    queue_delivery: QueueDelivery | None = None
    calls_started: int
    remaining: int
    slots: list[SlotExecution]
