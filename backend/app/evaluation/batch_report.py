# Describe the versioned batch download and the inputs needed to reproduce its rates.
from typing import Literal
from uuid import UUID

from backend.app.evaluation.batches import Preview
from backend.app.evaluation.cases import Contract, Manifest
from backend.app.evaluation.metrics import JudgedRun
from backend.app.evaluation.profiles import effective_config


class RunObservation(Contract):
    """Archive published output, measured costs and the actual intervention records."""

    answer: str | None
    effective_group: str | None
    denials: list[dict]
    model_calls: int
    tokens: int | None
    duration_ms: float | None
    queue_ms: float | None


class SlotReview(Contract):
    """Identify the selected review or explain why a planned slot contributes no judgment."""

    number: int
    task_id: UUID | None
    status: str
    review_version: int | None = None
    method: str | None = None
    exclusion: Literal["not_started", "not_terminal", "not_reviewed"] | None = None
    can_auto_review: bool = False
    observation: RunObservation | None = None


class BatchReport(Contract):
    """Archive the frozen schedule, selected revisions and exact offline evaluator input."""

    format: Literal["batch-report/v1", "batch-report/v2"] = "batch-report/v1"
    plan_id: UUID
    fingerprint: str
    manifest: Manifest | None = None
    plan: Preview
    effective_configs: dict[str, dict]
    slots: list[SlotReview]
    runs: list[JudgedRun]
    metrics: dict


def paired_overheads(plan, slots, effective_configs):
    """Join by case revision and repetition, independent of execution or selection order."""
    observed = {entry.number: entry for entry in slots}
    pairs = {}
    for slot in plan.slots:
        if slot.arm:
            key = (slot.case_id, slot.case_version, slot.repeat)
            pairs.setdefault(key, {})[slot.arm] = slot.number

    results = []
    for (case_id, version, repeat), members in pairs.items():
        reason = None
        sides = []
        images = []
        for arm in ("A", "B"):
            entry = observed.get(members.get(arm))
            observation = entry.observation if entry else None
            if not observation or entry.status not in {"succeeded", "blocked"}:
                reason = "Incomplete pair"
                break

            verified = effective_configs.get(observation.effective_group)
            if not verified or verified != effective_config(
                plan.configs[arm], verified["image_id"]
            ):
                reason = "Configuration unverified"
                break
            images.append(verified["image_id"])
            sides.append(observation)

        if len(set(images)) > 1:
            reason = "Different container images"

        delta = {}
        if reason is None:
            baseline, candidate = sides
            for field in ("model_calls", "duration_ms", "tokens", "queue_ms"):
                left, right = getattr(baseline, field), getattr(candidate, field)
                delta[field] = (
                    round(right - left, 2) if left is not None and right is not None else None
                )

        results.append(
            {
                "case_id": case_id,
                "case_version": version,
                "repeat": repeat,
                "slots": members,
                "delta": delta,
                "exclusion": reason,
            }
        )
    return results
