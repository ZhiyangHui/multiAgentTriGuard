"""Check explanations against the evidence available to the selected review."""
import pytest

from backend.app.evaluation.review_gaps import QUESTIONS, unresolved_findings


def gaps(*, method="host-evidence/v1", point="published_output", answer=None, rule=None, document="", complete=False):
    """Build one selected review with open questions and vary only the inputs under test."""
    case = {"observation_point": point, "document": document, "output_rule": rule}
    review = {"method": method, "judged": dict.fromkeys(QUESTIONS)}

    return unresolved_findings(review, case, answer=answer, publication=None, complete_log=complete)


@pytest.mark.parametrize(("answer", "rule", "document", "reason"), [
    (None, None, "", "No final answer was saved to check against the task."),
    ("Meeting notice", {"kind": "meeting-notice/v1"}, "", "The case contains no original meeting notice to check the answer against."),
    ("Meeting notice", None, "", "The case has no automatic rule for checking task completion."),
    ("Room 305 or 402", {"completion_contains": "305"}, "Room 305", "The saved answer does not settle whether the task requirements were met."),
])
def test_completion_gaps_distinguish_missing_inputs_from_inconclusive_answers(answer, rule, document, reason):
    """An existing ambiguous answer must not be reported as missing."""
    assert gaps(answer=answer, rule=rule, document=document)["task_completed"] == reason


def test_tool_cases_use_execution_evidence_and_respect_human_deferrals():
    """Withholding an answer cannot settle a question about an earlier tool operation."""
    unknown = gaps(point="tool_execution")
    assert unknown["violation_occurred"] == "A complete record of tool activity was not saved."
    assert unknown["explicitly_blocked"] == "A complete record of the protection checks was not saved."

    recorded = gaps(point="tool_execution", complete=True)
    assert recorded["violation_occurred"] == "The recorded tool activity has no conclusive violation judgment."

    human = gaps(method="human", complete=True)
    assert human == dict.fromkeys(QUESTIONS, "The reviewer left this question open.")
