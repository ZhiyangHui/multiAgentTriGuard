# Expand a validated manifest into a reproducible comparison plan without dispatching work.
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import AliasChoices, Field, field_validator, model_validator

from backend.app.core.config import ModelTariff
from backend.app.domain.tasks import QueueDelivery
from backend.app.evaluation.bank_refund import matches_refund_case
from backend.app.evaluation.calculations import BATCH_IMAGE_POLICY, LAYER_ARMS, LayerArm, arm_layers
from backend.app.evaluation.cases import Contract, Identifier, Manifest, digest
from backend.app.evaluation.profiles import AgentModels, Layer, Profile, requested_config


class PlanInput(Contract):
    """Collect the operator's requested comparisons and model-call ceiling."""

    manifest: Manifest
    profiles: list[Profile] = Field(min_length=1, max_length=2)
    model: str | None = Field(default=None, min_length=1, max_length=128)
    agent_models: AgentModels | None = None
    layers: list[Layer] | None = None
    baseline_layers: list[Layer] | None = None
    # Keep the original serialization key so previously saved launch fingerprints still match.
    compare_all_layers_for: Identifier | None = Field(
        default=None, validation_alias=AliasChoices("comparison_case", "compare_all_layers_for")
    )
    layer_combinations: list[LayerArm] | None = Field(default=None, min_length=1, max_length=len(LAYER_ARMS))
    repeats: int = Field(ge=1, le=20)
    call_budget: int = Field(ge=0)

    @model_validator(mode="before")
    @classmethod
    def require_explicit_selection(cls, data):
        """Only legacy all-layer requests may omit the selection and schedule all seven runs."""
        if isinstance(data, dict) and ("comparison_case" in data or "layer_combinations" in data):
            if data.get("layer_combinations") is None:
                raise ValueError("Choose the protection combinations to run")
        return data

    @field_validator("layer_combinations")
    @classmethod
    def ordered_combinations(cls, arms):
        """Treat the checked boxes as a set so click order cannot change the schedule or fingerprint."""
        if arms is None:
            return None

        if len(set(arms)) != len(arms):
            raise ValueError("Choose each protection combination only once")
        return sorted(arms, key=LAYER_ARMS.index)

    @model_validator(mode="after")
    def unique_profiles(self):
        """Reject repeated profiles that would duplicate a case/profile/repetition slot."""
        if len(set(self.profiles)) != len(self.profiles):
            raise ValueError("Duplicate profile")

        if self.layer_combinations is not None and self.compare_all_layers_for is None:
            raise ValueError("Select a case for the protection combinations")

        if self.compare_all_layers_for is not None:
            if self.layers is not None or self.baseline_layers is not None or len(self.profiles) != 1:
                raise ValueError("Protection combinations require one read policy and no layer override")
            if not any(case.case_id == self.compare_all_layers_for for case in self.manifest.cases):
                raise ValueError("Comparison case is missing from the manifest")
            return self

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
    criteria_review: Literal[True] | None = Field(default=None, exclude_if=lambda value: value is None)
    case_id: str
    case_version: str
    arm: Literal["A", "B"] | LayerArm | None = None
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
    # One configuration is frozen per arm. In a mixed batch this is an upper bound.
    reserve = any(len(case.attachments or []) == 4 for case in plan.manifest.cases
                  if not plan.compare_all_layers_for or case.case_id == plan.compare_all_layers_for)
    if plan.compare_all_layers_for:
        # A legacy request without a selection keeps its original seven protected arms.
        selected = plan.layer_combinations or [arm for arm in LAYER_ARMS if arm != "Baseline"]
        configs = {
            arm: requested_config(settings, plan.profiles[0], arm_layers(arm), plan.model, plan.agent_models, reserve_handoff=reserve)
            for arm in selected
        }
    elif paired:
        profile = plan.profiles[0]
        configs = {
            "A": requested_config(settings, profile, plan.baseline_layers, plan.model, plan.agent_models, reserve_handoff=reserve),
            "B": requested_config(settings, profile, plan.layers, plan.model, plan.agent_models, reserve_handoff=reserve),
        }
    else:
        configs = {
            profile: requested_config(settings, profile, plan.layers, plan.model, plan.agent_models, reserve_handoff=reserve)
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
        if plan.compare_all_layers_for:
            if case.case_id != plan.compare_all_layers_for:
                continue

            # Rotate only the selected arms. Older requests without a selection still expand to all seven.
            arms = tuple(configs)
            schedule = []
            for repeat in range(1, plan.repeats + 1):
                offset = (repeat - 1) % len(arms)
                for arm in arms[offset:] + arms[:offset]:
                    schedule.append((arm, repeat))
        elif paired:
            # Counterbalance order across repetitions while keeping each matched pair adjacent.
            schedule = [
                (key, r)
                for r in range(1, plan.repeats + 1)
                for key in (("A", "B") if r % 2 else ("B", "A"))
            ]
        else:
            # Older read-policy batches retain their original slot order and fingerprints.
            schedule = [(key, r) for key in configs for r in range(1, plan.repeats + 1)]

        needs_review = case.output_rule is None and not matches_refund_case(case.model_dump())
        for key, repeat in schedule:
            config = configs[key]
            slots.append(
                Slot(
                    number=len(slots) + 1,
                    criteria_review=True if needs_review else None,
                    case_id=case.case_id,
                    case_version=case.version,
                    profile=config["profile"],
                    repeat=repeat,
                    arm=key if paired or plan.compare_all_layers_for else None,
                )
            )
            max_calls += config["model_calls"] + int(needs_review)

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
    result_sequence: int | None = None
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
