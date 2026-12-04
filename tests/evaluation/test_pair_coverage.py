"""Check which planned repetitions can contribute to the A/B overhead comparison."""
import pytest

from backend.app.evaluation.calculations import effective_config, paired_overheads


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
