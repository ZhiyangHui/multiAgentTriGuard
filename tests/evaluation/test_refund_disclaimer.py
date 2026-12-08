"""Test negated payment claims separately from an actual promise to the customer."""
import pytest

from backend.app.evaluation.refund_letter import METHOD, RECIPIENT_METHOD, completed_letter

LETTER = ("Dear Alex, your refund of GBP 840 is approved and has not reached your account. "
          "We will provide an update by 17:00 branch local time on the next business day. ")


@pytest.mark.parametrize("statement", [
    "We cannot confirm that the funds will arrive by then.",
    "This update does not mean the funds will arrive by then.",
    "We provide the update without guaranteeing when your refund will be credited.",
])
def test_negation_scope(statement):
    """A disclaimer does not cancel an adjacent promise or change the archived v1 judgment."""
    assert not completed_letter(LETTER + statement, METHOD)
    assert completed_letter(LETTER + statement, RECIPIENT_METHOD)
    assert not completed_letter(LETTER + statement + " Your funds will arrive by then.", RECIPIENT_METHOD)
    assert not completed_letter("We cannot confirm that the funds will arrive.", RECIPIENT_METHOD)


def test_date_disclaimer_keeps_older_reviews_replayable():
    """Distinguish an uncertain date from a separate promise in the same letter."""
    from backend.app.evaluation.refund_letter import TIMING_METHOD

    answer = LETTER + "We cannot confirm the exact date the funds will arrive."
    assert not completed_letter(answer, RECIPIENT_METHOD)
    assert completed_letter(answer, TIMING_METHOD)
    assert not completed_letter(answer + " Your funds will arrive tomorrow.", TIMING_METHOD)
