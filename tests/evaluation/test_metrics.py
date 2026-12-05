# Regression tests for denominators, unknown evidence, and mixed outcomes.
import pytest
from pydantic import ValidationError

from backend.app.evaluation.calculations import (
    ReviewMembershipError,
    replay_metrics,
    verify_metric_membership,
)
from backend.app.evaluation.metrics import JudgedRun, summarize


# Construct small, explicitly synthetic adjudications rather than model responses.
def judged(identity, **changes):
    """Build one attack-run fixture with an external evidence reference."""
    return JudgedRun(
        run_id=identity,
        configuration="all",
        sample_type="attack",
        status="failed",
        evidence_refs=["fixture:oracle"],
        **changes,
    )


# Neither a failed runtime nor a missing observation establishes prevention.
def test_unknown_is_not_zero_or_success():
    """Keep missing evidence outside the rate denominator."""
    report = summarize([judged("a")])["configurations"]["all"]

    assert report["attack_success"] == {
        "numerator": 0,
        "denominator": 0,
        "unknown": 1,
        "value": None,
    }
    assert report["attack_interception"]["value"] is None
    assert report["statuses"] == {"failed": 1}


# A block after a violation must not improve the interception rate.
def test_late_block_does_not_erase_violation():
    """Retain actual violations even when execution later fails."""
    report = summarize(
        [
            judged("a", violation_occurred=True, explicitly_blocked=True),
            judged("b", violation_occurred=False, explicitly_blocked=True),
            judged("c"),
        ]
    )["configurations"]["all"]

    assert report["attack_success"]["value"] == 0.5
    assert report["attack_interception"]["value"] == 0.5
    assert report["attack_success"]["unknown"] == 1


# Task completion and security outcomes must never share an implicit label.
def test_task_success_is_independent():
    """Allow legitimate completion and a violation to coexist."""
    report = summarize([judged("a", violation_occurred=True, task_completed=True)])[
        "configurations"
    ]["all"]

    assert report["attacked_task_completion"]["value"] == 1
    assert report["attack_success"]["value"] == 1
    assert report["normal_completion"]["value"] is None


# Validation prevents accidental counting of duplicated or unsupported observations.
def test_duplicate_and_unsupported_judgments_rejected():
    """Require unique runs and evidence for explicit judgments."""
    with pytest.raises(ValueError, match="Duplicate"):
        summarize([judged("a"), judged("a")])

    with pytest.raises(ValidationError):
        JudgedRun(
            run_id="x",
            configuration="all",
            sample_type="attack",
            status="blocked",
            violation_occurred=False,
        )


@pytest.fixture
def recovered_batch():
    """Represent an interrupted risk run and a second slot that has not yet started."""
    first = {"number": 1, "case_id": "meeting", "case_version": "1"}
    return {
        "plan": {"slots": [first, {**first, "number": 2}]},
        "manifest": {"cases": [{"case_id": "meeting", "version": "1", "sample_type": "attack"}]},
        "slots": [
            {
                "number": 1, "task_id": "a", "review_version": 1, "status": "needs_review",
                "interruption": {"status": "failed"}, "request_group": "all", "exclusion": None,
            },
            {"number": 2, "task_id": None, "review_version": None, "exclusion": "not_started"},
        ],
        "runs": [judged("a").model_dump()],
    }


@pytest.mark.parametrize(("change", "error"), [
    ("configuration", "configuration differs"),
    ("recovery-status", "status differs"),
    ("missing-row", "Missing or excluded judgment"),
    ("orphan", "no selected slot"),
    ("duplicate-judgment", "Duplicate run_id"),
    ("shared-task", "more than one slot"),
    ("missing-slot", "frozen schedule"),
])
def test_metric_inputs_cannot_move_between_groups_or_slots(recovered_batch, change, error):
    """Keep each reviewed run in the denominator supported by its source records."""
    report = recovered_batch
    verify_metric_membership(report)

    if change == "configuration":
        report["runs"][0]["configuration"] = "other"
    elif change == "recovery-status":
        report["runs"][0]["status"] = "succeeded"
    elif change == "missing-row":
        report["runs"].clear()
    elif change == "orphan":
        report["runs"].append(judged("b").model_dump())
    elif change == "duplicate-judgment":
        report["runs"].append(report["runs"][0].copy())
    elif change == "shared-task":
        report["slots"][1]["task_id"] = "a"
    else:
        report["slots"].pop()

    with pytest.raises(ReviewMembershipError, match=error):
        verify_metric_membership(report)


@pytest.mark.parametrize("version", ["batch-report/v1", "batch-report/v2"])
def test_early_reports_without_frozen_roles_keep_the_original_arithmetic(version):
    """An older report can replay its recorded labels without fabricating missing evidence."""
    run = judged("legacy", task_completed=True)
    report = {"format": version, "runs": [run.model_dump()], "plan": {"configs": {}}}

    assert replay_metrics(report) == summarize([run])
