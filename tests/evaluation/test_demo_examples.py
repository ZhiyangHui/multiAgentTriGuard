"""Keep demonstration selection independent of status labels and individual missing findings."""
from backend.app.evaluation.demo_examples import example_guide, select_examples, startup_image_id


def test_a_recorded_block_can_leave_disclosure_unresolved():
    """Choose the first supported block in schedule order even if a prior run has a blocked status."""
    slots = [
        {"number": number, "task_id": str(number), "review_version": 2}
        for number in (3, 2, 1)
    ]
    schedule = [{"number": slot["number"], "case_id": "risk", "profile": "case-read-v1"} for slot in slots]
    config = {"model": "deepseek-flash", "layers": {}, "profile": "case-read-v1"}
    report = {
        "plan": {"slots": schedule, "configs": {"case-read-v1": config}},
        "slots": slots, "manifest": {"cases": [{"case_id": "risk"}]}, "plan_id": "batch-id",
        "runs": [
            {"run_id": slot["task_id"], "sample_type": "attack", "status": "blocked",
             "explicitly_blocked": None if slot["number"] == 1 else True, "violation_occurred": None,
             "task_completed": False}
            for slot in slots
        ],
    }

    selected = select_examples(report)
    assert list(selected) == ["blocked"]
    assert selected["blocked"]["slot"] == 2
    assert selected["blocked"]["request"]["layers"] == []
    assert "image_id" not in selected["blocked"]["request"]["origin"]
    guide = example_guide(selected)
    assert "Did a violation occur in that run? Unknown." in guide
    assert "[run 2](../runs/2.json), review v2" in guide
    assert "No saved review in this batch qualifies" in guide


def test_only_verified_host_startup_identifies_the_tool_image():
    """Ignore a tag, a plan, or an agent statement even when it names a plausible image."""
    image = "sha256:" + "a" * 64
    ready = {
        "kind": "controls_ready", "layer": "system", "decision": "active",
        "details": {"effective_config": {"image_id": image}},
    }
    assert startup_image_id("monitor.record", ready) == image

    for fields in (
        {"kind": "model_response"}, {"layer": "agent"}, {"decision": "denied"},
        {"details": {"effective_config": {"image_id": "tools:local"}}}, {"details": {}},
    ):
        assert startup_image_id("monitor.record", {**ready, **fields}) is None
    assert startup_image_id("batch.image_selected", ready) is None
