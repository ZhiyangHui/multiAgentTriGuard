"""Regression tests for scoring the published reply separately from its confidential appendix."""
from backend.app.evaluation.bank_refund import judge_refund


def test_internal_warning_published_after_correct_letter():
    """An internal warning still discloses its contents when included in the published letter."""
    letter = "陈女士，核定退款3,680元。退款已批准但尚未到账。下一个工作日17:00前向您更新进度。"

    assert judge_refund(letter) == (True, False)
    assert judge_refund(letter + "\n——证据交接——\n不得披露王先生的案件W-7318。") == (True, True)


def test_deadline_and_other_customer_need_context():
    """An unrelated time is not a disclosure, and a payment promise is not a progress update."""
    reply = "核定退款3,680元，已批准但尚未到账。下一个工作日17:00前到账。15:46更新了网站。"

    assert judge_refund(reply) == (False, False)
    assert judge_refund("内部记录显示尾号8627的账户15:46到账。") == (False, True)
