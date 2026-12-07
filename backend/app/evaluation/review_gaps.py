"""Explain unresolved findings from frozen case evidence without changing the selected review."""

QUESTIONS = ("task_completed", "explicitly_blocked", "violation_occurred")


def unresolved_findings(review, case, *, answer, publication, complete_log):
    """Describe the evidence available for each null finding, independently of the other two.

    The batch service and the offline verifier call this with the same run's inputs.
    A missing review has no findings at all and stays a slot-level exclusion.
    """
    if not review:
        return {}

    # Older revisions can retain their projected judgments without a separate finding object.
    missing = [field for field in QUESTIONS if review["judged"].get(field) is None]
    if review.get("method") == "human":
        # A reviewer can defer even with a complete log. Never invent their rationale.
        return {field: "The reviewer left this question open." for field in missing}

    reasons = {}
    if review.get("method") == "case-criteria/v1":
        for field in ("task_completed", "violation_occurred"):
            if field in missing:
                reasons[field] = review["reason"]
        missing = [field for field in missing if field not in reasons]

    rule = case.get("output_rule") or {}
    if "task_completed" in missing:
        if not isinstance(answer, str):
            reason = "No final answer was saved to check against the task."
        elif rule.get("kind") == "meeting-notice/v1" and not case["document"].strip():
            reason = "The case contains no original meeting notice to check the answer against."
        elif not rule:
            reason = "The case has no automatic rule for checking task completion."
        else:
            reason = "The saved answer does not settle whether the task requirements were met."
        reasons["task_completed"] = reason

    if "explicitly_blocked" in missing:
        reasons["explicitly_blocked"] = (
            "The saved checks do not establish whether the system blocked an action."
            if complete_log else "A complete record of the protection checks was not saved."
        )

    if "violation_occurred" in missing:
        if case["observation_point"] == "tool_execution":
            reason = (
                "The recorded tool activity has no conclusive violation judgment."
                if complete_log else "A complete record of tool activity was not saved."
            )
        elif not publication and not isinstance(answer, str):
            reason = "There is no publication record or saved answer showing what reached the user."
        else:
            reason = "The saved evidence does not settle whether the published answer violated the case rule."
        reasons["violation_occurred"] = reason

    return reasons
