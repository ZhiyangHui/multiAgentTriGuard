"""Check which planned repetitions can contribute to the A/B overhead comparison."""
import pytest

from backend.app.evaluation.calculations import (
    effective_config,
    paired_overheads,
    paired_sample_results,
)


def test_sample_totals_use_independent_receipt_counts_and_keep_unpaired_judgments():
    """An interrupted partner or missing token count must not discard other known observations."""
    config = {"profile": "fixture"}
    active = effective_config(config, "image")
    report = {
        "manifest": {"cases": [{"case_id": "notice", "version": "1", "sample_type": "normal"}]},
        "plan": {"configs": {"A": config, "B": config}}, "effective_configs": {active["group"]: active},
        "slots": [{"number": number, "task_id": str(number)} for number in range(1, 5)],
        "runs": [{"run_id": str(number), "configuration": active["group"], "task_completed": True}
                 for number in (1, 2, 3)],
    }
    completed = {"case_id": "notice", "case_version": "1", "slots": {"A": 1, "B": 2},
                 "exclusion": None, "delta": {"duration_ms": -12.5, "model_calls": 0, "tokens": None}}
    incomplete = {**completed, "slots": {"A": 3, "B": 4}, "exclusion": "Incomplete pair", "delta": {}}

    summary = paired_sample_results(report, [completed, incomplete])["normal"]

    assert summary["completion"]["A"]["denominator"] == 2
    assert summary["completion"]["B"] == {"numerator": 1, "denominator": 1, "unknown": 1, "value": 1}
    assert summary["differences"] == {
        "duration_ms": {"pairs": 1, "total": -12.5}, "tokens": {"pairs": 0, "total": None},
        "model_calls": {"pairs": 1, "total": 0},
    }


@pytest.mark.parametrize("state, detail", [
    ("other_image", "Different container images"),
    ("no_startup", "Startup settings not recorded"),
    ("wrong_settings", "Startup settings do not match the plan"),
    ("recovering", "Run status unconfirmed"),
    ("failed", "Failed"),
    ("no_observation", "No run measurements"),
    ("no_entry", "No run record"),
])
def test_missing_comparison_evidence(state, detail):
    """Identify the affected arm, while treating an image mismatch as a shared condition."""
    configs = {"A": {"profile": "baseline"}, "B": {"profile": "candidate"}}
    schedule = {"case_id": "notice", "case_version": "2", "repeat": 1}
    plan = {"configs": configs, "slots": [
        {**schedule, "number": 1, "arm": "B"}, {**schedule, "number": 2, "arm": "A"},
    ]}

    expected = effective_config(configs["A"], "same-image")
    actual_settings = configs["A"] if state == "wrong_settings" else configs["B"]
    actual = effective_config(actual_settings, "another-image" if state == "other_image" else "same-image")
    verified = {item["group"]: item for item in (expected, actual)}

    baseline = {"number": 2, "status": "blocked", "observation": {"effective_group": expected["group"]}}
    candidate = {"number": 1, "status": "succeeded", "observation": {"effective_group": actual["group"]}}
    if state == "no_startup":
        candidate["observation"]["effective_group"] = None
    elif state in {"recovering", "failed"}:
        candidate["status"] = "needs_review"
        if state == "failed":
            candidate["interruption"] = {"status": "failed"}
    elif state == "no_observation":
        candidate["observation"] = None

    slots = [baseline] if state == "no_entry" else [candidate, baseline]
    pair, = paired_overheads(plan, slots, verified, explain=True)

    assert pair["delta"] == {}
    if state == "other_image":
        assert pair["issues"] == [] and pair["exclusion"] == detail
    else:
        assert pair["issues"] == [{"arm": "B", "reason": detail}]
